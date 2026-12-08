"""The people endpoints, and the roles lookup (FS-006 section 4).

Thin on purpose: parse, gate, delegate, shape. Every transaction belongs to a
dependency, every rule to the service or the database.

**The docstrings below become prose in `docs/api/users.md`** (CLAUDE.md 2.3), the
document the frontend track builds against. They say what the endpoint is *for*.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Response, status
from fastapi.responses import JSONResponse

from api.deps import CallerDep, Claims, DbSession, IdemKey, require
from api.errors import ValidationFailed
from api.idempotency import payload_digest, redacted_digest, run_idempotent
from api.routers.exporting import EXPORT_RESPONSE, ExportFormat, export, filters_of
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.leads import UUID_RE
from api.schemas.users import (
    HandoverRequest,
    HandoverResult,
    OrgChart,
    PasswordSet,
    PasswordSetResult,
    ReportsToChoice,
    RevokeResult,
    RoleItem,
    SetupReport,
    UnlockResult,
    UserCreate,
    UserDetail,
    UserPage,
    UserPatch,
)
from api.services import exports
from api.services import org_chart as org_chart_service
from api.services import setup_check as setup_service
from api.services import users as service

router = APIRouter(prefix="/users", tags=["users"])
roles = APIRouter(prefix="/lookups", tags=["lookups"])

UserId = Annotated[str, Path(pattern=UUID_RE)]

_ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse, "description": "Not signed in."},
    403: {"model": ErrorResponse,
          "description": "The action is not in your permissions, or a temporary "
                         "password must be changed first (`password_change_required`)."},
    422: {"model": ErrorResponse, "description": "A field failed validation; see `fields`."},
}
_MUTATION_ERRORS: dict[int | str, dict[str, object]] = {
    **_ERRORS,
    400: {"model": ErrorResponse, "description": "Idempotency-Key missing."},
    404: {"model": ErrorResponse, "description": "No such person in your scope."},
    409: {"model": ErrorResponse, "description": "The key was used for a different body."},
}


def _reply(outcome: object) -> JSONResponse:
    return JSONResponse(outcome.body, status_code=outcome.status_code)  # type: ignore[attr-defined]


@router.get("", response_model=UserPage, responses=_ERRORS,
            dependencies=[Depends(require("users", "view"))])
async def list_users(
    db: DbSession,
    caller: CallerDep,
    q: Annotated[str | None, Query(description="Name, email or mobile substring.")] = None,
    user_type: Annotated[str | None, Query(
        description="staff, partner_user or consumer. Left out, the list is staff and "
                    "partner users: farmers' portal accounts (FS-044) only when asked.")] = None,
    role: Annotated[str | None, Query(description="A role code.")] = None,
    org_unit_id: Annotated[str | None, Query(pattern=UUID_RE,
                                              description="Staff anchored on this office.")] = None,
    partner_id: Annotated[str | None, Query(pattern=UUID_RE,
                                             description="Users anchored on this partner.")] = None,
    is_active: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(description="From a previous page's next_cursor.")] = None,
) -> UserPage:
    """The people list, newest first. Live people only; the system principal never
    appears. `open_leads` is filled for staff and null for partner users.

    Keyset pagination by `(created_at desc, id)`: pass `meta.next_cursor` back as
    `cursor`; it is absent on the last page. An empty list means nobody is in your
    scope, which is not an error; a 403 means you may not view people at all.
    """
    return await service.list_users(
        db, caller, q=q, user_type=user_type, role=role, org_unit_id=org_unit_id,
        partner_id=partner_id, is_active=is_active, limit=limit, cursor=cursor)


@router.get("/export", response_class=Response, responses={**_ERRORS, **EXPORT_RESPONSE},
            dependencies=[Depends(require("users", "view"))])
async def export_users(
    db: DbSession, caller: CallerDep,
    filters: Annotated[dict[str, Any], Depends(filters_of(list_users))], fmt: ExportFormat = "xlsx",
) -> Response:
    """Download the user list as an Excel file, with the same filters as the list.

    The file holds exactly the rows the list would show for these filters, across
    every page, and nothing outside your scope. Call it with `fetch` and the bearer
    token, then save the blob. More than 5,000 rows is `422 export_too_large`:
    narrow the filters. An empty list gives a file with the header row only.
    """
    return await export(list_users, fmt=fmt, stem="users", title="Users", columns=exports.USERS,
                        user_id=caller.user_id, filters=filters, db=db, caller=caller)


@router.get("/org-chart", response_model=Envelope[OrgChart], responses={
    **_ERRORS,
    403: {"model": ErrorResponse,
          "description": "`insufficient_permission`: a partner user, or `view=company` without "
                         "`users.view` at global scope. `consumer_not_allowed`: a farmer's "
                         "portal account."},
    404: {"model": ErrorResponse,
          "description": "`user_id` is not you or someone below you (and you are not a global "
                         "`users.view` holder), or the person is deactivated or deleted. On "
                         "a user's detail page, treat this as 'no reporting line to show'."},
    422: {"model": ErrorResponse,
          "description": "A bad `user_id`, an unknown `view`, or `view` sent with `user_id`."}})
async def org_chart(
    db: DbSession, caller: CallerDep,
    user_id: Annotated[str | None, Query(
        pattern=UUID_RE, description="Whose picture. Left out: yours.")] = None,
    view: Annotated[Literal["company"] | None, Query(
        description="`company`: everyone, for a `users.view` global holder. "
                    "Not sent with `user_id`.")] = None,
) -> Envelope[OrgChart]:
    """Who reports to whom (FS-080). For any staff member, no permission needed.

    By default this is your own picture: the chain of managers above you, nearest
    first, and everyone below you, with counts by role. Pass `user_id` to see the
    same for someone below you; a `users.view` global holder may pass anyone.
    `view=company` gives the whole company, roots being the people with empty
    `manager_ids`.

    A person with a named manager (`reports_to` on the user, FS-099) shows under
    that one manager; if the named manager is deactivated, under the next one up
    their chain. Everyone else is worked out from office and role: a person reports
    to the nearest higher line role in their own office or the offices above it. The
    chart follows any change straight away.
    """
    if view is not None and user_id is not None:
        raise ValidationFailed(fields={"view": "Send either view or user_id, not both."})
    return Envelope(data=await org_chart_service.org_chart(
        db, caller, user_id=user_id, company=view == "company"))


@router.get("/setup-check", response_model=Envelope[SetupReport], responses={
    **_ERRORS,
    403: {"model": ErrorResponse,
          "description": "`insufficient_permission`: you need `users.edit` at global scope "
                         "(Admin-Sales, MD/CEO)."}},
            dependencies=[Depends(require("users", "view"))])
async def setup_check(db: DbSession, caller: CallerDep) -> Envelope[SetupReport]:
    """What is set up wrong, for the admin dashboard (FS-082).

    Each check has a count, a one-line title, why it matters, and the first 100
    people or partners to fix, sorted by name. Every check is always listed, with
    `count` 0 when clean; `ok` is true when all are 0. Read-only.

    The checks: field staff in an office that covers no area; staff whose role
    works by area but who have none; staff with no manager one level above them;
    staff on the System office; partners with no area.
    """
    return Envelope(data=await setup_service.setup_check(db, caller))


@router.get("/reports-to-choices", response_model=Envelope[list[ReportsToChoice]], responses={
    **_ERRORS,
    403: {"model": ErrorResponse,
          "description": "`insufficient_permission`: you need `users.create` or `users.edit`, "
                         "and to be staff."}})
async def reports_to_choices(
    db: DbSession, caller: CallerDep,
    role: Annotated[str, Query(max_length=64, description="The person's role code, as the form "
                                                          "holds it now.")],
    org_unit_id: Annotated[str, Query(pattern=UUID_RE, description="The person's office, as "
                                                                   "the form holds it now.")],
    user_id: Annotated[str | None, Query(
        pattern=UUID_RE, description="When editing someone: leaves out them and everyone "
                                     "below them in the named chain.")] = None,
) -> Envelope[list[ReportsToChoice]]:
    """The people who may be picked as "Reports to" in the user form (FS-099).

    Active staff at a higher level than the role, in the office or an office above
    it; for a line role, line managers only; never someone who already reports to
    the person. Ordered by level, then name; at most 500. Ask again when the form's
    role or office changes, and clear a pick that is no longer offered. An empty
    list for the System office: place the person first.
    """
    return Envelope(data=await service.reports_to_choices(
        db, caller, role=role, org_unit_id=org_unit_id, user_id=user_id))


@router.get("/{user_id}", response_model=Envelope[UserDetail],
            responses={**_ERRORS, 404: _MUTATION_ERRORS[404]},
            dependencies=[Depends(require("users", "view"))])
async def get_user(user_id: UserId, db: DbSession, caller: CallerDep) -> Envelope[UserDetail]:
    """One person: identity, role, office or partner, territories, who created them.
    If you hold `users.edit` the answer also carries `locked_until` (a live sign-in
    lockout, staff only) and `active_sessions`. A deleted person is returned only to
    a `users.delete` holder, with `deleted_at` set.
    """
    return Envelope(data=await service.get_user(db, caller, user_id))


@router.post("", response_model=Envelope[UserDetail], status_code=status.HTTP_201_CREATED,
             responses=_MUTATION_ERRORS, dependencies=[Depends(require("users", "create"))])
async def create_user(
    body: UserCreate, db: DbSession, caller: CallerDep, claims: Claims, idem: IdemKey,
) -> JSONResponse:
    """Create a staff member or a partner user.

    A staff member needs an email, a non-portal role, an open office and a
    temporary password of at least 12 characters; tell them the password out of
    band. They must change it at first sign-in, and until they do every other call
    they make answers `403 password_change_required`. A partner user needs an
    Indian mobile and an active partner; the role is the partner's type and is
    never sent. Send `mobile` in any Indian form.

    **`Idempotency-Key` is required.** A retry with the same key and body replays
    the stored `201`; the same key with a different body (a different password
    counts) is `409`.
    """
    payload_hash = redacted_digest(body.model_dump(mode="json", exclude_unset=True), ["password"])

    async def work() -> tuple[int, dict]:
        user = await service.create_user(db, caller, body)
        return status.HTTP_201_CREATED, {"data": user.model_dump(mode="json")}

    return _reply(await run_idempotent(
        db, key=idem, user_id=claims.sub, route="POST /api/v1/users",
        payload_hash=payload_hash, work=work))


@router.patch("/{user_id}", response_model=Envelope[UserDetail], responses=_MUTATION_ERRORS,
              dependencies=[Depends(require("users", "edit"))])
async def patch_user(
    user_id: UserId, body: UserPatch, db: DbSession, caller: CallerDep, claims: Claims,
    idem: IdemKey,
) -> JSONResponse:
    """Correct a person. Send only what changes. `territory_ids` replaces the whole
    set. `is_active: false` signs them out everywhere first; `true` reactivates
    into an office that is open or a partner that is active. You cannot change your
    own role, office, partner, territories, active flag or manager, and the last
    administrator cannot be deactivated or demoted (`422 fields.id`).

    `reports_to_user_id` names the person's manager (FS-099); null clears it. A pick
    that does not fit answers `422 reports_to_invalid` with the reason. A new role or
    office that no longer fits someone who reports to this person answers `422
    reports_to_broken` on `role` or `org_unit_id`, naming them: re-point them first.
    """
    payload_hash = payload_digest(body.model_dump(mode="json", exclude_unset=True))

    async def work() -> tuple[int, dict]:
        user = await service.patch_user(db, caller, user_id, body)
        return status.HTTP_200_OK, {"data": user.model_dump(mode="json")}

    return _reply(await run_idempotent(
        db, key=idem, user_id=claims.sub, route=f"PATCH /api/v1/users/{user_id}",
        payload_hash=payload_hash, work=work))


@router.post("/{user_id}/password", response_model=Envelope[PasswordSetResult],
             responses=_MUTATION_ERRORS, dependencies=[Depends(require("users", "edit"))])
async def set_password(
    user_id: UserId, body: PasswordSet, db: DbSession, caller: CallerDep, claims: Claims,
    idem: IdemKey,
) -> JSONResponse:
    """Set a new temporary password for a staff member. Every session of theirs is
    signed out first; they sign in with the new password and must change it. A
    partner user signs in by OTP and has no password (`422 fields.user_type`).
    """
    payload_hash = redacted_digest(body.model_dump(mode="json"), ["password"])

    async def work() -> tuple[int, dict]:
        result = await service.set_password(db, caller, user_id, body.password)
        return status.HTTP_200_OK, {"data": result.model_dump(mode="json")}

    return _reply(await run_idempotent(
        db, key=idem, user_id=claims.sub, route=f"POST /api/v1/users/{user_id}/password",
        payload_hash=payload_hash, work=work))


@router.post("/{user_id}/sessions/revoke", response_model=Envelope[RevokeResult],
             responses=_MUTATION_ERRORS, dependencies=[Depends(require("users", "edit"))])
async def revoke_sessions(
    user_id: UserId, db: DbSession, caller: CallerDep, claims: Claims, idem: IdemKey,
) -> JSONResponse:
    """Sign a person out everywhere, now. Their next request on any device is a
    401 and their refresh tokens stop working."""
    async def work() -> tuple[int, dict]:
        result = await service.revoke_sessions(db, caller, user_id)
        return status.HTTP_200_OK, {"data": result.model_dump(mode="json")}

    return _reply(await run_idempotent(
        db, key=idem, user_id=claims.sub, route=f"POST /api/v1/users/{user_id}/sessions/revoke",
        payload_hash=payload_digest({}), work=work))


@router.post("/{user_id}/unlock", response_model=Envelope[UnlockResult],
             responses=_MUTATION_ERRORS, dependencies=[Depends(require("users", "edit"))])
async def unlock(
    user_id: UserId, db: DbSession, caller: CallerDep, claims: Claims, idem: IdemKey,
) -> JSONResponse:
    """Clear a staff member's sign-in lockout before the fifteen minutes pass. The
    failed attempts stay on record. A partner user has nothing to unlock
    (`422 fields.user_type`).
    """
    async def work() -> tuple[int, dict]:
        result = await service.unlock(db, caller, user_id)
        return status.HTTP_200_OK, {"data": result.model_dump(mode="json")}

    return _reply(await run_idempotent(
        db, key=idem, user_id=claims.sub, route=f"POST /api/v1/users/{user_id}/unlock",
        payload_hash=payload_digest({}), work=work))


@router.post("/{user_id}/handover", response_model=Envelope[HandoverResult],
             responses=_MUTATION_ERRORS,
             dependencies=[Depends(require("users", "edit")), Depends(require("leads", "edit"))])
async def handover(
    user_id: UserId, body: HandoverRequest, db: DbSession, caller: CallerDep, claims: Claims,
    idem: IdemKey,
) -> JSONResponse:
    """Hand every open lead this person owns to someone else, for the leaver's last
    day. Pick the target from `GET /leads/assignees`. One call moves at most 500
    leads and answers `remaining`; repeat with a **new** `Idempotency-Key` until it
    is 0 (a replay under the same key returns the stored answer and moves nothing).
    `deactivate: true` also signs the leaver out and deactivates them, and is
    refused while anything remains. Zero leads to move is still a 200.
    """
    payload_hash = payload_digest(body.model_dump(mode="json", exclude_unset=True))

    async def work() -> tuple[int, dict]:
        result = await service.handover(db, caller, user_id, body)
        return status.HTTP_200_OK, {"data": result.model_dump(mode="json")}

    return _reply(await run_idempotent(
        db, key=idem, user_id=claims.sub, route=f"POST /api/v1/users/{user_id}/handover",
        payload_hash=payload_hash, work=work))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_MUTATION_ERRORS,
               dependencies=[Depends(require("users", "delete"))])
async def delete_user(
    user_id: UserId, db: DbSession, caller: CallerDep, claims: Claims, idem: IdemKey,
) -> Response:
    """Soft-delete a person. They are signed out everywhere and disappear from the
    list; the row stays for the audit trail and the leads they created. Refused
    while they own an open lead (`422 fields.open_leads`, hand over first), for
    your own row, and for the last administrator. A repeat is `204`.
    """
    async def work() -> tuple[int, dict]:
        await service.delete_user(db, caller, user_id)
        return status.HTTP_204_NO_CONTENT, {}

    outcome = await run_idempotent(
        db, key=idem, user_id=claims.sub, route=f"DELETE /api/v1/users/{user_id}",
        payload_hash=payload_digest({}), work=work)
    if outcome.status_code == status.HTTP_204_NO_CONTENT:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return _reply(outcome)


@roles.get("/roles", response_model=Envelope[list[RoleItem]], responses=_ERRORS)
async def list_roles(db: DbSession, _: Claims) -> Envelope[list[RoleItem]]:
    """The sixteen roles a person can hold, for the role picker. The staff form
    filters out `is_portal` roles; a partner user's role is derived from its
    partner and never chosen. The system principal's role is never listed.
    """
    return Envelope(data=await service.list_roles(db))
