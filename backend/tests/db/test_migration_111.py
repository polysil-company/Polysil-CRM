"""Migration 111 (ISS-256): partner_names() and user_open_leads_bulk() return what they
did before, without a visibility check on every lead. Every test runs in the `db`
fixture's transaction and is rolled back."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db import test_migration_013 as m13
from tests.db.conftest import Fixtures

pytestmark = [pytest.mark.db]

FILE = Path(__file__).resolve().parents[2] / "api/db/migrations/versions/111_slow_lookups.py"
SIGS = ("partner_names(uuid[])", "user_open_leads_bulk(uuid[])")


def _111() -> Any:
    spec = importlib.util.spec_from_file_location("m111", FILE)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _text(db: AsyncSession, sig: str) -> str:
    v = (await (await db.connection()).exec_driver_sql(
        f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()
    return (v.decode() if isinstance(v, bytes) else str(v)).replace("\r\n", "\n")


async def _run(db: AsyncSession, step: str) -> None:
    """111's own upgrade or downgrade, inside the test's transaction."""
    live = {sig: await _text(db, sig) for sig in SIGS}
    sent: list[str] = []

    class _Result:
        def __init__(self, value: str) -> None:
            self.value = value

        def scalar_one(self) -> str:
            return self.value

    class _Bind:
        def execute(self, clause: Any) -> _Result:
            return _Result(next(v for sig, v in live.items() if f"'{sig}'" in str(clause)))

    class _Op:
        def get_bind(self) -> _Bind:
            return _Bind()

        def execute(self, sql: str) -> None:
            sent.append(sql)

    m = _111()
    m.op = _Op()
    getattr(m, step)()
    assert len(sent) == len(SIGS)
    for sql in sent:
        await (await db.connection()).exec_driver_sql(sql)


async def _rows(db: AsyncSession, who: str, fn: str, ids: list[str]) -> list[tuple[Any, ...]]:
    await m13._as(db, who)
    got = sorted(tuple(str(c) for c in r) for r in (await db.execute(
        text(f"SELECT * FROM {fn}(CAST(:ids AS uuid[]))"), {"ids": ids})).all())
    await m13._as_owner(db)
    return got


async def _lead(db: AsyncSession, ids: Fixtures, owner: str, partner: str | None) -> str:
    return str((await db.execute(text(
        "INSERT INTO lead (inquiry_no, inquiry_type, mis_system_id, lead_source_id, farmer_name, mobile, "
        "territory_id, owner_user_id, owner_org_unit_id, assigned_partner_id) "
        "SELECT :no, 'commercial', (SELECT id FROM mis_system WHERE code = 'drip'), "
        "(SELECT id FROM lead_source WHERE code = 'employee'), 'F', :m, :t, u.id, u.org_unit_id, CAST(:p AS uuid) "
        "FROM app_user u WHERE u.id = CAST(:u AS uuid) RETURNING id"),
        {"no": "F111-" + uuid.uuid4().hex[:10], "m": "+9198" + f"{uuid.uuid4().int % 10**8:08d}",
         "t": ids.territory_id, "u": owner, "p": partner})).scalar_one())


async def test_111_round_trips(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    before = [await _text(db, s) for s in SIGS]
    await _run(db, "downgrade")
    down = [await _text(db, s) for s in SIGS]
    assert all(a != b for a, b in zip(before, down, strict=True))
    await _run(db, "upgrade")
    assert [await _text(db, s) for s in SIGS] == before


async def test_dealers_are_named_through_an_order_or_a_lead_as_before(db: AsyncSession, ids: Fixtures) -> None:
    """One dealer reached through an order, one through a lead alone, for the officer
    who sees them and for the manager above. The old text and the new one agree, over
    every dealer in the database."""
    w = await m13._world(db)
    await m13._order(db, w, partner=ids.dealer_id)
    await _lead(db, ids, w.officer, str(ids.distributor_id))
    everyone = [str(x) for x in (await db.execute(text("SELECT id FROM channel_partner"))).scalars()]
    pair = {str(ids.dealer_id), str(ids.distributor_id)}
    new = {who: await _rows(db, who, "partner_names", everyone) for who in (w.officer, w.dm, w.sm)}
    assert pair <= {r[0] for r in new[w.officer]}
    assert {r[0] for r in await _rows(db, w.officer, "partner_names", [str(ids.dealer_id)])} == {str(ids.dealer_id)}, \
        "only the dealers asked about"
    await _run(db, "downgrade")
    old = {who: await _rows(db, who, "partner_names", everyone) for who in new}
    assert new == old


async def test_open_leads_are_counted_as_before(db: AsyncSession, ids: Fixtures) -> None:
    w = await m13._world(db)
    for _ in range(3):
        await _lead(db, ids, w.officer, None)
    lost = await _lead(db, ids, w.officer, None)
    await db.execute(text("UPDATE lead SET deleted_at = now() WHERE id = CAST(:l AS uuid)"), {"l": lost})
    await db.execute(text(
        "INSERT INTO role_permission (role_id, module, action, scope) SELECT role_id, 'users', 'view', 'org_subtree' "
        "FROM app_user WHERE id = CAST(:u AS uuid) ON CONFLICT DO NOTHING"), {"u": w.dm})
    everyone = [str(x) for x in (await db.execute(text("SELECT id FROM app_user"))).scalars()]
    new = await _rows(db, w.dm, "user_open_leads_bulk", everyone)
    assert int(dict(new)[w.officer]) >= 3, "the deleted lead is not counted"
    await _run(db, "downgrade")
    assert await _rows(db, w.dm, "user_open_leads_bulk", everyone) == new


async def test_no_lookup_checks_every_row(db: AsyncSession) -> None:
    """The plan, not the text. A hashed subplan here is a visibility check on the whole
    table, whoever was asked about."""
    body = await _text(db, SIGS[0])
    query = body.split("AS $function$", 1)[1].split("$function$", 1)[0]
    query = query.replace("ANY(p_ids)", "ANY(ARRAY(SELECT id FROM channel_partner LIMIT 5))")
    plan = "\n".join(r[0] for r in (await db.execute(text("EXPLAIN (COSTS OFF) " + query))).all())
    assert "hashed" not in plan, plan
    for line in plan.splitlines():
        # a sequential scan of a small table filters on the dealer before the check
        if "Filter:" in line and "_visible(" in line and "partner_id" in line:
            assert line.index("partner_id") < line.index("_visible("), line
    counts = await _text(db, SIGS[1])
    assert re.search(r"AS MATERIALIZED \(.*GROUP BY l\.owner_user_id\)\s+SELECT .*authz_user_in_scope", counts, re.S)
