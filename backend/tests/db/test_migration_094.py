"""Migration 094 (FS-093): `stock_count`, executed as the app, and the one mechanism
that exists only under concurrency: two counts of one product serialise on
`stock_record`'s advisory lock key, so the later count wins.

The concurrent test orders its connections with an Event, as test_migration_093
does. It commits, so the fixture cleans up.
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import enter_role

pytestmark = [pytest.mark.db, pytest.mark.rls]

HOLD = 0.8
ROOT = "73f0fdc5-8adb-50e6-b1b9-04005fe9e2ea"
Sessions = Callable[[], AsyncSession]


async def test_stock_count_is_pinned_and_only_the_app_runs_it(db: AsyncSession) -> None:
    row = (await db.execute(text(
        "SELECT p.prosecdef, p.proconfig, has_function_privilege('public', p.oid, 'EXECUTE'), "
        "has_function_privilege('app_role', p.oid, 'EXECUTE') FROM pg_proc p "
        "WHERE p.oid = CAST('stock_count(uuid, timestamptz, text, text, jsonb)' AS regprocedure)"))).one()
    assert row[0] is True and any(c.startswith("search_path=") for c in row[1])
    assert row[2] is False and row[3] is True


async def test_the_batch_kind_check_takes_stock(db: AsyncSession) -> None:
    src = (await db.execute(text(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'import_batch_kind_check'"))).scalar_one()
    assert "'stock'" in src and "'products'" in src


@dataclass
class World:
    warehouse: str
    product: str        # active, whole units
    off: str            # switched off
    dispatch: str       # a Dispatch user: stock.create
    officer: str        # a field officer: stock.view only


@pytest_asyncio.fixture
async def world(sessions: Sessions) -> AsyncIterator[World]:
    tag = uuid.uuid4().hex[:8].upper()
    s = sessions()

    async def one(sql: str, **p: object) -> str:
        return str((await s.execute(text(sql), p)).scalar_one())

    warehouse = await one("INSERT INTO warehouse (code, name) VALUES (:c, 'Count test depot') RETURNING id",
                          c=f"CT{tag}")
    products = []
    for name, active in ((f"COUNT PIPE {tag}", True), (f"COUNT FILTER {tag}", False)):
        products.append(await one(
            "INSERT INTO product (description, product_category_id, quotation_category, uom_id, is_active) "
            "SELECT CAST(:d AS citext), (SELECT id FROM product_category ORDER BY sort_order LIMIT 1), "
            "'field', (SELECT id FROM uom WHERE decimals = 0 LIMIT 1), :a RETURNING id", d=name, a=active))
    users = []
    for role in ("dispatch_manager", "field_officer"):
        users.append(await one(
            "INSERT INTO app_user (user_type, email, full_name, role_id, org_unit_id) "
            "SELECT 'staff', :e, 'Count tester', r.id, CAST(:o AS uuid) FROM role r WHERE r.code = :r RETURNING id",
            e=f"count_{role}_{tag}@polysil.in", r=role, o=ROOT))
    await s.commit()
    await s.close()
    try:
        yield World(warehouse, products[0], products[1], users[0], users[1])
    finally:
        c = sessions()
        for stmt in ("DELETE FROM stock_movement WHERE warehouse_id = CAST(:w AS uuid)",
                     "DELETE FROM app_user WHERE id = ANY(CAST(:u AS uuid[]))",
                     "DELETE FROM product WHERE id = ANY(CAST(:p AS uuid[]))",
                     "DELETE FROM warehouse WHERE id = CAST(:w AS uuid)"):
            await c.execute(text(stmt), {"w": warehouse, "u": users, "p": products})
        await c.commit()
        await c.close()


async def _as(s: AsyncSession, user_id: str) -> None:
    await s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user_id})
    await enter_role(s, "app_role")


async def _seed(sessions: Sessions, w: World, product: str, qty: int, kind: str = "receipt",
                days: int = 0) -> None:
    s = sessions()
    await s.execute(text(
        "INSERT INTO stock_movement (warehouse_id, product_id, qty, kind, created_at) "
        "VALUES (CAST(:w AS uuid), CAST(:p AS uuid), :q, CAST(:k AS stock_kind), now() - make_interval(days => :d))"),
        {"w": w.warehouse, "p": product, "q": qty, "k": kind, "d": days})
    await s.commit()
    await s.close()


COUNT = "SELECT stock_count(CAST(:w AS uuid), CAST(CAST(:b AS text) AS timestamptz), :r, :n, CAST(:l AS jsonb))"


def _lines(*pairs: tuple[str, str]) -> str:
    return json.dumps([{"product_id": p, "qty": q} for p, q in pairs])


async def _count(s: AsyncSession, w: World, *pairs: tuple[str, str], before: str | None = None) -> list[dict]:
    return list((await s.execute(text(COUNT), {
        "w": w.warehouse, "b": before, "r": "Count", "n": None, "l": _lines(*pairs)})).scalar_one())


async def _refused(s: AsyncSession, w: World, *pairs: tuple[str, str], before: str | None = None) -> str:
    try:
        async with s.begin_nested():
            await _count(s, w, *pairs, before=before)
    except DBAPIError as exc:
        return str(getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None))
    return "written"


async def test_a_count_writes_the_difference_and_skips_a_match(sessions: Sessions, world: World) -> None:
    await _seed(sessions, world, world.product, 900)
    s = sessions()
    try:
        await _as(s, world.dispatch)
        out = await _count(s, world, (world.product, "1250"))
        assert [(Decimal(str(o["qty"])), Decimal(str(o["on_hand_after"]))) for o in out] == [(350, 1250)]
        assert await _count(s, world, (world.product, "1250")) == [], "a match writes nothing"
        kind = (await s.execute(text("SELECT kind::text, reference FROM stock_movement WHERE id = CAST(:i AS uuid)"),
                                {"i": out[0]["id"]})).one()
        assert tuple(kind) == ("adjustment", "Count")
    finally:
        await s.rollback()
        await s.close()


async def test_it_refuses_what_stock_record_refuses(sessions: Sessions, world: World) -> None:
    """The validation lives in two definers now (plan review)."""
    await _seed(sessions, world, world.off, 10)
    s = sessions()
    try:
        await _as(s, world.officer)
        assert await _refused(s, world, (world.product, "5")) == "42501"
        await s.rollback()
        await _as(s, world.dispatch)
        assert await _refused(s, world, (world.product, "1.5")) == "STKPR"
        assert await _refused(s, world, (world.product, "-1")) == "STKPR"
        assert await _refused(s, world, (world.product, "100000000")) == "STKPR"
        assert await _refused(s, world, (str(uuid.uuid4()), "5")) == "STKNF"
        assert await _refused(s, world, (world.off, "12")) == "STKPI", "stock coming in on a switched-off product"
        assert await _refused(s, world, (world.off, "4")) == "written", "it can be counted down"
    finally:
        await s.rollback()
        await s.close()
    s = sessions()
    try:
        await s.execute(text("UPDATE warehouse SET is_active = false WHERE id = CAST(:w AS uuid)"), {"w": world.warehouse})
        await _as(s, world.dispatch)
        assert await _refused(s, world, (world.product, "5")) == "STKWI"
    finally:
        await s.rollback()
        await s.close()


async def test_a_count_date_keeps_later_movements_and_refuses_a_later_adjustment(
        sessions: Sessions, world: World) -> None:
    # 10,000 three days ago; 500 more came in yesterday: 10,500 now
    await _seed(sessions, world, world.product, 10000, days=3)
    await _seed(sessions, world, world.product, 500, days=1)
    s = sessions()
    try:
        await _as(s, world.dispatch)
        before = (await s.execute(text("SELECT (now() - interval '2 days')::text"))).scalar_one()
        out = await _count(s, world, (world.product, "9000"), before=before)
        # counted 9,000 two days ago against 10,000 then: 1,000 down, the later 500 stays
        assert [(Decimal(str(o["qty"])), Decimal(str(o["on_hand_after"]))) for o in out] == [(-1000, 9500)]
        # that adjustment is after the date now: a second count of the same date is refused
        assert await _refused(s, world, (world.product, "9000"), before=before) == "STKCL"
    finally:
        await s.rollback()
        await s.close()


async def _run(s: AsyncSession, user: str, sql: str, params: dict, *, after: asyncio.Event | None,
               ready: asyncio.Event | None) -> str:
    if after is not None:
        await after.wait()
    await _as(s, user)
    await s.execute(text(sql), params)
    if ready is not None:
        ready.set()
    await asyncio.sleep(HOLD)
    await s.commit()
    return "committed"


async def test_two_counts_at_once_end_at_the_later_one(sessions: Sessions, world: World) -> None:
    """Without the lock both read 900 and write +100 and +300: 1,300, not 1,200."""
    await _seed(sessions, world, world.product, 900)
    first = asyncio.Event()
    a, b = sessions(), sessions()
    params = {"w": world.warehouse, "b": None, "r": "Count", "n": None}
    try:
        got = await asyncio.gather(
            _run(a, world.dispatch, COUNT, {**params, "l": _lines((world.product, "1000"))}, after=None, ready=first),
            _run(b, world.dispatch, COUNT, {**params, "l": _lines((world.product, "1200"))}, after=first, ready=None))
    finally:
        await a.close()
        await b.close()
    assert got == ["committed", "committed"]
    s = sessions()
    on_hand = (await s.execute(text(
        "SELECT sum(qty) FROM stock_movement WHERE warehouse_id = CAST(:w AS uuid) AND product_id = CAST(:p AS uuid)"),
        {"w": world.warehouse, "p": world.product})).scalar_one()
    await s.close()
    assert on_hand == 1200


async def _seed_at(sessions: Sessions, w: World, product: str, qty: int, kind: str, at: str) -> None:
    s = sessions()
    await s.execute(text(
        "INSERT INTO stock_movement (warehouse_id, product_id, qty, kind, created_at) "
        "VALUES (CAST(:w AS uuid), CAST(:p AS uuid), :q, CAST(:k AS stock_kind), CAST(CAST(:t AS text) AS timestamptz))"),
        {"w": w.warehouse, "p": product, "q": qty, "k": kind, "t": at})
    await s.commit()
    await s.close()


async def test_the_count_date_boundary_is_exact(sessions: Sessions, world: World) -> None:
    """Code review F-1: before the cutoff is in the base; at it is after. A count of
    20 Nov has the cutoff 21 Nov 00:00 IST, as StockTarget.before gives."""
    cutoff = "2026-11-21 00:00:00+05:30"
    await _seed_at(sessions, world, world.product, 1000, "receipt", "2026-11-20 23:59:59+05:30")
    await _seed_at(sessions, world, world.product, 50, "receipt", cutoff)
    s = sessions()
    try:
        await _as(s, world.dispatch)
        out = await _count(s, world, (world.product, "1000"), before=cutoff)
        assert out == [], "the 23:59 receipt is the base; the midnight one stays on top"
    finally:
        await s.rollback()
        await s.close()
    await _seed_at(sessions, world, world.product, -10, "adjustment", cutoff)
    s = sessions()
    try:
        await _as(s, world.dispatch)
        assert await _refused(s, world, (world.product, "1000"), before=cutoff) == "STKCL"
    finally:
        await s.rollback()
        await s.close()


async def test_a_deleted_product_is_not_counted(sessions: Sessions, world: World) -> None:
    s = sessions()
    try:
        await s.execute(text("UPDATE product SET deleted_at = now() WHERE id = CAST(:p AS uuid)"), {"p": world.product})
        await _as(s, world.dispatch)
        assert await _refused(s, world, (world.product, "5")) == "STKNF"
    finally:
        await s.rollback()
        await s.close()
