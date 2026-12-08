"""FS-101: refresh this site's Android release from GitHub every five minutes."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import structlog

from api.config import get_settings
from api.integrations import cache
from api.services import android_release

log = structlog.get_logger()

BUDGET = 60.0       # seconds; the next run is five minutes away


async def android_release_refresh(ctx: dict[str, Any]) -> None:
    """Its own client, not `ctx["http"]`: that one has WhatsApp's timeouts and does
    not follow redirects, and GitHub's downloads always redirect (EC-1)."""
    try:
        async with asyncio.timeout(BUDGET), httpx.AsyncClient(
                follow_redirects=True, timeout=6.0,
                headers={"User-Agent": "polysil-crm"}) as client:
            doc = await android_release.refresh(client, get_settings(), cache.get_redis())
        answer = doc["answer"]
        log.info("android.refreshed", version_code=answer["version_code"] if answer else None)
    except android_release.FetchFailed:
        pass  # logged with the status where it happened; the last answer stays
    except TimeoutError:
        log.warning("android.refresh_timeout", budget=BUDGET)
