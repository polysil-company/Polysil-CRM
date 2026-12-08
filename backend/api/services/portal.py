"""The consumer portal (FS-044, migration 052). Every read is a definer keyed on
`portal_customer()`, so nothing here can name another farmer's rows; the service
only refuses the wrong caller and shapes the answer. Services never commit."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.config import get_settings
from api.domain import quotations as quote_domain
from api.errors import (
    ConflictError,
    ForbiddenError,
    RateLimitedError,
    ServiceUnavailableError,
    ValidationFailed,
)
from api.schemas import portal as sch
from api.services import website
from api.services.clock import IST, today_ist


async def _customer(db: AsyncSession, caller: Caller) -> str:
    if caller.user_type != "consumer":
        raise ForbiddenError("The portal is for farmers.", code="not_a_consumer")
    cid = (await db.execute(text("SELECT portal_customer()"))).scalar_one_or_none()
    if cid is None:
        raise ForbiddenError("The portal is switched off.", code="portal_off")
    return str(cid)


async def _json(db: AsyncSession, fn: str) -> Any:
    raw = (await db.execute(text(f"SELECT {fn}()"))).scalar_one()
    # parse_float: totals stay Decimal (rule 4, code review F-4)
    return json.loads(raw if isinstance(raw, str) else json.dumps(raw), parse_float=Decimal)


def _money(v: Any) -> str | None:
    return None if v is None else str(Decimal(str(v)).quantize(Decimal("0.01"), ROUND_HALF_UP))


async def me(db: AsyncSession, caller: Caller) -> sch.PortalMe:
    await _customer(db, caller)
    return sch.PortalMe(**await _json(db, "portal_me"))


async def set_consent(db: AsyncSession, caller: Caller, body: sch.PortalConsent) -> sch.PortalMe:
    await _customer(db, caller)
    try:
        await db.execute(text("SELECT portal_set_consent(:g)"), {"g": body.consent_given})
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "42501":
            raise ForbiddenError("The portal is switched off.", code="portal_off") from exc
        raise
    return await me(db, caller)


async def enquiries(db: AsyncSession, caller: Caller) -> list[sch.PortalEnquiry]:
    await _customer(db, caller)
    return [sch.PortalEnquiry(**x) for x in await _json(db, "portal_enquiries")]


async def quotations(db: AsyncSession, caller: Caller) -> list[sch.PortalQuotation]:
    await _customer(db, caller)
    base = get_settings().public_web_url
    out = []
    for x in await _json(db, "portal_quotations"):
        token = x.pop("share_token", None)
        out.append(sch.PortalQuotation(**{**x, "total": _money(x.get("total"))},
                                       link=quote_domain.share_url(base, token) if token else None))
    return out


async def orders(db: AsyncSession, caller: Caller) -> list[sch.PortalOrder]:
    await _customer(db, caller)
    return [sch.PortalOrder(**{**x, "total": _money(x.get("total"))})
            for x in await _json(db, "portal_orders")]


async def complaints(db: AsyncSession, caller: Caller) -> list[sch.PortalComplaint]:
    await _customer(db, caller)
    return [sch.PortalComplaint(**x) for x in await _json(db, "portal_complaints")]


async def ratings(db: AsyncSession, caller: Caller) -> list[sch.PortalRating]:
    """The customer ratings on his own orders and complaints (FS-060)."""
    await _customer(db, caller)
    raw: Any = (await db.execute(text("SELECT portal_ratings(NULL)"))).scalar_one()
    rows = json.loads(raw) if isinstance(raw, str) else raw
    return [sch.PortalRating(**x) for x in rows]


async def rate(db: AsyncSession, caller: Caller, body: sch.PortalRatingCreate) -> sch.PortalRating:
    """Record his rating. Refusals are the staff route's, by the same codes (FS-060 §4)."""
    from api.services.ratings import _refusal
    await _customer(db, caller)
    try:
        async with db.begin_nested():
            raw: Any = (await db.execute(text(
                "SELECT portal_rate(:t, :o, :c, :s, :m)"),
                {"t": body.target, "o": body.order_no, "c": body.complaint_no,
                 "s": body.score, "m": body.comment})).scalar_one()
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "42501":
            raise ForbiddenError("The portal is switched off.", code="portal_off") from exc
        raise _refusal(exc) from exc
    row = json.loads(raw) if isinstance(raw, str) else raw
    return sch.PortalRating(**row)


# ── FS-096: the website's forms ──────────────────────────────────────────────

_WEBSITE_DEFAULTS = {"inquiry_type": "commercial", "mis_system": "other"}   # GAP-617


def _refused(exc: DBAPIError) -> Exception:
    """The definers' refusals, by SQLSTATE, as the contract names them."""
    state = getattr(exc.orig, "sqlstate", None)
    if state == "42501":
        return ForbiddenError("The portal is switched off.", code="portal_off")
    if state == "PRFDN":
        return ConflictError("The profile is already complete.", code="profile_complete")
    if state == "PRFRQ":
        return ConflictError("Tell us about you first.", code="profile_required")
    if state == "PRONY":
        return ValidationFailed("That order is not yours.", code="order_not_yours",
                                fields={"order_no": "not one of your orders"})
    if state == "PRNTR":
        return ValidationFailed("We do not know your area yet.", code="no_territory",
                                fields={"order_no": "name an order, or call us"})
    if state == "CMPNC":
        return ServiceUnavailableError("Nobody can take complaints for your area yet. "
                                       "Please call us.", code="no_checker")
    if state == "PRTMN":
        return RateLimitedError("That is enough for today. Try again tomorrow.", code="too_many")
    return exc


async def lookups(db: AsyncSession, caller: Caller) -> sch.PortalLookups:
    await _customer(db, caller)
    return sch.PortalLookups(**await _json(db, "portal_lookups"))


async def _territory_level(db: AsyncSession, caller: Caller, territory_id: str) -> None:
    from api.deps import as_intake

    # a farmer reads no territory (the consumer floor); the intake principal does
    async with as_intake(db, caller.user_id):
        level = (await db.execute(text(
            "SELECT level::text FROM territory WHERE id = CAST(:t AS uuid) AND deleted_at IS NULL"),
            {"t": territory_id})).scalar_one_or_none()
    if level not in ("district", "taluka"):
        raise ValidationFailed(fields={"territory_id": "choose a district or taluka"})


async def _website_lead(db: AsyncSession, caller: Caller, *, name: str, mobile: str,
                        territory_id: str, village: str | None, note: str | None,
                        crops: list[str], land: Any, inquiry_type: str | None,
                        mis_system: str | None) -> tuple[str, str, str]:
    """The lead, made as the public form makes one (FS-003a), as the intake
    principal; then linked to the farmer (B-6). The Lead the service returns was read
    with the intake principal's scope and is never sent on (plan review R-1)."""
    from api.deps import as_intake
    from api.schemas.leads import LeadCreate
    from api.services import leads as lead_service

    settings = get_settings()
    intake = Caller(settings.intake_user_id, None, None, scopes={"leads": "global"})
    body = LeadCreate(
        farmer_name=name, mobile=mobile, territory_id=territory_id, village=village,
        inquiry_type=inquiry_type or _WEBSITE_DEFAULTS["inquiry_type"],  # type: ignore[arg-type]
        mis_system=mis_system or _WEBSITE_DEFAULTS["mis_system"], note=note, source="website",
        email=None, estimated_value=None, campaign_id=None, crops=crops, land_hectares=land)
    async with as_intake(db, caller.user_id):
        lead = await lead_service.create_lead(db, intake, body, intake=True)
    linked: Any = (await db.execute(text("SELECT portal_lead_link(CAST(:l AS uuid))"),
                               {"l": lead.id})).scalar_one()
    if not linked:
        raise RuntimeError("the website lead was not linked to its farmer")
    return lead.id, lead.inquiry_no, lead.stage


async def complete_profile(db: AsyncSession, caller: Caller,
                           body: sch.PortalProfile) -> sch.PortalMe:
    """FS-096 rule 7: the profile, then the lead, in one transaction."""
    await _customer(db, caller)
    await _territory_level(db, caller, body.territory_id)
    mobile = str((await _json(db, "portal_me"))["mobile"])
    try:
        async with db.begin_nested():
            await db.execute(text("SELECT portal_profile_complete(:n, CAST(:t AS uuid), :v)"),
                             {"n": body.name, "t": body.territory_id, "v": body.village})
    except DBAPIError as exc:
        raise _refused(exc) from exc
    await _website_lead(db, caller, name=body.name, mobile=mobile, territory_id=body.territory_id,
                        village=body.village, note=body.note, crops=body.crops, land=None,
                        inquiry_type=body.inquiry_type, mis_system=body.mis_system)
    return await me(db, caller)


async def raise_complaint(db: AsyncSession, caller: Caller,
                          body: sch.PortalComplaintCreate) -> sch.PortalComplaintRaised:
    await _customer(db, caller)
    try:
        async with db.begin_nested():
            raw: Any = (await db.execute(text("SELECT portal_complaint_raise(:o, :d)"),
                                         {"o": body.order_no, "d": body.description})).scalar_one()
    except DBAPIError as exc:
        raise _refused(exc) from exc
    row = json.loads(raw) if isinstance(raw, str) else raw
    return sch.PortalComplaintRaised(**row)


_LEAD_NOTE_MAX = 2000  # LeadCreate.note


async def new_enquiry(db: AsyncSession, caller: Caller,
                      body: sch.PortalEnquiryCreate) -> tuple[int, sch.PortalEnquiryMade]:
    """A new request (BE-051). At most `portal_enquiries_per_day` leads a day from
    the website, the profile's included; past it, the latest is answered."""
    from api.deps import as_intake

    customer = await _customer(db, caller)
    me_row = await _json(db, "portal_me")
    if not me_row.get("profile_complete", True):
        raise ConflictError("Tell us about you first.", code="profile_required")
    if not me_row.get("territory_id"):
        raise ValidationFailed("We do not know your area yet.", code="no_territory",
                               fields={"territory_id": "complete your profile"})
    # one farmer's requests one at a time, or two with different keys both pass the
    # count (code review F-5). Advisory lock namespace 12: website requests
    await db.execute(text("SELECT pg_advisory_xact_lock(12, hashtext(:c))"), {"c": customer})
    mobile = str(me_row["mobile"])
    day_start = datetime.combine(today_ist(), datetime.min.time(), tzinfo=IST)
    settings = get_settings()
    # the intake principal reads leads (global) and products; the farmer reads neither
    async with as_intake(db, caller.user_id):
        today = (await db.execute(text(
            # the farmer's own website leads only: a public-form lead on the same
            # number is not in GET /portal/enquiries, so it is never the answer (F-7)
            "SELECT inquiry_no::text AS inquiry_no, stage::text AS stage, created_at FROM lead "
            "WHERE mobile = :m AND customer_id = CAST(:c AS uuid) "
            "AND created_by = CAST(:i AS uuid) "
            "AND created_at >= :d AND deleted_at IS NULL ORDER BY created_at DESC"),
            {"m": mobile, "c": customer, "i": settings.intake_user_id, "d": day_start})).all()
        cap = int((await db.execute(text(
            "SELECT (app_setting_json('portal_enquiries_per_day') #>> '{}')::numeric::int"))
        ).scalar_one())
    # GAP-619: at the day's cap (the profile's lead included) the latest is answered
    earlier = today[0] if len(today) >= cap else None
    if earlier is not None:
        return 200, sch.PortalEnquiryMade(inquiry_no=earlier.inquiry_no, status=earlier.stage,
                                          created_at=earlier.created_at.isoformat(), created=False)
    # FS-097: the website's own products; a hidden or deleted one drops out (GAP-624)
    names = await website.product_titles(db, list(dict.fromkeys(body.product_ids)))
    # the lead's note holds 2000; the farmer's own words come first, the product
    # line is cut to fit (code review F-6)
    room = _LEAD_NOTE_MAX - (len(body.note) + 1 if body.note else 0)
    products = ("Products: " + ", ".join(names))[:room] if names else None
    note = "\n".join(x for x in (products, body.note) if x) or None
    _, inquiry_no, stage = await _website_lead(
        db, caller, name=str(me_row["name"]), mobile=mobile,
        territory_id=str(me_row["territory_id"]), village=me_row.get("village"), note=note,
        crops=[], land=body.land_hectares, inquiry_type=body.inquiry_type,
        mis_system=body.mis_system)
    created: Any = (await db.execute(text("SELECT now()"))).scalar_one()
    return 201, sch.PortalEnquiryMade(inquiry_no=inquiry_no, status=stage,
                                      created_at=created.isoformat(), created=True)


async def feedback(db: AsyncSession, caller: Caller,
                   body: sch.PortalFeedbackCreate) -> sch.PortalFeedbackGiven:
    await _customer(db, caller)
    try:
        async with db.begin_nested():
            raw: Any = (await db.execute(text("SELECT portal_feedback(:s, :m)"),
                                         {"s": body.score, "m": body.message})).scalar_one()
    except DBAPIError as exc:
        raise _refused(exc) from exc
    row = json.loads(raw) if isinstance(raw, str) else raw
    return sch.PortalFeedbackGiven(id=str(row["id"]), created_at=str(row["created_at"]))
