# ruff: noqa: E501  (field notes and one-line figures)

"""The month's usage counts, for the usage key's holder (FS-111)."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.domain import usage as domain
from api.schemas import usage as sch
from api.services.clock import today_ist


def _z(at: dt.datetime | None) -> str | None:
    return None if at is None else at.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def month(db: AsyncSession, first: dt.date | None) -> sch.UsageMonth:
    """`first` null means the latest month with a saved day."""
    rows = (await db.execute(text("SELECT * FROM usage_month(CAST(:f AS date))"), {"f": first})).all()
    saved = [domain.DayRow(day=r.day, grp=r.grp, accounts=r.accounts, active_day=r.active_day,
                           active_month=r.active_month, peak=r.peak, peak_at=r.peak_at) for r in rows]
    if first is None:
        first = (saved[0].day if saved else today_ist()).replace(day=1)
    m = domain.month_of(first, saved)
    return sch.UsageMonth(
        month=first.strftime("%Y-%m"), complete=m.complete,
        counted_to=m.counted_to.isoformat() if m.counted_to else None,
        total_accounts=m.accounts, highest_accounts=m.highest_accounts, active_users=m.active,
        peak_online=sch.UsagePeak(people=m.peak, at=_z(m.peak_at)),
        by_type=[sch.UsageType(type=g.name, total_accounts=g.accounts, active_users=g.active)
                 for g in m.types],
        days=[sch.UsageDay(date=d.day.isoformat(), total_accounts=d.accounts, active_users=d.active_day,
                           peak_online=d.peak) for d in m.days])
