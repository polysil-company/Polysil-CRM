"""Migration 115 (FS-118): installation, and only installation, on a subsidised document."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db.conftest import Fixtures
from tests.db.test_migration_012 import _as_owner, _lead, _quotation
from tests.db.test_migration_089 import VERSIONS, _refused

pytestmark = pytest.mark.db

_SPEC = importlib.util.spec_from_file_location("m115", VERSIONS / "115_installation_on_subsidised.py")
assert _SPEC is not None and _SPEC.loader is not None
_M115 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_M115)
_GUARD: str = _M115.GUARD

SET = ("UPDATE quotation SET installation_amount = 100, installation_slab = 5, "
       "installation_slab_chosen = false, installation_cgst = 2.50, installation_sgst = 2.50, "
       "installation_igst = 0, installation_total = 105, taxable = taxable + 100, "
       "cgst = cgst + 2.50, sgst = sgst + 2.50, total = total + 105 WHERE id = CAST(:q AS uuid)")


async def test_a_subsidised_quotation_takes_installation_and_a_sample_does_not(
        db: AsyncSession, ids: Fixtures) -> None:
    await _as_owner(db)
    q = await _quotation(db, ids, await _lead(db, ids))
    kind = "UPDATE quotation SET sales_type = CAST(:t AS quotation_sales_type) WHERE id = CAST(:q AS uuid)"
    await db.execute(text(kind), {"t": "sample", "q": q})
    await _refused(db, SET, {"q": q}, "ck_quotation_installation_type")
    await db.execute(text(kind), {"t": "subsidised", "q": q})
    await db.execute(text(SET), {"q": q})
    got = (await db.execute(text("SELECT installation_total FROM quotation WHERE id = CAST(:q AS uuid)"),
                            {"q": q})).scalar_one()
    assert str(got) == "105.00"
    # the downgrade stops here instead of failing on the old CHECK
    await _refused(db, _GUARD, {}, "115 downgrade")


@pytest.mark.parametrize("table", ["quotation", "sales_order"])
async def test_only_installation_was_opened(db: AsyncSession, table: str) -> None:
    defs = dict((await db.execute(text(
        "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid = CAST(:t AS regclass) AND conname LIKE '%\\_type'"), {"t": table})).all())
    opened = {k for k in ("freight", "installation", "fittings")
              if "subsidised" in defs[f"ck_{table}_{k}_type"]}
    assert opened == {"installation"}
    assert "NOT VALID" not in defs[f"ck_{table}_installation_type"], "validated"
