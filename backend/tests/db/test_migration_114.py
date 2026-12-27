# ruff: noqa: E501  (embedded SQL)

"""Migration 114 (FS-111): the usage counts. A bill is made from them, so each counting
rule is asserted. Everything runs in the `db` fixture's transaction and is rolled back.

The database holds other accounts, so a test compares with what the same days say
without its own people: `_save(..., skip=...)` for the baseline, then the real run."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import get_settings
from api.services.clock import IST, today_ist
from tests.db.conftest import Fixtures, _anon_role, make_partner_user, make_staff
from worker.jobs.outbox import enter_as_principal

pytestmark = [pytest.mark.db]

# the month before this one: finished, and inside the 85 days
LAST = today_ist().replace(day=1) - dt.timedelta(days=1)
FIRST = LAST.replace(day=1)
Rows = dict[tuple[dt.date, str], Any]


def _at(day: dt.date, hour: int = 12, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=IST)


def _day(n: int) -> dt.date:
    return FIRST.replace(day=n)


class Usage:
    def __init__(self, db: AsyncSession, ids: Fixtures) -> None:
        self.db, self.ids, self.made = db, ids, []

    async def staff(self, *, since: dt.datetime | None = None, active: bool = True) -> str:
        u = str(await make_staff(self.db, self.ids, email=f"{self.ids.unique('u')}{len(self.made)}@x.test", is_active=active))
        return await self._born(u, since)

    async def dealer(self, *, since: dt.datetime | None = None) -> str:
        n = f"9190{uuid.uuid4().int % 10**8:08d}"
        return await self._born(str(await make_partner_user(self.db, self.ids, mobile=n)), since)

    async def _born(self, u: str, since: dt.datetime | None) -> str:
        self.made.append(u)
        await self.db.execute(text("UPDATE app_user SET created_at = :c WHERE id = CAST(:u AS uuid)"),
                              {"c": since or _at(FIRST, 0), "u": u})
        # the fixture's own edits are not history
        await self.db.execute(text("DELETE FROM audit_log WHERE table_name = 'app_user' AND row_id = CAST(:u AS uuid)"), {"u": u})
        return u

    async def changed(self, u: str, at: dt.datetime, *sets: str) -> None:
        """One request's updates, in order, all with one time, as now() gives them."""
        seen = [str(x) for x in (await self.db.execute(text("SELECT id FROM audit_log WHERE row_id = CAST(:u AS uuid)"), {"u": u})).scalars()]
        before = (await self.db.execute(text("SELECT updated_at FROM app_user WHERE id = CAST(:u AS uuid)"), {"u": u})).scalar_one()
        for s in sets:
            await self.db.execute(text(f"UPDATE app_user SET {s} WHERE id = CAST(:u AS uuid)"), {"u": u})
        rows = (await self.db.execute(text(
            "SELECT id, old_jsonb ->> 'token_version' AS v FROM audit_log WHERE row_id = CAST(:u AS uuid) "
            "AND NOT (id = ANY(CAST(:s AS uuid[]))) ORDER BY ctid"), {"u": u, "s": seen})).all()
        assert len(rows) == len(sets)
        for i, r in enumerate(rows):
            await self.db.execute(text(
                "UPDATE audit_log SET at = :at, old_jsonb = old_jsonb || jsonb_build_object('updated_at', CAST(:w AS text)) "
                "WHERE id = :i"), {"at": at, "w": (before - dt.timedelta(days=400) if i == 0 else at).isoformat(), "i": r.id})

    async def used(self, u: str, *at: dt.datetime) -> None:
        for t in at:
            await self.db.execute(text(
                "INSERT INTO session (user_id, refresh_token_hash, family_id, token_version, issued_at, expires_at) "
                "VALUES (CAST(:u AS uuid), md5(random()::text) || md5(random()::text), gen_random_uuid(), 1, :t, "
                "CAST(:t AS timestamptz) + interval '30 days')"), {"u": u, "t": t})

    async def save(self, today: dt.date, *, skip: list[str] | None = None) -> int:
        # as the worker: app_role with the system claim, then back to read the table
        await enter_as_principal(self.db, get_settings())
        n = int((await self.db.execute(text("SELECT usage_save_days(:t, CAST(:s AS uuid[]))"),
                                       {"t": today, "s": skip or []})).scalar_one())
        await self.db.execute(text("RESET ROLE"))
        return n

    async def rows(self) -> Rows:
        return {(r.day, r.grp): r for r in (await self.db.execute(text("SELECT * FROM usage_day"))).all()}

    async def clear(self) -> None:
        await self.db.execute(text("DELETE FROM usage_day"))

    async def more(self, today: dt.date) -> tuple[Rows, Rows]:
        """(without this test's people, with them), for the same days."""
        await self.clear()
        await self.save(today, skip=self.made)
        base = await self.rows()
        await self.clear()
        await self.save(today)
        return base, await self.rows()


@pytest_asyncio.fixture
async def use(db: AsyncSession, ids: Fixtures) -> AsyncIterator[Usage]:
    yield Usage(db, ids)


def _diff(got: tuple[Rows, Rows], day: dt.date, grp: str = "all") -> tuple[int, int, int]:
    base, now = got[0][day, grp], got[1][day, grp]
    return (now.accounts - base.accounts, now.active_day - base.active_day, now.active_month - base.active_month)


async def test_accounts_and_active_users_by_type(use: Usage) -> None:
    a, b = await use.staff(), await use.staff(since=_at(_day(5), 23, 59))
    d = await use.dealer()
    # a phone and a computer, and many renewals, are one person
    await use.used(a, _at(_day(2), 9), _at(_day(2), 9, 5), _at(_day(2), 18), _at(_day(4)))
    await use.used(d, _at(_day(4)))
    got = await use.more(_day(8))
    assert _diff(got, _day(1)) == (2, 0, 0)
    assert _diff(got, _day(2)) == (2, 1, 1)
    assert _diff(got, _day(4)) == (2, 2, 2), "the month so far, not a sum of days"
    assert _diff(got, _day(5)) == (3, 0, 2), "made at 23:59 counts that day"
    assert _diff(got, _day(7), "staff") == (2, 0, 1) and _diff(got, _day(7), "dealer") == (1, 0, 1)
    assert b in use.made and (_day(8), "all") not in got[1], "today is not saved"


async def test_days_and_months_turn_at_midnight_in_india(use: Usage) -> None:
    a, b = await use.staff(since=_at(FIRST - dt.timedelta(days=3))), await use.staff(since=_at(FIRST - dt.timedelta(days=3)))
    await use.used(a, _at(FIRST) - dt.timedelta(hours=12, microseconds=1))   # 23:59:59.999999 the day before
    await use.used(b, _at(FIRST, 0), _at(FIRST, 5))                          # still the day before in UTC
    got = await use.more(_day(3))
    before = FIRST - dt.timedelta(days=1)
    if (before, "all") in got[1]:                                           # that month may be past the 85 days
        assert _diff(got, before)[1:] == (1, 1)
    assert _diff(got, FIRST)[1:] == (1, 1) and _diff(got, _day(2))[1:] == (0, 1)


async def test_a_closed_account_stops_that_day_and_still_counts_as_used(use: Usage) -> None:
    a = await use.staff()
    await use.used(a, _at(_day(2)))
    # the service bumps the token first, then deactivates: two rows with one time
    await use.changed(a, _at(_day(4)), "token_version = token_version + 1", "is_active = false")
    b = await use.staff()
    await use.changed(b, _at(_day(3)), "token_version = token_version + 1", "is_active = false")
    await use.changed(b, _at(_day(5)), "is_active = true")
    c = await use.staff()
    await use.changed(c, _at(_day(3)), "is_active = false", "deleted_at = now()")
    await use.staff(active=False)     # closed, and no history at all: never open
    got = await use.more(_day(8))
    assert [_diff(got, _day(n))[0] for n in range(1, 8)] == [3, 3, 1, 0, 1, 1, 1]
    assert _diff(got, _day(7))[2] == 1, "closed on the 4th, used on the 2nd"


async def test_the_system_accounts_and_farmers_never_count(use: Usage, db: AsyncSession) -> None:
    await use.staff()       # so the days exist on a fresh database
    others = [str(x) for x in (await db.execute(text(
        "SELECT u.id FROM app_user u JOIN role r ON r.id = u.role_id "
        "WHERE r.code IN ('system', 'intake') OR u.user_type = 'consumer' ORDER BY r.code LIMIT 40"))).scalars()]
    codes = set((await db.execute(text(
        "SELECT r.code FROM app_user u JOIN role r ON r.id = u.role_id WHERE u.id = ANY(CAST(:o AS uuid[]))"), {"o": others})).scalars())
    assert "system" in codes
    before = (await use.more(_day(3)))[1]
    assert (_day(2), "all") in before
    await db.execute(text("UPDATE app_user SET created_at = :c WHERE id = ANY(CAST(:o AS uuid[]))"), {"c": _at(FIRST, 0), "o": others})
    for u in others:
        await use.used(u, _at(_day(2)))
    after = (await use.more(_day(3)))[1]
    assert [(r.accounts, r.active_day) for k, r in sorted(before.items())] == [(r.accounts, r.active_day) for k, r in sorted(after.items())]
    assert not any(g in ("role:system", "role:intake") for _d, g in after)


async def test_the_peak_is_different_people_in_the_same_quarter_hour(use: Usage, db: AsyncSession) -> None:
    people = [await use.staff() for _ in range(3)]
    quiet = _at(_day(3), 3, 30)
    # only this test's people that day, so the peak is exact; rolled back with the rest
    await db.execute(text("DELETE FROM session WHERE issued_at >= :a AND issued_at < :b"), {"a": _at(_day(3), 0), "b": _at(_day(4), 0)})
    d = await use.dealer()
    await use.used(d, quiet, quiet + dt.timedelta(minutes=5))
    for p in people:
        await use.used(p, quiet + dt.timedelta(minutes=14, seconds=59))
    # the next quarter hour: someone counted already, and someone new
    await use.used(people[0], quiet + dt.timedelta(minutes=15))
    await use.used(await use.staff(), quiet + dt.timedelta(minutes=15))
    _base, now = await use.more(_day(4))
    got = {g: (now[_day(3), g].peak, now[_day(3), g].peak_at, now[_day(3), g].active_day) for g in ("all", "staff", "dealer")}
    assert got == {"all": (4, quiet, 5), "staff": (3, quiet, 4), "dealer": (1, quiet, 1)}


async def test_a_saved_day_never_changes_and_a_missed_night_is_filled(use: Usage, db: AsyncSession) -> None:
    a = await use.staff()
    await use.used(a, _at(_day(2)), _at(_day(6)))
    await use.clear()
    assert await use.save(_day(4)) >= 3
    kept = await use.rows()
    # a new role, a new sign-in in a saved day, and three missed nights
    await db.execute(text("UPDATE app_user SET role_id = (SELECT id FROM role WHERE code = 'qc_manager') WHERE id = CAST(:u AS uuid)"), {"u": a})
    await use.used(await use.staff(), _at(_day(2)))
    assert await use.save(_day(4)) == 0
    assert await use.save(_day(8)) == 4
    late = await use.rows()
    assert {k: late[k] for k in kept} == kept and {k[0] for k in late if k[1] == "all"} >= {_day(n) for n in range(1, 8)}
    # the 5th, filled on the 8th, does not see the 6th
    assert late[_day(5), "all"].active_day <= late[_day(5), "all"].active_month <= late[_day(6), "all"].active_month
    await use.clear()
    await use.save(_day(8))
    fresh = await use.rows()
    assert late[_day(6), "all"].active_month == fresh[_day(6), "all"].active_month, "late equals on time"


async def test_an_account_left_out_leaves_the_month_from_the_next_day(use: Usage) -> None:
    a = await use.staff()
    await use.used(a, _at(_day(2)))
    base, _now = await use.more(_day(8))
    await use.clear()
    await use.save(_day(4))
    await use.save(_day(6), skip=[a])
    rows = await use.rows()
    assert rows[_day(3), "all"].active_month == base[_day(3), "all"].active_month + 1
    assert rows[_day(4), "all"].active_month == base[_day(4), "all"].active_month


async def test_only_whole_months_with_their_records_are_started(use: Usage) -> None:
    await use.staff(since=_at(FIRST - dt.timedelta(days=200)))
    await use.clear()
    today = today_ist()
    await use.save(today)
    days = sorted({d for d, g in await use.rows() if g == "all"})
    oldest = today - dt.timedelta(days=85)
    assert days[0] == (oldest if oldest.day == 1 else (oldest.replace(day=28) + dt.timedelta(days=4)).replace(day=1))
    assert days == [days[0] + dt.timedelta(days=i) for i in range((today - days[0]).days)], "no gap, up to yesterday"


async def test_the_month_the_first_account_was_made_in_can_still_be_started(use: Usage, db: AsyncSession) -> None:
    """Nobody used the system before its first account, so that month misses nothing while
    the account's own first day is at most 85 days back. Production's first is 12 Oct."""
    back = today_ist() - dt.timedelta(days=86)
    first = (back if back.day >= 15 else back.replace(day=1) - dt.timedelta(days=1)).replace(day=15)
    await use.staff(since=_at(first))
    await db.execute(text("UPDATE app_user SET created_at = :c WHERE created_at < :c AND user_type IN ('staff', 'partner_user')"), {"c": _at(first)})
    for late, starts in ((85, first.replace(day=1)), (86, (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1))):
        await use.clear()
        await use.save(first + dt.timedelta(days=late))
        assert min(d for d, g in await use.rows() if g == "all") == starts, late


async def _refused(use: Usage, state: str, today: dt.date, skip: list[str]) -> None:
    async with use.db.begin_nested():
        with pytest.raises(DBAPIError) as err:
            async with use.db.begin_nested():
                await use.save(today, skip=skip)
    assert getattr(err.value.orig, "sqlstate", None) == state
    await use.db.execute(text("RESET ROLE"))


async def test_a_wrong_call_saves_nothing(use: Usage, db: AsyncSession) -> None:
    await use.clear()
    await _refused(use, "22023", today_ist() + dt.timedelta(days=1), [])
    await _refused(use, "22023", _day(4), ["00000000-0000-4000-8000-000000000000"])
    assert await use.rows() == {}
    # a signed-in member of staff, as the API runs them
    who = await use.staff()
    with pytest.raises(DBAPIError) as err:
        async with db.begin_nested():
            await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": who})
            await db.execute(text("SET LOCAL ROLE app_role"))
            await db.execute(text("SELECT usage_save_days(:t, '{}')"), {"t": _day(4)})
    assert getattr(err.value.orig, "sqlstate", None) == "42501" and "system principal" in str(err.value.orig)


async def test_the_pre_auth_role_reads_a_month_and_never_the_tables(use: Usage, db: AsyncSession) -> None:
    role = _anon_role()
    await use.staff()
    await use.clear()
    await use.save(_day(4))
    await db.execute(text(f"SET LOCAL ROLE {role}"))
    rows = (await db.execute(text("SELECT * FROM usage_month(CAST(:f AS date))"), {"f": FIRST})).all()
    latest = (await db.execute(text("SELECT * FROM usage_month(NULL)"))).all()
    assert {r.day for r in rows} == {_day(1), _day(2), _day(3)} and rows == latest
    assert {r.grp for r in rows} == {"all", "staff", "dealer"}, "a role with one holder would show one person"
    for table in ("usage_day", "app_user", "session"):
        with pytest.raises(DBAPIError) as err:
            async with db.begin_nested():
                await db.execute(text(f"SELECT 1 FROM {table}"))
        assert getattr(err.value.orig, "sqlstate", None) == "42501", table
    await db.execute(text("RESET ROLE"))


async def test_signed_in_staff_cannot_read_the_table(db: AsyncSession) -> None:
    for role in ("app_role", "app_anon"):
        got = (await db.execute(text("SELECT has_table_privilege(:r, 'usage_day', 'SELECT, INSERT, UPDATE, DELETE')"), {"r": role})).scalar_one()
        assert got is False, role
