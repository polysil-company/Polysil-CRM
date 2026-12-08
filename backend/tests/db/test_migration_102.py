"""Migration 102 (FS-102): a partner's deposit set per state. Every test runs in
the `db` fixture's transaction and is rolled back. The API paths are in
tests/api/test_deposit_per_state.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
import json
import re
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

VERSIONS = Path(__file__).resolve().parents[2] / "api" / "db" / "migrations" / "versions"

pytestmark = [pytest.mark.db, pytest.mark.rls]


def _102() -> Any:
    spec = importlib.util.spec_from_file_location("m102", VERSIONS / "102_deposit_per_state.py")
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
    """102 reads each function's live text once before swapping it; the bodies are
    read up front, in the test's own transaction."""

    def __init__(self, live: dict[str, str]) -> None:
        self.live = live

    def execute(self, clause: Any) -> _Result:
        sig = re.search(r"pg_get_functiondef\('([^']+)'", str(clause))
        assert sig, str(clause)
        return _Result(self.live[sig.group(1)])


class _Op:
    def __init__(self, live: dict[str, str]) -> None:
        self.sql: list[Any] = []
        self._bind = _Bind(live)

    def execute(self, sql: Any) -> None:
        self.sql.append(sql)

    def get_bind(self) -> _Bind:
        return self._bind


async def run_102(db: AsyncSession, step: str) -> None:
    """Run 102's upgrade or downgrade inside the test's transaction."""
    m = _102()
    sigs = ["app_setting_check()", m.CREATE_SIG, m.WRITE_SIG, m.GUARD_SIG, m.LOCKED_SIG, m.LOCKS_SIG]
    conn = await db.connection()
    live: dict[str, str] = {}
    for s in sigs:
        # bound, so the name is looked up each time: a literal regprocedure is fixed at
        # prepare, and a function dropped and recreated since answers NULL from the cache
        v = (await conn.exec_driver_sql("SELECT pg_get_functiondef(CAST($1 AS text)::regprocedure)", (s,))).scalar_one()
        assert v is not None, s
        # after another migration's DDL in the same transaction the driver can hand back bytes
        live[s] = v.decode() if isinstance(v, bytes) else str(v)
    op = _Op(live)
    m.op = op
    getattr(m, step)()
    for sql in op.sql:
        if isinstance(sql, str):
            await conn.exec_driver_sql(sql)
        else:
            await conn.execute(sql)


async def _as_owner(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))


async def _state(db: AsyncSession, code: str | None = None) -> tuple[str, str, str]:
    """A test state with a district under it: (code, state id, district id)."""
    await _as_owner(db)
    taken = set((await db.execute(text("SELECT upper(code::text) FROM territory WHERE code IS NOT NULL"))).scalars())
    if code is None:
        code = next(f"Q{c}" for c in "ABCDEFGHIJKLMNOPRSTUVWXYZ" if f"Q{c}" not in taken)
    st = str((await db.execute(text(
        "INSERT INTO territory (level, name, code) VALUES ('state', :n, :c) RETURNING id"),
        {"n": f"Test state {uuid.uuid4().hex[:6]}", "c": code})).scalar_one())
    dist = str((await db.execute(text(
        "INSERT INTO territory (level, name, parent_id) VALUES ('district', :n, CAST(:p AS uuid)) RETURNING id"),
        {"n": f"Test district {uuid.uuid4().hex[:6]}", "p": st})).scalar_one())
    return code, st, dist


async def _set(db: AsyncSession, key: str, value: Any) -> Any:
    await db.execute(text("UPDATE app_setting SET value = CAST(:v AS jsonb) WHERE key = :k"),
                     {"v": json.dumps(value), "k": key})
    return (await db.execute(text("SELECT value FROM app_setting WHERE key = :k"), {"k": key})).scalar_one()


async def _refused(db: AsyncSession, key: str, value: Any) -> str:
    async with db.begin_nested() as sp:
        with pytest.raises(DBAPIError) as err:
            await _set(db, key, value)
        await sp.rollback()
    return str(err.value)


async def _deposit(db: AsyncSession, ptype: str, territory: str) -> tuple[Any, str]:
    row = (await db.execute(text("SELECT amount, rule FROM deposit_for(:t, CAST(:p AS uuid))"),
                            {"t": ptype, "p": territory})).one()
    return row.amount, row.rule


async def test_the_two_settings_start_empty(db: AsyncSession) -> None:
    await _as_owner(db)
    rows = (await db.execute(text(
        "SELECT key, kind, value, min, max FROM app_setting WHERE key LIKE '%deposit_by_state' ORDER BY key"))).all()
    assert [(r.key, r.kind, r.value, r.min, r.max) for r in rows] == [
        ("dealer_deposit_by_state", "state_amounts", {}, 0, 10_000_000),
        ("distributor_deposit_by_state", "state_amounts", {}, 0, 10_000_000)]


async def test_a_map_is_stored_trimmed_and_upper_case(db: AsyncSession) -> None:
    code, _, _ = await _state(db)
    stored = await _set(db, "dealer_deposit_by_state", {f" {code.lower()} ": 50000, "gj": 0})
    assert stored == {code: 50000, "GJ": 0}
    assert await _set(db, "dealer_deposit_by_state", {}) == {}


@pytest.mark.parametrize(("value", "says"), [
    ({"ZZ9": 1}, "no state ZZ9"),
    ({"gj": 1, "GJ": 2}, "listed twice"),
    ({"GJ": 50000.5}, "whole rupees"),
    ({"GJ": 50000.0}, "whole rupees"),
    ({"GJ": "50000"}, "whole rupees"),
    ({"GJ": True}, "whole rupees"),
    ({"GJ": -1}, "whole rupees"),
    ({"GJ": 10_000_001}, "whole rupees, 0 to 10000000"),
    (["GJ"], "a map of state code to amount"),
    (5, "a map of state code to amount"),
])
async def test_a_bad_map_is_refused(db: AsyncSession, value: Any, says: str) -> None:
    await _as_owner(db)
    assert says in await _refused(db, "dealer_deposit_by_state", value)


async def test_a_district_code_and_a_deleted_state_are_not_states(db: AsyncSession) -> None:
    code, st, dist = await _state(db)
    await db.execute(text("UPDATE territory SET code = 'QQ9' WHERE id = CAST(:d AS uuid)"), {"d": dist})
    assert "no state QQ9" in await _refused(db, "dealer_deposit_by_state", {"QQ9": 1})
    await db.execute(text("UPDATE territory SET deleted_at = now() WHERE id = CAST(:s AS uuid)"), {"s": st})
    assert f"no state {code}" in await _refused(db, "dealer_deposit_by_state", {code: 1})


async def test_deposit_for_reads_the_map_then_the_default(db: AsyncSession) -> None:
    code, _, dist = await _state(db)
    await _set(db, "dealer_deposit_amount", 25000)
    await _set(db, "distributor_deposit_amount", 0)
    assert await _deposit(db, "dealer", dist) == (25000, "default")
    await _set(db, "dealer_deposit_by_state", {code: 50000})
    assert await _deposit(db, "dealer", dist) == (50000, f"state:{code}")
    assert await _deposit(db, "distributor", dist) == (0, "default"), "one map per type"
    await _set(db, "dealer_deposit_by_state", {code: 0})
    assert await _deposit(db, "dealer", dist) == (0, f"state:{code}"), "0 means no deposit (GAP-645)"
    assert await _deposit(db, "dealer", str(uuid.uuid4())) == (25000, "default"), "no state above it"


async def test_a_mixed_case_code_and_a_codeless_state(db: AsyncSession) -> None:
    """EC-7 and EC-8: citext in the table, upper-case in the map; no code, the default."""
    _, _, dist = await _state(db, "Qm")
    await _set(db, "dealer_deposit_by_state", {"QM": 7000})
    assert await _deposit(db, "dealer", dist) == (7000, "state:QM")
    st = str((await db.execute(text(
        "INSERT INTO territory (level, name) VALUES ('state', 'Codeless') RETURNING id"))).scalar_one())
    d2 = str((await db.execute(text(
        "INSERT INTO territory (level, name, parent_id) VALUES ('district', 'Under codeless', CAST(:p AS uuid)) RETURNING id"),
        {"p": st})).scalar_one())
    await _set(db, "dealer_deposit_amount", 300)
    assert await _deposit(db, "dealer", d2) == (300, "default")


async def test_deposit_for_is_stable_and_granted_to_nobody(db: AsyncSession) -> None:
    """EC-5 one snapshot; EC-11 only the definers call it."""
    row = (await db.execute(text(
        "SELECT CAST(provolatile AS text) AS provolatile, prosecdef FROM pg_proc WHERE proname = 'deposit_for'"))).one()
    assert (row.provolatile, row.prosecdef) == ("s", False)
    for who in ("app_role", "app_anon", "public"):
        assert (await db.execute(text(
            f"SELECT has_function_privilege('{who}', 'deposit_for(text, uuid)', 'EXECUTE')"))).scalar_one() is False


async def test_a_listed_states_code_cannot_change_and_says_so(db: AsyncSession) -> None:
    """EC-2 and plan review R-2: the guard and both lock readers agree."""
    code, st, _ = await _state(db)
    locked = "SELECT territory_code_locked(CAST(:s AS uuid))"
    await db.execute(text("SELECT set_config('app.current_user_id', (SELECT id::text FROM app_user WHERE user_type = 'staff' LIMIT 1), true)"))
    assert (await db.execute(text(locked), {"s": st})).scalar_one() is False
    await _set(db, "distributor_deposit_by_state", {code: 1000})
    assert (await db.execute(text(locked), {"s": st})).scalar_one() is True
    assert (await db.execute(text("SELECT count(*) FROM territory_codes_locked(ARRAY[CAST(:s AS uuid)])"), {"s": st})).scalar_one() == 1
    for change in (f"'{code}X'", "NULL"):
        async with db.begin_nested() as sp:
            with pytest.raises(DBAPIError, match="listed in the deposit settings"):
                await db.execute(text(f"UPDATE territory SET code = {change} WHERE id = CAST(:s AS uuid)"), {"s": st})
            await sp.rollback()
    await db.execute(text(f"UPDATE territory SET code = '{code.lower()}' WHERE id = CAST(:s AS uuid)"), {"s": st})
    await _set(db, "distributor_deposit_by_state", {})
    await db.execute(text(f"UPDATE territory SET code = '{code}X' WHERE id = CAST(:s AS uuid)"), {"s": st})


async def test_the_migration_round_trips(db: AsyncSession) -> None:
    """EC-12: an application copied from a map keeps its amount through a downgrade."""
    code, _, dist = await _state(db)
    await _set(db, "dealer_deposit_amount", 0)
    await _set(db, "dealer_deposit_by_state", {code: 40000})
    app = str((await db.execute(text(
        "INSERT INTO dealer_application (firm_name, contact_name, mobile, territory_id, token_hash, link_expires_at, "
        "  created_by, deposit_set, deposit_due) "
        "SELECT 'Mig102', 'Mig', '919812345678', CAST(:t AS uuid), md5(random()::text), now() + interval '1 day', "
        "  (SELECT id FROM app_user WHERE user_type = 'staff' LIMIT 1), 40000, 40000 RETURNING id"),
        {"t": dist})).scalar_one())
    m = _102()
    await run_102(db, "downgrade")
    assert (await db.execute(text("SELECT count(*) FROM app_setting WHERE kind = 'state_amounts'"))).scalar_one() == 0
    assert (await db.execute(text("SELECT count(*) FROM pg_proc WHERE proname = 'deposit_for'"))).scalar_one() == 0
    check = str((await db.execute(text("SELECT pg_get_functiondef('app_setting_check()'::regprocedure)"))).scalar_one())
    assert "state_amounts" not in check and m.CHECK_ANCHOR in check.replace("\r\n", "\n")
    # F-3: every patched function is back to its text before 102
    for sig, pairs in ((m.CREATE_SIG, m.CREATE_PAIRS), (m.WRITE_SIG, m.WRITE_PAIRS), (m.GUARD_SIG, m.GUARD_PAIRS),
                       (m.LOCKED_SIG, m.LOCKED_PAIRS), (m.LOCKS_SIG, m.LOCKS_PAIRS)):
        live = (await db.execute(text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)"))).scalar_one()
        body = (live.decode() if isinstance(live, bytes) else str(live)).replace("\r\n", "\n")
        assert all(old in body and new not in body for old, new in pairs), sig
    assert "for any state not listed" not in (await db.execute(text(
        "SELECT description FROM app_setting WHERE key = 'dealer_deposit_amount'"))).scalar_one(), "F-5"
    await run_102(db, "upgrade")
    assert (await db.execute(text("SELECT deposit_set FROM dealer_application WHERE id = CAST(:a AS uuid)"),
                             {"a": app})).scalar_one() == 40000
    assert await _deposit(db, "dealer", dist) == (0, "default"), "the map went with the downgrade (R-9)"


async def test_a_code_change_waits_for_a_save_that_lists_the_state(
        sessions: Callable[[], AsyncSession]) -> None:
    """Plan review R-6, code review F-1: the save holds the state FOR SHARE, so a code
    change racing it waits instead of leaving the map naming a code that is gone."""
    setup = sessions()
    code, st, _ = await _state(setup)
    await setup.commit()
    await setup.close()
    saver, renamer = sessions(), sessions()
    try:
        await _as_owner(saver)
        await _set(saver, "dealer_deposit_by_state", {code: 1})
        await _as_owner(renamer)
        await renamer.execute(text("SELECT set_config('lock_timeout', '500ms', true)"))
        with pytest.raises(DBAPIError) as err:
            await renamer.execute(text(f"UPDATE territory SET code = '{code}X' WHERE id = CAST(:s AS uuid)"), {"s": st})
        assert getattr(err.value.orig, "sqlstate", None) == "55P03", err.value
    finally:
        await renamer.rollback()
        await saver.rollback()
        await renamer.close()
        await saver.close()
        c = sessions()
        await c.execute(text("DELETE FROM territory WHERE parent_id = CAST(:s AS uuid)"), {"s": st})
        await c.execute(text("DELETE FROM territory WHERE id = CAST(:s AS uuid)"), {"s": st})
        await c.commit()
        await c.close()
