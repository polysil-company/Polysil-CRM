"""Migration 095 (FS-094): the data step. The INSERT, the UPDATE and the CHECK run
on rows of the test's own inside the `db` fixture's transaction, rolled back. The
chain itself is covered in test_migration_013.py and test_migration_090.py.

Other tests leave territory rows behind, so each test first hides every
territory-level sales_order row (rolled back with the rest)."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from decimal import Decimal
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db.test_migration_013 import _world

pytestmark = [pytest.mark.db]

D = Decimal
_FILE = Path(__file__).resolve().parents[2] / "api/db/migrations/versions/095_order_approval_order.py"


def _m095() -> ModuleType:
    spec = importlib.util.spec_from_file_location("m095", _FILE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = _m095()
INSERT_MD = ("INSERT INTO approval_threshold (doc_type, role_id, territory_id, max_amount) "
             "SELECT 'sales_order', r.id, NULL, NULL FROM role r "
             "WHERE r.code = 'md_ceo' AND r.deleted_at IS NULL "
             "ON CONFLICT (doc_type, role_id, territory_id) DO NOTHING")
UPDATE_RM = (f"UPDATE approval_threshold SET max_amount = {M.STAND_IN} "
             "WHERE doc_type = 'sales_order' AND deleted_at IS NULL AND max_amount IS NULL "
             "AND role_id IN (SELECT id FROM role WHERE code = 'regional_manager')")


def test_the_test_runs_the_migrations_own_statements() -> None:
    """The copies above are the upgrade's text, so a change there fails here."""
    source = _FILE.read_text(encoding="utf-8")
    for line in ('"SELECT \'sales_order\', r.id, NULL, NULL FROM role r "',
                 '"WHERE doc_type = \'sales_order\' AND deleted_at IS NULL AND max_amount IS NULL "',
                 "op.execute(CHECK)"):
        assert line in source, line
    assert source.index("SET max_amount = {STAND_IN}") < source.index("op.execute(CHECK)")


async def _isolate(db: AsyncSession) -> None:
    await db.execute(text("UPDATE approval_threshold SET deleted_at = now() "
                          "WHERE doc_type = 'sales_order' AND territory_id IS NOT NULL AND deleted_at IS NULL"))


async def _row(db: AsyncSession, role: str, territory: str | None, amount: str | None) -> None:
    await db.execute(text(
        "INSERT INTO approval_threshold (doc_type, role_id, territory_id, max_amount) "
        "SELECT 'sales_order', id, CAST(:t AS uuid), :a FROM role WHERE code = :r "
        "ON CONFLICT (doc_type, role_id, territory_id) DO UPDATE SET max_amount = EXCLUDED.max_amount, "
        "deleted_at = NULL"),
        {"r": role, "t": territory, "a": None if amount is None else D(amount)})


async def _limit(db: AsyncSession, role: str, territory: str | None) -> Decimal | None:
    return (await db.execute(text(
        "SELECT t.max_amount FROM approval_threshold t JOIN role r ON r.id = t.role_id "
        "WHERE t.doc_type = 'sales_order' AND r.code = :r AND t.deleted_at IS NULL "
        "AND t.territory_id IS NOT DISTINCT FROM CAST(:t AS uuid)"), {"r": role, "t": territory})).scalar_one()


async def _upgrade(db: AsyncSession) -> None:
    await db.execute(text(INSERT_MD))
    await db.execute(text(UPDATE_RM))
    await db.execute(text(M.CHECK))


async def _refused(db: AsyncSession, words: str) -> None:
    with pytest.raises(DBAPIError) as e:
        async with db.begin_nested():
            await _upgrade(db)
    assert words in str(e.value), e.value


async def test_the_seeded_sales_ladder(db: AsyncSession) -> None:
    rows = dict((await db.execute(text(
        "SELECT r.code::text, t.max_amount FROM approval_threshold t JOIN role r ON r.id = t.role_id "
        "WHERE t.doc_type = 'sales_order' AND t.territory_id IS NULL AND t.deleted_at IS NULL "
        "AND r.code IN ('regional_manager', 'md_ceo')"))).all())
    assert rows == {"regional_manager": D("2500000.00"), "md_ceo": None}


async def test_an_unlimited_rm_takes_the_stand_in_and_a_set_one_is_kept(db: AsyncSession) -> None:
    await _isolate(db)
    a, b = await _world(db), await _world(db)
    await _row(db, "regional_manager", None, None)
    await _row(db, "regional_manager", a.state, None)
    await _row(db, "regional_manager", b.state, "4000000")
    await _upgrade(db)
    assert await _limit(db, "regional_manager", None) == D("2500000.00")
    assert await _limit(db, "regional_manager", a.state) == D("2500000.00")
    assert await _limit(db, "regional_manager", b.state) == D("4000000.00")
    assert await _limit(db, "md_ceo", None) is None


async def test_the_md_row_goes_in_once(db: AsyncSession) -> None:
    await _isolate(db)
    await _upgrade(db)
    await _upgrade(db)
    count = (await db.execute(text(
        "SELECT count(*) FROM approval_threshold t JOIN role r ON r.id = t.role_id "
        "WHERE t.doc_type = 'sales_order' AND r.code = 'md_ceo' AND t.territory_id IS NULL"))).scalar_one()
    assert count == 1


@pytest.mark.parametrize("sm", ["2500000", "2600000"])
async def test_an_sm_at_or_above_the_stand_in_refuses_an_unlimited_rm(db: AsyncSession, sm: str) -> None:
    await _isolate(db)
    w = await _world(db)
    await _row(db, "state_manager", w.state, sm)
    await _row(db, "regional_manager", w.state, None)
    await _refused(db, "would not rise")


async def test_an_sm_just_below_the_stand_in_passes(db: AsyncSession) -> None:
    await _isolate(db)
    w = await _world(db)
    await _row(db, "state_manager", w.state, "2499999.99")
    await _row(db, "regional_manager", w.state, None)
    await _upgrade(db)
    assert await _limit(db, "regional_manager", w.state) == D("2500000.00")


@pytest.mark.parametrize("role", ["state_manager", "district_manager"])
async def test_an_unlimited_lower_manager_in_a_state_is_refused(db: AsyncSession, role: str) -> None:
    """Review F-1: before 095 a state group of one unlimited role was its own top,
    and it would skip the RM and the MD."""
    await _isolate(db)
    w = await _world(db)
    await _row(db, role, w.state, None)
    await _refused(db, "only the MD may have no sales order limit")


async def test_the_limits_must_rise_as_the_chain_resolves_them(db: AsyncSession) -> None:
    """Review F-2: the SM comes from the company-wide row and the RM from the state's.
    One group each, so a same-group check misses it."""
    await _isolate(db)
    w = await _world(db)
    await db.execute(text(
        "UPDATE approval_threshold SET max_amount = 3000000 WHERE doc_type = 'sales_order' "
        "AND territory_id IS NULL AND role_id = (SELECT id FROM role WHERE code = 'state_manager')"))
    await db.execute(text(
        "UPDATE approval_threshold SET max_amount = 5000000 WHERE doc_type = 'sales_order' "
        "AND territory_id IS NULL AND role_id = (SELECT id FROM role WHERE code = 'regional_manager')"))
    await _row(db, "regional_manager", w.state, None)
    await _refused(db, "would not rise")


async def test_a_district_row_resolves_through_its_state(db: AsyncSession) -> None:
    """A district's DM above the state's SM is caught at the district."""
    await _isolate(db)
    w = await _world(db)
    await _row(db, "state_manager", w.state, "800000")
    await _row(db, "district_manager", w.district, "900000")
    await _refused(db, "would not rise")
