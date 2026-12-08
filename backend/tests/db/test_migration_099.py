"""Migration 099 (FS-098): the chosen price list columns, their grant and freeze,
and the refund limits restored (ISS-245). Every test runs in the `db` fixture's
transaction and is rolled back. The service paths are in
tests/api/test_price_list_choice.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db.conftest import Fixtures
from tests.db.test_migration_012 import _lead, _quotation

VERSIONS = Path(__file__).resolve().parents[2] / "api" / "db" / "migrations" / "versions"

pytestmark = [pytest.mark.db, pytest.mark.rls]


def _099() -> Any:
    spec = importlib.util.spec_from_file_location("m099", VERSIONS / "099_price_list_choice.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _026() -> Any:
    spec = importlib.util.spec_from_file_location("m026", VERSIONS / "026_complaint_remedies.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def test_both_documents_carry_the_column_with_its_foreign_key(db: AsyncSession) -> None:
    for table in ("quotation", "sales_order"):
        fk = (await db.execute(text(
            "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
            "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
            "WHERE c.conrelid = CAST(:t AS regclass) AND c.contype = 'f' "
            "AND a.attname = 'chosen_price_list_id'"), {"t": table})).scalar_one()
        assert "REFERENCES price_list(id)" in fk, (table, fk)


async def test_app_role_writes_the_column_of_an_order(db: AsyncSession) -> None:
    """Plan review B-1: sales_order is column-granted; without this every order
    figures write is a 403."""
    got = {p for (p,) in (await db.execute(text(
        "SELECT privilege_type FROM information_schema.column_privileges "
        "WHERE table_name = 'sales_order' AND grantee = 'app_role' "
        "AND column_name = 'chosen_price_list_id'"))).all()}
    assert {"INSERT", "UPDATE"} <= got


async def test_a_sent_quotation_cannot_change_its_choice(db: AsyncSession, ids: Fixtures) -> None:
    """012's freeze covers the new column without being told (it is not on the
    allow-list)."""
    lead = await _lead(db, ids)
    q = await _quotation(db, ids, lead, status="sent")
    # CI starts empty: a list of its own, in a window nothing else uses
    other = (await db.execute(text(
        "INSERT INTO price_list (name, channel_tier, status, effective_from, effective_to, is_provisional) "
        "VALUES ('t099 ' || gen_random_uuid(), 'farmer', 'draft', DATE '2018-01-01', DATE '2018-02-01', true) "
        "RETURNING id"))).scalar_one()
    async with db.begin_nested() as sp:
        with pytest.raises(DBAPIError) as err:
            await db.execute(text("UPDATE quotation SET chosen_price_list_id = CAST(:l AS uuid) "
                                  "WHERE id = CAST(:q AS uuid)"), {"l": str(other), "q": q})
        await sp.rollback()
    assert "23514" in str(err.value) or "cannot change" in str(err.value), err.value


async def test_a_submitted_order_cannot_change_its_choice(db: AsyncSession) -> None:
    """013's freeze: the new column is not on its allow-list."""
    body = (await db.execute(text(
        "SELECT pg_get_functiondef('refuse_submitted_order_edit()'::regprocedure)"))).scalar_one()
    assert "chosen_price_list_id" not in body
    assert "to_jsonb(OLD)" in body or "to_jsonb(old)" in body.lower()


async def test_the_refund_limits_are_026s(db: AsyncSession) -> None:
    """ISS-245: prod never got them, because 026 ran before its roles existed."""
    assert _099().REFUND_LIMITS == _026().REFUND_LIMITS
    rows = dict((await db.execute(text(
        "SELECT r.code::text, t.max_amount FROM approval_threshold t JOIN role r ON r.id = t.role_id "
        "WHERE t.doc_type = 'complaint' AND t.territory_id IS NULL AND t.deleted_at IS NULL"))).all())
    for code in ("district_manager", "state_manager", "regional_manager"):
        assert code in rows, code


async def test_the_refund_insert_leaves_an_edited_row_and_skips_a_missing_role(db: AsyncSession) -> None:
    """EC-10: an existing row keeps its edited ceiling; a role that does not exist
    inserts nothing and raises nothing."""
    m = _099()
    await db.execute(text("UPDATE approval_threshold SET max_amount = 12345 WHERE doc_type = 'complaint' "
                          "AND territory_id IS NULL AND role_id = (SELECT id FROM role WHERE code = 'district_manager')"))
    await db.execute(text("DELETE FROM approval_threshold WHERE doc_type = 'complaint' AND territory_id IS NULL "
                          "AND role_id = (SELECT id FROM role WHERE code = 'state_manager')"))
    await db.execute(text("UPDATE role SET deleted_at = now() WHERE code = 'regional_manager'"))
    await db.execute(text("DELETE FROM approval_threshold WHERE doc_type = 'complaint' AND territory_id IS NULL "
                          "AND role_id = (SELECT id FROM role WHERE code = 'regional_manager')"))
    await db.execute(text(m._refund_limits()))
    rows = dict((await db.execute(text(
        "SELECT r.code::text, t.max_amount FROM approval_threshold t JOIN role r ON r.id = t.role_id "
        "WHERE t.doc_type = 'complaint' AND t.territory_id IS NULL"))).all())
    assert rows["district_manager"] == 12345, "the edited row stays"
    assert rows["state_manager"] == 100000, "the missing row comes back"
    assert "regional_manager" not in rows, "a deleted role gets none"
