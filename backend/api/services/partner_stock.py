"""A dealer's own stock and invoices (FS-092, BE-046).

Writes are one definer call each (migration 093), for the caller's own partner only.
Reads run under the caller's claim: RLS gives the partner reach, and every list also
asks `partner_visible_to_caller()` first, so an unreachable partner is a 404 rather
than an empty page (ADR-039's dual enforcement). Services never commit.
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.domain.identity import MobileError, normalise_mobile
from api.errors import ApiError, ConflictError, ForbiddenError, NotFoundError, ValidationFailed
from api.schemas import partner_stock as sch
from api.schemas.leads import PageMeta, UserRef
from api.services.leads import _decode_cursor, _encode_cursor

# The SQLSTATEs migration 093 raises. The message is the field key.
_FIELD_ERRORS: dict[str, tuple[type[ApiError], str, str]] = {
    "PSKNG": (ConflictError, "negative_stock", "Stock would go below zero."),
    "PSKPI": (ConflictError, "product_inactive", "This product is switched off; stock cannot go in."),
    "PSKPR": (ValidationFailed, "qty_precision", "Too many decimals for this product's unit."),
    "PSKNF": (ValidationFailed, "validation_error", "No such product."),
    "PSIDU": (ConflictError, "invoice_no_taken", "This invoice number is already recorded."),
}


def _sqlstate(exc: DBAPIError) -> str:
    return str(getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None) or "")


def _message(exc: DBAPIError) -> str:
    raw = str(exc.orig).split("\n")[0]
    return raw.split(": ", 1)[-1] if ": " in raw else raw


def _map(exc: DBAPIError) -> Exception | None:
    code = _sqlstate(exc)
    if code == "42501":
        return ForbiddenError("Only the partner records its own books.")
    if code == "PSINF":
        return NotFoundError("No such invoice.")
    if code == "PSIAV":
        return ConflictError("This invoice is already voided.", code="already_voided")
    if code == "22023":
        return ValidationFailed(fields={_message(exc): "not accepted"})
    if code in _FIELD_ERRORS:
        cls, name, human = _FIELD_ERRORS[code]
        return cls(human, code=name, fields={_message(exc): human})
    return None


async def _definer(db: AsyncSession, sql: str, params: dict[str, Any]) -> Any:
    try:
        async with db.begin_nested():
            return (await db.execute(text(sql), params)).scalar_one()
    except DBAPIError as exc:
        mapped = _map(exc)
        if mapped is None:
            raise
        raise mapped from exc


def _qty(v: Decimal) -> str:
    return format(v.normalize(), "f") if v != 0 else "0"


async def _partner(db: AsyncSession, caller: Caller, partner_id: str | None) -> str:
    """The partner a list reads: the caller's own when a partner user leaves it out;
    required for staff; a 404 outside the caller's reach."""
    pid = partner_id or caller.partner_id
    if pid is None:
        raise ValidationFailed(fields={"partner_id": "required"})
    seen: bool = (await db.execute(text("SELECT partner_visible_to_caller(CAST(:p AS uuid))"), {"p": pid})).scalar_one()
    if not seen:
        raise NotFoundError("No such partner.")
    return str(pid)


def _user(uid: Any, name: Any) -> UserRef | None:
    return None if uid is None else UserRef(id=str(uid), full_name=name or "")


async def _names(db: AsyncSession, partner_id: str, rows: Any) -> dict[str, str]:
    """The recorders' names the caller's users scope did not reach (code review F-3)."""
    missing = sorted({str(r.created_by) for r in rows if r.created_by and not r.full_name})
    if not missing:
        return {}
    got = (await db.execute(text(
        "SELECT id, full_name FROM partner_book_names(CAST(:p AS uuid), CAST(:ids AS uuid[]))"),
        {"p": partner_id, "ids": missing})).all()
    return {str(r.id): r.full_name for r in got}


# ── stock ───────────────────────────────────────────────────────────────────

async def record(db: AsyncSession, caller: Caller, body: sch.StockMovementIn) -> sch.StockMovementsOut:
    if caller.partner_id is None:
        raise ForbiddenError("Only the partner records its own books.")
    seen: set[str] = set()
    problems: dict[str, str] = {}
    for i, ln in enumerate(body.lines):
        if ln.product_id in seen:
            problems[f"lines.{i}.product_id"] = "given twice"
        seen.add(ln.product_id)
        if ln.qty == 0 or (body.kind == "sale" and ln.qty < 0):
            problems[f"lines.{i}.qty"] = "above 0 for a sale; not 0 for an adjustment"
    if problems:
        raise ValidationFailed(fields=problems)
    lines = [{"product_id": ln.product_id, "qty": str(ln.qty)} for ln in body.lines]
    out = await _definer(db, "SELECT partner_stock_record(:k, :r, :n, CAST(:l AS jsonb))",
                         {"k": body.kind, "r": body.reference, "n": body.note, "l": json.dumps(lines)})
    # back in request order: the definer worked in product order (lock order)
    out = sorted(out, key=lambda m: int(m["idx"]))
    return sch.StockMovementsOut(movements=[
        sch.StockMovementOut(id=str(m["id"]), product_id=str(m["product_id"]), qty=_qty(Decimal(str(m["qty"]))),
                             on_hand_after=_qty(Decimal(str(m["on_hand_after"])))) for m in out])


async def stock_list(db: AsyncSession, caller: Caller, *, partner_id: str | None, product_id: str | None,
                     limit: int, cursor: str | None) -> sch.PartnerStockPage:
    """One row per product the partner has ever held. The cursor is an offset: a
    partner holds a few hundred products at most, with no natural time order."""
    pid = await _partner(db, caller, partner_id)
    try:
        offset = max(int(cursor), 0) if cursor else 0
        if offset > 1_000_000:          # past bigint OFFSET was a 500 (code review F-7)
            raise ValueError(cursor)
    except ValueError as exc:
        raise ValidationFailed(fields={"cursor": "malformed cursor"}) from exc
    params: dict[str, Any] = {"p": pid, "lim": limit + 1, "off": offset}
    extra = ""
    if product_id:
        extra = "AND m.product_id = CAST(:pr AS uuid) "
        params["pr"] = product_id
    rows = (await db.execute(text(
        "SELECT m.product_id, sum(m.qty) AS on_hand, max(m.created_at) AS last_at, p.item_code, p.description, "
        "u.code AS uom, cp.name AS partner_name FROM partner_stock_movement m "
        "JOIN product p ON p.id = m.product_id JOIN uom u ON u.id = p.uom_id "
        "JOIN channel_partner cp ON cp.id = m.partner_id "
        "WHERE m.partner_id = CAST(:p AS uuid) " + extra +
        "GROUP BY m.product_id, p.item_code, p.description, u.code, cp.name "
        "ORDER BY p.description, m.product_id LIMIT :lim OFFSET :off"), params)).all()
    page = rows[:limit]
    return sch.PartnerStockPage(data=[sch.PartnerStockRow(
        partner=sch.PartnerBrief(id=pid, name=r.partner_name),
        product=sch.ProductBrief(id=str(r.product_id), code=None if r.item_code is None else str(r.item_code),
                                 name=str(r.description)),
        on_hand=_qty(Decimal(r.on_hand)), uom=str(r.uom), last_movement_at=r.last_at.isoformat()) for r in page],
        meta=PageMeta(limit=limit, next_cursor=str(offset + limit) if len(rows) > limit else None))


async def movements(db: AsyncSession, caller: Caller, *, partner_id: str | None, product_id: str | None,
                    kind: str | None, limit: int, cursor: str | None) -> sch.PartnerStockMovementPage:
    pid = await _partner(db, caller, partner_id)
    where = ["m.partner_id = CAST(:p AS uuid)"]
    params: dict[str, Any] = {"p": pid, "lim": limit + 1}
    if product_id:
        where.append("m.product_id = CAST(:pr AS uuid)")
        params["pr"] = product_id
    if kind:
        where.append("m.kind = CAST(:k AS partner_stock_kind)")
        params["k"] = kind
    if cursor:
        at, mid = _decode_cursor(cursor)
        where.append("(m.created_at, m.id) < (:cat, CAST(:cid AS uuid))")
        params |= {"cat": at, "cid": mid}
    rows = (await db.execute(text(
        "SELECT m.*, m.kind::text AS kind_text, p.item_code, p.description, cp.name AS partner_name, "
        "u.full_name, d.dispatch_no::text AS dispatch_no, o.order_no::text AS order_no "
        "FROM partner_stock_movement m JOIN product p ON p.id = m.product_id "
        "JOIN channel_partner cp ON cp.id = m.partner_id LEFT JOIN app_user u ON u.id = m.created_by "
        "LEFT JOIN dispatch_line dl ON dl.id = m.dispatch_line_id LEFT JOIN dispatch d ON d.id = dl.dispatch_id "
        "LEFT JOIN sales_order o ON o.id = m.sales_order_id "
        "WHERE " + " AND ".join(where) + " ORDER BY m.created_at DESC, m.id DESC LIMIT :lim"), params)).all()
    page = rows[:limit]
    names = await _names(db, pid, page)
    next_cursor = _encode_cursor(page[-1].created_at, str(page[-1].id)) if len(rows) > limit else None
    return sch.PartnerStockMovementPage(data=[sch.PartnerStockMovement(
        id=str(r.id), partner=sch.PartnerBrief(id=str(r.partner_id), name=r.partner_name),
        product=sch.ProductBrief(id=str(r.product_id), code=None if r.item_code is None else str(r.item_code),
                                 name=str(r.description)),
        qty=_qty(Decimal(r.qty)), uom=r.uom, kind=r.kind_text, reference=r.reference, note=r.note,
        dispatch_no=r.dispatch_no, order=r.order_no,
        created_by=_user(r.created_by, r.full_name or names.get(str(r.created_by))),
        created_at=r.created_at.isoformat()) for r in page], meta=PageMeta(limit=limit, next_cursor=next_cursor))


# ── invoices ────────────────────────────────────────────────────────────────

_INVOICE_SELECT = (
    "SELECT i.*, cp.name AS partner_name, u.full_name, f.id AS file_id, f.filename AS file_name, "
    "f.content_type AS file_type FROM partner_invoice i JOIN channel_partner cp ON cp.id = i.partner_id "
    "LEFT JOIN app_user u ON u.id = i.created_by "
    "LEFT JOIN LATERAL (SELECT d.id, d.filename, d.content_type FROM record_document d "
    "                    WHERE d.record_type = 'partner_invoice' AND d.record_id = i.id AND d.doc_type = 'invoice' "
    "                      AND d.deleted_at IS NULL ORDER BY d.uploaded_at, d.id LIMIT 1) f ON true ")


def _invoice_out(r: Any, names: dict[str, str]) -> sch.PartnerInvoice:
    return sch.PartnerInvoice(
        id=str(r.id), partner=sch.PartnerBrief(id=str(r.partner_id), name=r.partner_name),
        invoice_no=r.invoice_no, invoice_date=r.invoice_date, amount=format(Decimal(r.amount), "f"),
        buyer_name=r.buyer_name, buyer_mobile=r.buyer_mobile, note=r.note, status=r.status,
        void_reason=r.void_reason,
        file=None if r.file_id is None else sch.InvoiceFile(id=str(r.file_id), filename=r.file_name,
                                                             content_type=r.file_type),
        created_by=_user(r.created_by, r.full_name or names.get(str(r.created_by))),
        created_at=r.created_at.isoformat())


async def _invoice(db: AsyncSession, invoice_id: str) -> sch.PartnerInvoice:
    r = (await db.execute(text(_INVOICE_SELECT + "WHERE i.id = CAST(:i AS uuid)"), {"i": invoice_id})).one_or_none()
    if r is None:
        raise NotFoundError("No such invoice.")
    return _invoice_out(r, await _names(db, str(r.partner_id), [r]))


async def add_invoice(db: AsyncSession, caller: Caller, body: sch.InvoiceIn) -> sch.PartnerInvoice:
    if caller.partner_id is None:
        raise ForbiddenError("Only the partner records its own books.")
    mobile = None
    if body.buyer_mobile:
        try:
            mobile = normalise_mobile(body.buyer_mobile)
        except MobileError as exc:
            raise ValidationFailed(fields={"buyer_mobile": str(exc)}) from exc
    invoice_id = await _definer(db, "SELECT partner_invoice_add(:no, :d, :a, :b, :m, :n)",
                                {"no": body.invoice_no, "d": body.invoice_date, "a": body.amount,
                                 "b": body.buyer_name, "m": mobile, "n": body.note})
    return await _invoice(db, str(invoice_id))


async def void_invoice(db: AsyncSession, caller: Caller, invoice_id: str, body: sch.InvoiceVoidIn) -> sch.PartnerInvoice:
    await _definer(db, "SELECT partner_invoice_void(CAST(:i AS uuid), :r)::text", {"i": invoice_id, "r": body.reason})
    return await _invoice(db, invoice_id)


async def invoices(db: AsyncSession, caller: Caller, *, partner_id: str | None, q: str | None,
                   date_from: dt.date | None, date_to: dt.date | None, include_voided: bool, limit: int,
                   cursor: str | None) -> sch.PartnerInvoicePage:
    pid = await _partner(db, caller, partner_id)
    where = ["i.partner_id = CAST(:p AS uuid)"]
    params: dict[str, Any] = {"p": pid, "lim": limit + 1}
    if not include_voided:
        where.append("i.status = 'active'")
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params["q"] = f"%{escaped}%"
        digits = "".join(ch for ch in q if ch.isdigit())
        # the mobile arm only for a number typed as one: "A1" must not match every
        # mobile holding a 1 (code review F-6)
        if len(digits) >= 4 and not any(ch.isalpha() for ch in q):
            where.append("(i.invoice_no ILIKE :q OR i.buyer_name ILIKE :q OR i.buyer_mobile LIKE :qm)")
            params["qm"] = f"%{digits}%"
        else:
            where.append("(i.invoice_no ILIKE :q OR i.buyer_name ILIKE :q)")
    if date_from:
        where.append("i.invoice_date >= :df")
        params["df"] = date_from
    if date_to:
        where.append("i.invoice_date <= :dt")
        params["dt"] = date_to
    if cursor:
        at, iid = _decode_cursor(cursor)
        where.append("(i.invoice_date, i.id) < (:cd, CAST(:cid AS uuid))")
        params |= {"cd": at.date(), "cid": iid}
    rows = (await db.execute(text(
        _INVOICE_SELECT + "WHERE " + " AND ".join(where) + " ORDER BY i.invoice_date DESC, i.id DESC LIMIT :lim"),
        params)).all()
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        last = page[-1]
        next_cursor = _encode_cursor(dt.datetime.combine(last.invoice_date, dt.time()), str(last.id))
    names = await _names(db, pid, page)
    return sch.PartnerInvoicePage(data=[_invoice_out(r, names) for r in page],
                                  meta=PageMeta(limit=limit, next_cursor=next_cursor))
