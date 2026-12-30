"""Migration 103 (FS-105): a partner's lead is won only when the partner confirms.
The round trip runs in the `db` fixture's transaction and is rolled back. The
behaviour is in tests/api/test_partner_confirmed_win.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db.test_migration_110 import run_110

VERSIONS = Path(__file__).resolve().parents[2] / "api" / "db" / "migrations" / "versions"
TRIGGER_SQL = "SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE tgname = 'trg_notify_from_event'"

pytestmark = [pytest.mark.db, pytest.mark.rls]


def _103() -> Any:
    spec = importlib.util.spec_from_file_location("m103", VERSIONS / "103_partner_confirmed_win.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Result:
    def __init__(self, value: str) -> None:
        self.value = value

    def scalar_one(self) -> str:
        return self.value


class _Bind:
    """103 reads each function's live text, and the notify trigger's, before swapping
    it; they are read up front, in the test's own transaction."""

    def __init__(self, live: dict[str, str]) -> None:
        self.live = live

    def execute(self, clause: Any) -> _Result:
        q = str(clause)
        if "pg_get_triggerdef" in q:
            return _Result(self.live["trigger"])
        sig = re.search(r"pg_get_functiondef\('([^']+)'", q)
        assert sig, q
        return _Result(self.live[sig.group(1)])


class _Op:
    def __init__(self, live: dict[str, str]) -> None:
        self.sql: list[Any] = []
        self._bind = _Bind(live)

    def execute(self, sql: Any) -> None:
        self.sql.append(sql)

    def get_bind(self) -> _Bind:
        return self._bind


async def _live(db: AsyncSession) -> dict[str, str]:
    m = _103()
    conn = await db.connection()
    out: dict[str, str] = {}
    for sig, _pairs in m.PATCHES:
        # bound, so the name is looked up each time: a literal regprocedure is fixed at
        # prepare, and a function dropped and recreated since answers NULL from the cache
        v = (await conn.exec_driver_sql("SELECT pg_get_functiondef(CAST($1 AS text)::regprocedure)", (sig,))).scalar_one()
        assert v is not None, sig
        out[sig] = (v.decode() if isinstance(v, bytes) else str(v)).replace("\r\n", "\n")
    v = (await conn.exec_driver_sql(TRIGGER_SQL)).scalar_one()
    out["trigger"] = v.decode() if isinstance(v, bytes) else str(v)
    return out


async def run_103(db: AsyncSession, step: str) -> None:
    """Run 103's upgrade or downgrade inside the test's transaction, as alembic would."""
    m = _103()
    op = _Op(await _live(db))
    m.op = op
    getattr(m, step)()
    conn = await db.connection()
    for sql in op.sql:
        if isinstance(sql, str):
            await conn.exec_driver_sql(sql)
        else:
            await conn.execute(sql)


async def test_103_round_trips_and_leaves_nothing_behind(db: AsyncSession) -> None:
    """Code review F-3: every patch is in place once, the downgrade removes every trace,
    and the upgrade puts back the same text."""
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    # 110 rewrites the people_names line 103 anchors on: step it down first
    await run_110(db, "downgrade")
    m = _103()
    before = await _live(db)
    for sig, pairs in m.PATCHES:
        for _old, new in pairs:
            assert before[sig].count(new) == 1, sig
    assert before["trigger"].count(m.TRIGGER_NEW) == 1

    await run_103(db, "downgrade")
    down = await _live(db)
    for key, body in down.items():
        assert "lead_win" not in body and "win_request" not in body and "lead.win_" not in body, key
    cols = (await db.execute(text(
        "SELECT count(*) FROM information_schema.columns WHERE table_name = 'lead' "
        "AND column_name LIKE 'win_request%'"))).scalar_one()
    funcs = (await db.execute(text(
        "SELECT count(*) FROM pg_proc WHERE proname LIKE 'lead_win%'"))).scalar_one()
    guard = (await db.execute(text(
        "SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_lead_aa_win_guard'"))).scalar_one()
    assert (cols, funcs, guard) == (0, 0, 0)

    await run_103(db, "upgrade")
    assert await _live(db) == before
    await run_110(db, "upgrade")
