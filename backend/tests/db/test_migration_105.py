"""Migration 105 (FS-108): BOQ templates. Every test runs in the `db` fixture's
transaction and is rolled back. Behaviour over the API, RLS included, is in
tests/api/test_boq_templates.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz import activity

VERSIONS = Path(__file__).resolve().parents[2] / "api" / "db" / "migrations" / "versions"

pytestmark = [pytest.mark.db, pytest.mark.rls]


def _105() -> Any:
    spec = importlib.util.spec_from_file_location("m105", VERSIONS / "105_boq_templates.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Result:
    def __init__(self, value: int) -> None:
        self.value = value

    def scalar_one(self) -> int:
        return self.value


class _Op:
    """105 reads the HA unit's decimals once, after inserting it."""

    def __init__(self, decimals: int = 3) -> None:
        self.sql: list[Any] = []
        self.decimals = decimals

    def execute(self, sql: Any) -> None:
        self.sql.append(sql)

    def get_bind(self) -> Any:
        op = self

        class _Bind:
            def execute(self, clause: Any) -> _Result:
                assert "FROM uom WHERE code = 'HA'" in str(clause), str(clause)
                return _Result(op.decimals)
        return _Bind()


async def run_105(db: AsyncSession, step: str) -> None:
    m = _105()
    op = _Op()
    m.op = op
    getattr(m, step)()
    conn = await db.connection()
    for sql in op.sql:
        await conn.exec_driver_sql(sql) if isinstance(sql, str) else await conn.execute(sql)


async def _policy(db: AsyncSession) -> str:
    v = (await db.execute(text(
        "SELECT pg_get_expr(polqual, polrelid) FROM pg_policy "
        "WHERE polname = 'activity_event_sel' AND polrelid = 'activity_event'::regclass"))).scalar_one()
    return str(v)


async def _counts(db: AsyncSession) -> tuple[int, ...]:
    q = ("SELECT (SELECT count(*) FROM pg_class WHERE relname IN ('boq_template', 'boq_template_row') AND relkind = 'r'),"
         " (SELECT count(*) FROM pg_policy WHERE polname LIKE 'boq_template%'),"
         " (SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'trg_boq_template%'),"
         " (SELECT count(*) FROM uom WHERE code = 'HA' AND decimals = 3)")
    return tuple((await db.execute(text(q))).one())


async def test_105_round_trips(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    before = await _policy(db)
    assert "boq_template" in before
    # six hand policies and the consumer floor on each table
    up = await _counts(db)
    assert up[0] == 2 and up[1] >= 6 and up[2] == 3 and up[3] == 1, up
    await run_105(db, "downgrade")
    assert "boq_template" not in await _policy(db)
    assert await _counts(db) == (0, 0, 0, 0)
    await run_105(db, "upgrade")
    assert await _policy(db) == before
    assert await _counts(db) == up


async def test_the_live_activity_policy_matches_the_authz_module(db: AsyncSession) -> None:
    """105's literal is what api/authz/activity.py builds, so the drift test and the next writer agree."""
    assert _105()._activity_105() == activity.policy_sql()
    assert list(activity.ENTITY_BY_ID)[-1] == "boq_template"


async def test_a_unit_ha_with_other_decimals_stops_the_upgrade() -> None:
    m = _105()
    m.op = _Op(decimals=2)
    with pytest.raises(RuntimeError, match="2 decimals"):
        m.upgrade()


async def test_the_downgrade_keeps_ha_while_a_product_uses_it(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    ha = (await db.execute(text("SELECT id FROM uom WHERE code = 'HA'"))).scalar_one()
    used = (await db.execute(text("SELECT count(*) FROM product WHERE uom_id = :u"), {"u": ha})).scalar_one()
    if not used:
        await db.execute(text(
            "INSERT INTO product (description, product_category_id, quotation_category, uom_id) "
            "SELECT CAST('T105 fittings per hectare' AS citext), "
            "(SELECT id FROM product_category ORDER BY sort_order LIMIT 1), 'field', :u"), {"u": ha})
    await run_105(db, "downgrade")
    assert (await db.execute(text("SELECT count(*) FROM uom WHERE code = 'HA'"))).scalar_one() == 1


@pytest.mark.parametrize(("kind", "qty", "ok"), [
    ("fixed", "1", True),
    ("per_ha", "0.5", True),
    ("typed", None, True),
    ("typed", "1", False),
    ("fixed", None, False),
    ("fixed", "0", False),
    ("per_ha", "100000000", False),
])
async def test_the_row_quantity_check(db: AsyncSession, kind: str, qty: str | None, ok: bool) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    tpl = (await db.execute(text(
        "INSERT INTO boq_template (name, system_type) VALUES ('T105 check', 'drip') RETURNING id"))).scalar_one()
    product = (await db.execute(text("SELECT id FROM product LIMIT 1"))).scalar_one()
    sql = ("INSERT INTO boq_template_row (template_id, position, block, product_id, qty_kind, qty) "
           "VALUES (:t, 1, 'head', :p, :k, CAST(:q AS numeric))")
    params = {"t": tpl, "p": product, "k": kind, "q": qty}
    if ok:
        await db.execute(text(sql), params)
        return
    with pytest.raises(DBAPIError, match="ck_boq_template_row_qty"):
        async with db.begin_nested():
            await db.execute(text(sql), params)


async def test_sprinkler_templates_are_refused(db: AsyncSession) -> None:
    await db.execute(text("SELECT set_config('role', 'none', true)"))
    with pytest.raises(DBAPIError, match="ck_boq_template_system"):
        async with db.begin_nested():
            await db.execute(text("INSERT INTO boq_template (name, system_type) VALUES ('T105 sprinkler', 'sprinkler')"))
