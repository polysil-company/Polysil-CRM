"""Field tracking's housekeeping (FS-021, review B-4).

- `tracking_auto_end`: ends a duty left open, by `api/domain/tracking.auto_end`
  (idle 30 minutes after the working day's end, or 14 hours). The rule lives in
  the domain, so the worker and its tests read one definition.
- `visit_auto_close`: closes a visit open for 12 hours.
- `location_point_purge`: deletes points past the policy's retention, in chunks.

Each reads and writes through a definer guarded on `app_is_system()`.
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import datetime as dt
import time
from collections import defaultdict
from typing import Any

import structlog
from sqlalchemy import text

from api.config import get_settings
from api.db.session import async_session_factory
from api.domain import tracking as domain
from api.services.clock import today_ist
from worker.jobs.outbox import enter_as_principal

log = structlog.get_logger()

PURGE_BATCH = 5000
PURGE_MAX_ROUNDS = 200


async def tracking_auto_end(ctx: dict[str, Any], *, now: dt.datetime | None = None,
                            only: frozenset[str] | None = None) -> int:
    """`only` narrows to some sessions: tests run a fake clock on a shared database
    and must not end anyone else's duty (code review F-7)."""
    now = now or dt.datetime.now(dt.UTC)
    settings = get_settings()
    ended = 0
    async with async_session_factory() as session, session.begin():
        await enter_as_principal(session, settings)
        policy = (await session.execute(text(
            "SELECT work_start, work_end, work_days FROM tracking_policy WHERE effective_from <= :n "
            "ORDER BY effective_from DESC LIMIT 1"), {"n": now})).one_or_none()
        if policy is None:
            return 0
        hours = domain.Hours(policy.work_start, policy.work_end, frozenset(int(d) for d in policy.work_days))
        for d in (await session.execute(text("SELECT * FROM tracking_open_duties()"))).all():
            if only is not None and str(d.id) not in only:
                continue
            end = domain.auto_end(d.started_at, d.last_point_at, now, hours)
            if end is not None and (await session.execute(text(
                    "SELECT tracking_auto_end(CAST(:i AS uuid), :e)"), {"i": str(d.id), "e": end})).scalar_one():
                ended += 1
    if ended:
        log.info("tracking.auto_end", ended=ended)
    return ended


async def visit_auto_close(ctx: dict[str, Any], *, now: dt.datetime | None = None) -> int:
    now = now or dt.datetime.now(dt.UTC)
    async with async_session_factory() as session, session.begin():
        await enter_as_principal(session, get_settings())
        closed = int((await session.execute(text("SELECT visit_auto_close(:n)"), {"n": now})).scalar_one())
    if closed:
        log.info("tracking.visit_auto_close", closed=closed)
    return closed


async def location_point_purge(ctx: dict[str, Any]) -> int:
    """One transaction per chunk, so a large backlog never holds a long lock."""
    total = 0
    for _ in range(PURGE_MAX_ROUNDS):
        async with async_session_factory() as session, session.begin():
            await enter_as_principal(session, get_settings())
            n = int((await session.execute(text("SELECT location_point_purge(:b)"),
                                           {"b": PURGE_BATCH})).scalar_one())
        total += n
        if n < PURGE_BATCH:
            break
    if total:
        log.info("tracking.purge", deleted=total)
    return total


# FS-106: each person's km per day. A day is taken from the dirty queue, read in one
# transaction, and each person saved in their own, so a late upload for that day waits
# on one save, not a team's (plan review delta). A mark is cleared only if no batch
# moved it meanwhile, so nothing that lands during a save is lost (B-1).
DAY_KM_BUDGET_S = 240


async def _system(session: Any) -> None:
    await enter_as_principal(session, get_settings())


async def tracking_day_km(ctx: dict[str, Any]) -> int:
    """Oldest dirty day first, until the budget runs out; the next run resumes."""
    started = time.monotonic()
    today = today_ist()
    last: dt.date | None = None
    days = saved = failed = 0
    while time.monotonic() - started < DAY_KM_BUDGET_S:
        async with async_session_factory() as session, session.begin():
            await _system(session)
            # after the last day handled: a day re-marked meanwhile waits for the next
            # run, and the days after it are not held up (code review CR-3)
            marks = (await session.execute(text(
                "SELECT day, user_id, marked_xid::text AS xid FROM tracking_day_take(:t, :a)"),
                {"t": today, "a": last})).all()
            if not marks:
                break
            day = last = marks[0].day
            days += 1
            points = (await session.execute(text(
                "SELECT * FROM tracking_day_points(CAST(:u AS uuid[]), :d)"),
                {"u": [str(m.user_id) for m in marks], "d": day})).all()
        by_user: dict[str, list[Any]] = defaultdict(list)
        for p in points:
            by_user[str(p.user_id)].append(p)
        for m in marks:
            rows = by_user.get(str(m.user_id), [])
            fixes = [domain.Fix(r.recorded_at, float(r.lat), float(r.lng),
                                None if r.accuracy_m is None else float(r.accuracy_m)) for r in rows]
            kept, _ = domain.route_fixes(fixes)
            # the office of the last point that has one (code review CR-8)
            office = next((r.org_unit_id for r in reversed(rows) if r.org_unit_id), None)
            try:
                async with async_session_factory() as session, session.begin():
                    await _system(session)
                    await session.execute(text(
                        "SELECT tracking_day_save(CAST(:u AS uuid), :d, CAST(:o AS uuid), :km, :n, :k, :mk, CAST(CAST(:x AS text) AS xid8))"),
                        {"u": str(m.user_id), "d": day, "o": None if office is None else str(office),
                         "km": domain.km(domain.distance_m(kept)), "n": len(rows), "k": len(kept),
                         "mk": sum(1 for r in rows if r.is_mock), "x": m.xid})
                saved += 1
            except Exception as exc:   # one person's day never stops everyone's (CR-1)
                failed += 1
                log.error("tracking.day_km_failed", user_id=str(m.user_id), day=day.isoformat(),
                          error=type(exc).__name__)
    if saved or failed:
        log.info("tracking.day_km", saved=saved, failed=failed, days=days)
    return saved

