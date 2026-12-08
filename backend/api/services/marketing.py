# ruff: noqa: E501  (embedded SQL)

"""Marketing material (FS-034): the catalogue and orders. Order writes are definers in
migration 038; the catalogue is written here under `marketing_material.edit`. Services
never commit."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import timedelta
from decimal import Decimal
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.config import get_settings
from api.domain import complaints as files
from api.domain import pictures
from api.domain import website as picture_rules
from api.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailed,
)
from api.schemas import marketing as sch
from api.schemas.leads import PageMeta
from api.services.clock import today_ist
from api.services.leads import _covering_org_unit, _decode_cursor, _encode_cursor
from api.services.orders import _pg_text, _sqlstate
from api.storage import Storage, get_storage

log = structlog.get_logger()

_LIMIT = 100
_ACTIONS = ("approve", "reject", "cancel", "dispatch")


def _db_error(exc: DBAPIError) -> Exception:
    code = _sqlstate(exc) or ""
    msg = _pg_text(exc).split("\n", 1)[0]
    if code == "MKTNF":
        return NotFoundError("No such order.")
    if code == "MKTSC":
        return ConflictError(msg, code="status_changed")
    if code == "MKTIN":
        return ValidationFailed(msg, code="material_inactive")
    if code == "MKTVL":
        return ValidationFailed(msg)
    if code == "APRRM":
        return ValidationFailed("A remark is required.", code="remark_required")
    if code == "42501":
        reason = msg if msg in ("own_order", "not_your_approval") else None
        return ForbiddenError("Not permitted on this order.", code=reason) if reason else ForbiddenError()
    return exc


def _m(v: Any) -> str:
    return format(Decimal(v).quantize(Decimal("0.01")), "f")


def _pct(v: Any) -> str:
    """Two places, or three when the stored share needs them (33.333): the display must
    not hide what the lines compute with (code review F-7)."""
    d = Decimal(v)
    two = d.quantize(Decimal("0.01"))
    return format(two if two == d else d.quantize(Decimal("0.001")), "f")


# ── the catalogue ────────────────────────────────────────────────────────────

_MAT_SELECT = """
SELECT m.*, m.code::text AS code_text, p.price, p.company_share_pct, coalesce(p.is_provisional, false) AS prov
  FROM marketing_material m
  LEFT JOIN marketing_material_price p ON p.material_id = m.id
       AND daterange(p.effective_from, p.effective_to, '[)') @> CAST(:today AS date)"""


PICTURE_TTL = timedelta(hours=1)
# FS-100 rule 9: a 40 MP PNG decodes to a few hundred MB, so one at a time per process
_THUMB_GATE = asyncio.Semaphore(1)


class _Links:
    """FS-100 rule 6: one storage client per read, links signed only for items with
    a picture. A store that cannot sign gives nulls for the item, never an error,
    and one warning per read (EC-1)."""

    def __init__(self) -> None:
        self._storage: Storage | None = None
        self._ready = False
        self._warned = False

    def _warn(self, reason: str) -> None:
        if not self._warned:
            self._warned = True
            log.warning("marketing.picture_links_unavailable", reason=reason)

    def __call__(self, r: Any) -> tuple[str | None, str | None, str | None]:
        if r.image_key is None:
            return None, None, None
        if not self._ready:
            self._ready = True
            try:
                s = get_storage(get_settings())
                self._storage = None if s.name == "unconfigured" else s
            except Exception as exc:  # a missing client library or a bad setting
                self._warn(type(exc).__name__)
        if self._storage is None:
            self._warn("storage not configured")
            return None, None, None
        ext = r.image_key.rsplit(".", 1)[-1]
        try:
            # EC-9: the code is ASCII by its CHECK; a name may not be
            full, a = self._storage.presign_get(r.image_key, filename=f"{r.code_text}.{ext}", ttl=PICTURE_TTL)
            thumb, b = self._storage.presign_get(r.image_thumb_key, filename=f"{r.code_text}-400.webp",
                                                 ttl=PICTURE_TTL)
        except Exception as exc:  # botocore raises its own types
            self._warn(type(exc).__name__)
            return None, None, None
        return full, thumb, min(a, b).isoformat()


def _mat(r: Any, links: _Links) -> sch.Material:
    full, thumb, expires = links(r)
    return sch.Material(id=str(r.id), code=r.code_text, name=r.name, description=r.description, unit=r.unit,
                        price=_m(r.price) if r.price is not None else None,
                        company_share_pct=_pct(r.company_share_pct) if r.company_share_pct is not None else None,
                        is_active=r.is_active, is_provisional=bool(r.prov),
                        image_url=full, image_thumb_url=thumb, image_expires_at=expires,
                        image_updated_at=(r.image_updated_at.isoformat()
                                          if full is not None and r.image_updated_at else None))


async def list_materials(db: AsyncSession, active: bool | None) -> list[sch.Material]:
    where = "" if active is None else " WHERE m.is_active = :a"
    rows = (await db.execute(text(_MAT_SELECT + where + " ORDER BY m.name"),
                             {"today": today_ist(), "a": active})).all()
    links = _Links()
    return [_mat(r, links) for r in rows]


async def get_material(db: AsyncSession, material_id: str) -> sch.Material:
    r = (await db.execute(text(_MAT_SELECT + " WHERE m.id = CAST(:i AS uuid)"),
                          {"today": today_ist(), "i": material_id})).one_or_none()
    if r is None:
        raise NotFoundError("No such item.")
    return _mat(r, _Links())


# ── the picture (FS-100) ─────────────────────────────────────────────────────

def _not_a_picture(why: str) -> ValidationFailed:
    return ValidationFailed(why, code="attachment_type", fields={"file": why})


async def _writable(db: AsyncSession, caller: Caller, material_id: str) -> str | None:
    """The item's current picture hash, or 404. A partner user never changes the
    catalogue (the UPDATE policy refuses them too; plan review 2)."""
    if caller.partner_id is not None:
        raise NotFoundError("No such item.")
    row = (await db.execute(text("SELECT image_sha256 FROM marketing_material WHERE id = CAST(:i AS uuid)"),
                            {"i": material_id})).one_or_none()
    if row is None:
        raise NotFoundError("No such item.")
    return row.image_sha256  # type: ignore[no-any-return]


async def set_image(db: AsyncSession, caller: Caller, material_id: str, data: bytes,
                    storage: Storage) -> sch.Material:
    """FS-100 rule 3: visible, then checked and thumbnailed, then stored, then one
    UPDATE. Nothing reaches the row unless every step worked."""
    current = await _writable(db, caller, material_id)
    sniffed = files.sniff(data[:16])
    if sniffed is None or sniffed.content_type not in picture_rules.IMAGE_TYPES:
        raise _not_a_picture("JPEG, PNG or WebP.")
    pic = picture_rules.picture(data)
    if pic is None or pic.content_type != sniffed.content_type:
        raise _not_a_picture("A picture we cannot read, or over 40 megapixels.")
    sha = hashlib.sha256(data).hexdigest()
    if sha == current:  # the same file again: nothing to store or change
        return await get_material(db, material_id)
    async with _THUMB_GATE:
        try:
            thumb = await asyncio.to_thread(pictures.thumbnail, data)
        except ValueError as exc:  # EC-4: the header read, the body did not
            raise _not_a_picture("A picture we cannot read; it may be cut off.") from exc
    key = f"marketing/{sha[:2]}/{sha}.{sniffed.extension}"
    thumb_key = f"marketing/{sha[:2]}/{sha}-400.{pictures.THUMB_EXTENSION}"
    try:
        await asyncio.gather(asyncio.to_thread(storage.put, key, data, sniffed.content_type),
                             asyncio.to_thread(storage.put, thumb_key, thumb, pictures.THUMB_TYPE))
    except Exception as exc:  # the unconfigured adapter's RuntimeError and every network error
        log.warning("marketing.storage_unavailable", error=type(exc).__name__)
        raise ServiceUnavailableError("Pictures cannot be stored right now; try again later.",
                                      code="storage_unavailable") from exc
    done = (await db.execute(text(
        "UPDATE marketing_material SET image_key = :k, image_thumb_key = :t, image_content_type = :ct, "
        "image_sha256 = :s, image_updated_at = now(), updated_by = CAST(:me AS uuid) "
        "WHERE id = CAST(:i AS uuid) RETURNING id"),
        {"k": key, "t": thumb_key, "ct": sniffed.content_type, "s": sha, "me": caller.user_id,
         "i": material_id})).scalar_one_or_none()
    if done is None:
        raise NotFoundError("No such item.")
    return await get_material(db, material_id)


async def clear_image(db: AsyncSession, caller: Caller, material_id: str) -> None:
    """FS-100 rule 5: the columns only; the objects stay (GAP-638)."""
    await _writable(db, caller, material_id)
    done = (await db.execute(text(
        "UPDATE marketing_material SET image_key = NULL, image_thumb_key = NULL, image_content_type = NULL, "
        "image_sha256 = NULL, image_updated_at = NULL, updated_by = CAST(:me AS uuid) "
        "WHERE id = CAST(:i AS uuid) RETURNING id"),
        {"me": caller.user_id, "i": material_id})).scalar_one_or_none()
    if done is None:
        raise NotFoundError("No such item.")


async def create_material(db: AsyncSession, caller: Caller, body: sch.MaterialCreate) -> sch.Material:
    try:
        async with db.begin_nested():
            mid: Any = (await db.execute(text(
                "INSERT INTO marketing_material (code, name, description, unit, created_by, updated_by) "
                "VALUES (:c, :n, :d, :u, CAST(:me AS uuid), CAST(:me AS uuid)) RETURNING id"),
                {"c": body.code, "n": body.name.strip(), "d": body.description, "u": body.unit.strip(),
                 "me": caller.user_id})).scalar_one()
    except IntegrityError as exc:
        raise ConflictError("An item with this code exists.", code="code_taken",
                            fields={"code": "Already used."}) from exc
    await db.execute(text(
        "INSERT INTO marketing_material_price (material_id, price, company_share_pct, effective_from, created_by) "
        "VALUES (CAST(:m AS uuid), :p, :c, :d, CAST(:me AS uuid))"),
        {"m": str(mid), "p": body.price, "c": body.company_share_pct, "d": today_ist(), "me": caller.user_id})
    return await get_material(db, str(mid))


async def patch_material(db: AsyncSession, caller: Caller, material_id: str,
                         body: sch.MaterialPatch) -> sch.Material:
    current = await get_material(db, material_id)
    sent = body.model_dump(exclude_unset=True)
    item = {k: v for k, v in sent.items() if k in ("name", "description", "unit", "is_active")}
    if item:
        sets = ", ".join(f"{k} = :{k}" for k in item)
        await db.execute(text(f"UPDATE marketing_material SET {sets}, updated_by = CAST(:me AS uuid) "
                              "WHERE id = CAST(:i AS uuid)"), {**item, "me": caller.user_id, "i": material_id})
    if "price" in sent or "company_share_pct" in sent:
        price = sent.get("price") if sent.get("price") is not None else Decimal(current.price or "0")
        pct = (sent.get("company_share_pct") if sent.get("company_share_pct") is not None
               else Decimal(current.company_share_pct or "50"))
        today = today_ist()
        # rule 10: the row in force ends today and a new one starts. A row that started today
        # and no order has used is replaced instead, so a typo on the day an item is added can
        # be corrected (code review F-1); once an order uses it, the next change waits a day.
        await db.execute(text(
            "DELETE FROM marketing_material_price WHERE material_id = CAST(:m AS uuid) AND effective_from = :d"),
            {"m": material_id, "d": today})
        try:
            async with db.begin_nested():
                await db.execute(text(
                    "UPDATE marketing_material_price SET effective_to = :d WHERE material_id = CAST(:m AS uuid) "
                    "AND effective_from < :d AND (effective_to IS NULL OR effective_to > :d)"),
                    {"m": material_id, "d": today})
                await db.execute(text(
                    "INSERT INTO marketing_material_price (material_id, price, company_share_pct, effective_from, created_by) "
                    "VALUES (CAST(:m AS uuid), :p, :c, :d, CAST(:me AS uuid))"),
                    {"m": material_id, "p": price, "c": pct, "d": today, "me": caller.user_id})
        except DBAPIError as exc:
            raise ConflictError("An order already uses today's price; change it again tomorrow.",
                                code="price_changed_today") from exc
    return await get_material(db, material_id)


# ── orders ───────────────────────────────────────────────────────────────────

_SELECT = """
SELECT o.*, o.order_no::text AS no_text, p.name AS partner_name, ru.full_name AS requester_name,
       ou.name AS office_name, du.full_name AS decider_name, xu.full_name AS dispatcher_name
  FROM marketing_order o
  LEFT JOIN channel_partner p ON p.id = o.partner_id
  LEFT JOIN app_user ru ON ru.id = o.requested_by
  LEFT JOIN org_unit ou ON ou.id = o.owner_org_unit_id
  LEFT JOIN app_user du ON du.id = o.decided_by
  LEFT JOIN app_user xu ON xu.id = o.dispatched_by"""


def _totals(r: Any) -> sch.MarketingTotals:
    return sch.MarketingTotals(value=_m(r.value), company_share=_m(r.company_share), dealer_share=_m(r.dealer_share))


def _summary(r: Any) -> sch.MarketingOrderSummary:
    return sch.MarketingOrderSummary(
        id=str(r.id), order_no=r.no_text, status=r.status,
        partner=sch.MarketingRef(id=str(r.partner_id), name=r.partner_name) if r.partner_id else None,
        requested_by=sch.MarketingRef(id=str(r.requested_by), name=r.requester_name),
        office=sch.MarketingRef(id=str(r.owner_org_unit_id), name=r.office_name), totals=_totals(r),
        is_provisional=r.is_provisional, created_at=r.created_at.isoformat())


async def get_order(db: AsyncSession, caller: Caller, order_id: str) -> sch.MarketingOrder:
    r = (await db.execute(text(_SELECT + " WHERE o.id = CAST(:i AS uuid)"), {"i": order_id})).one_or_none()
    if r is None:
        raise NotFoundError("No such order.")
    lines = (await db.execute(text(
        "SELECT * FROM marketing_order_line WHERE order_id = CAST(:i AS uuid) ORDER BY line_no"), {"i": order_id})).all()
    can = {a: (await db.execute(text("SELECT marketing_order_refusal(CAST(:i AS uuid), :a)"),
                                {"i": order_id, "a": a})).scalar_one() is None for a in _ACTIONS}
    portal = caller.partner_id is not None
    decision = None
    if r.decided_at is not None and r.status in ("approved", "rejected", "dispatched", "cancelled"):
        decision = sch.DecisionOut(
            status="rejected" if r.status == "rejected" else "approved",
            by=None if portal else sch.MarketingRef(id=str(r.decided_by), name=r.decider_name),
            at=r.decided_at.isoformat(), remark=r.decision_remark)
    dispatch = (sch.DispatchOut(dispatched_on=r.dispatched_on.isoformat(), reference=r.dispatch_reference,
                                by=None if portal else sch.MarketingRef(id=str(r.dispatched_by), name=r.dispatcher_name))
                if r.dispatched_on else None)
    s = _summary(r)
    return sch.MarketingOrder(
        **s.model_dump(exclude={"partner", "requested_by", "office", "totals"}),
        partner=s.partner, requested_by=s.requested_by, office=s.office, totals=s.totals,
        lines=[sch.MarketingLine(id=str(x.id), material=sch.MaterialRef(id=str(x.material_id), code=x.code, name=x.name),
                        unit=x.unit, qty=x.qty, price=_m(x.price), value=_m(x.value),
                        company_share_pct=_pct(x.company_share_pct), company_share=_m(x.company_share),
                        dealer_share=_m(x.dealer_share)) for x in lines],
        remark=r.remark, decision=decision, dispatch=dispatch, cancel_remark=r.cancel_remark,
        can=sch.MarketingCan(**can))


async def create_order(db: AsyncSession, caller: Caller, body: sch.MarketingOrderCreate) -> sch.MarketingOrder:
    partner_id = caller.partner_id or body.partner_id
    territory = None
    if partner_id:
        territory = (await db.execute(text("SELECT territory_id FROM channel_partner WHERE id = CAST(:p AS uuid)"),
                                      {"p": partner_id})).scalar_one_or_none()
        if territory is None:
            raise ValidationFailed(fields={"partner_id": "No such partner in your scope."})
    # rule 6: a dealer's own order goes to the office over its territory (the lead routing rule);
    # a staff order to the requester's own office, whoever it is for (code review F-5)
    if caller.partner_id:
        office = await _covering_org_unit(db, str(territory))
    elif caller.org_unit_id:
        office = caller.org_unit_id
    elif territory is not None:
        office = await _covering_org_unit(db, str(territory))
    else:
        raise ValidationFailed(fields={"partner_id": "Required for a user with no office."})
    seen: set[str] = set()
    for i, line in enumerate(body.lines):
        if line.material_id in seen:
            raise ValidationFailed(fields={f"lines[{i}].material_id": "Listed twice."})
        seen.add(line.material_id)
    try:
        async with db.begin_nested():
            oid: Any = (await db.execute(text(
                "SELECT marketing_order_create(CAST(:p AS uuid), CAST(:o AS uuid), CAST(:l AS jsonb), :r)"),
                {"p": partner_id, "o": office, "l": json.dumps([x.model_dump() for x in body.lines]),
                 "r": body.remark})).scalar_one()
    except DBAPIError as exc:
        raise _db_error(exc) from exc
    return await get_order(db, caller, str(oid))


async def act(db: AsyncSession, caller: Caller, order_id: str, action: str, remark: str | None = None,
              dispatched_on: Any = None, reference: str | None = None) -> sch.MarketingOrder:
    try:
        async with db.begin_nested():
            await db.execute(text("SELECT marketing_order_act(CAST(:i AS uuid), :a, :r, :d, :ref)"),
                             {"i": order_id, "a": action, "r": remark, "d": dispatched_on, "ref": reference})
    except DBAPIError as exc:
        raise _db_error(exc) from exc
    return await get_order(db, caller, order_id)


async def list_orders(db: AsyncSession, caller: Caller, *, status: str | None = None,
                      partner_id: str | None = None, awaiting: str | None = None, mine: bool = False,
                      cursor: str | None = None, limit: int = 50) -> sch.MarketingOrderPage:
    limit = max(1, min(limit, _LIMIT))
    where = ["true"]
    params: dict[str, Any] = {"lim": limit + 1}
    if status:
        where.append("o.status = ANY(CAST(:st AS text[]))")
        params["st"] = [s.strip() for s in status.split(",") if s.strip()]
    if partner_id:
        where.append("o.partner_id = CAST(:p AS uuid)")
        params["p"] = partner_id
    if mine:
        where.append("o.requested_by = CAST(:me AS uuid)")
        params["me"] = caller.user_id
    if awaiting == "me":
        where.append("o.status = 'submitted' AND marketing_order_refusal(o.id, 'approve') IS NULL")
    if cursor:
        at, oid = _decode_cursor(cursor)
        where.append("(o.created_at, o.id) < (:at, CAST(:oid AS uuid))")
        params.update(at=at, oid=oid)
    rows = (await db.execute(text(_SELECT + " WHERE " + " AND ".join(where)
                                  + " ORDER BY o.created_at DESC, o.id DESC LIMIT :lim"), params)).all()
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = _encode_cursor(rows[-1].created_at, str(rows[-1].id))
    return sch.MarketingOrderPage(data=[_summary(r) for r in rows],
                                  meta=PageMeta(limit=limit, next_cursor=next_cursor))
