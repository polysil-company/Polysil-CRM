"""scripts/requeue_pdfs.py: only live quotations go back in the render queue."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
import pathlib

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db import test_migration_012 as m12
from tests.db.conftest import Fixtures

pytestmark = pytest.mark.db

_spec = importlib.util.spec_from_file_location(
    "requeue_pdfs", pathlib.Path(__file__).resolve().parents[2] / "scripts" / "requeue_pdfs.py")
assert _spec and _spec.loader
requeue_pdfs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(requeue_pdfs)


async def test_a_dead_quotation_keeps_its_failed_pdf(db: AsyncSession, ids: Fixtures) -> None:
    """PR 11 review: a re-render queues the share link, so a superseded or rejected
    quotation must not come back and message the farmer late."""
    lead = await m12._lead(db, ids)
    live = await m12._quotation(db, ids, lead, status="sent")
    old = await m12._quotation(db, ids, lead, status="sent")
    rejected = await m12._quotation(db, ids, lead, status="rejected")
    await db.execute(text("UPDATE quotation SET superseded_by_id = CAST(:n AS uuid) WHERE id = CAST(:o AS uuid)"),
                     {"n": live, "o": old})
    await db.execute(text("UPDATE quotation SET pdf_state = 'failed', pdf_attempts = 5 "
                          "WHERE id = ANY(CAST(:q AS uuid[]))"), {"q": [live, old, rejected]})
    quotations, _ = await requeue_pdfs.requeue_rows(db)
    back = {str(r.id) for r in quotations}
    assert live in back
    assert old not in back and rejected not in back


async def test_ready_orders_are_made_again_by_their_number_of_items(db: AsyncSession) -> None:
    """BE-063: both copies again; a failed, cancelled or short order is not touched, and
    one being rendered keeps its lease. The stored files stay until the new ones land."""
    from tests.db.test_migration_016 import _approved

    _, order = await _approved(db)
    items = (await db.execute(text("SELECT count(*) FROM order_line WHERE sales_order_id = CAST(:o AS uuid)"),
                              {"o": order})).scalar_one()

    async def again(n: int, **change: str) -> bool:
        put = {"pdf_state": "'ready'", "pdf_lease_until": "NULL", **change}
        await db.execute(text("UPDATE sales_order SET pdf_key = 'orders/c.pdf', pdf_internal_key = 'orders/i.pdf', "
                              "pdf_attempts = 3, pdf_internal_attempts = 5, " + ", ".join(f"{k} = {v}" for k, v in put.items())
                              + " WHERE id = CAST(:o AS uuid)"), {"o": order})
        return order in {str(r.id) for r in await requeue_pdfs.remake_order_rows(db, n)}

    assert not await again(items + 1)
    assert not await again(items, pdf_state="'failed'")
    assert not await again(items, pdf_lease_until="now() + interval '5 minutes'")
    assert not await again(items, deleted_at="now()")
    assert not await again(items, deleted_at="NULL", status="'cancelled'", cancelled_at="now()",
                           cancel_reason="'test'")
    assert await again(items, status="'approved'", cancelled_at="NULL", cancel_reason="NULL")
    row = (await db.execute(text("SELECT pdf_state, pdf_attempts + pdf_internal_attempts, pdf_key, pdf_internal_key FROM sales_order "
                                 "WHERE id = CAST(:o AS uuid)"), {"o": order})).one()
    assert tuple(row) == ("pending", 0, "orders/c.pdf", "orders/i.pdf")


async def test_a_remake_that_failed_gives_the_old_file_back(db: AsyncSession) -> None:
    """Code review F-1: five failed tries leave the order failed with both files in storage."""
    from tests.db.test_migration_016 import _approved

    _, order = await _approved(db)

    async def back(state: str, key: str | None, error: str | None) -> bool:
        await db.execute(text("UPDATE sales_order SET pdf_state = :s, pdf_key = :k, pdf_error = :e, "
                              "pdf_attempts = 5 WHERE id = CAST(:o AS uuid)"),
                         {"s": state, "k": key, "e": error, "o": order})
        return order in {str(r.id) for r in await requeue_pdfs.restore_order_rows(db)}

    assert not await back("failed", None, "NoSuchBucket"), "never had a file"
    assert not await back("pending", "orders/c.pdf", None), "waiting for its first try"
    assert await back("pending", "orders/c.pdf", "NoSuchBucket")
    assert await back("failed", "orders/c.pdf", "NoSuchBucket")
    row = (await db.execute(text("SELECT pdf_state, pdf_key, pdf_attempts, pdf_error FROM sales_order "
                                 "WHERE id = CAST(:o AS uuid)"), {"o": order})).one()
    assert tuple(row) == ("ready", "orders/c.pdf", 0, None)


async def test_an_internal_copy_that_gave_up_comes_back_and_the_customer_copy_stays(
        db: AsyncSession) -> None:
    """FS-091, plan review R-3: after a storage outage the internal copy is retried."""
    from tests.db.test_migration_016 import _approved

    _, order = await _approved(db)
    await db.execute(text("UPDATE sales_order SET pdf_state = 'ready', pdf_key = 'orders/c.pdf', "
                          "pdf_internal_key = NULL, pdf_internal_attempts = 5, "
                          "pdf_internal_error = 'NoSuchBucket' WHERE id = CAST(:o AS uuid)"),
                     {"o": order})
    _, orders = await requeue_pdfs.requeue_rows(db)
    assert order in {str(r.id) for r in orders}
    row = (await db.execute(text("SELECT pdf_state, pdf_key, pdf_internal_attempts, pdf_internal_error "
                                 "FROM sales_order WHERE id = CAST(:o AS uuid)"), {"o": order})).one()
    assert tuple(row) == ("ready", "orders/c.pdf", 0, None)
