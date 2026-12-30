"""BOQ templates for the subsidy calculator (FS-108).

Head office (`masters.edit`) keeps named product lists per system; co-ordinators
(`subsidy.view`) fill one into calculator lines. Written directly under RLS, as the
website and masters tables are. Fill stores nothing and reads rates the way the
pricing engine does, without `price_document`, so a missing rate, HSN or seller
registration never refuses it (rule 8, edge case EC-4).
"""

# ruff: noqa: E501  (SQL and field descriptions)

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.domain import boq_templates as domain
from api.domain.pricing.resolve import pick
from api.domain.pricing.types import PriceList, price_sales_type
from api.errors import ApiError, ConflictError, ForbiddenError, NotFoundError, ValidationFailed
from api.schemas import boq_templates as sch
from api.services import pricing, quotation_subsidy
from api.services import subsidy as subsidy_service
from api.services.clock import today_ist

SALE_TYPE = "subsidised"


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(getattr(exc.orig, "__cause__", None),
                                                          "sqlstate", None)


def _q(v: Decimal) -> str:
    return f"{v:f}"


async def _can_edit(db: AsyncSession) -> bool:
    return bool((await db.execute(text("SELECT app_has_permission('masters', 'edit')"))).scalar())


def _staff(caller: Caller) -> None:
    if caller.user_type != "staff" or caller.partner_id is not None:
        raise ForbiddenError("Only staff use BOQ templates.")


async def _event(db: AsyncSession, caller: Caller, template_id: str, kind: str,
                 payload: dict[str, Any]) -> None:
    # CLAUDE.md 4.1 rule 7, in the same transaction; read through the template's own
    # visibility (activity.py ENTITY_BY_ID)
    await db.execute(text(
        "INSERT INTO activity_event (entity_type, entity_id, kind, actor_id, payload) "
        "VALUES ('boq_template', CAST(:i AS uuid), :k, CAST(:me AS uuid), "
        "CAST(:p AS jsonb) || jsonb_build_object('actor_name', "
        "coalesce((SELECT full_name FROM app_user WHERE id = CAST(:me AS uuid)), '')))"),
        {"i": template_id, "k": kind, "me": caller.user_id, "p": json.dumps(payload, default=str)})


# ── reading ──────────────────────────────────────────────────────────────────

_HEADER = (
    "SELECT b.id::text AS id, b.name::text AS name, b.system_type::text AS system_type, "
    "b.state_territory_id::text AS state_id, t.name AS state_name, b.notes, b.is_active, b.version, "
    "b.updated_at, b.updated_by::text AS updated_by, u.full_name AS updated_by_name "
    "FROM boq_template b LEFT JOIN territory t ON t.id = b.state_territory_id "
    "LEFT JOIN app_user u ON u.id = b.updated_by ")

_ROWS = (
    "SELECT r.id::text AS id, r.template_id::text AS template_id, r.position, r.block, "
    "r.product_id::text AS product_id, r.qty_kind, r.qty, "
    "p.description::text AS description, u.code::text AS uom, u.decimals, "
    "p.quotation_category::text AS category, (p.is_active AND p.deleted_at IS NULL) AS sold, "
    "p.is_active, p.is_subsidy_eligible "
    "FROM boq_template_row r JOIN product p ON p.id = r.product_id JOIN uom u ON u.id = p.uom_id ")


def _state_ref(r: Any) -> sch.Ref | None:
    return None if r.state_id is None else sch.Ref(id=r.state_id, name=r.state_name)


def _person(r: Any) -> sch.PersonRef | None:
    return None if r.updated_by is None else sch.PersonRef(id=r.updated_by, full_name=r.updated_by_name)


def _product(r: Any) -> domain.Product:
    return domain.Product(description=r.description, uom=r.uom, decimals=int(r.decimals),
                          category=r.category, sold=bool(r.sold), eligible=bool(r.is_subsidy_eligible))


def _row_out(r: Any) -> sch.TemplateRowOut:
    return sch.TemplateRowOut(
        id=r.id, position=r.position, block=r.block,
        product=sch.TemplateProduct(id=r.product_id, description=r.description, uom=r.uom,
                                    decimals=int(r.decimals), quotation_category=r.category,
                                    is_active=bool(r.sold), is_subsidy_eligible=bool(r.is_subsidy_eligible)),
        qty_kind=r.qty_kind, qty=_row_qty(r),
        problem=domain.problem(r.block, _product(r)))


def _row_qty(r: Any) -> str | None:
    """A fixed quantity prints in its unit's decimals ("1" on NOS.); a per-Ha factor
    keeps the column's 3. A fixed quantity that no longer fits its unit keeps 3 too."""
    if r.qty is None:
        return None
    places = min(int(r.decimals), domain.QTY_PLACES)
    if r.qty_kind == "fixed" and domain.fits(r.qty, places):
        return _q(r.qty.quantize(Decimal(1).scaleb(-places)))
    return _q(r.qty)


async def _rows(db: AsyncSession, template_id: str) -> list[Any]:
    return list((await db.execute(text(_ROWS + "WHERE r.template_id = CAST(:i AS uuid) ORDER BY r.position"),
                                  {"i": template_id})).all())


async def _out(db: AsyncSession, template_id: str) -> sch.TemplateOut:
    h = (await db.execute(text(_HEADER + "WHERE b.id = CAST(:i AS uuid)"), {"i": template_id})).one_or_none()
    if h is None:
        raise NotFoundError("No such BOQ template.", code="not_found")
    return sch.TemplateOut(id=h.id, name=h.name, system_type=h.system_type, state=_state_ref(h),
                           notes=h.notes, is_active=h.is_active, version=h.version,
                           rows=[_row_out(r) for r in await _rows(db, template_id)],
                           updated_at=h.updated_at, updated_by=_person(h))


async def list_templates(db: AsyncSession, caller: Caller, *, system_type: str | None,
                         state_territory_id: str | None, include_retired: bool) -> list[sch.TemplateSummary]:
    _staff(caller)
    if include_retired and not await _can_edit(db):
        raise ForbiddenError("Only head office sees retired templates.")
    where, params = ["true"], {}
    if not include_retired:
        where.append("b.is_active")
    if system_type is not None:
        where.append("b.system_type = CAST(:sys AS subsidy_system_type)")
        params["sys"] = system_type
    if state_territory_id is not None:
        # a district resolves up to its state (EC-14); all-states templates always match
        where.append("(b.state_territory_id IS NULL OR b.state_territory_id IN ("
                     "SELECT c.ancestor_id FROM territory_closure c JOIN territory s ON s.id = c.ancestor_id "
                     "WHERE c.descendant_id = CAST(:st AS uuid) AND s.level = 'state'))")
        params["st"] = state_territory_id
    got = (await db.execute(text(
        "SELECT h.*, "
        "(SELECT count(*) FROM boq_template_row r WHERE r.template_id = CAST(h.id AS uuid) AND r.block = 'head') AS heads, "
        "(SELECT count(*) FROM boq_template_row r WHERE r.template_id = CAST(h.id AS uuid) AND r.block = 'field') AS fields "
        f"FROM ({_HEADER}WHERE {' AND '.join(where)}) h ORDER BY h.name"), params)).all()
    return [sch.TemplateSummary(id=r.id, name=r.name, system_type=r.system_type, state=_state_ref(r),
                                notes=r.notes, is_active=r.is_active, version=r.version,
                                rows=sch.RowCounts(head=r.heads, field=r.fields),
                                updated_at=r.updated_at, updated_by=_person(r)) for r in got]


async def get_template(db: AsyncSession, caller: Caller, template_id: str) -> sch.TemplateOut:
    _staff(caller)
    out = await _out(db, template_id)
    if not out.is_active and not await _can_edit(db):
        raise NotFoundError("No such BOQ template.", code="not_found")
    return out


# ── writing ──────────────────────────────────────────────────────────────────

async def _check(db: AsyncSession, body: sch.TemplateIn) -> None:
    """Rule 4, every problem at once."""
    fields: dict[str, str] = {}
    if body.state_territory_id is not None:
        ok = (await db.execute(text(
            "SELECT 1 FROM territory WHERE id = CAST(:i AS uuid) AND level = 'state' AND deleted_at IS NULL"),
            {"i": body.state_territory_id})).one_or_none()
        if ok is None:
            fields["state_territory_id"] = "Pick a state, or none for every state."
    ids = sorted({r.product_id for r in body.rows})
    found = {r.id: r for r in (await db.execute(text(
        "SELECT p.id::text AS id, p.description::text AS description, u.code::text AS uom, u.decimals, "
        "p.quotation_category::text AS category, (p.is_active AND p.deleted_at IS NULL) AS sold, "
        "p.is_subsidy_eligible FROM product p JOIN uom u ON u.id = p.uom_id "
        "WHERE p.id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids})).all()}
    for i, row in enumerate(body.rows):
        if (row.qty_kind == "typed") != (row.qty is None):
            fields[f"rows[{i}].qty"] = ("Leave it empty for a typed row." if row.qty_kind == "typed"
                                        else "A quantity is needed.")
        r = found.get(row.product_id)
        if r is None:
            fields[f"rows[{i}].product_id"] = "No such product."
            continue
        why = domain.problem(row.block, _product(r))
        if why == "inactive":
            fields[f"rows[{i}].product_id"] = f"{r.description} is no longer sold."
        elif why == "ineligible":
            fields[f"rows[{i}].product_id"] = f"{r.description} is not eligible for subsidy."
        elif why == "wrong_block":
            other = "head unit" if r.category == "head" else "field unit"
            fields[f"rows[{i}].block"] = f"{r.description} belongs in the {other}."
        elif (row.qty_kind == "fixed" and row.qty is not None
              and not domain.fits(row.qty, int(r.decimals))):
            fields[f"rows[{i}].qty"] = f"{r.uom} takes {int(r.decimals)} decimals."
    if fields:
        raise ValidationFailed(fields=fields)


async def _write_rows(db: AsyncSession, template_id: str, rows: list[sch.TemplateRowIn]) -> None:
    await db.execute(text(
        "INSERT INTO boq_template_row (template_id, position, block, product_id, qty_kind, qty) "
        "SELECT CAST(:t AS uuid), x.pos, x.block, x.product, x.kind, x.qty "
        "FROM unnest(CAST(:pos AS int[]), CAST(:block AS text[]), CAST(:product AS uuid[]), "
        "CAST(:kind AS text[]), CAST(:qty AS numeric[])) AS x(pos, block, product, kind, qty)"),
        {"t": template_id, "pos": list(range(1, len(rows) + 1)), "block": [r.block for r in rows],
         "product": [r.product_id for r in rows], "kind": [r.qty_kind for r in rows],
         "qty": [r.qty for r in rows]})


def _name_taken(exc: DBAPIError) -> bool:
    return _sqlstate(exc) == "23505" and "uq_boq_template_name" in str(exc.orig)


async def create(db: AsyncSession, caller: Caller, body: sch.TemplateIn) -> sch.TemplateOut:
    _staff(caller)
    await _check(db, body)
    try:
        async with db.begin_nested():
            new_id = str((await db.execute(text(
                "INSERT INTO boq_template (name, system_type, state_territory_id, notes, created_by, updated_by) "
                "VALUES (:n, CAST(:s AS subsidy_system_type), CAST(:st AS uuid), :notes, "
                "CAST(:me AS uuid), CAST(:me AS uuid)) RETURNING id::text"),
                {"n": body.name, "s": body.system_type, "st": body.state_territory_id, "notes": body.notes,
                 "me": caller.user_id})).scalar_one())
    except DBAPIError as exc:
        if _name_taken(exc):
            raise ConflictError("A template with this name exists (it may be retired).",
                                code="name_taken") from exc
        raise
    await _write_rows(db, new_id, body.rows)
    await _event(db, caller, new_id, "boq_template.created",
                 {"name": body.name, "system_type": body.system_type, "rows": len(body.rows)})
    return await _out(db, new_id)


async def _lock(db: AsyncSession, template_id: str) -> Any:
    row = (await db.execute(text(
        "SELECT id::text AS id, name::text AS name, system_type::text AS system_type, is_active, version "
        "FROM boq_template WHERE id = CAST(:i AS uuid) FOR UPDATE"), {"i": template_id})).one_or_none()
    if row is None:
        raise NotFoundError("No such BOQ template.", code="not_found")
    return row


async def replace(db: AsyncSession, caller: Caller, template_id: str, body: sch.TemplatePut) -> sch.TemplateOut:
    _staff(caller)
    cur = await _lock(db, template_id)
    if not cur.is_active:
        raise ConflictError("This template is retired. Restore it first.", code="template_retired")
    if cur.version != body.version:
        raise ConflictError("Someone changed this template. Reload to see their version.",
                            code="stale_version")
    if cur.system_type != body.system_type:
        raise ValidationFailed(fields={"system_type": "The system cannot change. Make a new template."})
    await _check(db, body)
    try:
        async with db.begin_nested():
            await db.execute(text(
                "UPDATE boq_template SET name = :n, state_territory_id = CAST(:st AS uuid), notes = :notes, "
                "version = version + 1, updated_by = CAST(:me AS uuid) WHERE id = CAST(:i AS uuid)"),
                {"n": body.name, "st": body.state_territory_id, "notes": body.notes, "me": caller.user_id,
                 "i": template_id})
    except DBAPIError as exc:
        if _name_taken(exc):
            raise ConflictError("A template with this name exists (it may be retired).",
                                code="name_taken") from exc
        raise
    await db.execute(text("DELETE FROM boq_template_row WHERE template_id = CAST(:i AS uuid)"),
                     {"i": template_id})
    await _write_rows(db, template_id, body.rows)
    await _event(db, caller, template_id, "boq_template.updated",
                 {"name": body.name, "version": body.version + 1, "rows": len(body.rows)})
    return await _out(db, template_id)


async def set_active(db: AsyncSession, caller: Caller, template_id: str, active: bool) -> sch.TemplateOut:
    """Retire or restore. A repeat changes nothing and emits nothing (rule 15).
    Restore does not re-check the rows: fill skips what cannot be used (EC-5)."""
    _staff(caller)
    cur = await _lock(db, template_id)
    if cur.is_active != active:
        await db.execute(text(
            "UPDATE boq_template SET is_active = :a, version = version + 1, updated_by = CAST(:me AS uuid) "
            "WHERE id = CAST(:i AS uuid)"), {"a": active, "me": caller.user_id, "i": template_id})
        await _event(db, caller, template_id, "boq_template.restored" if active else "boq_template.retired",
                     {"name": cur.name, "version": cur.version + 1})
    return await _out(db, template_id)


# ── fill ─────────────────────────────────────────────────────────────────────

_EXCLUSIVE = ("place_of_supply_territory_id", "scheme", "as_of", "chosen_price_list_id")


async def _scheme_code(db: AsyncSession, state_id: str) -> str | None:
    """The state's active scheme, else the legacy mode of subsidy_scheme_for_lead
    (044): the only active scheme, and only while no active scheme names a state."""
    found = await db.execute(text(
        "SELECT code::text FROM subsidy_scheme WHERE is_active AND deleted_at IS NULL "
        "AND state_territory_id = CAST(:s AS uuid)"), {"s": state_id})
    codes: list[str] = list(map(str, found.scalars().all()))
    if len(codes) == 1:
        return codes[0]
    if codes:
        return None
    every = await db.execute(text(
        "SELECT code::text FROM subsidy_scheme WHERE is_active AND deleted_at IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM subsidy_scheme s WHERE s.is_active AND s.deleted_at IS NULL "
        "AND s.state_territory_id IS NOT NULL)"))
    any_active: list[str] = list(map(str, every.scalars().all()))
    return any_active[0] if len(any_active) == 1 else None


async def fill(db: AsyncSession, caller: Caller, template_id: str, body: sch.FillRequest) -> sch.FillOut:
    _staff(caller)
    head = (await db.execute(text(
        "SELECT id::text AS id, name::text AS name, system_type::text AS system_type, "
        "state_territory_id::text AS state_id, is_active, version FROM boq_template WHERE id = CAST(:i AS uuid)"),
        {"i": template_id})).one_or_none()
    if head is None:
        raise NotFoundError("No such BOQ template.", code="not_found")
    if not head.is_active:
        raise ConflictError("This template was retired. Pick another.", code="template_retired")

    sent = body.model_fields_set
    fields: dict[str, str] = {}
    if body.quotation_id is not None:
        for f in _EXCLUSIVE:
            if f in sent and getattr(body, f) is not None:
                fields[f] = "Not with quotation_id: the quotation's own is used."
    elif body.place_of_supply_territory_id is None:
        fields["place_of_supply_territory_id"] = "Required without quotation_id."
    areas = [c.area for c in body.crops]
    if body.group_total_area is not None and body.group_total_area < sum(areas, Decimal(0)):
        fields["group_total_area"] = "At least the sum of the crop areas."
    rows = await _rows(db, template_id)
    products = {r.product_id: _product(r) for r in rows}
    template_rows = [domain.Row(r.id, r.block, r.product_id, r.qty_kind, r.qty) for r in rows]
    filled = domain.fill_lines(template_rows, products, areas, body.group_total_area)
    # rule 12 counts the lines the fill returns, not the rows it skips
    most = domain.max_crops(len(filled.head), len(filled.crops[0]) if filled.crops else 0)
    if len(areas) > most:
        fields["crops"] = (f"This template fills at most {most} crop block(s): the calculator takes "
                           f"{domain.LINE_LIMIT} lines in all.")
    if fields:
        raise ValidationFailed(fields=fields)

    partner_id: str | None = None
    place: str
    chosen_id: str | None
    new_choice = True
    scheme_code: str | None = body.scheme
    if body.quotation_id is not None:
        q = (await db.execute(text(
            "SELECT place_of_supply_territory_id::text AS place, price_effective_date, partner_id::text AS partner, "
            "chosen_price_list_id::text AS chosen, sales_type::text AS sales_type, lead_id::text AS lead_id "
            "FROM quotation WHERE id = CAST(:q AS uuid)"), {"q": body.quotation_id})).one_or_none()
        if q is None:
            raise ValidationFailed(fields={"quotation_id": "No such quotation."})
        if q.sales_type != SALE_TYPE:
            raise ValidationFailed(fields={"quotation_id": "Not a subsidised quotation. Only a subsidised "
                                                           "quotation takes a subsidy."})
        mis = (await db.execute(text(
            "SELECT ms.code FROM lead l JOIN mis_system ms ON ms.id = l.mis_system_id "
            "WHERE l.id = CAST(:l AS uuid)"), {"l": q.lead_id})).scalar_one_or_none()
        if mis is not None and mis != head.system_type:
            raise ValidationFailed(fields={"system_type": f"The lead's system is {mis}; this template is "
                                                          f"for {head.system_type}."})
        place, partner_id, chosen_id, new_choice = q.place, q.partner, q.chosen, False
        as_of = q.price_effective_date or today_ist()
        try:
            async with db.begin_nested():
                scheme_code = await quotation_subsidy.lead_scheme(db, q.lead_id)
        except ApiError:
            scheme_code = None
    else:
        assert body.place_of_supply_territory_id is not None
        place, chosen_id = body.place_of_supply_territory_id, body.chosen_price_list_id
        as_of = body.as_of or today_ist()
        if as_of > today_ist():
            raise ValidationFailed(fields={"as_of": "A fill cannot be dated in the future."})

    _, tier, state = await pricing.resolve_scope(db, partner_id=partner_id, place_of_supply_territory_id=place)
    only: PriceList | None = None
    if chosen_id is not None:
        only = await pricing.chosen_list(db, chosen_id, day=as_of, state_territory_id=state, tier=tier,
                                         document_type=SALE_TYPE, new=new_choice)

    over: dict[str, str] = {}
    for line in filled.head:
        if line.qty is not None and line.qty > domain.QTY_LIMIT:
            key = "group_total_area" if body.group_total_area is not None else "crops"
            over[key] = "This area makes a quantity above the calculator's limit."
    for i, crop in enumerate(filled.crops):
        if any(ln.qty is not None and ln.qty > domain.QTY_LIMIT for ln in crop):
            over[f"crops[{i}].area"] = "This area makes a quantity above the calculator's limit."
    if over:
        raise ValidationFailed(fields=over)

    # GAP-669: rates from the subsidised list in force, farmer tier unless a quotation says otherwise
    wanted = sorted({ln.product_id for ln in filled.head} | {ln.product_id for c in filled.crops for ln in c})
    rates = await pricing.load_rates(db, wanted, as_of=as_of, state_territory_id=state, tier=tier,
                                     sales_type=price_sales_type(SALE_TYPE), only=only) if wanted else {}
    chosen = {pid: r for pid in wanted if (r := pick(rates.get(pid, []))) is not None}

    warnings: list[sch.FillWarning] = []
    by_row = {r.id: r for r in rows}
    reasons = {"inactive": "is no longer sold", "ineligible": "is not eligible for subsidy",
               "wrong_block": "now belongs in the other block"}
    for row_id, reason in filled.skipped:
        name = by_row[row_id].description
        warnings.append(sch.FillWarning(code="row_skipped", row_id=row_id, reason=reason,
                                        message=f"{name} {reasons[reason]}, so it was left out."))

    used: dict[str, PriceList] = {}
    no_rate: list[sch.FillWarning] = []

    def out(ln: domain.Line, path: str) -> sch.FillLine:
        r = chosen.get(ln.product_id)
        if r is None:
            no_rate.append(sch.FillWarning(code="no_rate", path=f"{path}.rate",
                                           message=f"No rate for {ln.description} on the price list in force. Type it."))
        else:
            used[r.price_list.id] = r.price_list
            if r.price_list.is_provisional:
                warnings.append(sch.FillWarning(code="provisional_rate", path=f"{path}.rate",
                                                message=f"{ln.description}: a provisional rate."))
            if r.price_list.sales_type is None:
                warnings.append(sch.FillWarning(code="rate_from_general_list", path=f"{path}.rate",
                                                message=f"{ln.description}: the rate is from a general list, "
                                                        f"not a subsidy list."))
        if ln.rounded:
            warnings.append(sch.FillWarning(code="qty_rounded", path=f"{path}.qty",
                                            message=f"{ln.description}: rounded up to a whole {ln.uom}."))
        return sch.FillLine(row_id=ln.row_id, product_id=ln.product_id, description=ln.description,
                            uom=ln.uom, rate=None if r is None else f"{r.rate.quantize(Decimal('0.0001')):f}",
                            qty=None if ln.qty is None else _q(ln.qty), qty_kind=ln.qty_kind,
                            price_list_id=None if r is None else r.price_list.id)

    head_lines = [out(ln, f"head_lines[{j}]") for j, ln in enumerate(filled.head)]
    crops = [sch.FillCropOut(area=_q(areas[i].quantize(Decimal("0.001"))), lines=[out(ln, f"crops[{i}].lines[{j}]")
                                                        for j, ln in enumerate(crop)])
             for i, crop in enumerate(filled.crops)]
    if wanted and not chosen:
        warnings.append(sch.FillWarning(code="no_price_list",
                                        message="No price list in force has these products. Type the rates."))
    else:
        warnings.extend(no_rate)
    if len(used) > 1:
        warnings.append(sch.FillWarning(code="mixed_price_lists",
                                        message="The rates come from more than one price list."))
    if head.state_id is not None and head.state_id != state:
        warnings.append(sch.FillWarning(code="template_other_state",
                                        message="This template is for another state."))

    scheme: sch.FillScheme | None = None
    if scheme_code is None:
        scheme_code = await _scheme_code(db, state)
    system: Any = None
    if scheme_code is not None:
        try:
            async with db.begin_nested():
                system = await subsidy_service._system_row(db, scheme_code, head.system_type)
        except ApiError:
            system = None
    if system is None or scheme_code is None:
        warnings.append(sch.FillWarning(code="no_scheme",
                                        message="No subsidy scheme covers this state for this system."))
    else:
        scheme = sch.FillScheme(code=scheme_code.upper(), system_type=head.system_type)
        if system.pipeline == "gst_inclusive":
            warnings.append(sch.FillWarning(code="rates_exclude_gst",
                                            message="This state's scheme uses rates including GST. Check the rates."))
        if system.pipeline == "portal_manual":
            warnings.append(sch.FillWarning(code="portal_rates_expected",
                                            message="This state's scheme uses the portal's rates. Check the rates."))
        if not system.has_head_unit and head_lines:
            warnings.append(sch.FillWarning(code="head_unit_not_taken",
                                            message="This scheme's system has no head unit. Remove the head-unit lines."))

    return sch.FillOut(
        template=sch.FillTemplate(id=head.id, name=head.name, version=head.version), scheme=scheme,
        head_lines=head_lines, crops=crops,
        price_lists=[sch.FillPriceList(id=pl.id, name=pl.name, sales_type=pl.sales_type,
                                       is_provisional=pl.is_provisional) for pl in used.values()],
        warnings=warnings)
