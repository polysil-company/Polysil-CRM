"""FS-111: the nightly usage job runs as the system principal and passes the settings on."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from sqlalchemy import text

from api.config import get_settings
from api.db.session import async_session_factory
from worker.jobs import usage as job
from worker.schedules import CRON_JOBS


def test_it_runs_once_a_night_after_midnight_in_india() -> None:
    (c,) = [c for c in CRON_JOBS if c.coroutine is job.usage_nightly]
    at = dt.datetime(2026, 12, 22, c.hour, c.minute, tzinfo=dt.UTC)  # type: ignore[arg-type]
    assert (at + dt.timedelta(hours=5, minutes=30)).strftime("%d %H:%M") == "23 00:40"


@pytest.mark.db
async def test_the_job_saves_the_missing_days_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run inside one transaction that is rolled back, so no day is kept on this database."""
    skip = "00000000-0000-4000-8000-000000000000"
    async with async_session_factory() as s:
        class Held:
            async def __aenter__(self) -> Any:
                return s

            async def __aexit__(self, *_a: Any) -> None:
                return None

        # a fresh database has no account older than today, so nothing to count
        await s.execute(text(
            "UPDATE app_user SET created_at = now() - interval '200 days' WHERE id = "
            "(SELECT u.id FROM app_user u JOIN role r ON r.id = u.role_id "
            "WHERE u.user_type = 'staff' AND r.code NOT IN ('system', 'intake') LIMIT 1)"))
        await s.execute(text("DELETE FROM usage_day"))
        monkeypatch.setattr(job, "async_session_factory", Held)
        monkeypatch.setattr(s, "begin", s.begin_nested)
        today = dt.date(dt.date.today().year, dt.date.today().month, 1)
        monkeypatch.setattr(job, "today_ist", lambda: today)
        try:
            out = await job.usage_nightly({})
            assert out["days"] >= 28
            assert await job.usage_nightly({}) == {"days": 0}
            monkeypatch.setattr(get_settings(), "usage_skip_user_ids", (skip,))
            with pytest.raises(Exception, match="not a staff or dealer account"):
                await job.usage_nightly({})
        finally:
            await s.rollback()
