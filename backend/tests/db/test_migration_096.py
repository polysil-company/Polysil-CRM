"""Migration 096 (FS-095): the order PDF at every stage. `order_document()` is a
draft or pending order's print document for the caller; `order_print_doc()` is the
builder it shares with the render claim. Every test runs in the `db` fixture's
transaction and is rolled back. The API path is in tests/api/test_order_pdf_preview.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import enter_role
from tests.db import test_migration_013 as m13
from tests.db.conftest import Fixtures, make_partner_user
from tests.db.test_migration_016 import _claim

pytestmark = [pytest.mark.db]


async def _document(db: AsyncSession, who: str, order: str) -> dict[str, Any] | None:
    await m13._as(db, who)
    raw = (await db.execute(text("SELECT CAST(order_document(CAST(:o AS uuid)) AS text)"),
                            {"o": order})).scalar_one()
    await m13._as_owner(db)
    return None if raw is None else json.loads(raw)


@pytest.mark.parametrize(("role", "fn", "allowed"), [
    ("app_role", "order_print_doc(uuid)", False),
    ("app_anon", "order_print_doc(uuid)", False),
    ("public", "order_print_doc(uuid)", False),
    ("app_role", "order_document(uuid)", True),
    ("app_anon", "order_document(uuid)", False),
    ("public", "order_document(uuid)", False),
])
async def test_only_app_role_runs_order_document_and_nobody_the_builder(
        db: AsyncSession, role: str, fn: str, allowed: bool) -> None:
    """Plan review B-1: a new function is PUBLIC's unless revoked."""
    got = (await db.execute(text("SELECT has_function_privilege(:r, :f, 'EXECUTE')"),
                            {"r": role, "f": fn})).scalar_one()
    assert got is allowed


async def test_both_are_pinned_definers(db: AsyncSession) -> None:
    rows = (await db.execute(text(
        "SELECT proname, prosecdef, proconfig FROM pg_proc "
        "WHERE proname IN ('order_print_doc', 'order_document')"))).all()
    assert len(rows) == 2
    for r in rows:
        assert r.prosecdef and any(c.startswith("search_path=") for c in r.proconfig), r


async def test_staff_who_see_a_draft_get_the_document_with_the_remarks(db: AsyncSession) -> None:
    w = await m13._world(db)
    order = await m13._order(db, w)
    await db.execute(text("UPDATE sales_order SET remarks = 'Deliver before sowing' WHERE id = CAST(:o AS uuid)"),
                     {"o": order})
    doc = await _document(db, w.officer, order)
    assert doc is not None and doc["order"]["status"] == "draft"
    assert doc["order"]["order_no"] is None and [ln["line_no"] for ln in doc["lines"]] == [1]
    assert doc["internal"]["remarks"] == "Deliver before sowing"
    assert "remarks" not in doc["order"], "rule 9: never inside order"
    assert doc["order"]["seller_legal_name"], "a draft prints the seller from the master"


async def test_a_pending_order_carries_its_waiting_round(db: AsyncSession) -> None:
    w = await m13._world(db)
    order = await m13._order(db, w)
    await m13._submit(db, w, order)
    doc = await _document(db, w.dm, order)
    assert doc is not None and doc["order"]["status"] == "submitted" and doc["order"]["order_no"]
    (round_,) = doc["internal"]["approvals"]
    assert round_["status"] == "pending" and round_["steps"][0]["decision"] is None


async def test_a_returned_draft_prints_the_seller_from_the_master_not_its_old_snapshot(
        db: AsyncSession) -> None:
    """Plan review B-2: a rejection keeps the last submit's seller snapshot."""
    w = await m13._world(db)
    order = await m13._order(db, w)
    request = await m13._submit(db, w, order)
    step = await m13._line_step(db, w, request)
    await m13._decide(db, w.dm, step.id, "reject", "Rate too low")
    assert await m13._status(db, order) == "draft"
    await db.execute(text("UPDATE sales_order SET seller_legal_name = 'Old Seller Pvt Ltd', "
                          "seller_gstin_no = '24OLDXX0000X1Z1' WHERE id = CAST(:o AS uuid)"), {"o": order})
    master = (await db.execute(text(
        "SELECT sg.legal_name, sg.gstin::text FROM sales_order o JOIN seller_gstin sg "
        "ON sg.id = o.seller_gstin_id WHERE o.id = CAST(:o AS uuid)"), {"o": order})).one()
    doc = await _document(db, w.officer, order)
    assert doc is not None
    assert (doc["order"]["seller_legal_name"], doc["order"]["seller_gstin_no"]) == tuple(master)
    assert doc["order"]["order_no"], "the number survives the return"
    assert [r["status"] for r in doc["internal"]["approvals"]] == ["rejected"]


async def _master_moves_on(db: AsyncSession, order: str) -> tuple[str, str]:
    """The seller master changes after submit; returns the order's own snapshot."""
    snapshot = (await db.execute(text(
        "SELECT seller_legal_name, seller_gstin_no::text FROM sales_order WHERE id = CAST(:o AS uuid)"),
        {"o": order})).one()
    await db.execute(text("UPDATE seller_gstin SET legal_name = 'Renamed Master Pvt Ltd' "
                          "WHERE id = (SELECT seller_gstin_id FROM sales_order WHERE id = CAST(:o AS uuid))"),
                     {"o": order})
    assert snapshot[0] and snapshot[0] != "Renamed Master Pvt Ltd"
    return snapshot[0], snapshot[1]


async def test_a_submitted_order_prints_its_own_seller_snapshot(db: AsyncSession) -> None:
    """Code review F-4: only a draft reads the master."""
    w = await m13._world(db)
    order = await m13._order(db, w)
    await m13._submit(db, w, order)
    snapshot = await _master_moves_on(db, order)
    doc = await _document(db, w.officer, order)
    assert doc is not None
    assert (doc["order"]["seller_legal_name"], doc["order"]["seller_gstin_no"]) == snapshot


async def test_an_approved_or_cancelled_order_has_no_preview(db: AsyncSession) -> None:
    w = await m13._world(db)
    approved = await m13._approved(db, w)
    assert await _document(db, w.officer, approved) is None, "the stored copy is the PDF"
    draft = await m13._order(db, w)
    await m13._as(db, w.officer)
    await db.execute(text("SELECT order_cancel(CAST(:o AS uuid), 'not needed')"), {"o": draft})
    await m13._as_owner(db)
    assert await _document(db, w.officer, draft) is None


async def test_staff_out_of_scope_get_nothing(db: AsyncSession) -> None:
    w, elsewhere = await m13._world(db), await m13._world(db)
    order = await m13._order(db, w)
    assert await _document(db, elsewhere.dm, order) is None
    assert await _document(db, elsewhere.officer, order) is None


async def test_a_dealer_gets_its_own_draft_without_the_internal_key_and_not_anothers(
        db: AsyncSession, ids: Fixtures) -> None:
    w = await m13._world(db)
    await db.execute(text(
        "INSERT INTO role_permission (role_id, module, action, scope) VALUES "
        "(:r, 'sales_orders', 'view', 'partner_subtree') ON CONFLICT DO NOTHING"), {"r": ids.portal_role_id})
    dealer = await make_partner_user(db, ids, mobile="9198" + f"{uuid.uuid4().int % 10**8:08d}")
    sibling = str((await db.execute(text(
        "INSERT INTO channel_partner (parent_id, partner_type, code, name, territory_id, price_tier) "
        "SELECT parent_id, 'dealer', :c, 'Other Dealer', territory_id, 'dealer' FROM channel_partner "
        "WHERE id = CAST(:d AS uuid) RETURNING id"), {"c": "DLR" + uuid.uuid4().hex[:10], "d": ids.dealer_id})).scalar_one())
    own = await m13._order(db, w, partner=ids.dealer_id)
    theirs = await m13._order(db, w, partner=sibling)
    direct = await m13._order(db, w)
    doc = await _document(db, dealer, own)
    assert doc is not None and "internal" not in doc, "remarks and names are for staff"
    assert await _document(db, dealer, theirs) is None, "another dealer's draft"
    assert await _document(db, dealer, direct) is None


async def test_a_consumer_gets_nothing_even_with_a_role_that_sees_every_order(
        db: AsyncSession) -> None:
    """R-5: the consumer floor is not in order_visible. A consumer has no role, so
    order_visible alone would say no; here it holds Admin-Sales' (sales_orders view
    global), and only the consumer check stops it (code review F-3)."""
    w = await m13._world(db)
    order = await m13._order(db, w)
    assert await _document(db, w.admin, order) is not None, "the role sees the order"
    customer = (await db.execute(text(
        "INSERT INTO customer (name, mobile) VALUES ('Print Farmer', :m) RETURNING id"),
        {"m": "+9196" + f"{uuid.uuid4().int % 10**8:08d}"})).scalar_one()
    me = (await db.execute(text(
        "SELECT id FROM app_user WHERE customer_id = :c AND user_type = 'consumer'"),
        {"c": customer})).scalar_one()
    # a real consumer holds no role (005's trigger); off for this rolled-back test only,
    # as test_functions_007 does, so the role is all that would let it through
    await db.execute(text("ALTER TABLE app_user DISABLE TRIGGER trg_app_user_role_family"))
    await db.execute(text("UPDATE app_user SET role_id = (SELECT id FROM role WHERE code = 'admin_sales') "
                          "WHERE id = :u"), {"u": me})
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": str(me)})
    await enter_role(db, "app_role")
    visible = (await db.execute(text("SELECT order_visible(CAST(:o AS uuid))"), {"o": order})).scalar_one()
    assert visible, "the role alone would let it see the order"
    got = (await db.execute(text("SELECT order_document(CAST(:o AS uuid))"), {"o": order})).scalar_one()
    await m13._as_owner(db)
    assert got is None


async def test_the_claim_still_carries_every_key_through_the_shared_builder(db: AsyncSession) -> None:
    w = await m13._world(db)
    order = await m13._approved(db, w)
    await db.execute(text("UPDATE sales_order SET pdf_next_attempt_at = now() + interval '1 day' "
                          "WHERE pdf_state = 'pending' AND id <> CAST(:o AS uuid)"), {"o": order})
    snapshot = await _master_moves_on(db, order)
    doc = await _claim(db)
    assert doc is not None and doc["order"]["id"] == order
    # code review F-4: the stored copy is the seller the order was approved under
    assert (doc["order"]["seller_legal_name"], doc["order"]["seller_gstin_no"]) == snapshot
    assert set(doc) == {"lease_token", "mode", "attempt", "order", "lines", "internal"}
    assert doc["attempt"] == 1 and doc["mode"] == "both"
    o = doc["order"]
    assert o["status"] == "approved" and o["seller_legal_name"] and o["place_of_supply"]
    assert not {"remarks", "cancel_remark", "close_remark", "pdf_lease", "amend_reason"} & o.keys()
