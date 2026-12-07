# ruff: noqa: E501  (route signatures and field notes)

"""The Android app's update check (FS-101, BE-048). No sign-in and no database.

**The docstrings below become prose in `docs/api/app.md`** (CLAUDE.md 2.3).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

import structlog
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from api.config import get_settings
from api.integrations import cache
from api.routers.auth import _client_ip
from api.schemas.auth import Envelope, ErrorResponse
from api.services import android_release as service

log = structlog.get_logger()

router = APIRouter(prefix="/app/android", tags=["app"])

BURST = 60                          # GAP-642: a stand-in
WINDOW = timedelta(minutes=1)
_NO_STORE = {"Cache-Control": "no-store"}
_TOO_MANY = '{"error": {"code": "rate_limited", "message": "Too many requests."}}'
_UNAVAILABLE = ('{"error": {"code": "releases_unavailable", "message": '
                '"The update check is not available right now; try again later."}}')


class AndroidRelease(BaseModel):
    version_code: int = Field(description="The newest release's Android version code. Show no banner "
                                          "when the app's own code is at or above this.")
    version_name: str = Field(description="For people, such as 0.1.4.")
    apk_url: str = Field(description="Where to download the APK. Public; no sign-in.")
    sha256: str = Field(description="The APK's SHA-256, lower-case hex, to check the download.")
    size_bytes: int = Field(description="The APK's size in bytes.")
    notes: str | None = Field(description="What changed, for the banner. Up to 1,000 characters.")
    published_at: str = Field(description="When the release was published, UTC, ending in Z.")
    min_version_code: int = Field(description="The oldest version code still allowed. An app below "
                                              "it must update before going on. 0 when none is required.")


@router.get("/latest", response_model=Envelope[AndroidRelease | None],
            responses={429: {"model": ErrorResponse,
                             "description": "`rate_limited`: over 60 calls a minute from one address."},
                       503: {"model": ErrorResponse,
                             "description": "`releases_unavailable`: no answer yet. Carry on and ask "
                                            "again later; `Retry-After` says when."}})
async def android_latest(
        request: Request,
        version_code: Annotated[str | None, Query(
            description="The app's own version code. Optional; only logged, never changes the answer.")]
        = None) -> Response:
    """The newest Android app release for this site, and the oldest version still
    allowed. Call at app launch; no sign-in. `data` is null when no release exists
    for this site. A new release shows here within about 11 minutes of publishing.
    On a dev box the answer is 503 until the worker has run once."""
    ip = _client_ip(request) or "unknown"
    try:
        over = await cache.hit_rate_limit(f"android:ip:{ip}", BURST, WINDOW)
    except Exception as exc:  # Redis down: serve, and say so
        log.warning("android.limiter_unavailable", error=type(exc).__name__)
        over = False
    if over:
        return Response(status_code=429, media_type="application/json", headers=_NO_STORE,
                        content=_TOO_MANY)
    if version_code:
        v = version_code[:12]
        if v.isascii() and v.isdigit():
            log.info("android.version_checked", version_code=int(v))
    doc = await service.read(get_settings(), cache.get_redis())
    if doc is None:
        return Response(status_code=503, media_type="application/json",
                        headers={**_NO_STORE, "Retry-After": "60"}, content=_UNAVAILABLE)
    return JSONResponse({"data": doc.get("answer")}, headers={"Cache-Control": "public, max-age=300"})
