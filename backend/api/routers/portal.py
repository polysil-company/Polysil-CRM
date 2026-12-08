"""/portal: a farmer's own record (FS-044). Sign in with the existing OTP routes.
Staff and dealers get `403 not_a_consumer`; while the portal is off, `403 portal_off`."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from api.deps import CallerDep, Claims, DbSession, IdemKey
from api.idempotency import payload_digest, run_idempotent
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.portal import (
    PortalComplaint,
    PortalComplaintCreate,
    PortalComplaintRaised,
    PortalConsent,
    PortalEnquiry,
    PortalEnquiryCreate,
    PortalEnquiryMade,
    PortalFeedbackCreate,
    PortalFeedbackGiven,
    PortalLookups,
    PortalMe,
    PortalOrder,
    PortalProfile,
    PortalQuotation,
    PortalRating,
    PortalRatingCreate,
)
from api.schemas.website import MemberSite
from api.services import portal as service
from api.services import website

router = APIRouter(prefix="/portal", tags=["portal"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse,
          "description": "Not signed in, or the portal was switched off: sign in again."},
    403: {"model": ErrorResponse,
          "description": "`not_a_consumer`: staff and dealers use the main app. `portal_off`: "
                         "the portal is switched off."},
}


@router.get("/site", response_model=Envelope[MemberSite], responses=_ERRORS)
async def site(db: DbSession, caller: CallerDep) -> Envelope[MemberSite]:
    """The signed-in website (FS-097): the welcome line, the contact details and
    every visible item by kind then position. For anyone signed in, staff and
    dealers too; a farmer only while the portal is on (`403 portal_off`)."""
    return Envelope(data=await website.member_site(db))


@router.get("/me", response_model=Envelope[PortalMe], responses=_ERRORS)
async def me(db: DbSession, caller: CallerDep) -> Envelope[PortalMe]:
    """The farmer's own details and consent."""
    return Envelope(data=await service.me(db, caller))


@router.patch("/me", response_model=Envelope[PortalMe],
              responses={**_ERRORS, 400: {"model": ErrorResponse,
                                          "description": "No Idempotency-Key."}})
async def set_consent(body: PortalConsent, db: DbSession, caller: CallerDep, claims: Claims,
                      idem: IdemKey) -> Response:
    """Give consent (`true`) or withdraw it (`false`). Giving it again keeps the
    first date."""
    async def work() -> tuple[int, dict[str, Any]]:
        out = await service.set_consent(db, caller, body)
        return 200, {"data": out.model_dump(mode="json")}
    outcome = await run_idempotent(
        db, key=idem, user_id=claims.sub, route="PATCH /api/v1/portal/me",
        payload_hash=payload_digest(body.model_dump(mode="json")), work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@router.get("/enquiries", response_model=Envelope[list[PortalEnquiry]], responses=_ERRORS)
async def enquiries(db: DbSession, caller: CallerDep) -> Envelope[list[PortalEnquiry]]:
    """The farmer's enquiries, once qualified, newest first."""
    return Envelope(data=await service.enquiries(db, caller))


@router.get("/quotations", response_model=Envelope[list[PortalQuotation]], responses=_ERRORS)
async def quotations(db: DbSession, caller: CallerDep) -> Envelope[list[PortalQuotation]]:
    """Quotations sent to the farmer, the current version of each."""
    return Envelope(data=await service.quotations(db, caller))


@router.get("/orders", response_model=Envelope[list[PortalOrder]], responses=_ERRORS)
async def orders(db: DbSession, caller: CallerDep) -> Envelope[list[PortalOrder]]:
    """The farmer's orders with their dispatches."""
    return Envelope(data=await service.orders(db, caller))


@router.get("/complaints", response_model=Envelope[list[PortalComplaint]], responses=_ERRORS)
async def complaints(db: DbSession, caller: CallerDep) -> Envelope[list[PortalComplaint]]:
    """Complaints on the farmer's enquiries or orders."""
    return Envelope(data=await service.complaints(db, caller))


@router.get("/ratings", response_model=Envelope[list[PortalRating]], responses=_ERRORS)
async def ratings(db: DbSession, caller: CallerDep) -> Envelope[list[PortalRating]]:
    """His ratings on his own orders and complaints, newest first: the ones he gave
    here and the ones an officer recorded for him. Show "Rated" and the stars beside
    the order or complaint with that number and target; offer "Rate" on the others
    once an order has a dispatch or a complaint is closed. A complaint listed as
    closed may have been cancelled or rejected: rating it answers `422 not_rateable`,
    and the button should go away."""
    return Envelope(data=await service.ratings(db, caller))


_RATE_ERRORS: dict[int | str, dict[str, Any]] = {
    **_ERRORS,
    400: {"model": ErrorResponse, "description": "No Idempotency-Key."},
    404: {"model": ErrorResponse, "description": "No such order or complaint among his own."},
    409: {"model": ErrorResponse,
          "description": "`rating_exists`: rated already, by him or by an officer for him."},
    422: {"model": ErrorResponse,
          "description": "`not_rateable`: nothing has shipped, or the complaint is not "
                         "closed. Otherwise a field."},
}


@router.post("/ratings", status_code=201, response_model=Envelope[PortalRating],
             responses=_RATE_ERRORS)
async def rate(body: PortalRatingCreate, db: DbSession, caller: CallerDep, claims: Claims,
               idem: IdemKey) -> Response:
    """Rate an installation (an order with a dispatch) or a service visit (a closed
    complaint), 1 to 5 stars with an optional comment. Once only; it cannot be
    changed. Send the number from the orders or complaints list."""
    async def work() -> tuple[int, dict[str, Any]]:
        out = await service.rate(db, caller, body)
        return 201, {"data": out.model_dump(mode="json")}
    outcome = await run_idempotent(
        db, key=idem, user_id=claims.sub, route="POST /api/v1/portal/ratings",
        payload_hash=payload_digest(body.model_dump(mode="json")), work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


# ── FS-096: the website's forms (BE-050, BE-051) ─────────────────────────────

_FORM_ERRORS: dict[int | str, dict[str, Any]] = {
    **_ERRORS,
    400: {"model": ErrorResponse, "description": "No Idempotency-Key."},
    409: {"model": ErrorResponse,
          "description": "`profile_required`: send POST /portal/profile first. "
                         "`profile_complete`: the profile was given already."},
    422: {"model": ErrorResponse, "description": "A field; `order_not_yours`; `no_territory`."},
    429: {"model": ErrorResponse, "description": "`too_many`: the day's limit for this form."},
    503: {"model": ErrorResponse,
          "description": "`no_checker`: nobody takes complaints for the farmer's area yet."},
}


async def _run(db: Any, claims: Any, idem: Any, route: str, body: Any, status: int,
               work_fn: Any) -> Response:
    async def work() -> tuple[int, dict[str, Any]]:
        got = await work_fn()
        code, out = got if isinstance(got, tuple) else (status, got)
        return code, {"data": out.model_dump(mode="json")}
    outcome = await run_idempotent(
        db, key=idem, user_id=claims.sub, route=route,
        payload_hash=payload_digest(body.model_dump(mode="json")), work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@router.get("/lookups", response_model=Envelope[PortalLookups], responses=_ERRORS)
async def lookups(db: DbSession, caller: CallerDep) -> Envelope[PortalLookups]:
    """The lists for "Tell us about you" and a new request: states, irrigation
    systems, inquiry types and crops. Districts and talukas below a state come from
    `GET /public/territories?parent_id=`."""
    return Envelope(data=await service.lookups(db, caller))


@router.post("/profile", response_model=Envelope[PortalMe], responses=_FORM_ERRORS)
async def profile(body: PortalProfile, db: DbSession, caller: CallerDep, claims: Claims,
                  idem: IdemKey) -> Response:
    """"Tell us about you" (FS-096): the name and place of a farmer who signed in
    on the website for the first time. Completes the account and makes the lead
    (source Website), which the farmer sees at once in GET /portal/enquiries. Once
    only: `409 profile_complete` after."""
    return await _run(db, claims, idem, "POST /api/v1/portal/profile", body, 200,
                      lambda: service.complete_profile(db, caller, body))


@router.post("/complaints", status_code=201, response_model=Envelope[PortalComplaintRaised],
             responses=_FORM_ERRORS)
async def raise_complaint(body: PortalComplaintCreate, db: DbSession, caller: CallerDep,
                          claims: Claims, idem: IdemKey) -> Response:
    """A complaint from the website (BE-051): about one of the farmer's own orders
    (`order_no` from GET /portal/orders, not a dealer's order) or none. It is
    submitted at once, with type Website; the team fills in the details."""
    return await _run(db, claims, idem, "POST /api/v1/portal/complaints", body, 201,
                      lambda: service.raise_complaint(db, caller, body))


@router.post("/enquiries", status_code=201, response_model=Envelope[PortalEnquiryMade],
             responses=_FORM_ERRORS)
async def new_enquiry(body: PortalEnquiryCreate, db: DbSession, caller: CallerDep,
                      claims: Claims, idem: IdemKey) -> Response:
    """A new request (BE-051): a lead (source Website) with the chosen products in
    its note. At most three leads a day, the profile's included: past that it answers
    `200` with the latest (`created: false`)."""
    return await _run(db, claims, idem, "POST /api/v1/portal/enquiries", body, 201,
                      lambda: service.new_enquiry(db, caller, body))


@router.post("/feedback", status_code=201, response_model=Envelope[PortalFeedbackGiven],
             responses=_FORM_ERRORS)
async def give_feedback(body: PortalFeedbackCreate, db: DbSession, caller: CallerDep,
                        claims: Claims, idem: IdemKey) -> Response:
    """Feedback (BE-051): 1 to 5 stars and a message, about Polysil in general. It
    shows on the CRM's Ratings screen as General."""
    return await _run(db, claims, idem, "POST /api/v1/portal/feedback", body, 201,
                      lambda: service.feedback(db, caller, body))
