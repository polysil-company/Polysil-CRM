"""The subsidy block on a subsidised quotation (FS-057).

One calculator answer for one category, stored with the quotation. The
calculation runs on the lead's scheme; a request that names no scheme takes the
lead's (the request model defaults to GGRC, so an absent key is read from
`model_fields_set`, plan review B-3). Writes go through the definers: the app
role holds SELECT only on `quotation_subsidy`.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from decimal import Decimal
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.domain.pricing.tax import MAX_DOCUMENT_TOTAL, compute_charge, default_charge_slab
from api.domain.pricing.types import PricingError
from api.errors import ConflictError, ForbiddenError, NotFoundError, ValidationFailed
from api.schemas import quotations as sch
from api.schemas.subsidy import CalculateRequest
from api.services import pricing, rate_lock, subsidy_schemes
from api.services import subsidy as engine
from api.services.clock import today_ist
from api.services.subsidy_applications import _prefixed, figures_for

log = structlog.get_logger(__name__)

DRIFT = Decimal("0.01")      # GAP-462: the 1 % is ours; a setting when the client names one
CENT = Decimal("0.01")
GST_DRIFT = Decimal("0.02")   # FS-118 rule 5a: two halves, a paisa of rounding each
_RATE_FIELD = "calculation.installation_rate_per_ha"


def _state(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(getattr(exc.orig, "__cause__", None),
                                                          "sqlstate", None)


async def lead_scheme(db: AsyncSession, lead_id: str) -> str:
    sid = await subsidy_schemes.scheme_id_for_lead(db, lead_id)
    code: str = (await db.execute(text("SELECT code::text FROM subsidy_scheme WHERE id = :i"),
                                  {"i": sid})).scalar_one()
    return code


async def set_block(db: AsyncSession, row: Any, body: sch.QuotationSubsidyIn) -> list[str]:
    """Rule 2. `row` is the quotation, already locked behind its lead. Returns the
    warnings the calculation raised."""
    if row.status != "draft":
        raise ConflictError("Only a draft takes a subsidy.", code="quotation_not_draft")
    if row.sales_type != "subsidised":
        raise ValidationFailed("Only a subsidised quotation takes a subsidy.",
                               code="not_subsidised", fields={"sales_type": row.sales_type})
    lead_id = str(row.lead_id)
    mis = (await db.execute(text(
        "SELECT ms.code FROM lead l JOIN mis_system ms ON ms.id = l.mis_system_id "
        "WHERE l.id = CAST(:l AS uuid)"), {"l": lead_id})).scalar_one_or_none()
    if mis is not None and body.calculation.system_type != mis:
        raise ValidationFailed(fields={"calculation.system_type": f"the lead's system is {mis}"})
    scheme = await lead_scheme(db, lead_id)
    calc_req = body.calculation
    if "scheme" not in calc_req.model_fields_set:
        calc_req = calc_req.model_copy(update={"scheme": scheme})
    elif calc_req.scheme.upper() != scheme.upper():
        raise ValidationFailed(fields={"calculation.scheme": f"This lead's scheme is {scheme}."})
    if scheme.upper() in rate_lock.LOCKED_SCHEMES:
        # FS-110 EC-6: one price date for the masters and the rates, the quotation's
        price_day = row.price_effective_date or today_ist()
        if calc_req.as_of is not None and calc_req.as_of != price_day:
            raise ValidationFailed(fields={"calculation.as_of":
                                           f"The quotation is priced on {price_day.isoformat()}."})
        calc_req = calc_req.model_copy(update={"as_of": price_day})
        await rate_lock.check(
            db, calc_req, place_territory_id=str(row.place_of_supply_territory_id),
            partner_id=str(row.partner_id) if row.partner_id else None,
            chosen_list_id=str(row.chosen_price_list_id) if row.chosen_price_list_id else None,
            as_of=price_day)
    await rate_lock.check_quantities(db, calc_req)
    try:
        calc = await engine.calculate(db, calc_req)
    except ValidationFailed as exc:
        raise _prefixed(exc) from exc
    except NotFoundError as exc:
        # no masters in force on that date is the caller's date, not a missing quotation
        raise ValidationFailed(str(exc), code="masters_not_in_force",
                               fields={"calculation.as_of": str(exc)}) from exc
    subsidy, farmer, name, pct = figures_for(calc, body.category_code)
    total = Decimal(calc.total.blocks.total_incl_gst)
    flat = Decimal(calc.total.blocks.flat_inspection)
    warnings = list(calc.warnings)
    if subsidy > total + flat:
        # FS-056 GAP-458: a scheme that pays above the cost is held to the cost here,
        # so the order's checks (subsidy at most the material) hold
        warnings.append(f"subsidy_capped_at_cost: the scheme's {subsidy} is held to the cost "
                        f"{total + flat}")
        subsidy, farmer = total + flat, Decimal(0)
    try:
        async with db.begin_nested():
            await db.execute(text(
                "SELECT quotation_subsidy_set(CAST(:q AS uuid), :sc, :sy, :cc, :cn, "
                "CAST(:cp AS numeric), CAST(:req AS jsonb), CAST(:calc AS jsonb), :tc, :fl, :sub, "
                ":fs, :fv, :as_of)"),
                {"q": str(row.id), "sc": scheme.upper(), "sy": calc_req.system_type,
                 "cc": body.category_code, "cn": name, "cp": pct,
                 "req": calc_req.model_dump_json(), "calc": calc.model_dump_json(),
                 "tc": total, "fl": flat, "sub": subsidy, "fs": farmer,
                 "fv": calc.masters.formula_version,
                 "as_of": dt.date.fromisoformat(calc.masters.as_of)})
    except DBAPIError as exc:
        state = _state(exc)
        if state == "42501":
            raise ForbiddenError("You may not set a quotation's subsidy.") from exc
        if state == "QSBNF":
            raise NotFoundError("No such quotation.") from exc
        if state == "QSBND":
            raise ConflictError("Only a draft takes a subsidy.",
                                code="quotation_not_draft") from exc
        if state == "QSBTY":
            raise ValidationFailed("Only a subsidised quotation takes a subsidy.",
                                   code="not_subsidised",
                                   fields={"sales_type": "not subsidised"}) from exc
        raise
    return warnings + await set_installation(db, str(row.id))


# ── the installation row (FS-118) ────────────────────────────────────────────

_INSTALLATION = "s.calculation->'total'->'blocks'"


async def held_charges(db: AsyncSession, quotation_id: str) -> pricing.Charges:
    """What a subsidised quotation charges besides its goods: the stored calculation's
    installation, and nothing else (rule 2). Empty with no calculation or none in it."""
    got = (await db.execute(text(
        f"SELECT CAST({_INSTALLATION}->>'installation' AS numeric) FROM quotation_subsidy s "
        "WHERE s.quotation_id = CAST(:q AS uuid)"), {"q": quotation_id})).scalar_one_or_none()
    amount = Decimal(got or 0).quantize(CENT)
    return {"installation": pricing.FreightSpec(amount=amount)} if amount else {}


async def set_installation(db: AsyncSession, quotation_id: str) -> list[str]:
    """Rule 3: the draft's installation is its calculation's, just written. The goods
    are not priced again (rule 3a): the header moves by the old row and the new one, in
    one statement, because the taxable identity is checked on each. Returns warnings."""
    spec = (await held_charges(db, quotation_id)).get("installation")
    row = (await db.execute(text(
        "SELECT q.intra_state, q.taxable, q.cgst, q.sgst, q.igst, q.total, "
        "q.installation_amount, q.installation_cgst, q.installation_sgst, q.installation_igst, "
        "q.installation_total, "
        f"COALESCE(CAST({_INSTALLATION}->>'cgst_c' AS numeric), 0) "
        f"+ COALESCE(CAST({_INSTALLATION}->>'sgst_c' AS numeric), 0) AS asked_gst, "
        "(SELECT array_agg(l.gst_slab) FROM quotation_line l WHERE l.quotation_id = q.id) AS slabs "
        "FROM quotation q LEFT JOIN quotation_subsidy s ON s.quotation_id = q.id "
        "WHERE q.id = CAST(:q AS uuid)"), {"q": quotation_id})).one()
    new = None
    if spec is not None and row.slabs:      # an old draft with no line gets it with its first
        try:
            new = compute_charge("installation", amount=spec.amount, chosen=False,
                                 slab=default_charge_slab("installation", row.slabs,
                                                          "subsidised"),
                                 intra_state=bool(row.intra_state))
        except PricingError as exc:
            raise ValidationFailed(exc.message, code=exc.code,
                                   fields={_RATE_FIELD: exc.message}) from exc
    put = pricing.charge_values("installation", new)
    head = {f: Decimal(getattr(row, f)) - Decimal(getattr(row, f"installation_{of}") or 0)
            + Decimal(put[f"installation_{of}"] or 0)
            for f, of in (("taxable", "amount"), ("cgst", "cgst"), ("sgst", "sgst"),
                          ("igst", "igst"), ("total", "total"))}
    if head["total"] > MAX_DOCUMENT_TOTAL:
        why = f"A document total may not exceed {MAX_DOCUMENT_TOTAL:f}."
        raise ValidationFailed(why, code="document_total_too_large", fields={_RATE_FIELD: why})
    sets = ", ".join(f"{c} = :{c}" for c in (*put, *head))
    await db.execute(text(f"UPDATE quotation SET {sets} WHERE id = CAST(:q AS uuid)"),
                     {**put, **head, "q": quotation_id})
    if new is None:
        return []
    charged = new.money.cgst + new.money.sgst + new.money.igst
    if abs(charged - Decimal(row.asked_gst)) <= GST_DRIFT:
        return []
    return [f"installation_gst_differs: the installation's GST is {charged} here and "
            f"{Decimal(row.asked_gst).quantize(CENT)} in the calculation"]


# ── from a subsidy application (FS-112 rev 2) ────────────────────────────────

_APPLICATION = "subsidy_application_id"
_LINE_PATH = re.compile(r"^calculation\.(?:crops\[(\d+)\]\.lines|head_lines)\[(\d+)\]")


async def application_for(db: AsyncSession, application_id: str, lead_id: str) -> Any:
    """The application a quotation on this lead may take its subsidy from. Read after
    the lead is locked: a cancel locks the lead first. One made on a lead merged into
    this one counts, as the quotation list has it (AC-LEAD-8)."""
    app = (await db.execute(text(
        "SELECT a.id, a.status::text AS status, a.category_code, a.calculation_request, a.subsidy, "
        "a.farmer_share, (a.lead_id = CAST(:l AS uuid) OR EXISTS (SELECT 1 FROM lead m "
        "WHERE m.id = a.lead_id AND m.merged_into_id = CAST(:l AS uuid))) AS on_lead "
        "FROM subsidy_application a WHERE a.id = CAST(:a AS uuid)"),
        {"a": application_id, "l": lead_id})).one_or_none()
    if app is None:
        raise ValidationFailed("No such subsidy application.", code="application_not_readable",
                               fields={_APPLICATION: "not found"})
    if not app.on_lead:
        raise ValidationFailed("The subsidy application is on another lead.",
                               code="application_of_another_lead",
                               fields={_APPLICATION: "on another lead"})
    if app.status == "cancelled":
        raise ValidationFailed("The subsidy application was cancelled.",
                               code="application_cancelled", fields={_APPLICATION: "cancelled"})
    return app


def _reason(exc: ValidationFailed, req: CalculateRequest | None) -> str:
    """Why a design was not calculated, as one sentence for the user, who saw no form:
    the texts of the items and the category at fault, never a path; else the refusal's
    message; else, as many carry only the default one, the fields' texts."""
    fields = exc.fields or {}
    at_fault = {k: v for k, v in fields.items() if _LINE_PATH.match(k) or k == "category_code"}
    if not at_fault and exc.message != ValidationFailed.message:
        return exc.message.rstrip(".") + "."
    said: list[str] = []
    for path, why in (at_fault or fields).items():
        where = _LINE_PATH.match(path)
        if where is not None and req is not None:
            crop, at = where.groups()
            lines = req.head_lines if crop is None else req.crops[int(crop)].lines
            name = lines[int(at)].description
            why = why if name.lower() in why.lower() else f"{name}: {why}"
        elif path == "category_code":
            why = f"The farmer's category: {why}"
        said.append(why[:1].upper() + why[1:])
    said = list(dict.fromkeys(said)) or [exc.message]
    first = said[0].rstrip(".")
    return f"{first}, and {len(said) - 1} more." if len(said) > 1 else f"{first}."


async def fill_from_application(db: AsyncSession, row: Any, app: Any) -> list[str]:
    """Calculate the application's design on a draft just created, and store it as its
    subsidy. `row` is the draft, locked, its header figures written. Returns warnings.

    A design that cannot be calculated here never costs the user the draft (rule 5):
    it comes back as `subsidy_not_filled`. Only a refused rule does that; a fault in the
    database or in our code still fails the request."""
    req: CalculateRequest | None = None
    day = row.price_effective_date or today_ist()
    try:
        async with db.begin_nested():
            if day > today_ist():
                raise ValidationFailed("The price date is in the future, and a subsidy is "
                                       "calculated on today's date or before")
            raw = app.calculation_request
            try:
                req = CalculateRequest.model_validate(json.loads(raw) if isinstance(raw, str)
                                                      else raw)
            except ValidationError as exc:
                # pydantic's text repeats the input: it goes nowhere near the answer
                raise ValidationFailed("The application's design was saved in an older "
                                       "format") from exc
            req = req.model_copy(update={"as_of": day})
            req = await rate_lock.reprice(
                db, req, place_territory_id=str(row.place_of_supply_territory_id),
                partner_id=str(row.partner_id) if row.partner_id else None,
                chosen_list_id=str(row.chosen_price_list_id) if row.chosen_price_list_id else None,
                as_of=day)
            warnings = await set_block(db, row, sch.QuotationSubsidyIn(
                category_code=app.category_code, calculation=req))
    except ValidationFailed as exc:
        log.info("quotation.subsidy_not_filled", code=exc.code, quotation_id=str(row.id),
                 application_id=str(app.id))
        return [f"subsidy_not_filled: {_reason(exc, req)}"]
    now = (await db.execute(text(
        "SELECT subsidy, farmer_share FROM quotation_subsidy "
        "WHERE quotation_id = CAST(:q AS uuid)"), {"q": str(row.id)})).one()
    if (now.subsidy, now.farmer_share) != (app.subsidy, app.farmer_share):
        # GAP-463, GAP-465: a dealer's price tier, a moved price or a revised scheme
        warnings.append("subsidy_differs_from_application: The subsidy or the farmer's share is "
                        "not the application's. Check it before sending.")
    return warnings


async def block(db: AsyncSession, quotation_id: str,
                quotation_total: Decimal) -> tuple[sch.QuotationSubsidy | None, list[str]]:
    r = (await db.execute(text(
        "SELECT scheme_code, system_type, category_code, category_name, category_pct, total_cost, "
        "flat_charge, subsidy, farmer_share, as_of, formula_version, "
        # before FS-119 a calculation kept only its tables, not the day they started
        "COALESCE(calculation->'masters'->>'unit_cost_as_of', (SELECT max(m.effective_from)::text "
        "FROM unit_cost_matrix m WHERE m.id::text IN ("
        "calculation->'masters'->>'regular_matrix_id', "
        "calculation->'masters'->>'seven_year_matrix_id'))) AS cost_day, "
        "COALESCE(CAST(calculation->'total'->'blocks'->>'gst_paid_by_state' AS numeric), 0) "
        "AS state_gst FROM quotation_subsidy "
        "WHERE quotation_id = CAST(:q AS uuid)"), {"q": quotation_id})).one_or_none()
    if r is None:
        return None, []
    cost = Decimal(r.total_cost) + Decimal(r.flat_charge)
    warnings = []
    # rule 4: the lines are what is sold; the calculation is what the scheme pays on
    if quotation_total <= 0 or abs(cost - quotation_total) > quotation_total * DRIFT:
        warnings.append(f"calculation_total_differs: the calculation's total {cost} differs from "
                        f"the quotation's {quotation_total}")
    out = sch.QuotationSubsidy(
        scheme=r.scheme_code, system_type=r.system_type,
        category=sch.SubsidyCategory(code=r.category_code, name=r.category_name,
                                     pct=f"{Decimal(r.category_pct).normalize():f}"),
        total_cost=f"{cost.quantize(CENT):.2f}", flat_charge=f"{Decimal(r.flat_charge):.2f}",
        subsidy=f"{Decimal(r.subsidy):.2f}", farmer_share=f"{Decimal(r.farmer_share):.2f}",
        as_of=r.as_of.isoformat(), formula_version=r.formula_version,
        unit_cost_as_of=r.cost_day,
        gst_paid_by_state=f"{Decimal(r.state_gst):.2f}")
    return out, warnings


async def _lead_system(db: AsyncSession, lead_id: str) -> str | None:
    got: str | None = (await db.execute(text(
        "SELECT ms.code FROM lead l JOIN mis_system ms ON ms.id = l.mis_system_id "
        "WHERE l.id = CAST(:l AS uuid)"), {"l": lead_id})).scalar_one_or_none()
    return got


async def _same_system(db: AsyncSession, lead_id: str, held: str, field: str) -> None:
    """Code review F-3: the lead's system can be corrected after the calculation."""
    now = await _lead_system(db, lead_id)
    if now is not None and now != held:
        raise ValidationFailed(f"The lead's system is now {now}. Calculate the subsidy again.",
                               code="subsidy_system_changed", fields={field: "recalculate"})


async def check_ready(db: AsyncSession, quotation_id: str, lead_id: str) -> None:
    """Rule 5 and EC-2: a subsidised quotation is sent with a block on the lead's
    current scheme. FS-118 rule 9: and with the calculation's installation on it."""
    held = (await db.execute(text(
        "SELECT s.scheme_code, s.system_type, COALESCE(q.installation_amount, 0) AS installation "
        "FROM quotation_subsidy s JOIN quotation q ON q.id = s.quotation_id "
        "WHERE s.quotation_id = CAST(:q AS uuid)"),
        {"q": quotation_id})).one_or_none()
    if held is None:
        raise ValidationFailed("Calculate the subsidy before sending.", code="subsidy_missing",
                               fields={"subsidy": "required"})
    scheme = held.scheme_code
    await _same_system(db, lead_id, held.system_type, "subsidy")
    now = await lead_scheme(db, lead_id)
    if now.upper() != scheme.upper():
        raise ValidationFailed(f"The lead's scheme is now {now}. Calculate the subsidy again.",
                               code="subsidy_scheme_changed", fields={"subsidy": "recalculate"})
    spec = (await held_charges(db, quotation_id)).get("installation")
    if Decimal(held.installation) != (spec.amount if spec is not None else 0):
        raise ValidationFailed("Save the quotation again: its installation is not on it yet.",
                               code="installation_not_current", fields={"subsidy": "save again"})


async def copy(db: AsyncSession, src: str, dst: str, lead_id: str) -> list[str]:
    """Rule 6: a revision carries the block while the lead's scheme is unchanged."""
    scheme = (await db.execute(text(
        "SELECT scheme_code FROM quotation_subsidy WHERE quotation_id = CAST(:q AS uuid)"),
        {"q": src})).scalar_one_or_none()
    if scheme is None:
        return []
    try:
        now = await lead_scheme(db, lead_id)
    except (ValidationFailed, NotFoundError):
        now = None
    if now is None or now.upper() != scheme.upper():
        return ["subsidy_not_carried: the lead's scheme changed; calculate the subsidy again"]
    if scheme.upper() in rate_lock.LOCKED_SCHEMES:
        # FS-110 EC-7: GGRC rates are the price list's on the quotation's date; a
        # revision on another date would carry the old date's rates
        days = (await db.execute(text(
            "SELECT (SELECT price_effective_date FROM quotation WHERE id = CAST(:f AS uuid)) "
            "IS NOT DISTINCT FROM "
            "(SELECT price_effective_date FROM quotation WHERE id = CAST(:t AS uuid))"),
            {"f": src, "t": dst})).scalar_one()
        if not days:
            return ["subsidy_not_carried: the price date changed; calculate the subsidy again"]
    await db.execute(text("SELECT quotation_subsidy_copy(CAST(:f AS uuid), CAST(:t AS uuid))"),
                     {"f": src, "t": dst})
    return []


async def calculation(db: AsyncSession, quotation_id: str) -> dict[str, Any]:
    got = (await db.execute(text(
        "SELECT calculation FROM quotation_subsidy WHERE quotation_id = CAST(:q AS uuid)"),
        {"q": quotation_id})).scalar_one_or_none()
    if got is None:
        raise NotFoundError("This quotation has no subsidy calculation.")
    data: dict[str, Any] = got
    return data


async def for_order(db: AsyncSession, quotation_id: str, lead_id: str) -> dict[str, Decimal]:
    """Rule 8: the order's subsidy from the quotation's block. Material is the
    calculation's total with any flat charge, so subsidy and share stay within it
    whatever the order's lines come to (plan review S-3). FS-063 rule 13: the
    order's subsidy is what the government pays, so AP's state GST joins it and
    material less subsidy is the farmer's share exactly."""
    r = (await db.execute(text(
        "SELECT scheme_code, system_type, total_cost, flat_charge, subsidy, farmer_share, "
        "COALESCE(CAST(calculation->'total'->'blocks'->>'gst_paid_by_state' AS numeric), 0) "
        "AS state_gst FROM quotation_subsidy WHERE quotation_id = CAST(:q AS uuid)"),
        {"q": quotation_id})).one_or_none()
    if r is None:
        raise ValidationFailed("The quotation has no subsidy calculation.",
                               code="quotation_subsidy_missing",
                               fields={"quotation_ids": quotation_id})
    await _same_system(db, lead_id, r.system_type, "quotation_ids")
    now = await lead_scheme(db, lead_id)
    if now.upper() != r.scheme_code.upper():
        raise ValidationFailed(f"The lead's scheme is now {now}. Revise the quotation.",
                               code="subsidy_scheme_changed",
                               fields={"quotation_ids": quotation_id})
    return {"material": Decimal(r.total_cost) + Decimal(r.flat_charge),
            "subsidy": Decimal(r.subsidy) + Decimal(r.state_gst),
            "farmer": Decimal(r.farmer_share)}
