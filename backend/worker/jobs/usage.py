"""The nightly usage counts (FS-111): every finished day not saved yet, so a missed
night is filled by the next one. `usage_save_days()` in migration 114 does the work
and refuses anyone but the system principal."""

from __future__ import annotations

from typing import Any

import structlog
from sqlalchemy import text

from api.config import get_settings
from api.db.session import async_session_factory
from api.services.clock import today_ist
from worker.jobs.outbox import enter_as_principal

log = structlog.get_logger(__name__)


async def usage_nightly(ctx: dict[str, Any]) -> dict[str, int]:
    settings = get_settings()
    async with async_session_factory() as session, session.begin():
        await enter_as_principal(session, settings)
        saved = int((await session.execute(
            text("SELECT usage_save_days(:today, CAST(:skip AS uuid[]))"),
            {"today": today_ist(), "skip": list(settings.usage_skip_user_ids)})).scalar_one())
    log.info("usage.saved", days=saved)
    return {"days": saved}
