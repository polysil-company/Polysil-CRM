"""Sales orders (FS-011): every transaction.

An order prices through the one pipeline (`pricing.price_document`), like a
quotation: every save and the submit re-resolve, and a difference from what was
shown is `409 rate_changed`, never a silent repricing (rule 1). Rates resolve at
the order's price date; the HSN, the GST slab and the seller registration at
today's date, because tax follows the date of supply (rule 3).

**The database owns every state change.** `app_role` may write only the columns a
draft edits (migration 013's column grants), so submit, cancel, delete, the
quotation claim and every approval and dispatch step are definer calls. This
module prices, checks what the service checks first, calls the definer, and maps
its refusal. Every mutation takes the order row first (rule 12); no path here
locks a lead (rule 15).

Nothing here makes a network call.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
import structlog
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.modules import SPECS
from api.authz.predicate import Caller, scope_predicate
from api.config import Settings
from api.domain import orders as domain
from api.domain.identity import MobileError, normalise_mobile
from api.domain.pricing.resolve import other_sale_type_warning
from api.domain.pricing.types import PricedLine, price_sales_type
from api.errors import (
    ApiError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationFailed,
)
from api.schemas import orders as sch
from api.schemas.leads import (
    OrgUnitRef,
    PageMeta,
    TerritoryRef,
    TimelineEvent,
    TimelinePage,
    UserRef,
)
from api.schemas.quotations import PdfLink, PriceListRef, QuotationLineIn, Totals
from api.schemas.stock import WarehouseRef
from api.services import approval_view, order_pdf, people, pricing, quotation_subsidy
from api.services import payments as payments_service
from api.services import stock as stock_service
from api.services.clock import IST, today_ist
from api.services.leads import (
    _capped_total,
    _decode_cursor,
    _encode_cursor,
    _id_list,
    _route,
    _under,
)
from api.services.order_points import order_points
from api.services.pricing import Charges, FreightSpec, LineSpec, PricedContext, _rate, _s
from api.services.quotations import _STORAGE_DOWN
from api.storage import Storage

log = structlog.get_logger(__name__)

_ORDERS = SPECS["sales_orders"]
_MAX_LIMIT = 100
# FS-061 EC-3: the two sale types that are interchangeable in FS-011 but price from
# their own lists now.
TYPED_COMMERCIAL = ("commercial", "industrial")
_UUID = sa.Uuid()
_TS = sa.DateTime(timezone=True)
order_t = sa.table(
    "sales_order",
    sa.column("id", _UUID), sa.column("created_at", _TS), sa.column("status"),
    sa.column("order_type"), sa.column("lead_id", _UUID), sa.column("owner_user_id", _UUID),
    sa.column("owner_org_unit_id", _UUID), sa.column("territory_id", _UUID),
    sa.column("partner_id", _UUID), sa.column("deleted_at", _TS), sa.column("party_name"),
    sa.column("party_mobile"), sa.column("order_no"),
)

# The seller block is the master while draft and the row's snapshot once
# submitted, by status (FS-005 F-5). People and the lead are RLS-filtered LEFT
# JOINs: null when the caller cannot see them (FS-011 4).
_O_SELECT = """
SELECT o.*, o.status::text AS status_text, o.order_type::text AS type_text,
       o.payment_terms::text AS terms_text,
       l.inquiry_no AS lead_inquiry_no,
       cp.name AS partner_name, cp.partner_type::text AS partner_type,
       ow.full_name AS owner_name, ou.name AS owner_org_unit_name,
       t.name AS territory_name, t.level::text AS territory_level,
       pt.name AS pos_name, pt.level::text AS pos_level,
       CASE WHEN o.status = 'draft' THEN sg.gstin::text ELSE o.seller_gstin_no::text END AS s_gstin,
       CASE WHEN o.status = 'draft' THEN sg.legal_name ELSE o.seller_legal_name END AS s_name,
       CASE WHEN o.status = 'draft' THEN sg.address ELSE o.seller_address END AS s_address,
       CASE WHEN o.status = 'draft' THEN sst.code::text ELSE o.seller_state_code END AS s_state,
       cpl.name AS chosen_price_list_name, cpl.sales_type AS chosen_price_list_sales_type
  FROM sales_order o
  JOIN org_unit ou ON ou.id = o.owner_org_unit_id
  JOIN territory t ON t.id = o.territory_id
  JOIN territory pt ON pt.id = o.place_of_supply_territory_id
  LEFT JOIN lead l ON l.id = o.lead_id
  LEFT JOIN channel_partner cp ON cp.id = o.partner_id
  LEFT JOIN app_user ow ON ow.id = o.owner_user_id
  LEFT JOIN seller_gstin sg ON sg.id = o.seller_gstin_id
  LEFT JOIN territory sst ON sst.id = sg.state_territory_id
  LEFT JOIN price_list cpl ON cpl.id = o.chosen_price_list_id
"""

# a line with what has left against it (live dispatches only)
_LINE_SELECT = """
SELECT l.*, COALESCE((SELECT sum(dl.qty) FROM dispatch_line dl
                        JOIN dispatch d ON d.id = dl.dispatch_id
                       WHERE dl.order_line_id = l.id AND d.voided_at IS NULL), 0) AS sent
  FROM order_line l WHERE l.sales_order_id = CAST(:o AS uuid) ORDER BY l.line_no
"""


# ── small helpers ────────────────────────────────────────────────────────────

def _iso(v: Any) -> str | None:
    return None if v is None else v.isoformat()


def _money(v: Any) -> str:
    return f"{Decimal(v):.2f}"


def _qty(v: Any) -> str:
    return f"{Decimal(v):.3f}"


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


def _pg_text(exc: DBAPIError) -> str:
    return str(getattr(exc.orig, "args", [""])[0] or exc.orig)


def map_db_error(exc: DBAPIError) -> Exception:
    """A definer's or a trigger's refusal, as the API says it (FS-011 4). An
    unknown SQLSTATE is re-raised: a CHECK failing is a server bug and must show
    as a 500 (PR #10 review)."""
    code = _sqlstate(exc) or ""
    msg = _pg_text(exc)
    if code in ("40P01", "40001"):
        # a deadlock or serialization abort: nothing was written, the same request can be retried
        return ConflictError("Someone else changed this at the same moment. Try again.",
                             code="try_again")
    if code == "42501":
        if "self_approval" in msg:
            return ForbiddenError("You cannot decide on your own request.", code="self_approval")
        if "not_your_step" in msg:
            return ForbiddenError("This step is not yours to decide.", code="not_your_step")
        return ForbiddenError("Not permitted on this document.")
    if code == "23514" and ("submitted order cannot change" in msg or "cannot move from" in msg
                            or "lines of a submitted order" in msg):
        return ConflictError("Only a draft can be changed.", code="order_not_draft")
    if code in domain.SQLSTATE_TO_ERROR:
        status, api_code = domain.SQLSTATE_TO_ERROR[code]
        sentence = msg.split("\n", 1)[0]
        if status == 404:
            return NotFoundError("No such document.")
        if status == 403:
            return ForbiddenError(sentence, code=api_code)
        if status == 409:
            return ConflictError(sentence, code=api_code)
        return ValidationFailed(sentence, code=api_code)
    return exc


async def _call(db: AsyncSession, sql: str, params: dict[str, Any]) -> Any:
    try:
        return (await db.execute(text(sql), params)).scalar_one_or_none()
    except DBAPIError as exc:
        raise map_db_error(exc) from exc


async def _emit(db: AsyncSession, *, order_id: Any, lead_id: Any, kind: str, actor_id: str,
                **payload: Any) -> None:
    """An order event: no money in any payload (FS-005 rule 17)."""
    name = (await db.execute(text(
        "SELECT full_name FROM app_user WHERE id = (SELECT app_current_user_id())"))
    ).scalar_one_or_none()
    await db.execute(text(
        "INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload) "
        "VALUES ('sales_order', CAST(:o AS uuid), CAST(:l AS uuid), :k, CAST(:me AS uuid), "
        "CAST(:p AS jsonb))"),
        {"o": str(order_id), "l": str(lead_id) if lead_id else None, "k": kind,
         "me": actor_id, "p": json.dumps({"actor_name": name or "", **payload})})


async def _lock(db: AsyncSession, order_id: str) -> Any:
    """The order row, locked, as the caller sees it (rule 12)."""
    row = (await db.execute(text(
        "SELECT id, status::text AS status, lead_id, partner_id, place_of_supply_territory_id, "
        "seller_gstin_id, price_effective_date, territory_id, owner_org_unit_id, total, order_no, "
        "order_type::text AS order_type, tax_treatment, export_country, sample_pricing, "
        "amend_count, party_gstin::text AS party_gstin, chosen_price_list_id, "
        + ", ".join(pricing.CHARGE_COLUMNS)
        + " FROM sales_order WHERE id = CAST(:o AS uuid) AND deleted_at IS NULL FOR UPDATE"),
        {"o": order_id})).one_or_none()
    if row is None:
        raise NotFoundError("No such order.")
    return row


def _expect(row: Any, expected: str | None) -> None:
    if expected and expected != row.status:
        raise ConflictError(f"The order is now {row.status}.", code="status_changed",
                            fields={"status": row.status})


def _must_be_draft(row: Any) -> None:
    if row.status != "draft":
        raise ConflictError("Only a draft can be changed.", code="order_not_draft",
                            fields={"status": row.status})


def _check_type(order_type: str) -> None:
    if order_type not in domain.TYPES_ACCEPTED:
        raise ValidationFailed(f"{order_type} orders are not built yet: "
                               f"{domain.TYPE_BLOCKED_ON[order_type]}.",
                               code="order_type_unsupported", fields={"order_type": order_type})


@dataclass(frozen=True)
class _Mode:
    """How a document is taxed and priced (FS-042): read from the settings once, at
    create or at a type change, then stored and re-used (rule 5)."""

    treatment: str = "domestic"
    sample_pricing: str | None = None


async def _setting(db: AsyncSession, key: str) -> str:
    return str((await db.execute(text("SELECT app_setting_text(:k)"), {"k": key})).scalar_one())


async def _new_mode(db: AsyncSession, order_type: str) -> _Mode:
    treatment = (domain.treatment_for(order_type, await _setting(db, "export_tax_treatment"))
                 if order_type == "export" else "domestic")
    pricing_mode = await _setting(db, "sample_pricing") if order_type == "sample" else None
    return _Mode(treatment, pricing_mode)


def _row_mode(row: Any) -> _Mode:
    return _Mode(row.tax_treatment, row.sample_pricing)


def _moded(specs: list[LineSpec], mode: _Mode, *, was_free: bool = False) -> list[LineSpec]:
    """A free sample's lines are every one 100 % off (rule 11). A line leaving a
    free sample drops the 100 %, or it would be a commercial order worth nothing."""
    if mode.sample_pricing == "free":
        return [LineSpec(s.product_id, s.qty, domain.FREE_DISCOUNTS) for s in specs]
    if was_free:
        return [LineSpec(s.product_id, s.qty) for s in specs]
    return specs


def _check_staff(caller: Caller, order_type: str) -> None:
    # user_type, not partner_id: a consumer has no partner either (FS-044)
    if order_type in domain.STAFF_ONLY_TYPES and caller.user_type != "staff":
        raise ForbiddenError(f"{order_type.capitalize()} orders are raised by Polysil staff.",
                             code="type_staff_only")


def _check_export(order_type: str, country: str | None, party_gstin: str | None) -> None:
    problems = domain.export_problems(order_type, country, party_gstin)
    if problems:
        code = next(iter(problems.values()))[0]
        raise ValidationFailed(fields={k: m for k, (_, m) in problems.items()}, code=code)


async def _export_pos(db: AsyncSession, seller: str | None) -> str:
    """Rule 7: an export is priced from the seller's state, which is stored as the
    place of supply for pricing only."""
    _, state, _ = await pricing.seller_state(db, gstin_id=seller, as_of=today_ist())
    return state


async def _check_sample(db: AsyncSession, order_type: str, ctx: PricedContext) -> None:
    """Rule 13: on the gross as priced, against the setting in force now."""
    if order_type != "sample":
        return
    limit = Decimal(str((await db.execute(text(
        "SELECT app_setting_json('sample_max_value') #>> '{}'"))).scalar_one()))
    gross = ctx.document.totals.gross
    if gross > limit:
        raise ValidationFailed(f"A sample may be worth up to {_s(limit)} at list price; this one "
                               f"is {_s(gross)}.", code="sample_over_limit",
                               fields={"lines": f"gross {_s(gross)} over {_s(limit)}"})


async def _check_lut(db: AsyncSession, treatment: str, seller: str) -> None:
    """Rule 4: an order is taxed on its submit day, so a LUT must cover today."""
    if treatment != "export_lut":
        return
    arn: str | None = (await db.execute(text("SELECT seller_gstin_lut_on(CAST(:g AS uuid), :d)"),
                            {"g": seller, "d": today_ist()})).scalar_one()
    if arn is None:
        raise ValidationFailed("No LUT of the seller registration covers today. Record the "
                               "year's LUT under Seller GSTINs.", code="lut_missing",
                               fields={"seller_gstin_id": seller})


def _party_values(p: sch.OrderParty) -> dict[str, Any]:
    try:
        mobile = normalise_mobile(p.mobile) if p.mobile else None
    except MobileError as exc:   # a 422 on the field, never a 500 (PR 11 review)
        raise ValidationFailed(fields={"party.mobile": str(exc)}) from exc
    return {"pn": p.name, "pm": mobile,
            "pa": p.address, "pg": p.gstin.upper() if p.gstin else None}


async def _linked_quotations(db: AsyncSession, order_id: str) -> list[str]:
    return [str(r[0]) for r in (await db.execute(text(
        "SELECT quotation_id FROM order_quotation WHERE sales_order_id = CAST(:o AS uuid) "
        "AND released_at IS NULL"), {"o": order_id})).all()]


# ── pricing ──────────────────────────────────────────────────────────────────

# FS-098 EC-3: the header fields that can move a draft out of its list's scope
_SCOPE_FIELDS = ("place_of_supply_territory_id", "price_effective_date", "partner_id",
                 "order_type", "seller_gstin_id")


def _stored_choice(row: Any) -> str | None:
    return str(row.chosen_price_list_id) if row.chosen_price_list_id else None


async def _price(db: AsyncSession, *, partner_id: str | None, pos: str, seller: str | None,
                 as_of: dt.date | None, specs: list[LineSpec], existing: bool,
                 order_type: str, submitting: bool = False,
                 treatment: str = "domestic", charges: Charges,
                 offered: Sequence[Decimal] | None = None,
                 chosen: str | None, new_choice: bool = False) -> PricedContext:
    """Rates at the price date, tax at today (rule 3), under the order's stored
    treatment (FS-042 rule 5), from the lists for the order's type (FS-061).
    `charges` has no default: every caller passes what the order holds or what the
    request says (FS-069 rule 9; FS-088); `offered` only on input (rule 3).
    `chosen` has none either: the stored or requested price list (FS-098 rule 4c)."""
    try:
        return await pricing.price_document(
            db, partner_id=partner_id, place_of_supply_territory_id=pos, seller_gstin_id=seller,
            as_of=as_of, lines=specs, existing=existing, tax_as_of=today_ist(),
            sales_type=order_type, tax_treatment=treatment, charges=charges, offered=offered,
            chosen_price_list_id=chosen, new_choice=new_choice)
    except ValidationFailed as exc:
        if exc.fields and "as_of" in exc.fields:
            exc.fields = {("price_effective_date" if k == "as_of" else k): v
                          for k, v in exc.fields.items()}
        raise
    except NotFoundError as exc:
        # the seller registration no longer in force today (plan review R-1)
        if submitting or seller is not None:
            raise ValidationFailed("The seller registration on this order is no longer in force.",
                                   code="seller_registration_ended",
                                   fields={"seller_gstin_id": seller or ""}) from exc
        raise


def _compare_preview(lines: list[QuotationLineIn], ctx: PricedContext) -> None:
    fields: dict[str, str] = {}
    for i, (ln, p) in enumerate(zip(lines, ctx.document.lines, strict=True)):
        if ln.price_list_item_id and ln.price_list_item_id != p.rate.price_list_item_id:
            fields[f"lines[{i}].rate"] = f"now {_s(p.rate.rate)}"
        # FS-069 rule 9: the HSN master moving under a chosen slab changes nothing
        if ln.gst_rate_id and ln.gst_rate_id != p.tax.gst_rate_id and not p.chosen:
            fields[f"lines[{i}].gst_slab"] = f"now {_rate(p.tax.slab)}"
    if fields:
        raise ConflictError("Prices or tax changed since the preview. Review the new figures "
                            "and save again.", code="rate_changed", fields=fields)


_MONEY = ("gross", "discount", "taxable", "cgst", "sgst", "igst", "total")


def _compare_stored(stored: list[Any], ctx: PricedContext, head: Any) -> None:
    """At submit: the stored lines against a fresh resolution, ids and every
    printed figure (FS-005 9.7 A-1), freight's included (FS-069 rule 9)."""
    fields: dict[str, str] = {}
    fields.update(pricing.charges_drift(head, ctx.document))
    for i, (row, p) in enumerate(zip(stored, ctx.document.lines, strict=True)):
        if str(row.price_list_item_id) != p.rate.price_list_item_id:
            fields[f"lines[{i}].rate"] = f"{_s(row.rate)} -> {_s(p.rate.rate)}"
        # F-6: a line chosen when saved keeps its slab whatever the master did
        if str(row.gst_rate_id) != p.tax.gst_rate_id and not p.chosen \
                and not row.gst_slab_chosen:
            fields[f"lines[{i}].gst_slab"] = f"{_rate(row.gst_slab)} -> {_rate(p.tax.slab)}"
        moved = [f for f in _MONEY if Decimal(getattr(row, f)) != getattr(p.money, f)]
        if moved:
            fields[f"lines[{i}].tax"] = ", ".join(
                f"{f} {_s(getattr(row, f))} -> {_s(getattr(p.money, f))}" for f in moved)
    if fields:
        raise ConflictError("Prices or tax changed since this order was saved. Review the new "
                            "figures and save again.", code="rate_changed", fields=fields)


def _line_row(order_id: str, n: int, p: PricedLine, snap: Any | None,
              source: str | None) -> dict[str, Any]:
    steps = list(p.money.steps) + [None] * (3 - len(p.money.steps))
    s1, s2, s3 = steps[:3]
    zero = Decimal("0")
    return {
        "o": order_id, "n": n, "product": p.product.id,
        "desc": snap.description if snap is not None else p.product.description,
        "hsn": snap.hsn_code if snap is not None else p.tax.hsn_code,
        "uom": snap.uom if snap is not None else p.product.uom_code,
        "dec": p.product.uom_decimals, "qty": p.qty, "rate": p.rate.rate,
        "pl": p.rate.price_list.id, "pli": p.rate.price_list_item_id, "gr": p.tax.gst_rate_id,
        "gross": p.money.gross,
        "d1p": s1.pct if s1 else zero, "d1a": s1.amount if s1 else zero,
        "a1": s1.after if s1 else p.money.gross,
        "d2p": s2.pct if s2 else zero, "d2a": s2.amount if s2 else zero,
        "a2": s2.after if s2 else (s1.after if s1 else p.money.gross),
        "d3p": s3.pct if s3 else zero, "d3a": s3.amount if s3 else zero,
        "disc": p.money.discount, "taxable": p.money.taxable, "slab": p.slab,
        "hslab": p.tax.slab, "chosen": p.chosen,
        "cr": p.money.cgst_rate, "sr": p.money.sgst_rate, "ir": p.money.igst_rate,
        "cgst": p.money.cgst, "sgst": p.money.sgst, "igst": p.money.igst, "total": p.money.total,
        "prov": list(p.provisional_fields), "src": source,
    }


_LINE_INSERT = text("""
    INSERT INTO order_line (sales_order_id, line_no, product_id, description, hsn_code, uom,
        uom_decimals, qty, rate, price_list_id, price_list_item_id, gst_rate_id, gross,
        discount_pct, discount1_amt, after_discount1, discount2_pct, discount2_amt,
        after_discount2, discount3_pct, discount3_amt, discount, taxable, gst_slab,
        hsn_slab, gst_slab_chosen,
        cgst_rate, sgst_rate, igst_rate, cgst, sgst, igst, total, provisional_fields,
        source_quotation_line_id)
    VALUES (CAST(:o AS uuid), :n, CAST(:product AS uuid), :desc, :hsn, :uom, :dec, :qty, :rate,
        CAST(:pl AS uuid), CAST(:pli AS uuid), CAST(:gr AS uuid), :gross,
        :d1p, :d1a, :a1, :d2p, :d2a, :a2, :d3p, :d3a, :disc, :taxable, :slab, :hslab, :chosen,
        :cr, :sr, :ir, :cgst, :sgst, :igst, :total, CAST(:prov AS text[]),
        CAST(:src AS uuid))
""")


async def _write_lines(db: AsyncSession, order_id: str, ctx: PricedContext,
                       snaps: list[Any] | None = None, sources: list[str | None] | None = None
                       ) -> None:
    try:
        await db.execute(text("DELETE FROM order_line WHERE sales_order_id = CAST(:o AS uuid)"),
                         {"o": order_id})
        for i, p in enumerate(ctx.document.lines):
            await db.execute(_LINE_INSERT, _line_row(
                order_id, i + 1, p, snaps[i] if snaps else None,
                sources[i] if sources else None))
    except DBAPIError as exc:
        raise map_db_error(exc) from exc


async def _write_figures(db: AsyncSession, order_id: str, ctx: PricedContext,
                         caller: Caller) -> None:
    t = ctx.document.totals
    lists = {p.rate.price_list.id for p in ctx.document.lines}
    try:
        await db.execute(text("""
            UPDATE sales_order SET seller_gstin_id = CAST(:sg AS uuid),
                place_of_supply_state_id = CAST(:ps AS uuid), intra_state = :intra,
                price_effective_date = :day, price_list_id = CAST(:pl AS uuid),
                chosen_price_list_id = CAST(:cpl AS uuid),
                gross = :gross, discount = :disc, taxable = :taxable, cgst = :cgst, sgst = :sgst,
                igst = :igst, total = :total, is_provisional = :prov,
                updated_by = CAST(:me AS uuid), """ + pricing.CHARGE_SET_SQL + """
            WHERE id = CAST(:o AS uuid)"""),
            {"sg": ctx.seller_gstin_id, "ps": ctx.place_of_supply_state_id,
             "intra": ctx.intra_state, "day": ctx.as_of,
             "pl": next(iter(lists)) if len(lists) == 1 else None,
             "cpl": ctx.chosen.id if ctx.chosen is not None else None,
             "gross": t.gross, "disc": t.discount, "taxable": t.taxable, "cgst": t.cgst,
             "sgst": t.sgst, "igst": t.igst, "total": t.total,
             "prov": any(p.provisional_fields for p in ctx.document.lines),
             "me": caller.user_id, "o": order_id, **pricing.charge_params(ctx.document)})
    except DBAPIError as exc:
        raise map_db_error(exc) from exc


def _specs(rows: list[Any], *, keep_choice: bool = True) -> list[LineSpec]:
    """A stored basket re-priced, its GST choices kept unless the order's type takes
    none (FS-069 rules 2 and 9). Quotation lines read the same way."""
    return [pricing.line_spec(str(r.product_id), Decimal(r.qty),
                              (Decimal(r.discount_pct), Decimal(r.discount2_pct),
                               Decimal(r.discount3_pct)),
                              pricing.stored_slab(r) if keep_choice else None) for r in rows]


def _body_specs(lines: list[QuotationLineIn]) -> list[LineSpec]:
    return [pricing.line_spec(ln.product_id, ln.qty, ln.discounts, ln.gst_slab, typed=True)
            for ln in lines]


def _quotations_freight(rows: list[Any], kind: str = "freight") -> FreightSpec | None:
    """FS-069 rule 11, FS-088 rule 8: the quotations' charge summed; its slab chosen
    only when every quotation with that charge chose the same one."""
    def col(r: Any, x: str) -> Any:
        return getattr(r, f"{kind}_{x}")
    carrying = [r for r in rows if col(r, "amount") is not None]
    if not carrying:
        return None
    slabs = {Decimal(col(r, "slab")) if col(r, "slab_chosen") else None for r in carrying}
    only = next(iter(slabs)) if len(slabs) == 1 else None
    return FreightSpec(amount=sum((Decimal(col(r, "amount")) for r in carrying), Decimal(0)),
                       gst_slab=only)


def _quotations_charges(rows: list[Any]) -> Charges:
    return {k: _quotations_freight(rows, k) for k in pricing.CHARGE_KINDS}


async def _stored(db: AsyncSession, order_id: str) -> list[Any]:
    return list((await db.execute(text(
        "SELECT * FROM order_line WHERE sales_order_id = CAST(:o AS uuid) ORDER BY line_no"),
        {"o": order_id})).all())


# ── reads ────────────────────────────────────────────────────────────────────

def _is_portal(caller: Caller) -> bool:
    return caller.partner_id is not None


async def _approval(db: AsyncSession, order_id: str, portal: bool,
                    request_id: str | None = None) -> tuple[sch.Approval | None, Any]:
    """The named request of the order, or its latest."""
    return await approval_view.load(db, "sales_order", order_id, portal, request_id)


async def _dispatches(db: AsyncSession, order_id: str, portal: bool = False
                      ) -> list[sch.Dispatch]:
    rows = (await db.execute(text(
        "SELECT d.*, u.full_name, o.order_no::text AS order_no, o.party_name, "
        "w.code::text AS w_code, w.name AS w_name FROM dispatch d "
        "JOIN sales_order o ON o.id = d.sales_order_id "
        "LEFT JOIN warehouse w ON w.id = d.warehouse_id "
        "LEFT JOIN app_user u ON u.id = d.dispatched_by "
        "WHERE d.sales_order_id = CAST(:o AS uuid) ORDER BY d.created_at, d.dispatch_no"),
        {"o": order_id})).all()
    return await _with_lines(db, rows, portal)


async def _with_lines(db: AsyncSession, rows: Sequence[Any], portal: bool) -> list[sch.Dispatch]:
    if not rows:
        return []
    lines = (await db.execute(text(
        "SELECT dl.dispatch_id, dl.order_line_id, dl.qty, l.line_no FROM dispatch_line dl "
        "JOIN order_line l ON l.id = dl.order_line_id "
        "WHERE dl.dispatch_id = ANY(CAST(:ids AS uuid[])) ORDER BY l.line_no"),
        {"ids": [str(r.id) for r in rows]})).all()
    by_dispatch: dict[str, list[sch.DispatchLineOut]] = {}
    for ln in lines:
        by_dispatch.setdefault(str(ln.dispatch_id), []).append(sch.DispatchLineOut(
            order_line_id=str(ln.order_line_id), line_no=ln.line_no, qty=_qty(ln.qty)))
    names = (people.Names() if portal
             else await people.resolve(db, rows, [("dispatched_by", "full_name")]))
    return [_dispatch_out(r, by_dispatch.get(str(r.id), []), portal, names) for r in rows]


def _dispatch_out(r: Any, lines: list[sch.DispatchLineOut], portal: bool = False,
                  names: people.Names | None = None) -> sch.Dispatch:
    """A partner sees what shipped and when, not who recorded it or why a dispatch
    was voided (question 15.14)."""
    return sch.Dispatch(
        id=str(r.id),
        order=sch.DispatchOrderRef(id=str(r.sales_order_id), order_no=r.order_no,
                                   party_name=r.party_name),
        dispatch_no=r.dispatch_no, dc_no=r.dc_no, dc_date=_iso(r.dc_date),
        invoice_no=r.invoice_no, invoice_date=_iso(r.invoice_date),
        dispatched_at=r.dispatched_at.isoformat(), transporter=r.transporter,
        vehicle_no=r.vehicle_no,
        dispatched_by=(None if portal
                       else (names or people.Names()).user(r.dispatched_by, r.full_name)),
        voided_at=_iso(r.voided_at), void_remark=None if portal else r.void_remark,
        # a dealer sees no warehouse (FS-023 B-1); a staff reader without stock.view
        # gets null from the join, which warehouse RLS hides
        warehouse=(None if portal or getattr(r, "w_code", None) is None
                   else WarehouseRef(id=str(r.warehouse_id), code=r.w_code, name=r.w_name)),
        lines=lines)


def _line_out(r: Any) -> sch.OrderLine:
    sent = Decimal(r.sent)
    return sch.OrderLine(
        id=str(r.id), line_no=r.line_no, product_id=str(r.product_id), description=r.description,
        hsn_code=r.hsn_code, uom=r.uom, uom_decimals=r.uom_decimals, qty=_qty(r.qty),
        rate=_money(r.rate), gross=_money(r.gross), discount_pct=_qty(r.discount_pct),
        discount1_amt=_money(r.discount1_amt), after_discount1=_money(r.after_discount1),
        discount2_pct=_qty(r.discount2_pct), discount2_amt=_money(r.discount2_amt),
        after_discount2=_money(r.after_discount2), discount3_pct=_qty(r.discount3_pct),
        discount3_amt=_money(r.discount3_amt), discount=_money(r.discount),
        taxable=_money(r.taxable), gst_slab=_qty(r.gst_slab), hsn_slab=_qty(r.hsn_slab),
        gst_slab_chosen=bool(r.gst_slab_chosen), cgst_rate=_qty(r.cgst_rate),
        sgst_rate=_qty(r.sgst_rate), igst_rate=_qty(r.igst_rate), cgst=_money(r.cgst),
        sgst=_money(r.sgst), igst=_money(r.igst), total=_money(r.total),
        provisional_fields=list(r.provisional_fields or []), qty_dispatched=_qty(sent),
        qty_short=_qty(r.qty_short),
        qty_open=_qty(domain.open_quantity(Decimal(r.qty), sent, Decimal(r.qty_short))))


def _totals(r: Any) -> Totals:
    # FS-088 rule 13: each charge from its own column, never derived from the identity
    return Totals(gross=_money(r.gross), discount=_money(r.discount),
                  **{k: _money(getattr(r, f"{k}_amount") or 0) for k in pricing.CHARGE_KINDS},
                  taxable=_money(r.taxable), cgst=_money(r.cgst), sgst=_money(r.sgst),
                  igst=_money(r.igst), total=_money(r.total))


def _warnings(r: Any, lines: list[sch.OrderLine]) -> list[str]:
    out = []
    provisional = sum(1 for ln in lines if ln.provisional_fields)
    if provisional:
        out.append(f"provisional_pricing: {provisional} of {len(lines)} lines use a stand-in "
                   f"rate or tax slab that the client has not confirmed.")
    # FS-098 rule 4e: from the stored choice, so a reload shows it too
    list_type = r.chosen_price_list_sales_type
    if list_type is not None and list_type != price_sales_type(r.type_text):
        out.append(other_sale_type_warning(r.chosen_price_list_name, list_type, r.type_text))
    return out


async def get_order(db: AsyncSession, caller: Caller, order_id: str, *,
                    with_points: bool = True) -> sch.Order:
    r = (await db.execute(text(_O_SELECT + " WHERE o.id = CAST(:o AS uuid)"),
                          {"o": order_id})).one_or_none()
    if r is None:
        raise NotFoundError("No such order.")
    portal = _is_portal(caller)
    line_rows = (await db.execute(text(_LINE_SELECT), {"o": order_id})).all()
    lines = [_line_out(x) for x in line_rows]
    warehouse = None
    if not portal and r.status_text not in ("dispatched", "closed_short", "cancelled"):
        open_lines = [(str(x.id), str(x.product_id), Decimal(x.qty) - Decimal(x.sent))
                      for x in line_rows if Decimal(x.qty) - Decimal(x.sent) > 0]
        wid = None if r.warehouse_id is None else str(r.warehouse_id)
        stock = await stock_service.order_lines(db, wid, open_lines,
                                                committed=r.status_text != "draft")
        for ln in lines:
            ln.stock = stock.get(ln.id)
    if not portal and r.warehouse_id is not None:
        w = (await db.execute(text(
            "SELECT code::text AS code, name FROM warehouse WHERE id = CAST(:w AS uuid)"),
            {"w": str(r.warehouse_id)})).one_or_none()
        warehouse = (None if w is None
                     else WarehouseRef(id=str(r.warehouse_id), code=w.code, name=w.name))
    quotations = [sch.QuotationRef(id=str(q.id), quote_no=q.quote_no, version=q.version)
                  for q in (await db.execute(text(
                      "SELECT q.id, q.quote_no::text AS quote_no, q.version "
                      "FROM order_quotation oq "
                      "JOIN quotation q ON q.id = oq.quotation_id "
                      "WHERE oq.sales_order_id = CAST(:o AS uuid) AND oq.released_at IS NULL "
                      "ORDER BY q.quote_no, q.version"), {"o": order_id})).all()]
    approval, raw = await _approval(db, order_id, portal)
    last_rejection = None
    if r.status_text == "draft" and raw is not None and raw[0].status == "rejected":
        rej = next((s for s in raw[1] if s.decision == "reject"), None)
        if rej is not None:
            last_rejection = sch.LastRejection(
                remark=domain.PORTAL_REMARK if portal else (rej.remark or ""),
                role=rej.role, at=rej.decided_at.isoformat())
    seller = (sch.OrderSeller(gstin=r.s_gstin, legal_name=r.s_name, address=r.s_address,
                              state_code=r.s_state) if r.s_gstin else None)
    names = await people.resolve(db, [r], [("owner_user_id", "owner_name")],
                                 [("partner_id", "partner_name")])
    partner = names.partner(r.partner_id, r.partner_name, r.partner_type)
    complaint = None
    if r.type_text == "replacement":
        c = (await db.execute(text("SELECT * FROM order_complaint(CAST(:o AS uuid))"),
                              {"o": order_id})).one_or_none()
        complaint = sch.OrderComplaintRef(id=str(c.id), complaint_no=c.complaint_no) if c else None
    from api.services import schemes as scheme_service  # schemes imports this module
    totals = _totals(r)
    subsidy, subsidy_warnings = (await _subsidy_block(db, order_id, Decimal(totals.total))
                                 if r.type_text == domain.SUBSIDISED else (None, []))
    # FS-055 rule 4: a subsidised order is paid by the farmer's share, as order_owed() has it
    base = Decimal(totals.total)
    if subsidy is not None:
        base = max(Decimal(0), min(base, Decimal(subsidy.farmer_payable)))   # EC-6, EC-12
    benefits, payable = await scheme_service.order_benefits(db, order_id, base)
    dispatches = await _dispatches(db, order_id, portal)
    points = (await order_points(
        db, caller, order_id=order_id, status=r.status_text, order_type=r.type_text,
        partner_id=None if r.partner_id is None else str(r.partner_id),
        owner_user_id=None if r.owner_user_id is None else str(r.owner_user_id),
        dispatches=dispatches) if with_points else None)
    return sch.Order(
        points=points,
        benefits=benefits, payable=payable, subsidy=subsidy,
        id=str(r.id), order_no=r.order_no, complaint=complaint, status=r.status_text,
        order_type=r.type_text,
        party=sch.OrderParty(name=r.party_name, mobile=r.party_mobile, address=r.party_address,
                             gstin=r.party_gstin),
        partner=partner,
        lead=(sch.OrderLeadRef(id=str(r.lead_id), inquiry_no=r.lead_inquiry_no)
              if r.lead_id and r.lead_inquiry_no else None),
        quotations=quotations,
        owner=names.user(r.owner_user_id, r.owner_name),
        owner_org_unit=OrgUnitRef(id=str(r.owner_org_unit_id), name=r.owner_org_unit_name),
        territory=TerritoryRef(id=str(r.territory_id), name=r.territory_name,
                               level=r.territory_level),
        delivery_address=r.delivery_address, payment_terms=r.terms_text, seller=seller,
        place_of_supply=TerritoryRef(id=str(r.place_of_supply_territory_id), name=r.pos_name,
                                     level=r.pos_level),
        intra_state=r.intra_state, tax_treatment=r.tax_treatment,
        export_country=r.export_country, lut_arn=r.lut_arn, sample_pricing=r.sample_pricing,
        price_effective_date=r.price_effective_date.isoformat(),
        # EC-12: a list the reader's policy hides reads as null, never a 500
        chosen_price_list=(PriceListRef(id=str(r.chosen_price_list_id),
                                        name=r.chosen_price_list_name)
                           if r.chosen_price_list_id and r.chosen_price_list_name else None),
        tax_date=_iso(r.tax_date), is_provisional=r.is_provisional, lines=lines,
        freight=pricing.charge_from_row(r, "freight"),
        installation=pricing.charge_from_row(r, "installation"),
        fittings=pricing.charge_from_row(r, "fittings"),
        gst_changed_lines=sum(1 for ln in lines if ln.gst_slab_chosen),
        totals=totals, approval=approval, last_rejection=last_rejection,
        dispatches=dispatches,
        warnings=_warnings(r, lines) + subsidy_warnings,
        pdf_state=("pending" if r.pdf_state == "rendering" else r.pdf_state or "none"),
        pdf_error=None if portal else r.pdf_error,
        pdf_internal_state=None if portal else domain.internal_pdf_state(
            r.pdf_state, r.pdf_internal_key, r.pdf_internal_attempts,
            leased=r.pdf_lease_until is not None and r.pdf_lease_until > dt.datetime.now(dt.UTC),
            cancelled=r.status_text == "cancelled"),
        confirmation=(await db.execute(text(
            "SELECT payload->>'confirmation' FROM activity_event WHERE entity_type = 'sales_order' "
            "AND entity_id = CAST(:o AS uuid) AND kind = 'order.approved' "
            "ORDER BY occurred_at DESC LIMIT 1"), {"o": order_id})).scalar_one_or_none(),
        remarks=r.remarks, submitted_at=_iso(r.submitted_at), approved_at=_iso(r.approved_at),
        fully_dispatched_at=_iso(r.fully_dispatched_at),
        over_credit_limit=r.over_credit_limit if await _sees_credit_flag(db, caller) else None,
        amend_count=r.amend_count,
        amended_from_total=str(r.amended_from_total) if r.amended_from_total is not None else None,
        amend_reason=None if portal else r.amend_reason,
        cancelled_at=_iso(r.cancelled_at),
        # a partner reads its own cancel reason, never a staff one (question 15.14)
        cancel_remark=(r.cancel_remark if not portal or str(r.updated_by) == caller.user_id
                       else None),
        closed_at=_iso(r.closed_at), close_remark=None if portal else r.close_remark,
        warehouse=warehouse,
        payments=await payments_service.position(db, order_id),
        created_at=r.created_at.isoformat())


def _parse_date(value: str, field: str) -> dt.datetime:
    try:
        return dt.datetime.combine(dt.date.fromisoformat(value), dt.time.min, tzinfo=IST)
    except ValueError as exc:
        raise ValidationFailed(fields={field: "not an ISO date"}) from exc


def _order_filters(caller: Caller, *, status: str | None = None,
                   order_type: str | None = None, partner_id: str | None = None,
                   lead_id: str | None = None, owner: str | None = None, q: str | None = None,
                   created_from: str | None = None, created_to: str | None = None,
                   quotation_id: str | None = None, waiting_on: str | None = None,
                   territory_id: str | None = None,
                   owner_org_unit_id: str | None = None) -> list[Any]:
    """The scope and every filter of the order list, shared with the counts."""
    where: list[Any] = [scope_predicate(_ORDERS, caller, order_t)]
    # FS-052, client sheet item 2: as the lead list, a state selects everything under it
    if territory_id:
        where.append(order_t.c.territory_id.in_(
            _under("territory_closure", *_id_list(territory_id, "territory_id"))))
    if owner_org_unit_id:
        where.append(order_t.c.owner_org_unit_id.in_(_under("org_closure", owner_org_unit_id)))
    if status:
        # a comma list, like the lead list's stage: "open" is several statuses
        wanted = [x.strip() for x in status.split(",") if x.strip()]
        where.append(sa.cast(order_t.c.status, sa.Text).in_(wanted) if wanted else sa.true())
    if order_type:
        where.append(sa.cast(order_t.c.order_type, sa.Text) == order_type)
    if partner_id:
        where.append(order_t.c.partner_id == partner_id)
    if lead_id:
        where.append(order_t.c.lead_id == lead_id)
    if quotation_id:
        # every order the quotation was ever on, a released link included: a cancelled
        # order shows why the quotation is free again (BE-019)
        where.append(sa.exists(
            sa.select(sa.literal(1)).select_from(_oq_t)
            .where(_oq_t.c.sales_order_id == order_t.c.id, _oq_t.c.quotation_id == quotation_id)))
    if waiting_on:
        # BE-022: the role of the lowest undecided step of a pending request, the same
        # rule as the row's approval_waiting_on, read under the same policies
        step = _step_t.alias("s")
        lower = _step_t.alias("lower")
        where.append(sa.exists(
            sa.select(sa.literal(1))
            .select_from(_request_t.join(step, step.c.request_id == _request_t.c.id)
                         .join(_role_t, _role_t.c.id == step.c.approver_role_id))
            .where(_request_t.c.doc_type == "sales_order",
                   _request_t.c.entity_id == order_t.c.id,
                   sa.cast(_request_t.c.status, sa.Text) == "pending",
                   step.c.decision.is_(None),
                   sa.cast(_role_t.c.code, sa.Text) == waiting_on,
                   ~sa.exists(sa.select(sa.literal(1)).where(
                       lower.c.request_id == step.c.request_id,
                       lower.c.decision.is_(None), lower.c.seq < step.c.seq)))))
    if owner == "me":
        where.append(order_t.c.owner_user_id == caller.user_id)
    elif owner:
        where.append(order_t.c.owner_user_id == owner)
    if created_from:
        where.append(order_t.c.created_at >= _parse_date(created_from, "from"))
    if created_to:
        where.append(order_t.c.created_at < _parse_date(created_to, "to") + dt.timedelta(days=1))
    if q:
        esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{esc}%"
        where.append(sa.or_(sa.cast(order_t.c.order_no, sa.Text).ilike(like),
                            order_t.c.party_name.ilike(like), order_t.c.party_mobile.ilike(like)))
    return where


_oq_t = sa.table("order_quotation", sa.column("sales_order_id", sa.Uuid),
                 sa.column("quotation_id", sa.Uuid))

_STATUSES = ("draft", "submitted", "approved", "partially_dispatched", "dispatched",
             "closed_short", "cancelled")
_step_t = sa.table("approval_step", sa.column("request_id", sa.Uuid),
                   sa.column("approver_role_id", sa.Uuid), sa.column("decision"),
                   sa.column("seq", sa.Integer))
_request_t = sa.table("approval_request", sa.column("id", sa.Uuid), sa.column("doc_type"),
                      sa.column("entity_id", sa.Uuid), sa.column("status"))
_role_t = sa.table("role", sa.column("id", sa.Uuid), sa.column("code"))


async def order_stats(db: AsyncSession, caller: Caller, **filters: str | None) -> sch.OrderStats:
    """Counts for the order board (API review B2): every status, and the submitted
    orders by the role whose step is next."""
    where = _order_filters(caller, **filters)
    status = sa.cast(order_t.c.status, sa.Text)
    by_status = dict.fromkeys(_STATUSES, 0)
    for r in (await db.execute(sa.select(status.label("s"), sa.func.count().label("n"))
                               .select_from(order_t).where(sa.and_(*where))
                               .group_by(status))).all():
        by_status[r.s] = r.n
    # the next undecided step of each pending request on a submitted order in scope
    first = (sa.select(_step_t.c.request_id, sa.func.min(_step_t.c.seq).label("seq"))
             .where(_step_t.c.decision.is_(None)).group_by(_step_t.c.request_id).subquery())
    submitted = sa.select(order_t.c.id).where(sa.and_(*where, status == "submitted"))
    waiting = (await db.execute(
        sa.select(sa.cast(_role_t.c.code, sa.Text).label("role"), sa.func.count().label("n"))
        .select_from(_request_t
                     .join(first, first.c.request_id == _request_t.c.id)
                     .join(_step_t, sa.and_(_step_t.c.request_id == first.c.request_id,
                                            _step_t.c.seq == first.c.seq))
                     .join(_role_t, _role_t.c.id == _step_t.c.approver_role_id))
        .where(_request_t.c.doc_type == "sales_order",
               sa.cast(_request_t.c.status, sa.Text) == "pending",
               _request_t.c.entity_id.in_(submitted))
        .group_by(_role_t.c.code))).all()
    return sch.OrderStats(total=sum(by_status.values()), by_status=by_status,
                          waiting_on={r.role: r.n for r in waiting})


async def list_orders(db: AsyncSession, caller: Caller, *, status: str | None = None,
                      order_type: str | None = None, partner_id: str | None = None,
                      lead_id: str | None = None, owner: str | None = None, q: str | None = None,
                      created_from: str | None = None, created_to: str | None = None,
                      limit: int = 25, cursor: str | None = None,
                      include_total: bool = False,
                      quotation_id: str | None = None,
                      waiting_on: str | None = None, territory_id: str | None = None,
                      owner_org_unit_id: str | None = None) -> sch.OrderPage:
    limit = max(1, min(limit, _MAX_LIMIT))
    where = _order_filters(caller, status=status, order_type=order_type,
                           partner_id=partner_id, lead_id=lead_id, owner=owner, q=q,
                           created_from=created_from, created_to=created_to,
                           quotation_id=quotation_id, waiting_on=waiting_on,
                           territory_id=territory_id, owner_org_unit_id=owner_org_unit_id)
    filters = list(where)
    if cursor:
        c_ts, c_id = _decode_cursor(cursor)
        where.append(sa.or_(order_t.c.created_at < c_ts,
                            sa.and_(order_t.c.created_at == c_ts, order_t.c.id < c_id)))
    total, capped = (await _capped_total(db, order_t, filters)
                     if include_total else (None, False))
    page = (await db.execute(sa.select(order_t.c.id, order_t.c.created_at)
                             .where(sa.and_(*where))
                             .order_by(order_t.c.created_at.desc(), order_t.c.id.desc())
                             .limit(limit + 1))).all()
    next_cursor = None
    if len(page) > limit:
        last = page[limit - 1]
        next_cursor = _encode_cursor(last.created_at, str(last.id))
        page = page[:limit]
    ids = [str(r.id) for r in page]
    if not ids:
        return sch.OrderPage(data=[], meta=PageMeta(limit=limit, next_cursor=None, total=total,
                                                    total_capped=capped))
    rows = (await db.execute(text(_O_SELECT + " WHERE o.id = ANY(CAST(:ids AS uuid[]))"),
                             {"ids": ids})).all()
    extra = {str(x.id): x for x in (await db.execute(text("""
        SELECT o.id,
               (SELECT COALESCE(sum(l.qty), 0) FROM order_line l WHERE l.sales_order_id = o.id)
                 AS ordered,
               (SELECT COALESCE(sum(dl.qty), 0) FROM dispatch_line dl
                  JOIN dispatch d ON d.id = dl.dispatch_id AND d.voided_at IS NULL
                 WHERE d.sales_order_id = o.id) AS sent,
               (SELECT r.code::text FROM approval_request q
                  JOIN approval_step s ON s.request_id = q.id AND s.decision IS NULL
                  JOIN role r ON r.id = s.approver_role_id
                 WHERE q.doc_type = 'sales_order' AND q.entity_id = o.id AND q.status = 'pending'
                 ORDER BY s.seq LIMIT 1) AS waiting
          FROM sales_order o WHERE o.id = ANY(CAST(:ids AS uuid[]))"""), {"ids": ids})).all()}
    by_id = {str(r.id): r for r in rows}
    names = await people.resolve(db, rows, [("owner_user_id", "owner_name")],
                                 [("partner_id", "partner_name")])
    credit = await _sees_credit_flag(db, caller)
    data = []
    for i in ids:
        r = by_id.get(i)
        if r is None:
            continue
        x = extra[i]
        data.append(sch.OrderSummary(
            id=i, order_no=r.order_no, status=r.status_text, order_type=r.type_text,
            party_name=r.party_name,
            partner=names.partner(r.partner_id, r.partner_name, r.partner_type),
            owner=names.user(r.owner_user_id, r.owner_name),
            totals=_totals(r), is_provisional=r.is_provisional,
            dispatched_pct=domain.dispatched_pct(Decimal(x.ordered), Decimal(x.sent)),
            approval_waiting_on=x.waiting, submitted_at=_iso(r.submitted_at),
            amend_count=r.amend_count,
            over_credit_limit=r.over_credit_limit if credit else None,
            created_at=r.created_at.isoformat()))
    return sch.OrderPage(data=data, meta=PageMeta(limit=limit, next_cursor=next_cursor,
                                                  total=total, total_capped=capped))


async def _sees_credit_flag(db: AsyncSession, caller: Caller) -> bool:
    """Whether the caller may see that an order is over its dealer's credit limit:
    staff who approve orders, edit dealers or read payments; never a portal
    caller or a field officer (FS-027 rule 8, GAP-244)."""
    if _is_portal(caller):
        return False
    return bool((await db.execute(text(
        "SELECT app_has_permission('sales_orders', 'approve') "
        "OR app_has_permission('partners', 'edit') "
        "OR app_has_permission('payments', 'view')"))).scalar_one())


async def timeline(db: AsyncSession, caller: Caller, order_id: str, *, limit: int = 100,
                   cursor: str | None = None) -> TimelinePage:
    """The order's events. An approval event's payload is {seq, role, decision}
    (B-5); staff also get the step's remark and decider, joined here by the
    decision's own timestamp, which is its event's (both are the transaction's
    now()). A dealer gets neither."""
    limit = max(1, min(limit, _MAX_LIMIT))
    if not (await db.execute(text("SELECT order_visible(CAST(:o AS uuid))"),
                             {"o": order_id})).scalar_one():
        raise NotFoundError("No such order.")
    portal = _is_portal(caller)
    before_at, before_id = (None, None)
    if cursor:
        before_at, before_id = _decode_cursor(cursor)
    rows = (await db.execute(text(
        "SELECT e.id, e.kind, e.occurred_at, e.actor_id, e.payload, s.remark, u.full_name "
        "FROM activity_event e "
        "LEFT JOIN LATERAL (SELECT st.remark FROM approval_step st "
        "     JOIN approval_request q ON q.id = st.request_id "
        "     WHERE q.doc_type = 'sales_order' AND q.entity_id = e.entity_id "
        "     AND st.decided_at = e.occurred_at AND st.seq = (e.payload ->> 'seq')::int "
        "     LIMIT 1) s ON e.kind = 'approval.decided' "
        "LEFT JOIN app_user u ON u.id = e.actor_id "
        "WHERE e.entity_type = 'sales_order' AND e.entity_id = CAST(:o AS uuid) "
        "AND (CAST(:bat AS timestamptz) IS NULL OR (e.occurred_at, e.id) < "
        "(CAST(:bat AS timestamptz), CAST(:bid AS uuid))) "
        "ORDER BY e.occurred_at DESC, e.id DESC LIMIT :lim"),
        {"o": order_id, "bat": before_at, "bid": before_id, "lim": limit + 1})).all()
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last.occurred_at, str(last.id))
        rows = rows[:limit]
    names = await people.resolve(db, rows, [("actor_id", "full_name")])
    events = []
    for r in rows:
        payload = json.loads(r.payload) if isinstance(r.payload, str) else dict(r.payload or {})
        approval = r.kind.startswith("approval.")
        if approval and not portal and r.remark:
            payload["remark"] = r.remark
        name = (payload.pop("actor_name", None) or r.full_name
                or names.users.get(str(r.actor_id)) or "")
        hidden = portal and domain.actor_hidden_from_partner(r.kind)
        actor = (UserRef(id=str(r.actor_id), full_name=name)
                 if r.actor_id is not None and not hidden else None)
        events.append(TimelineEvent(id=str(r.id), kind=r.kind,
                                    occurred_at=r.occurred_at.isoformat(), actor=actor,
                                    payload=payload))
    return TimelinePage(data=events, meta=PageMeta(limit=limit, next_cursor=next_cursor))


# ── create ───────────────────────────────────────────────────────────────────

async def _from_quotations(db: AsyncSession, caller: Caller, body: sch.OrderCreate
                           ) -> dict[str, Any]:
    ids = list(dict.fromkeys(body.quotation_ids))
    rows = (await db.execute(text(
        "SELECT q.id, q.status::text AS status, q.lead_id, q.partner_id, q.superseded_by_id, "
        "q.version, "
        "q.place_of_supply_territory_id, q.seller_gstin_id, q.price_effective_date, "
        "q.owner_user_id, q.owner_org_unit_id, q.territory_id, q.party_name, q.party_mobile, "
        "q.party_address, q.party_gstin::text AS party_gstin, q.quote_no::text AS quote_no, "
        "q.sales_type::text AS sales_type, q.tax_treatment, q.export_country, "
        "q.chosen_price_list_id, cpl.name AS chosen_price_list_name, "
        + ", ".join(f"q.{k}_{x}" for k in pricing.CHARGE_KINDS
                    for x in ("amount", "slab", "slab_chosen"))
        + " FROM quotation q LEFT JOIN price_list cpl ON cpl.id = q.chosen_price_list_id "
          "WHERE q.id = ANY(CAST(:ids AS uuid[])) AND q.deleted_at IS NULL"),
        {"ids": ids})).all()
    if len(rows) != len(ids):
        raise NotFoundError("No such quotation.")
    # FS-109 A15: a stable "first", whatever order the database answered in
    rows = sorted(rows, key=lambda r: (str(r.quote_no), r.version))
    for r in rows:
        if r.status != "accepted" or r.superseded_by_id is not None:
            raise ValidationFailed(f"Quotation {r.quote_no} is {r.status}; only an accepted, "
                                   f"current quotation is ordered.",
                                   code="quotation_not_accepted",
                                   fields={"quotation_ids": str(r.id)})
    if len({r.lead_id is None for r in rows}) > 1:
        # FS-109 A16 (GAP-678), first: a farmer's quotation sits on the lead's territory
        # and the dealer's on its own, so the agreement checks below would answer
        # quotations_disagree for every real mix (code review F-1)
        raise ValidationFailed("A dealer's own purchase is ordered on its own, not with a "
                               "farmer's quotation.", code="buyer_mixed",
                               fields={"quotation_ids": "farmer and dealer quotations mixed"})
    # FS-042 rule 17: an export order from export quotations only, one treatment.
    # Commercial and industrial keep FS-011's behaviour.
    subsidised = {r.sales_type == "subsidised" for r in rows}
    if subsidised != {body.order_type == domain.SUBSIDISED}:
        raise ValidationFailed("A subsidised order is made from a subsidised quotation, and "
                               "only it.", code="type_mismatch",
                               fields={"order_type": body.order_type})
    # FS-061 EC-3: commercial and industrial price from their own lists, so an order
    # of one is not made from a quotation of the other (GAP-474).
    if body.order_type in TYPED_COMMERCIAL and any(
            r.sales_type in TYPED_COMMERCIAL and r.sales_type != body.order_type for r in rows):
        raise ValidationFailed(f"A {body.order_type} order is made from {body.order_type} "
                               f"quotations only: the two price from different lists.",
                               code="type_mismatch", fields={"order_type": body.order_type})
    exports = {r.sales_type == "export" for r in rows}
    if len(exports) > 1 or exports != {body.order_type == "export"} \
            or len({(r.tax_treatment, r.export_country) for r in rows}) > 1:
        raise ValidationFailed("An export order is made from export quotations only, all taxed "
                               "the same way.", code="type_mismatch",
                               fields={"order_type": body.order_type})
    for field in domain.PARTY_FIELDS_FROM_QUOTATIONS:
        if len({getattr(r, field) for r in rows}) > 1:
            raise ValidationFailed(f"The quotations differ on {field}.",
                                   code="quotations_disagree", fields={field: "differs"})
    # FS-098 rule 6, EC-7: the quotations' one choice, which the body may echo only
    choices = {str(r.chosen_price_list_id) if r.chosen_price_list_id else None for r in rows}
    if len(choices) > 1:
        # code review F-10: a list the caller's policy hides is not "automatic"
        each = "; ".join(f"{r.quote_no}: " + (r.chosen_price_list_name or "a list you cannot see"
                                              if r.chosen_price_list_id else "automatic")
                         for r in sorted(rows, key=lambda r: str(r.quote_no)))
        raise ValidationFailed(f"The quotations are priced from different lists ({each}).",
                               code="quotations_disagree",
                               fields={"chosen_price_list_id": "differs"})
    chosen = next(iter(choices))
    if "chosen_price_list_id" in body.model_fields_set \
            and not pricing.same_id(body.chosen_price_list_id, chosen):
        raise ValidationFailed("An order from quotations takes its price list from them.",
                               code="quotations_disagree",
                               fields={"chosen_price_list_id": "fixed by the quotations"})
    first = rows[0]
    given = {"partner_id": body.partner_id if body.partner_given else None,
             "place_of_supply_territory_id": body.place_of_supply_territory_id,
             "seller_gstin_id": body.seller_gstin_id,
             "price_effective_date": body.price_effective_date}
    for field, value in given.items():
        if value is None and not (field == "partner_id" and body.partner_given):
            continue
        ours = getattr(first, field)
        if (str(value) if value is not None else None) != (str(ours) if ours is not None else None):
            raise ValidationFailed(f"An order from quotations takes {field} from them.",
                                   code="quotations_disagree",
                                   fields={field: "fixed by the quotations"})
    if any(r.lead_id is None for r in rows):
        return await _from_partner_buys(db, caller, body, rows, ids, chosen)
    leads = {str(r.lead_id) for r in rows}
    if body.lead_id and body.lead_id not in leads:
        raise ValidationFailed("An order from quotations takes its lead from them.",
                               code="quotations_disagree",
                               fields={"lead_id": "fixed by the quotations"})
    single = len(leads) == 1
    partner = str(first.partner_id) if first.partner_id else None
    if not single and partner is None:
        raise ValidationFailed("An order across several leads is a dealer's consolidated order "
                               "and needs a partner.", code="partner_required",
                               fields={"partner_id": "required for several leads"})
    lead_id = next(iter(leads)) if single else None
    if lead_id and not (await db.execute(text("SELECT lead_visible(CAST(:l AS uuid))"),
                                         {"l": lead_id})).scalar_one():
        raise ValidationFailed("You cannot see the quotations' lead.", code="lead_not_visible",
                               fields={"lead_id": lead_id})
    if single:
        party = {"pn": first.party_name, "pm": first.party_mobile, "pa": first.party_address,
                 "pg": first.party_gstin}
        owner = str(first.owner_user_id) if first.owner_user_id else None
    else:
        p = (await db.execute(text(
            "SELECT name, mobile, address, gstin::text AS gstin FROM channel_partner "
            "WHERE id = CAST(:p AS uuid)"), {"p": partner})).one_or_none()
        if p is None:
            # The dealer is the buyer of record, so its details go on the order. A
            # caller who prices with the dealer only through a document (FS-020
            # rule 2) cannot read them: a manager or the dealer places this one.
            raise ValidationFailed(
                "A consolidated order is placed by the dealer or a manager who can see "
                "the dealer.", code="partner_not_readable",
                fields={"partner_id": "outside your area"})
        party = {"pn": p.name, "pm": p.mobile, "pa": p.address, "pg": p.gstin}
        owner = caller.user_id if not _is_portal(caller) else (await db.execute(text(
            "SELECT lead_auto_owner(CAST(:t AS uuid))"), {"t": str(first.territory_id)})
        ).scalar_one_or_none()
        owner = str(owner) if owner else None
    lines = (await db.execute(text(
        "SELECT l.* FROM quotation_line l JOIN quotation q ON q.id = l.quotation_id "
        "WHERE l.quotation_id = ANY(CAST(:ids AS uuid[])) "
        "ORDER BY q.quote_no, q.version, l.line_no"),
        {"ids": ids})).all()
    return {"ids": ids, "lead": lead_id, "partner": partner, "party": party, "owner": owner,
            "office": str(first.owner_org_unit_id), "territory": str(first.territory_id),
            "pos": str(first.place_of_supply_territory_id),
            "seller": str(first.seller_gstin_id), "day": first.price_effective_date,
            "chosen": chosen,
            "lines": list(lines), "mode": _Mode(first.tax_treatment, None),
            "country": first.export_country, "charges": _quotations_charges(list(rows))}


_PARTY = ("party_name", "party_mobile", "party_address", "party_gstin")


async def _from_partner_buys(db: AsyncSession, caller: Caller, body: sch.OrderCreate,
                             rows: list[Any], ids: list[str], chosen: str | None
                             ) -> dict[str, Any]:
    """FS-109 A15 to A17: an order from a dealer's own purchase quotations (no lead).
    The quotations already agree on the partner, the place of supply, the office and
    the territory (PARTY_FIELDS_FROM_QUOTATIONS), and none has a lead (buyer_mixed is
    checked first)."""
    if body.lead_id:
        raise ValidationFailed("A dealer's own purchase has no lead.", code="quotations_disagree",
                               fields={"lead_id": "fixed by the quotations"})
    first = rows[0]
    partner = str(first.partner_id)
    if _is_portal(caller) and partner != str(caller.partner_id):
        # GAP-679: the level above reads its dealers' purchases but does not order them
        raise ValidationFailed("Only the dealer buying on these quotations orders them.",
                               code="buyer_not_you", fields={"quotation_ids": "another dealer's"})
    for r in rows:
        if (await db.execute(text("SELECT quotation_buyer_open(CAST(:q AS uuid))"),
                             {"q": str(r.id)})).scalar_one() is False:
            raise ValidationFailed("The dealer buying on these quotations is closed. Reopen the "
                                   "dealer first.", code="partner_closed",
                                   fields={"partner_id": "closed"})
    if len(rows) == 1 or len({tuple(getattr(r, f) for f in _PARTY) for r in rows}) == 1:
        party = {"pn": first.party_name, "pm": first.party_mobile, "pa": first.party_address,
                 "pg": first.party_gstin}
    else:
        p = (await db.execute(text(
            "SELECT name, mobile, address, gstin::text AS gstin FROM channel_partner "
            "WHERE id = CAST(:p AS uuid)"), {"p": partner})).one_or_none()
        if p is None:
            raise ValidationFailed(
                "These quotations name different parties, and you cannot read the dealer's "
                "record to use instead.", code="partner_not_readable",
                fields={"partner_id": "outside your area"})
        if not p.mobile or (p.address and len(p.address) > 500):
            # code review F-7: an order stores at most 500 characters of address and
            # needs a mobile; a 422 naming the record, never the CHECK's 500
            raise ValidationFailed(
                "These quotations name different parties, and the dealer's record cannot be "
                "the order's party: fix its mobile or address.", code="partner_record_unusable",
                fields={"partner_id": "no mobile, or an address over 500 characters"})
        party = {"pn": p.name, "pm": p.mobile, "pa": p.address, "pg": p.gstin}
    if len(rows) == 1:
        owner = str(first.owner_user_id) if first.owner_user_id else None
    elif _is_portal(caller):
        # a partner's user never owns an order (plan review, rev 2 delta)
        found = (await db.execute(text("SELECT lead_auto_owner(CAST(:t AS uuid))"),
                                  {"t": str(first.territory_id)})).scalar_one_or_none()
        owner = str(found) if found else None
    else:
        owner = caller.user_id
    lines = (await db.execute(text(
        "SELECT l.* FROM quotation_line l JOIN quotation q ON q.id = l.quotation_id "
        "WHERE l.quotation_id = ANY(CAST(:ids AS uuid[])) "
        "ORDER BY q.quote_no, q.version, l.line_no"),
        {"ids": ids})).all()
    return {"ids": ids, "lead": None, "partner": partner, "party": party, "owner": owner,
            "office": str(first.owner_org_unit_id), "territory": str(first.territory_id),
            "pos": str(first.place_of_supply_territory_id),
            "seller": str(first.seller_gstin_id), "day": first.price_effective_date,
            "chosen": chosen,
            "lines": list(lines), "mode": _Mode(first.tax_treatment, None),
            "country": first.export_country, "charges": _quotations_charges(list(rows))}


def _repriced(source: list[Any], ctx: PricedContext) -> list[str]:
    out = []
    for i, (row, p) in enumerate(zip(source, ctx.document.lines, strict=True)):
        # FS-069: the slab charged, so a chosen line copied as chosen is not repriced
        if Decimal(row.rate) != p.rate.rate or Decimal(row.gst_slab) != p.slab \
                or Decimal(row.total) != p.money.total:
            out.append(f"repriced: line {i + 1} changed from its quotation "
                       f"(total {_s(row.total)} -> {_s(p.money.total)}).")
    return out


# ── FS-054: the subsidy block ────────────────────────────────────────────────

_LEAD_IDS = "subsidy.lead_ids"


def _subsidy_leads(block: sch.SubsidyBlockIn) -> list[str]:
    return list(dict.fromkeys(block.lead_ids))   # EC-5: repeats dropped, order kept


async def _check_subsidy_leads(db: AsyncSession, ids: list[str]) -> None:
    """Rule 3 and 5b: each lead seen by the caller (RLS), orderable and not merged. The
    definer checks again; this names the lead in `fields`."""
    rows = {str(r.id): r for r in (await db.execute(text(
        "SELECT id, stage::text AS stage, merged_into_id FROM lead "
        "WHERE id = ANY(CAST(:ids AS uuid[])) AND deleted_at IS NULL"), {"ids": ids})).all()}
    for i in ids:
        r = rows.get(i)
        if r is None:
            raise ValidationFailed("You cannot see that lead.", code="lead_not_visible",
                                   fields={_LEAD_IDS: i})
        if r.stage not in domain.LEAD_STAGES_ORDERABLE or r.merged_into_id:
            raise ValidationFailed(f"A named lead is {r.stage}.", code="lead_not_open",
                                   fields={_LEAD_IDS: i})


def _check_subsidy_amounts(material: Decimal | None, subsidy: Decimal, payable: Decimal | None,
                           total: Decimal) -> None:
    """Rule 4, against the material given or the order total now (rule 3a)."""
    resolved = total if material is None else material
    if subsidy > resolved:
        raise ValidationFailed("The subsidy is more than the material amount.",
                               code="subsidy_above_material",
                               fields={"subsidy.subsidy_amount": str(subsidy)})
    if payable is not None and payable > resolved:
        raise ValidationFailed("The farmer payable is more than the material amount.",
                               code="payable_above_material",
                               fields={"subsidy.farmer_payable": str(payable)})


async def _write_subsidy(db: AsyncSession, order_id: str, block: sch.SubsidyBlockIn,
                         ids: list[str]) -> None:
    await _call(db, "SELECT order_subsidy_set(CAST(:o AS uuid), :m, :s, :p, CAST(:l AS uuid[]))",
                {"o": order_id, "m": block.material_amount, "s": block.subsidy_amount,
                 "p": block.farmer_payable, "l": ids})


def _check_subsidy_shape(body: sch.OrderCreate) -> None:
    if body.order_type != domain.SUBSIDISED:
        if body.subsidy is not None:
            raise ValidationFailed("Only a subsidised order takes a subsidy.",
                                   code="subsidy_not_allowed", fields={"subsidy": "not allowed"})
        return
    if body.quotation_ids:
        # FS-057 rule 8: from one accepted subsidised quotation, its subsidy with it
        if len(set(body.quotation_ids)) != 1:
            raise ValidationFailed("A subsidised order is made from one quotation.",
                                   code="subsidised_quotation_count",
                                   fields={"quotation_ids": "exactly one"})
        if body.subsidy is not None:
            raise ValidationFailed("The subsidy comes from the quotation.",
                                   code="subsidy_from_quotation", fields={"subsidy": "not allowed"})
        return
    if body.subsidy is None:
        raise ValidationFailed("A subsidised order needs its subsidy and leads.",
                               code="subsidy_missing", fields={"subsidy": "required"})
    if body.lead_id is not None:
        raise ValidationFailed("A subsidised order takes its leads from subsidy.lead_ids.",
                               code="lead_from_subsidy", fields={"lead_id": "use subsidy.lead_ids"})


async def set_subsidy(db: AsyncSession, caller: Caller, order_id: str,
                      body: sch.SubsidyBlockIn) -> sch.Order:
    """FS-054 rule 5: replace a draft's subsidy block; the first lead stays."""
    row = await _lock(db, order_id)
    _must_be_draft(row)
    if row.order_type != domain.SUBSIDISED:
        raise ValidationFailed("Only a subsidised order takes a subsidy.",
                               code="order_type_not_subsidised",
                               fields={"order_type": row.order_type})
    _check_staff(caller, row.order_type)
    ids = _subsidy_leads(body)
    if row.lead_id is None or ids[0] != str(row.lead_id):
        raise ValidationFailed("The first lead routes the order and cannot change.",
                               code="first_lead_fixed",
                               fields={_LEAD_IDS: str(row.lead_id) if row.lead_id else "none"})
    await _check_subsidy_leads(db, ids)
    _check_subsidy_amounts(body.material_amount, body.subsidy_amount, body.farmer_payable,
                           Decimal(row.total))
    await _write_subsidy(db, order_id, body, ids)
    return await get_order(db, caller, order_id)


async def _subsidy_block(db: AsyncSession, order_id: str,
                         total: Decimal) -> tuple[sch.SubsidyBlock | None, list[str]]:
    """The block with the defaults resolved (rule 3a), and its warnings (rule 4, EC-2)."""
    b = (await db.execute(text(
        "SELECT material_amount, subsidy_amount, farmer_payable FROM order_subsidy "
        "WHERE sales_order_id = CAST(:o AS uuid)"), {"o": order_id})).one_or_none()
    if b is None:
        return None, []
    links = (await db.execute(text(
        "SELECT sl.lead_id, l.inquiry_no::text AS inquiry_no FROM order_subsidy_lead sl "
        "LEFT JOIN lead l ON l.id = sl.lead_id "
        "WHERE sl.sales_order_id = CAST(:o AS uuid) ORDER BY sl.position"), {"o": order_id})).all()
    material = total if b.material_amount is None else Decimal(b.material_amount)
    subsidy = Decimal(b.subsidy_amount)
    derived = material - subsidy
    payable = derived if b.farmer_payable is None else Decimal(b.farmer_payable)
    warnings = []
    if subsidy > material:
        warnings.append("subsidy_above_material")
    if b.farmer_payable is not None and payable != derived:
        warnings.append("farmer_payable_not_material_less_subsidy")   # GAP-451
    return sch.SubsidyBlock(
        material_amount=_money(material), subsidy_amount=_money(subsidy),
        farmer_payable=_money(payable), material_is_total=b.material_amount is None,
        farmer_payable_is_derived=b.farmer_payable is None,
        leads=[sch.SubsidyLeadRef(id=str(r.lead_id), inquiry_no=r.inquiry_no) for r in links],
    ), warnings


async def create_order(db: AsyncSession, caller: Caller, body: sch.OrderCreate,
                       settings: Settings) -> sch.Order:
    _check_type(body.order_type)
    _check_staff(caller, body.order_type)
    _check_subsidy_shape(body)
    subsidy_ids = _subsidy_leads(body.subsidy) if body.subsidy is not None else []
    if subsidy_ids:
        await _check_subsidy_leads(db, subsidy_ids)
    if body.quotation_ids and body.lines:
        raise ValidationFailed("Order from quotations or type lines in, not both.",
                               fields={"lines": "not with quotation_ids"})
    if body.order_type == "sample" and body.quotation_ids:
        raise ValidationFailed("A sample is typed in, not made from quotations.",
                               code="sample_from_quotation",
                               fields={"quotation_ids": "not on a sample"})
    if _is_portal(caller) and body.partner_given and body.partner_id is None:
        raise ValidationFailed("A dealer's order is its own.", code="partner_required",
                               fields={"partner_id": "required"})
    await stock_service.check_order_warehouse(db, caller, body.warehouse_id)
    warnings: list[str] = []
    sources: list[str | None] | None = None
    snaps: list[Any] | None = None
    from_quote: dict[str, Decimal] | None = None
    if body.quotation_ids:
        src = await _from_quotations(db, caller, body)
        mode: _Mode = src["mode"]
        country = src["country"]
        if body.export_country is not None and body.export_country != country:
            raise ValidationFailed("An order from quotations takes the country from them.",
                                   code="quotations_disagree",
                                   fields={"export_country": "fixed by the quotations"})
        keeps = body.order_type in pricing.CHOICE_TYPES and mode.treatment == "domestic"
        given = set(pricing.CHARGE_KINDS) & body.model_fields_set
        summed: Charges = src["charges"] if keeps else {}
        charges: Charges = {
            k: (pricing.freight_spec(getattr(body, k)) if k in given else summed.get(k))
            for k in pricing.CHARGE_KINDS}
        if body.order_type == domain.SUBSIDISED:
            # FS-118 rule 6: the quotation's installation, which nobody types
            charges = pricing.subsidised_charges(body, src["charges"])
        ctx = await _price(db, partner_id=src["partner"], pos=src["pos"], seller=src["seller"],
                           as_of=src["day"], specs=_specs(src["lines"], keep_choice=keeps),
                           existing=True, order_type=body.order_type, treatment=mode.treatment,
                           charges=charges,
                           offered=await pricing.slab_choices(db) if given else None,
                           chosen=src["chosen"])
        warnings += _repriced(src["lines"], ctx)
        if body.order_type == domain.SUBSIDISED:
            from_quote = await quotation_subsidy.for_order(db, body.quotation_ids[0], src["lead"])
            asked = await quotation_subsidy.held_charges(db, body.quotation_ids[0])
            if asked and src["charges"].get("installation") is None:
                # rule 6a: sent before installation was on the quotation
                warnings.append("installation_not_on_quotation: The subsidy calculation has "
                                "installation and the accepted quotation does not, so this "
                                "order has none.")
        sources = [str(r.id) for r in src["lines"]]
        snaps = src["lines"]
        lead_id, partner, party = src["lead"], src["partner"], src["party"]
        owner, office, territory, pos = src["owner"], src["office"], src["territory"], src["pos"]
    else:
        if body.party is None:
            raise ValidationFailed("A direct order needs its party.", fields={"party": "required"})
        lead = None
        # FS-054 rule 6: a subsidised order's first named lead is its lead and routes it
        lead_ref = subsidy_ids[0] if subsidy_ids else body.lead_id
        if lead_ref:
            lead = (await db.execute(text(
                "SELECT id, stage::text AS stage, territory_id, merged_into_id, owner_user_id "
                "FROM lead WHERE id = CAST(:l AS uuid) AND deleted_at IS NULL"),
                {"l": lead_ref})).one_or_none()
            if lead is None:
                raise ValidationFailed("You cannot see that lead.", code="lead_not_visible",
                                       fields={"lead_id": lead_ref})
            if lead.stage not in domain.LEAD_STAGES_ORDERABLE or lead.merged_into_id:
                raise ValidationFailed(f"The lead is {lead.stage}.", code="lead_not_open",
                                       fields={"lead_stage": lead.stage})
        mode = await _new_mode(db, body.order_type)
        country = body.export_country
        _check_export(body.order_type, country, body.party.gstin)
        pos = body.place_of_supply_territory_id or (str(lead.territory_id) if lead else None)
        if pos is None:
            raise ValidationFailed("Where are the goods going?",
                                   fields={"place_of_supply_territory_id": "required"})
        territory = str(lead.territory_id) if lead else pos
        if mode.treatment != "domestic":
            # rule 7: priced from the seller's state; the office and the approvers stay
            # those of the territory the order was raised in
            pos = await _export_pos(db, body.seller_gstin_id)
        owner, office, _ = await _route(db, caller, territory)
        if _is_portal(caller) and lead is not None and lead.owner_user_id:
            owner = str(lead.owner_user_id)
        partner = (body.partner_id if body.partner_given else
                   (caller.partner_id if _is_portal(caller) else None))
        lead_id = lead_ref
        party = _party_values(body.party)
        chosen, new_choice = pricing.choice_for(
            caller.user_type, given=body.chosen_price_list_id is not None,
            value=body.chosen_price_list_id, current=None)
        ctx = await _price(db, partner_id=partner, pos=pos, seller=body.seller_gstin_id,
                           as_of=body.price_effective_date,
                           specs=_moded(_body_specs(body.lines), mode),
                           existing=False, order_type=body.order_type, treatment=mode.treatment,
                           charges=pricing.request_charges(body),
                           offered=await pricing.slab_choices(db),
                           chosen=chosen, new_choice=new_choice)
        _compare_preview(body.lines, ctx)
    await _check_sample(db, body.order_type, ctx)
    await _check_lut(db, mode.treatment, ctx.seller_gstin_id)
    if body.subsidy is not None:
        _check_subsidy_amounts(body.subsidy.material_amount, body.subsidy.subsidy_amount,
                               body.subsidy.farmer_payable, ctx.document.totals.total)
    try:
        order_id = str((await db.execute(text("""
            INSERT INTO sales_order (order_type, lead_id, partner_id, party_name, party_mobile,
                party_address, party_gstin, delivery_address, owner_user_id, owner_org_unit_id,
                territory_id, seller_gstin_id, place_of_supply_territory_id,
                place_of_supply_state_id, intra_state, price_effective_date, payment_terms,
                remarks, created_by, updated_by, warehouse_id, tax_treatment, export_country,
                sample_pricing)
            VALUES (CAST(:ty AS order_type), CAST(:lead AS uuid), CAST(:p AS uuid), :pn, :pm,
                :pa, :pg, :da, CAST(:ou AS uuid), CAST(:oou AS uuid), CAST(:terr AS uuid),
                CAST(:sg AS uuid), CAST(:pos AS uuid), CAST(:ps AS uuid), :intra, :day,
                CAST(:pt AS order_payment_terms), :rem, CAST(:me AS uuid), CAST(:me AS uuid),
                CAST(:wh AS uuid), :tt, :ec, :sp)
            RETURNING id"""),
            {"ty": body.order_type, "lead": lead_id, "p": ctx.partner_id if partner else None,
             **party, "da": body.delivery_address, "ou": owner, "oou": office,
             "terr": territory, "sg": ctx.seller_gstin_id, "pos": pos,
             "ps": ctx.place_of_supply_state_id, "intra": ctx.intra_state, "day": ctx.as_of,
             "pt": body.payment_terms, "rem": body.remarks, "me": caller.user_id,
             "wh": body.warehouse_id, "tt": mode.treatment,
             "ec": country.strip() if country else None,
             "sp": mode.sample_pricing})).scalar_one())
    except DBAPIError as exc:
        raise map_db_error(exc) from exc
    await _write_lines(db, order_id, ctx, snaps, sources)
    await _write_figures(db, order_id, ctx, caller)
    if from_quote is not None:
        await _call(db, "SELECT order_subsidy_set(CAST(:o AS uuid), :m, :s, :p, "
                        "CAST(:l AS uuid[]))",
                    {"o": order_id, "m": from_quote["material"], "s": from_quote["subsidy"],
                     "p": from_quote["farmer"], "l": [str(lead_id)]})
    if body.subsidy is not None:
        # after the figures: a null material is capped against the stored total (S-1)
        await _write_subsidy(db, order_id, body.subsidy, subsidy_ids)
    if body.quotation_ids:
        await _call(db, "SELECT order_quotations_claim(CAST(:o AS uuid), CAST(:ids AS uuid[]))",
                    {"o": order_id, "ids": list(dict.fromkeys(body.quotation_ids))})
    await _emit(db, order_id=order_id, lead_id=lead_id, kind="order.created",
                actor_id=caller.user_id, lines=len(ctx.document.lines),
                quotations=len(body.quotation_ids))
    out = await get_order(db, caller, order_id)
    out.warnings += [w for w in ctx.document.warnings if w not in out.warnings] + warnings
    return out


# ── draft edits ──────────────────────────────────────────────────────────────

async def patch_order(db: AsyncSession, caller: Caller, order_id: str, body: sch.OrderPatch,
                      settings: Settings) -> sch.Order:
    row = await _lock(db, order_id)
    _expect(row, body.expected_status)
    _must_be_draft(row)
    if body.order_type:
        _check_type(body.order_type)
    linked = await _linked_quotations(db, order_id)
    new_type = body.order_type or row.order_type
    _check_staff(caller, new_type)
    mode = _row_mode(row)
    if new_type != row.order_type:
        # FS-042 rule 18: an amended order, or one made from quotations, keeps its type;
        # FS-054 rule 5a: so does a subsidised one, either way
        if row.amend_count > 0 or linked or domain.SUBSIDISED in (new_type, row.order_type):
            raise ValidationFailed("This order's type is fixed.", code="order_type_fixed",
                                   fields={"order_type": row.order_type})
        mode = await _new_mode(db, new_type)
    if "export_country" in body.model_fields_set:
        country = body.export_country
    else:
        country = row.export_country if new_type == "export" else None
    gstin = (body.party.gstin if body.party is not None else row.party_gstin)
    _check_export(new_type, country, gstin)
    partner = (body.partner_id if body.partner_given else
               (str(row.partner_id) if row.partner_id else None))
    pos = body.place_of_supply_territory_id or str(row.place_of_supply_territory_id)
    seller = body.seller_gstin_id or str(row.seller_gstin_id)
    if mode.treatment != "domestic":
        pos = await _export_pos(db, seller)
    elif row.order_type == "export" and not body.place_of_supply_territory_id:
        # code review F-1: back to the territory the order is routed to, which an
        # export kept (rule 7)
        pos = str(row.territory_id)
    day = body.price_effective_date or row.price_effective_date
    if linked:
        fixed = {"partner_id": (partner, row.partner_id),
                 "place_of_supply_territory_id": (pos, row.place_of_supply_territory_id),
                 "seller_gstin_id": (seller, row.seller_gstin_id),
                 "price_effective_date": (day, row.price_effective_date),
                 "export_country": (country, row.export_country)}
        for field, (new, old) in fixed.items():
            if (str(new) if new is not None else None) != (str(old) if old is not None else None):
                raise ValidationFailed(f"An order from quotations takes {field} from them.",
                                       code="quotations_disagree",
                                       fields={field: "fixed by the quotations"})
    if _is_portal(caller) and body.partner_given and body.partner_id is None:
        raise ValidationFailed("A dealer's order is its own.", code="partner_required",
                               fields={"partner_id": "required"})
    current = str(row.chosen_price_list_id) if row.chosen_price_list_id else None
    if linked and "chosen_price_list_id" in body.model_fields_set \
            and not pricing.same_id(body.chosen_price_list_id, current):
        raise ValidationFailed("An order from quotations takes its price list from them.",
                               code="quotations_disagree",
                               fields={"chosen_price_list_id": "fixed by the quotations"})
    chosen, new_choice = pricing.choice_for(
        caller.user_type, given="chosen_price_list_id" in body.model_fields_set,
        value=body.chosen_price_list_id, current=current)
    await stock_service.check_order_warehouse(db, caller, body.warehouse_id)
    stored = await _stored(db, order_id)
    # FS-069 rule 2: a type that takes no choice and no freight clears both
    keeps = new_type in pricing.CHOICE_TYPES and mode.treatment == "domestic"
    given = set(pricing.CHARGE_KINDS) & body.model_fields_set
    sent = [k for k in pricing.CHARGE_KINDS if k in given and getattr(body, k) is not None]
    if sent and not keeps:
        refused = sent[0]
        raise ValidationFailed(f"{refused.title()} is for commercial and industrial orders only.",
                               code="freight_not_allowed" if refused == "freight"
                               else "charge_not_allowed", fields={refused: "Not allowed."})
    held = new_type == domain.SUBSIDISED        # FS-118 rule 8; the type never changes
    charges = (pricing.subsidised_charges(body, pricing.stored_charges(row)) if held
               else pricing.request_charges(body, row))
    cleared_lines = sum(1 for r in stored if r.gst_slab_chosen) if not keeps else 0
    # FS-088 rule 15: any charge, not freight alone
    cleared_freight = pricing.has_charge(row) and not keeps and not held
    try:
        ctx = await _price(db, partner_id=partner, pos=pos, seller=seller, as_of=day,
                           specs=_moded(_specs(stored, keep_choice=keeps), mode,
                                        was_free=row.sample_pricing == "free"),
                           existing=True, order_type=new_type, treatment=mode.treatment,
                           charges=charges if keeps or held else {},
                           offered=await pricing.slab_choices(db) if given else None,
                           chosen=chosen, new_choice=new_choice)
    except ValidationFailed as exc:
        # FS-098 EC-3: name the field that moved the draft out of its list's scope
        raise pricing.scope_moved(exc, [f for f in _SCOPE_FIELDS
                                        if f in body.model_fields_set],
                                   new_choice=new_choice) from None
    await _check_sample(db, new_type, ctx)
    await _check_lut(db, mode.treatment, ctx.seller_gstin_id)
    sets: dict[str, Any] = {"tt": mode.treatment, "ec": country.strip() if country else None,
                            "sp": mode.sample_pricing}
    if body.order_type:
        sets["order_type"] = body.order_type
    if body.party is not None:
        sets.update(_party_values(body.party))
    if "delivery_address" in body.model_fields_set:
        sets["da"] = body.delivery_address
    if body.payment_terms:
        sets["pt"] = body.payment_terms
    if "remarks" in body.model_fields_set:
        sets["rem"] = body.remarks
    if "warehouse_id" in body.model_fields_set:
        sets["wh"] = body.warehouse_id
    columns = {"order_type": "order_type = CAST(:order_type AS order_type)",
               "pn": "party_name = :pn", "pm": "party_mobile = :pm", "pa": "party_address = :pa",
               "pg": "party_gstin = :pg", "da": "delivery_address = :da",
               "pt": "payment_terms = CAST(:pt AS order_payment_terms)", "rem": "remarks = :rem",
               "wh": "warehouse_id = CAST(:wh AS uuid)", "tt": "tax_treatment = :tt",
               "ec": "export_country = :ec", "sp": "sample_pricing = :sp"}
    assignments = [columns[k] for k in sets] + [
        "partner_id = CAST(:p AS uuid)", "place_of_supply_territory_id = CAST(:pos AS uuid)",
        "updated_by = CAST(:me AS uuid)"]
    # an export's stored place of supply is the seller's state (rule 7), not where
    # the order is routed
    if not row.lead_id and mode.treatment == "domestic" \
            and pos != str(row.place_of_supply_territory_id):
        assignments.append("territory_id = CAST(:pos AS uuid)")
    # 077 checks freight against the type on every statement: going to a type that
    # takes none, the figures (freight cleared) are written before the type moves
    # (code review F-1)
    if not keeps:
        await _write_figures(db, order_id, ctx, caller)
    try:
        await db.execute(text(f"UPDATE sales_order SET {', '.join(assignments)} "
                              f"WHERE id = CAST(:o AS uuid)"),
                         {**sets, "p": partner, "pos": pos, "me": caller.user_id, "o": order_id})
    except DBAPIError as exc:
        raise map_db_error(exc) from exc
    await _write_lines(db, order_id, ctx, stored,
                       [str(r.source_quotation_line_id) if r.source_quotation_line_id else None
                        for r in stored])
    if keeps:
        await _write_figures(db, order_id, ctx, caller)
    extra = ({"cleared": {"lines": cleared_lines,
                          **{k: getattr(row, f"{k}_amount") is not None
                             for k in pricing.CHARGE_KINDS}}}
             if cleared_lines or cleared_freight else {})
    await _emit(db, order_id=order_id, lead_id=row.lead_id, kind="order.updated",
                actor_id=caller.user_id, fields=sorted(body.model_fields_set - {"expected_status"}),
                **extra)
    out = await get_order(db, caller, order_id)
    out.warnings += [w for w in ctx.document.warnings if w not in out.warnings]
    if extra:
        out.warnings.append(pricing.cleared_warning(cleared_lines, cleared_freight))
    return out


async def replace_lines(db: AsyncSession, caller: Caller, order_id: str,
                        body: sch.OrderLinesReplace, settings: Settings) -> sch.Order:
    row = await _lock(db, order_id)
    _expect(row, body.expected_status)
    _must_be_draft(row)
    mode = _row_mode(row)
    ctx = await _price(db, partner_id=str(row.partner_id) if row.partner_id else None,
                       pos=str(row.place_of_supply_territory_id), seller=str(row.seller_gstin_id),
                       as_of=row.price_effective_date,
                       specs=_moded(_body_specs(body.lines), mode),
                       existing=False, order_type=row.order_type, treatment=mode.treatment,
                       charges=(pricing.subsidised_charges(body, pricing.stored_charges(row))
                                if row.order_type == domain.SUBSIDISED
                                else pricing.request_charges(body, row)),
                       offered=await pricing.slab_choices(db), chosen=_stored_choice(row))
    _compare_preview(body.lines, ctx)
    await _check_sample(db, row.order_type, ctx)
    await _write_lines(db, order_id, ctx)
    await _write_figures(db, order_id, ctx, caller)
    await _emit(db, order_id=order_id, lead_id=row.lead_id, kind="order.lines_replaced",
                actor_id=caller.user_id, lines=len(body.lines))
    out = await get_order(db, caller, order_id)
    out.warnings += [w for w in ctx.document.warnings if w not in out.warnings]
    return out


# ── submit, cancel, delete ───────────────────────────────────────────────────

async def submit_order(db: AsyncSession, caller: Caller, order_id: str,
                       body: sch.SubmitRequest, settings: Settings) -> sch.Order:
    row = await _lock(db, order_id)
    _expect(row, body.expected_status)
    _must_be_draft(row)
    stored = await _stored(db, order_id)
    if not stored:
        raise ValidationFailed("Add at least one line before submitting.", code="no_lines",
                               fields={"lines": "empty"})
    ctx = await _price(db, partner_id=str(row.partner_id) if row.partner_id else None,
                       pos=str(row.place_of_supply_territory_id), seller=str(row.seller_gstin_id),
                       as_of=row.price_effective_date, specs=_specs(stored), existing=True,
                       order_type=row.order_type, submitting=True, treatment=row.tax_treatment,
                       charges=pricing.stored_charges(row), chosen=_stored_choice(row))
    _compare_stored(stored, ctx, row)
    _check_staff(caller, row.order_type)
    await _check_sample(db, row.order_type, ctx)
    await _check_lut(db, row.tax_treatment, str(row.seller_gstin_id))
    # FS-042 rule 14: a free sample is worth nothing by design; nothing else may be
    if ctx.document.totals.total <= 0 and row.sample_pricing != "free":
        raise ValidationFailed("An order worth nothing cannot be approved.", code="zero_total",
                               fields={"total": "0.00"})
    if row.order_type == domain.SUBSIDISED:
        # FS-054 rule 5b: the block, its caps against the total now, every named lead
        block = (await db.execute(text(
            "SELECT material_amount, subsidy_amount, farmer_payable FROM order_subsidy "
            "WHERE sales_order_id = CAST(:o AS uuid)"), {"o": order_id})).one_or_none()
        if block is None:
            raise ValidationFailed("A subsidised order needs its subsidy.", code="subsidy_missing",
                                   fields={"subsidy": "required"})
        _check_subsidy_amounts(block.material_amount, block.subsidy_amount, block.farmer_payable,
                               ctx.document.totals.total)
        await _check_subsidy_leads(db, [str(i) for i in (await db.execute(text(
            "SELECT lead_id FROM order_subsidy_lead WHERE sales_order_id = CAST(:o AS uuid) "
            "ORDER BY position"), {"o": order_id})).scalars()])
    if row.lead_id:
        # read without a lock: a lead lost at this moment is a race the submit
        # accepts, because people still review the order (FS-011 4)
        lead = (await db.execute(text(
            "SELECT stage::text AS stage, merged_into_id FROM lead WHERE id = CAST(:l AS uuid)"),
            {"l": str(row.lead_id)})).one_or_none()
        if lead is None or lead.stage not in domain.LEAD_STAGES_ORDERABLE or lead.merged_into_id:
            raise ValidationFailed("The order's lead is no longer open.", code="lead_not_open",
                                   fields={"lead_stage": lead.stage if lead else "unknown"})
    request = await _call(db, "SELECT order_submit(CAST(:o AS uuid))", {"o": order_id})
    await _emit(db, order_id=order_id, lead_id=row.lead_id, kind="order.submitted",
                actor_id=caller.user_id, request=str(request))
    return await get_order(db, caller, order_id)


async def cancel_order(db: AsyncSession, caller: Caller, order_id: str,
                       body: sch.RemarkRequest, settings: Settings) -> sch.Order:
    await _call(db, "SELECT order_cancel(CAST(:o AS uuid), :r, :e)",
                {"o": order_id, "r": body.remark, "e": body.expected_status})
    return await get_order(db, caller, order_id)


async def amend_order(db: AsyncSession, caller: Caller, order_id: str,
                      body: sch.RemarkRequest, settings: Settings) -> sch.Order:
    """FS-036: an approved order with nothing shipped or paid back to draft under its
    number. The rules are order_amend()'s, in migration 041."""
    # FS-110 rule 5 (EC-10): the dealer's named employees only; on a farmer order the
    # order's partner can be the supplying distributor (087), which is not checked
    ok = (await db.execute(text(
        "SELECT coalesce(partner_employee_can_act(lead_dealer_of(o.lead_id), 'sales_orders') "
        "AND (o.lead_id IS NOT NULL "
        "OR partner_employee_can_act(o.partner_id, 'sales_orders')), false) "
        "FROM sales_order o WHERE o.id = CAST(:o AS uuid)"), {"o": order_id})).scalar_one_or_none()
    if ok is False:
        raise ForbiddenError("Only the dealer's named employees can do this.",
                             code="not_dealer_employee")
    await _call(db, "SELECT order_amend(CAST(:o AS uuid), :r, :e)",
                {"o": order_id, "r": body.remark, "e": body.expected_status})
    return await get_order(db, caller, order_id)


async def delete_order(db: AsyncSession, caller: Caller, order_id: str) -> None:
    await _call(db, "SELECT order_delete(CAST(:o AS uuid))", {"o": order_id})


# ── dispatch ─────────────────────────────────────────────────────────────────

async def record_dispatch(db: AsyncSession, caller: Caller, order_id: str,
                          body: sch.DispatchCreate) -> sch.Dispatch:
    problems = domain.dispatch_line_problems([ln.order_line_id for ln in body.lines])
    if problems:
        raise ValidationFailed("Check the dispatch lines.",
                               code="no_lines" if "lines" in problems else "duplicate_line",
                               fields=problems)
    sent_at = body.dispatched_at if body.dispatched_at.tzinfo else body.dispatched_at.replace(
        tzinfo=IST)
    if sent_at.astimezone(IST).date() > today_ist():
        raise ValidationFailed("Goods cannot have left in the future.",
                               fields={"dispatched_at": "in the future"})
    payload = {
        "dc_no": body.dc_no, "dc_date": _iso(body.dc_date), "invoice_no": body.invoice_no,
        "invoice_date": _iso(body.invoice_date), "dispatched_at": sent_at.isoformat(),
        "transporter": body.transporter, "vehicle_no": body.vehicle_no,
        "warehouse_id": body.warehouse_id,
        "lines": [{"order_line_id": ln.order_line_id, "qty": str(ln.qty)} for ln in body.lines],
    }
    dispatch_id = await _call(db, "SELECT dispatch_record(CAST(:o AS uuid), CAST(:p AS jsonb))",
                              {"o": order_id, "p": json.dumps(payload)})
    warnings = []
    if body.invoice_date and body.dc_date and body.invoice_date < body.dc_date:
        warnings.append("invoice_before_dc: the invoice date is before the DC date.")
    if body.invoice_no:
        repeats: int = (await db.execute(text(
            "SELECT count(*) FROM dispatch WHERE invoice_no = :i AND id <> CAST(:d AS uuid) "
            "AND voided_at IS NULL"), {"i": body.invoice_no, "d": str(dispatch_id)})).scalar_one()
        if repeats:
            warnings.append("duplicate_invoice_no: this invoice number is on another dispatch.")
    out = next(d for d in await _dispatches(db, order_id) if d.id == str(dispatch_id))
    out.warnings = warnings
    return out


async def void_dispatch(db: AsyncSession, caller: Caller, dispatch_id: str,
                        body: sch.RemarkRequest) -> sch.Order:
    order_id = (await db.execute(text(
        "SELECT sales_order_id FROM dispatch WHERE id = CAST(:d AS uuid)"),
        {"d": dispatch_id})).scalar_one_or_none()
    if order_id is None:
        raise NotFoundError("No such dispatch.")
    await _call(db, "SELECT dispatch_void(CAST(:d AS uuid), :r)",
                {"d": dispatch_id, "r": body.remark})
    return await get_order(db, caller, str(order_id))


async def close_short(db: AsyncSession, caller: Caller, order_id: str,
                      body: sch.RemarkRequest) -> sch.Order:
    await _call(db, "SELECT order_close_short(CAST(:o AS uuid), :r)",
                {"o": order_id, "r": body.remark})
    return await get_order(db, caller, order_id)


async def order_dispatches(db: AsyncSession, caller: Caller, order_id: str
                          ) -> list[sch.Dispatch]:
    if not (await db.execute(text("SELECT order_visible(CAST(:o AS uuid))"),
                             {"o": order_id})).scalar_one():
        raise NotFoundError("No such order.")
    return await _dispatches(db, order_id, _is_portal(caller))


async def list_dispatches(db: AsyncSession, caller: Caller, *, order_id: str | None = None,
                          partner_id: str | None = None, created_from: str | None = None,
                          created_to: str | None = None, limit: int = 50,
                          cursor: str | None = None) -> sch.DispatchPage:
    limit = max(1, min(limit, _MAX_LIMIT))
    before_at, before_id = (None, None)
    if cursor:
        before_at, before_id = _decode_cursor(cursor)
    rows = (await db.execute(text(
        "SELECT d.*, u.full_name, o.order_no::text AS order_no, o.party_name, "
        "w.code::text AS w_code, w.name AS w_name "
        "FROM dispatch d JOIN sales_order o ON o.id = d.sales_order_id "
        "LEFT JOIN warehouse w ON w.id = d.warehouse_id "
        "LEFT JOIN app_user u ON u.id = d.dispatched_by "
        "WHERE (CAST(:o AS uuid) IS NULL OR d.sales_order_id = CAST(:o AS uuid)) "
        "AND (CAST(:p AS uuid) IS NULL OR o.partner_id = CAST(:p AS uuid)) "
        "AND (CAST(:f AS timestamptz) IS NULL OR d.dispatched_at >= CAST(:f AS timestamptz)) "
        "AND (CAST(:t AS timestamptz) IS NULL OR d.dispatched_at < CAST(:t AS timestamptz)) "
        "AND (CAST(:bat AS timestamptz) IS NULL OR (d.created_at, d.id) < "
        "(CAST(:bat AS timestamptz), CAST(:bid AS uuid))) "
        "ORDER BY d.created_at DESC, d.id DESC LIMIT :lim"),
        {"o": order_id, "p": partner_id,
         "f": _parse_date(created_from, "from") if created_from else None,
         "t": (_parse_date(created_to, "to") + dt.timedelta(days=1)) if created_to else None,
         "bat": before_at, "bid": before_id, "lim": limit + 1})).all()
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last.created_at, str(last.id))
        rows = rows[:limit]
    out = await _with_lines(db, list(rows), _is_portal(caller))
    return sch.DispatchPage(data=out, meta=PageMeta(limit=limit, next_cursor=next_cursor))


__all__ = ["ApiError", "cancel_order", "close_short", "create_order", "delete_order",
           "get_order", "list_dispatches", "list_orders", "map_db_error", "order_dispatches",
           "patch_order", "record_dispatch", "replace_lines", "submit_order", "timeline",
           "void_dispatch"]


# ── the order PDF (FS-012) ───────────────────────────────────────────────────

# FS-095: a PDF made when asked for, marked Draft or Pending approval
_BEFORE_APPROVAL = ("draft", "submitted")

async def pdf_link(db: AsyncSession, caller: Caller, order_id: str, storage: Storage,
                   *, internal: bool = False) -> PdfLink:
    """A ten-minute link to the order's PDF. The row is read under RLS, so an order
    out of scope is a 404 like any other. `internal` is the staff-only copy with the
    approval trail (FS-091); a dealer is refused it outright. A draft or pending
    order's PDF is made now and marked so (FS-095); from approval on it is the
    stored copy."""
    if internal and _is_portal(caller):
        raise ForbiddenError("The internal copy is for Polysil staff.")
    sql = text(
        "SELECT order_no::text AS order_no, status::text AS status, pdf_state, pdf_key, "
        "pdf_internal_key, pdf_internal_attempts, pdf_internal_error, pdf_error, "
        "COALESCE(pdf_lease_until > now(), false) AS leased "
        "FROM sales_order WHERE id = CAST(:id AS uuid) AND deleted_at IS NULL")
    row = (await db.execute(sql, {"id": order_id})).one_or_none()
    if row is None:
        raise NotFoundError("No such order.")
    if row.status in _BEFORE_APPROVAL:
        link = await order_pdf.preview_link(db, order_id, storage, internal=internal)
        if link is not None:
            return link
        # FS-095 R-3: approved, cancelled or deleted between the two reads
        row = (await db.execute(sql, {"id": order_id})).one_or_none()
        if row is None or row.status in _BEFORE_APPROVAL:
            raise NotFoundError("No such order.")
    if row.status == "cancelled":
        # rule 8: the PDF is the approved order, and this one no longer stands
        raise ConflictError("The order was cancelled; its PDF is withdrawn.",
                            code="order_cancelled")
    if row.pdf_state is None:
        # FS-095 R-10: approved with no render queued; 016 backfilled, so not expected
        raise ConflictError("The PDF is being prepared; try again in a few seconds.",
                            code="pdf_pending")
    if row.pdf_state == "failed":
        raise ConflictError("The PDF could not be produced.", code="pdf_failed",
                            fields={} if _is_portal(caller) else {"pdf_error": row.pdf_error or ""})
    key = row.pdf_internal_key if internal else row.pdf_key
    if internal and row.pdf_state == "ready" and domain.internal_pdf_state(
            row.pdf_state, key, row.pdf_internal_attempts, leased=row.leased) == "failed":
        raise ConflictError("The internal copy could not be produced.", code="pdf_failed",
                            fields={"pdf_error": row.pdf_internal_error
                                    or "the worker stopped during each of 5 renders"})
    # an order rendered before 092 owes its internal copy until the worker renders it
    if row.pdf_state != "ready" or key is None:
        raise ConflictError("The PDF is being prepared; try again in a few seconds.",
                            code="pdf_pending")
    filename = domain.pdf_filename(row.order_no, internal=internal)
    try:
        url, expires = storage.presign_get(key, filename=filename)
    except RuntimeError as exc:
        log.warning("order.storage_unavailable", reason=str(exc))
        raise ConflictError(_STORAGE_DOWN, code="storage_unavailable") from exc
    return PdfLink(url=url, expires_at=expires.isoformat(), filename=filename)
