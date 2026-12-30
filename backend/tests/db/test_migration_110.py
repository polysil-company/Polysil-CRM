"""Migration 110 (ISS-255): people_names() keeps its cheap column tests ahead of the
visibility calls. Every test runs in the `db` fixture's transaction and is rolled
back. What the function returns is covered by tests/db/test_migration_014.py, 018
(the task people) and 103 (the win requester); they run against this text."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = [pytest.mark.db]

VERSIONS = Path(__file__).resolve().parents[2] / "api" / "db" / "migrations" / "versions"


def _110() -> Any:
    spec = importlib.util.spec_from_file_location("m110", VERSIONS / "110_people_names_speed.py")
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
    """110 reads people_names()' live text once; it is read up front."""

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


async def names_text(db: AsyncSession) -> str:
    v = (await (await db.connection()).exec_driver_sql(
        "SELECT pg_get_functiondef('people_names(uuid[])'::regprocedure)")).scalar_one()
    return (v.decode() if isinstance(v, bytes) else str(v)).replace("\r\n", "\n")


async def run_110(db: AsyncSession, step: str) -> None:
    """Run 110's upgrade or downgrade inside the test's transaction. Migration 103's
    round trip steps 110 down first: 110 rewrites the line 103 anchors on."""
    m = _110()
    op = _Op(await names_text(db))
    m.op = op
    getattr(m, step)()
    conn = await db.connection()
    for sql in op.sql:
        await conn.exec_driver_sql(sql)


def _lead_branch(body: str) -> str:
    start = body.index("FROM lead l")
    return body[start:body.index("lead_visible(l.id)", start)]


async def test_110_round_trips(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    before = await names_text(db)
    await run_110(db, "downgrade")
    down = await names_text(db)
    assert down.count("task_visible(t.id)") == 3
    await run_110(db, "upgrade")
    assert await names_text(db) == before


async def test_the_auth_call_in_the_lead_branch_is_a_scalar_subselect(db: AsyncSession) -> None:
    """CLAUDE.md rule 8. Bare, it cost as much as lead_visible(), which then ran on
    every lead for every person asked about: 42 s on prod's 200 leads."""
    branch = _lead_branch(await names_text(db))
    assert "(SELECT app_current_partner()) IS NULL" in branch
    assert not re.search(r"(?<!SELECT )app_current_partner\(\)", branch), branch


async def test_the_task_people_are_one_branch(db: AsyncSession) -> None:
    body = await names_text(db)
    assert body.count("task_visible(t.id)") == 1
    assert "(t.assigned_to = u.id OR t.assigned_by = u.id OR t.completed_by = u.id)" in body


async def test_lead_visible_runs_only_on_the_persons_own_leads(db: AsyncSession) -> None:
    """The plan, not the text: the lead branch's filter runs the column tests first.
    Postgres evaluates a filter's ANDed clauses in the order EXPLAIN prints them."""
    body = await names_text(db)
    query = body.split("AS $function$", 1)[1].split("$function$", 1)[0]
    query = query.replace("ANY(p_ids)", "ANY(ARRAY(SELECT id FROM app_user LIMIT 5))")
    plan = "\n".join(r[0] for r in (await db.execute(text("EXPLAIN (COSTS OFF) " + query))).all())
    lead_filter = next(line for line in plan.splitlines()
                       if "Filter:" in line and "lead_visible" in line)
    # an index scan on the person's columns leaves only lead_visible in the filter
    if "owner_user_id" in lead_filter:
        assert lead_filter.index("owner_user_id") < lead_filter.index("lead_visible"), lead_filter
