"""Migration 104 (FS-106): each person's km per day. The round trip runs in the `db`
fixture's transaction and is rolled back. Behaviour: tests/api/test_visits_km.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

VERSIONS = Path(__file__).resolve().parents[2] / "api" / "db" / "migrations" / "versions"

pytestmark = [pytest.mark.db, pytest.mark.rls]


def _104() -> Any:
    spec = importlib.util.spec_from_file_location("m104", VERSIONS / "104_tracking_day_km.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Result:
    def __init__(self, value: str) -> None:
        self.value = value

    def scalar_one(self) -> str:
        return self.value


class _Op:
    """104 reads people_names()' live text once; it is read up front."""

    def __init__(self, live: str) -> None:
        self.sql: list[Any] = []
        self.live = live

    def execute(self, sql: Any) -> None:
        self.sql.append(sql)

    def get_bind(self) -> Any:
        op = self

        class _Bind:
            def execute(self, clause: Any) -> _Result:
                assert re.search(r"pg_get_functiondef\('people_names", str(clause)), str(clause)
                return _Result(op.live)
        return _Bind()


async def _names(db: AsyncSession) -> str:
    v = (await (await db.connection()).exec_driver_sql(
        "SELECT pg_get_functiondef('people_names(uuid[])'::regprocedure)")).scalar_one()
    return (v.decode() if isinstance(v, bytes) else str(v)).replace("\r\n", "\n")


async def run_104(db: AsyncSession, step: str) -> None:
    m = _104()
    op = _Op(await _names(db))
    m.op = op
    getattr(m, step)()
    conn = await db.connection()
    for sql in op.sql:
        await conn.exec_driver_sql(sql) if isinstance(sql, str) else await conn.execute(sql)


async def _counts(db: AsyncSession) -> tuple[int, ...]:
    q = ("SELECT (SELECT count(*) FROM pg_class WHERE relname IN ('tracking_day', 'tracking_day_dirty')),"
         " (SELECT count(*) FROM pg_proc WHERE proname LIKE 'tracking_day%'),"
         " (SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_location_point_mark_day'),"
         " (SELECT count(*) FROM information_schema.columns WHERE table_name = 'tracking_view_log' AND column_name = 'viewed_to')")
    return tuple((await db.execute(text(q))).one())


async def test_104_round_trips(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    before = await _names(db)
    assert before.count("FS-106: a tracked person") == 1
    assert await _counts(db) == (2, 4, 1, 1)
    await run_104(db, "downgrade")
    assert "tracking_day" not in await _names(db)
    assert await _counts(db) == (0, 0, 0, 0)
    await run_104(db, "upgrade")
    assert await _names(db) == before
    assert await _counts(db) == (2, 4, 1, 1)


async def test_the_view_log_takes_a_range_only_for_the_km_report(db: AsyncSession) -> None:
    """Plan review B-2: the CHECK keeps viewed_to to km_report."""
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    me = (await db.execute(text("SELECT id FROM app_user WHERE user_type = 'staff' LIMIT 1"))).scalar_one()
    await db.execute(text(
        "INSERT INTO tracking_view_log (viewer_id, subject_user_id, what, viewed_date, viewed_to) "
        "VALUES (:m, :m, 'km_report', CURRENT_DATE - 3, CURRENT_DATE)"), {"m": me})
    with pytest.raises(Exception, match="ck_tracking_view_log_range"):
        async with db.begin_nested():
            await db.execute(text(
                "INSERT INTO tracking_view_log (viewer_id, subject_user_id, what, viewed_date, viewed_to) "
                "VALUES (:m, :m, 'route', CURRENT_DATE, CURRENT_DATE)"), {"m": me})
