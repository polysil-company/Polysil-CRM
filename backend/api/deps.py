"""The two dependencies that own a transaction, and the gates built on them.

**This is the most important file in the backend** (`Proposed-Backend-Architecture.md`
section 5.2). One line in it - `set_config(..., true)` - is the difference between
correct authorization and every RLS policy silently evaluating as the wrong user.

Sessions are created here and in `worker/` and nowhere else (CLAUDE.md 4.1 rule 2).
`tests/test_scaffold.py` greps for violations and fails the build on one, because
the claim propagation below only works if exactly one place owns the boundary.

There are two dependencies, and one context manager for the public form:

  * `get_db` - a request that carries an access token. Verifies it, opens one
    transaction, sets the claim inside that transaction, then switches into
    `app_role` so RLS applies to every statement the service issues.
  * `get_db_anon` - the four endpoints that *cannot* carry one: login, OTP verify,
    refresh and cookie-only logout (rule 25). Sets no claim at all, switches into
    `app_anon`, and reaches the database only through the eight `SECURITY DEFINER`
    functions.
  * `intake_session` - the public lead form (FS-003a). Enters `app_anon`, consumes
    the WhatsApp code, and only when it matched sets the intake principal's claim
    and switches into `app_role`. The order of those two steps is the whole of its
    security: anyone can call it, and only a verified code reaches the claim.

The order inside `get_db` is load-bearing (FS-002 5.1): the claims lookup runs
first, as the owner, because under `app_role` a self-only policy on `app_user` would
return nothing for a caller whose claim is not yet set, and every request would 401.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, Any

import structlog
from fastapi import Depends, Header, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.config import Settings, get_settings
from api.db.session import act_as, async_session_factory, enter_role
from api.domain.auth import (
    AccessClaims,
    decode_access_token,
    hash_refresh_token,
    is_device_token,
)
from api.errors import (
    ApiError,
    ForbiddenError,
    PasswordChangeRequiredError,
    UnauthenticatedError,
)

log = structlog.get_logger()

# One statement, and the join predicate is load-bearing.
#
# An earlier revision of the spec wrote `JOIN session s ON s.id = :sid` with no
# u-to-s condition and no filter on u.id - a cross join returning every user for a
# valid session id. It is written here as it must actually run.
#
# deleted_at IS NULL is not in the spec's diagram and belongs here anyway: it is
# the same hole the cross-vendor review found on the refresh path (X-3), where an
# account hidden from both sign-in lookups kept working through a token it already
# held.
_CLAIMS_QUERY = text(
    """
    SELECT u.is_active, u.token_version, u.must_change_password, u.user_type::text AS user_type
      FROM app_user u
      JOIN session s ON s.id = :sid AND s.user_id = u.id
     WHERE u.id = :sub
       AND u.deleted_at IS NULL
       AND s.revoked_at IS NULL
       AND s.expires_at > now()
    """
)


# The two routes a forced-change session may still reach: read who you are, and
# change the password. Refresh and logout take the anonymous dependency and never
# come through here, so the session keeps refreshing long enough to do it.
_PASSWORD_CHANGE_ALLOWED = frozenset({("GET", "/auth/me"), ("POST", "/auth/password")})
_API_PREFIX_RE = re.compile(r"^/api/v\d+")


def _password_change_allowed(request: Request) -> bool:
    """Compares the matched route's path template, not the URL: on this FastAPI
    (0.141.1) the path in `request.scope["route"]` is router-relative inside a
    dependency (`/auth/me`, executed); the prefix is stripped in case a later
    version reports it mounted."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    path = _API_PREFIX_RE.sub("", path)
    return (request.method.upper(), path) in _PASSWORD_CHANGE_ALLOWED


# FS-044: a consumer reaches the auth routes and the portal, nothing else. Checked
# here, on the matched route, so a new router can never forget it (plan review B-1);
# the consumer floor in the database is the second belt.
_CONSUMER_PREFIXES = ("/auth", "/portal")


def _consumer_allowed(request: Request) -> bool:
    route = request.scope.get("route")
    path = _API_PREFIX_RE.sub("", getattr(route, "path", None) or request.url.path)
    return any(path == p or path.startswith(p + "/") for p in _CONSUMER_PREFIXES)


# FS-072: a device token reaches these three and nothing else. Exact (method,
# template) pairs, and no matched route means no (plan review EC-8: fail closed).
_DEVICE_TOKEN_ALLOWED = frozenset({("POST", "/locations/batch"), ("POST", "/tracking/duty/end"),
                                   ("GET", "/me/tracking-config")})

# Run as the owner, before any claim is set: the function is the owner's alone
# (it maps a hash to a user). Returns the family's live session, so the claims
# query below checks it exactly as it checks an access token's.
_DEVICE_QUERY = text("SELECT * FROM tracking_device_token_resolve(:h)")


def _device_route_allowed(request: Request) -> bool:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if not path:
        return False
    return (request.method.upper(), _API_PREFIX_RE.sub("", path)) in _DEVICE_TOKEN_ALLOWED


def bearer_token(request: Request) -> str | None:
    """The Bearer token, or None. Public because /auth/logout needs to read a
    session id out of an access token without requiring a valid one."""
    header = request.headers.get("Authorization")
    if not header:
        return None
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return token.strip()


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """A transaction with the caller's identity set on it.

    Revocation applies on the *next request* rather than when a token happens to
    expire, which is what AC-AUTH-8 to 12 require - so this re-reads `app_user` and
    `session` every time rather than trusting the token's own claims.
    """
    settings = get_settings()
    token = bearer_token(request)
    if token is None:
        raise UnauthenticatedError()

    device = is_device_token(token)
    claims: AccessClaims | None = None
    if not device:
        claims = decode_access_token(token, settings.jwt_secret.get_secret_value(),
                                     algorithm=settings.jwt_algorithm)
        if claims is None:
            raise UnauthenticatedError()

    async with async_session_factory() as session, session.begin():
        if claims is None:
            # FS-072: resolve first, so an unknown token is 401 before any 403
            found = (await session.execute(
                _DEVICE_QUERY, {"h": hash_refresh_token(token)})).one_or_none()
            if found is None:
                raise UnauthenticatedError()
            claims = AccessClaims(sub=str(found.user_id), sid=str(found.session_id),
                                  token_version=int(found.token_version),
                                  device_id=found.device_id)
        row = (
            await session.execute(_CLAIMS_QUERY, {"sid": claims.sid, "sub": claims.sub})
        ).one_or_none()

        # No row means the session is revoked, expired, belongs to someone else,
        # or the user is gone. All of them are the same 401.
        if row is None or not row.is_active or row.token_version != claims.token_version:
            raise UnauthenticatedError()

        # FS-006 rule 4: a temporary password is changed before anything else is
        # done. Enforced here, not by the client, and before require() so the
        # answer is password_change_required rather than insufficient_permission.
        if row.must_change_password and not _password_change_allowed(request):
            raise PasswordChangeRequiredError()
        if row.user_type == "consumer" and not _consumer_allowed(request):
            raise ForbiddenError("This is for staff and dealers.", code="consumer_not_allowed")
        if device and not _device_route_allowed(request):
            raise ForbiddenError("A device token is only for sending locations and ending duty.",
                                 code="device_token_not_allowed")

        # TRANSACTION-LOCAL. The third argument is the whole point: a plain SET
        # here leaks this user's identity onto whichever request next borrows this
        # pooled connection, and every policy after that evaluates as the wrong
        # person. Invisible under light load; catastrophic under real load. The
        # pooled-connection test asserts both halves of this.
        #
        # app.current_user_id is the ONLY claim set. An earlier design also set
        # app.current_role; nothing read it and ADR-038 forbids it, because a
        # second claim policies could be written against is a second source of
        # truth for a role that must only ever come from app_user.role_id.
        #
        # Then the role switch, after the claim and before the yield. Everything the
        # service runs from here is policy-filtered. Forgetting it makes every policy
        # decorative; tests/db/test_role_switch.py asserts current_user inside the
        # request. Both statements live in act_as (api/db/session.py).
        await act_as(session, claims.sub, settings.db_app_role,
                     statement_timeout=settings.db_read_timeout if request.method == "GET" else 0,
                     idle_timeout=settings.db_idle_timeout)
        request.state.claims = claims
        yield session


async def get_db_anon() -> AsyncIterator[AsyncSession]:
    """A transaction with no claim at all, for the pre-auth endpoints: the four
    auth doors and the two public quotation reads (FS-005).

    A connection with no claim must not be able to read `app_user` freely: it holds
    every password hash, and once `app_user` acquires RLS in FS-002 a NULL claim
    resolves every scope check to nothing and login silently returns zero rows for
    everyone. So this path reaches the database only through definer functions.

    `SET LOCAL ROLE`, and only when there is a role to switch to. `db_anon_role` is
    unset on the development box because `appuser` holds no CREATEROLE and is a
    member of no role - issuing it unconditionally would return 500 on every
    sign-in here (GAP-021). It is written as `set_config('role', ..., true)` rather
    than `SET LOCAL ROLE <name>` because a role name cannot be a bind parameter and
    this form takes one; `role` is an ordinary GUC and `true` makes it
    transaction-local, for exactly the reason the claim is.
    """
    settings = get_settings()
    async with async_session_factory() as session, session.begin():
        await enter_role(session, settings.db_anon_role)
        yield session


@dataclass
class Intake:
    """What the code check found. `session` is set only when it matched."""

    outcome: str                       # ok, replay or invalid
    session: AsyncSession | None = None
    challenge_id: str | None = None
    inquiry_no: str | None = None      # the earlier lead's, on a replay


@asynccontextmanager
async def intake_session(mobile: str, code_hash: str) -> AsyncIterator[Intake]:
    """FS-003a §5, plan review B-1. One transaction: consume the code as `app_anon`;
    on a match, the intake claim and `app_role`, and the caller creates the lead in
    the same transaction. A wrong code is returned, not raised, so its attempt
    count commits; an error inside the block rolls the consumption back, so the
    farmer's code is still good after a 422 elsewhere (EC-3)."""
    settings = get_settings()
    async with async_session_factory() as session, session.begin():
        await enter_role(session, settings.db_anon_role)
        row = (await session.execute(
            text("SELECT outcome, challenge_id, inquiry_no FROM lead_intake_consume(:m, :h)"),
            {"m": mobile, "h": code_hash})).one()
        if row.outcome != "ok":
            yield Intake(row.outcome, inquiry_no=row.inquiry_no)
            return
        await session.execute(text("SELECT set_config('app.current_user_id', :u, true)"),
                              {"u": settings.intake_user_id})
        await enter_role(session, settings.db_app_role)
        yield Intake("ok", session=session, challenge_id=str(row.challenge_id))


@asynccontextmanager
async def as_intake(db: AsyncSession, caller_id: str) -> AsyncIterator[AsyncSession]:
    """FS-096 §5.2: a farmer's request becomes a lead the way the public form makes
    one, as the intake principal, inside the request's own transaction. The claim
    is transaction-local (SET LOCAL through set_config), so it never leaves this
    transaction under PgBouncer.

    The farmer's claim comes back on the success path only. On an error the
    caller's savepoint rollback (run_idempotent) restores it; a restore inside an
    aborted transaction would raise and mask the real error (plan review R-1)."""
    settings = get_settings()
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"),
                     {"u": settings.intake_user_id})
    yield db
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"),
                     {"u": caller_id})


async def assert_runtime_role(settings: Settings | None = None) -> None:
    """Rule 5, at startup. Outside `local`, refuse to serve if the runtime role is
    unset, missing, or not granted to the login: a policy migration on a cluster
    without the role is one where every policy is bypassed, and a NOTICE in a log
    is not the way to say that (ISS-052). In `local` it is a warning, so a box
    without the role still starts.
    """
    settings = settings or get_settings()
    role = settings.db_app_role
    problem: str | None = None
    if not role:
        problem = "DB_APP_ROLE is unset; every transaction would run as the schema owner"
    else:
        async with async_session_factory() as session:
            exists = (await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :r)"),
                {"r": role})).scalar_one()
            member = exists and (await session.execute(
                text("SELECT pg_has_role(current_user, CAST(:r AS name), 'MEMBER')"),
                {"r": role})).scalar_one()
        if not exists:
            problem = f"role {role!r} does not exist on this cluster"
        elif not member:
            problem = f"{role!r} exists but the login is not a member; SET ROLE would fail"
    if problem is None:
        return
    if settings.environment != "local":
        raise RuntimeError(f"refusing to start: {problem}. See FS-002 5.1 and GAP-028.")
    log.warning("runtime role not active", problem=problem)


async def get_claims(request: Request) -> AccessClaims:
    """The verified claims `get_db` put on the request.

    Depends on `get_db` so it cannot be used without the transaction that
    validated it - asking for claims alone would otherwise give a caller a
    plausible identity with nothing checked behind it.
    """
    claims: AccessClaims | None = getattr(request.state, "claims", None)
    if claims is None:
        raise UnauthenticatedError()
    return claims


# scope="function" is load-bearing, not a tidy default.
#
# A yield dependency defaults to request scope, and its exit code - which is where
# `session.begin()` COMMITs - then runs *after* the response has been handed to the
# client. Executed on FastAPI 0.141.1: the observed order was route returns,
# middleware sees the response, and only then the dependency exits. So a failed
# COMMIT could not change the answer: a sign-in would return 200 and a token for a
# session that was never persisted, and a logout would return 204 having revoked
# nothing.
#
# "function" ends the dependency after the path operation and BEFORE the response
# goes out, so a commit failure becomes a 500 rather than a lie.
DbSession = Annotated[AsyncSession, Depends(get_db, scope="function")]
AnonSession = Annotated[AsyncSession, Depends(get_db_anon, scope="function")]
Claims = Annotated[AccessClaims, Depends(get_claims)]


def require(module: str, action: str) -> Callable[..., Coroutine[Any, Any, None]]:
    """Gate an endpoint on a permission, asking the database rather than the token.

    Rule 19, and ISS-027. The obvious implementation checks `claims.role`, which
    was captured at sign-in and is up to fifteen minutes stale, while RLS
    re-derives the role from `app_user.role_id` on every call - so the API would
    enforce the old role while the database had already switched, producing a 403
    on something the database would allow, or the reverse. `app_has_permission`
    runs inside the same transaction as the policies, so both paths read the same
    row at the same instant and cannot disagree.

    This is authorization for *whether*, not *which rows*. Scope is RLS's job and
    is never checked here.
    """

    async def dep(db: DbSession) -> None:
        allowed = await db.execute(
            text("SELECT app_has_permission(:m, :a)"), {"m": module, "a": action}
        )
        if not allowed.scalar_one():
            raise ForbiddenError()
        if module == "tasks" and await _dealer_tasks_off(db):
            raise ForbiddenError()

    return dep


# FS-037: portal roles hold `tasks V:own E` (RBAC.md 6.3), but a dealer has tasks
# only while the `tasks_for_dealers` setting is on. Off, a dealer is refused the
# tasks routes and gets no tasks scope, as before 042.
_DEALER_TASKS_OFF = text(
    "SELECT app_current_partner() IS NOT NULL AND app_setting_text('tasks_for_dealers') <> 'on'"
)


async def _dealer_tasks_off(db: AsyncSession) -> bool:
    return bool((await db.execute(_DEALER_TASKS_OFF)).scalar_one())


def require_any(*pairs: tuple[str, str]) -> Callable[..., Coroutine[Any, Any, None]]:
    """`require()` for an endpoint shared by several documents: any one of the
    permissions passes. The per-document check stays with the database."""

    async def dep(db: DbSession) -> None:
        for module, action in pairs:
            allowed = await db.execute(
                text("SELECT app_has_permission(:m, :a)"), {"m": module, "a": action})
            if allowed.scalar_one():
                return
        raise ForbiddenError()

    return dep


# ── who is calling, and what they may reach ──────────────────────────────────
#
# Stage 3 of FS-002 section 3, resolved once per request into the Caller that the
# service scope predicate and the parent lookups read (api/authz/predicate.py).
# Two reads, under the caller's own claim and app_role: the anchor row, which the
# app_user self policy admits, and the permission rows, which role_permission
# grants every authenticated caller.
#
#   scopes  -- module -> the scope of its *view* row, which is what app_scope()
#              resolves and what every branch is guarded on.
#   deletes -- the modules the caller may delete, which is also what lets them see
#              a soft-deleted row ({t}_res_deleted; FS-002 code review F-5).
#
# A module the caller holds no permission for is absent from both, and the
# predicate for it is the self row or false -- the service never issues an
# unscoped read (rule 2).
_ANCHOR_QUERY = text(
    "SELECT org_unit_id, partner_id, user_type::text AS user_type FROM app_user "
    "WHERE id = (SELECT app_current_user_id())"
)
_PERMS_QUERY = text(
    "SELECT rp.module, rp.action::text AS action, rp.scope::text AS scope "
    "FROM role_permission rp JOIN app_user u ON u.role_id = rp.role_id "
    "WHERE u.id = (SELECT app_current_user_id())"
)


async def get_caller(db: DbSession, claims: Claims) -> Caller:
    return await caller_for(db, claims.sub)


async def caller_for(db: AsyncSession, user_id: str) -> Caller:
    """The Caller for `user_id`, read in a transaction whose claim is already that
    user (`act_as`). `get_caller` for a request; a script acting as a named person
    calls it directly (FS-085 rule 23)."""
    anchor = (await db.execute(_ANCHOR_QUERY)).one()
    rows = (await db.execute(_PERMS_QUERY)).all()
    holds_tasks = any(r.module == "tasks" for r in rows)
    if anchor.partner_id is not None and holds_tasks and await _dealer_tasks_off(db):
        rows = [r for r in rows if r.module != "tasks"]
    return Caller(
        user_id=user_id,
        org_unit_id=str(anchor.org_unit_id) if anchor.org_unit_id is not None else None,
        partner_id=str(anchor.partner_id) if anchor.partner_id is not None else None,
        scopes={r.module: r.scope for r in rows if r.action == "view"},
        deletes=frozenset(r.module for r in rows if r.action == "delete"),
        user_type=anchor.user_type,
        permissions=frozenset((r.module, r.action) for r in rows),
    )


CallerDep = Annotated[Caller, Depends(get_caller)]


# ── the idempotency key, one per mutation ────────────────────────────────────
#
# Rule 5. Every POST, PATCH and DELETE carries an Idempotency-Key, so a mobile
# client that retries a request whose reply it never saw does not create the row
# twice. Missing is a 400 the client can fix, not a 422 about the body: the header
# is the fault, and it is read before the body is even looked at.
#
# This only *requires* the header. Reserving the record happens inside the route,
# after require() and body validation, so a 400 here, a 403 from require() and a
# schema 422 all store nothing and re-execute on a retry (FS-003 4, plan review
# B-5). api/idempotency.py owns the reserve-work-store algorithm.
async def idempotency_key(
    idempotency_key: Annotated[str | None, Header()] = None,
) -> str:
    if not idempotency_key or not idempotency_key.strip():
        raise ApiError(
            "An Idempotency-Key header is required on this request.",
            code="idempotency_key_required",
        )
    return idempotency_key.strip()


IdemKey = Annotated[str, Depends(idempotency_key)]
