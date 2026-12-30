# ruff: noqa: E501  (route signatures and field notes)

"""The usage counts the managing agency reads with its own key (FS-111).

**The docstrings below become prose in `docs/api/usage.md`** (CLAUDE.md 2.3).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Query, Request, Response

from api.config import get_settings
from api.deps import AnonSession, bearer_token
from api.domain import usage as domain
from api.errors import NotFoundError, RateLimitedError, UnauthenticatedError, ValidationFailed
from api.integrations import cache
from api.routers.auth import _client_ip
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.usage import UsageMonth
from api.services import usage as service

log = structlog.get_logger()

router = APIRouter(prefix="/usage", tags=["usage"])

BURST = 60
WINDOW = timedelta(minutes=1)


async def _usage_key(request: Request) -> None:
    """Before the session opens, so a wrong key never takes a database connection."""
    ip = _client_ip(request) or "unknown"
    try:
        over = await cache.hit_rate_limit(f"usage:ip:{ip}", BURST, WINDOW)
    except Exception as exc:  # Redis down: serve, and say so. The key is 32 random bytes
        log.warning("usage.limiter_unavailable", error=type(exc).__name__)
        over = False
    if over:
        raise RateLimitedError()
    hashes = get_settings().usage_api_key_hashes
    if not hashes:
        raise NotFoundError()
    if not domain.key_matches(bearer_token(request) or "", hashes):
        log.warning("usage.key_refused", ip=ip)
        raise UnauthenticatedError("The usage key is missing or wrong.", code="invalid_key")


@router.get("", response_model=Envelope[UsageMonth], dependencies=[Depends(_usage_key)],
            responses={401: {"model": ErrorResponse, "description": "`invalid_key`: no usage key, or a wrong one."},
                       404: {"model": ErrorResponse, "description": "No usage key is set on this site."},
                       422: {"model": ErrorResponse, "description": "`month` is not YYYY-MM."},
                       429: {"model": ErrorResponse, "description": "`rate_limited`: over 60 calls a minute from one address."}})
async def get_usage(request: Request, response: Response, db: AnonSession,
                    month: Annotated[str | None, Query(
                        description="YYYY-MM. The latest month with a saved day by default.")] = None,
                    ) -> Envelope[UsageMonth]:
    """How many staff and dealer accounts there are, and how many were used, in one
    month. Server to server only, with `Authorization: Bearer <usage key>`; a staff
    sign-in does not open it. Each day is counted just after midnight, Indian time.
    **To bill, always send `month`, and use the numbers only when `complete` is true.**"""
    first = None
    if month is not None:
        first = domain.parse_month(month)
        if first is None:
            raise ValidationFailed(fields={"month": "Use YYYY-MM, for example 2026-12."})
    response.headers["Cache-Control"] = "no-store"
    out = await service.month(db, first)
    log.info("usage.read", ip=_client_ip(request), month=out.month)
    return Envelope(data=out)
