"""Migration 093 (FS-092): a dealer's own books, executed as the roles that touch them,
and the two mechanisms that exist only under concurrency: the per-(partner, product)
advisory lock and the invoice number's unique index.

The concurrent tests order their connections with an Event, as test_concurrency_007
does: the first signals once its statement has returned (its lock held), the second
starts only then, and the first commits a little later. They commit, so they clean up.
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import asyncio
import random
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import enter_role

pytestmark = [pytest.mark.db, pytest.mark.rls]

HOLD = 0.8
Sessions = Callable[[], AsyncSession]


@pytest.mark.parametrize("sig", [
    "partner_invoice_visible(uuid)", "partner_stock_on_hand(uuid, uuid)",
    "partner_stock_record(text, text, text, jsonb)",
    "partner_invoice_add(text, date, numeric, text, text, text)", "partner_invoice_void(uuid, text)",
    "partner_stock_on_dispatch_line()", "partner_stock_on_dispatch_void()"])
async def test_every_definer_is_pinned_and_not_public(db: AsyncSession, sig: str) -> None:
    row = (await db.execute(text(
        "SELECT p.prosecdef, p.proconfig, has_function_privilege('public', p.oid, 'EXECUTE'), "
        "has_function_privilege('app_role', p.oid, 'EXECUTE') "
        "FROM pg_proc p WHERE p.oid = CAST(:s AS regprocedure)"), {"s": sig})).one()
    assert row[0] is True and any(c.startswith("search_path=") for c in row[1]) and row[2] is False
    internal = sig.endswith("()") or sig.startswith("partner_stock_on_hand")
    assert row[3] is (not internal), "triggers and on_hand are not callable by the app (code review F-2)"


@pytest.mark.parametrize("table", ["partner_stock_movement", "partner_invoice"])
async def test_the_app_reads_and_never_writes_the_tables(db: AsyncSession, table: str) -> None:
    for verb, held in (("SELECT", True), ("INSERT", False), ("UPDATE", False), ("DELETE", False)):
        got = (await db.execute(text("SELECT has_table_privilege('app_role', :t, :v)"),
                                {"t": table, "v": verb})).scalar_one()
        assert got is held, (table, verb)


async def test_the_documents_functions_keep_every_earlier_arm(db: AsyncSession) -> None:
    """093 patches 062's and 078's live text: a re-paste from 061 would drop them."""
    src = dict((await db.execute(text(
        "SELECT proname, prosrc FROM pg_proc WHERE proname IN "
        "('record_document_refusal', 'record_document_add', 'record_document_remove', 'record_document_event')"))).all())
    assert "dealer_application_visible" in src["record_document_refusal"] and "partner_invoice_visible" in src["record_document_refusal"]
    assert "dealer_application_deposit_entry" in src["record_document_remove"] and "partner_invoice" in src["record_document_remove"]
    assert "FROM partner_invoice WHERE partner_invoice.id = p_id FOR UPDATE" in src["record_document_add"]
    assert "'channel_partner', i.partner_id" in src["record_document_event"]


# ── RLS, with no service filter in the way (code review F-1) ────────────────

async def test_each_role_reads_exactly_the_books_its_partners_reach_allows(db: AsyncSession) -> None:
    """One dealer P (district A) under distributor D, with sub-dealer S under P; dealer
    Q in district B. P has one movement and one invoice. Each caller counts P's rows
    straight from the table, so only the policy decides. Opening either policy to
    `true` turns every 0 below into 1."""
    tag = uuid.uuid4().hex[:6].upper()

    async def one(sql: str, **p: object) -> str:
        return str((await db.execute(text(sql), p)).scalar_one())

    state = await one("INSERT INTO territory (level, name, code) VALUES ('state', :n, :c) RETURNING id",
                      n=f"rls93_{tag}", c="Q" + tag[:3])
    dist_a = await one("INSERT INTO territory (level, name, parent_id) VALUES ('district', :n, CAST(:p AS uuid)) RETURNING id",
                       n=f"rls93_a_{tag}", p=state)
    dist_b = await one("INSERT INTO territory (level, name, parent_id) VALUES ('district', :n, CAST(:p AS uuid)) RETURNING id",
                       n=f"rls93_b_{tag}", p=state)
    office_a = await one("INSERT INTO org_unit (name, role_level, territory_id) VALUES (:n, 2, CAST(:t AS uuid)) RETURNING id",
                         n=f"rls93_oa_{tag}", t=dist_a)
    office_b = await one("INSERT INTO org_unit (name, role_level, territory_id) VALUES (:n, 2, CAST(:t AS uuid)) RETURNING id",
                         n=f"rls93_ob_{tag}", t=dist_b)

    async def partner(kind: str, territory: str, parent: str | None) -> str:
        return await one(
            "INSERT INTO channel_partner (partner_type, code, name, mobile, territory_id, price_tier, parent_id) "
            "VALUES (CAST(:k AS partner_type), :c, :n, :m, CAST(:t AS uuid), CAST(:tier AS channel_tier), CAST(:p AS uuid)) RETURNING id",
            k=kind, tier=kind, c=f"R{kind[:2].upper()}{uuid.uuid4().hex[:6].upper()}", n=f"{kind} {tag}",
            m="9191" + f"{random.randint(0, 10**8 - 1):08d}", t=territory, p=parent)

    d = await partner("distributor", state, None)
    p = await partner("dealer", dist_a, d)
    s = await partner("sub_dealer", dist_a, p)
    q = await partner("dealer", dist_b, None)

    async def partner_user(of: str, role: str) -> str:
        return await one(
            "INSERT INTO app_user (user_type, mobile, full_name, role_id, partner_id) "
            "SELECT 'partner_user', :m, :n, r.id, CAST(:p AS uuid) FROM role r WHERE r.code = :r RETURNING id",
            m="9190" + f"{random.randint(0, 10**8 - 1):08d}", n=f"{role} {tag}", p=of, r=role)

    async def staff(role: str, office: str) -> str:
        return await one(
            "INSERT INTO app_user (user_type, email, password_hash, full_name, role_id, org_unit_id) "
            "SELECT 'staff', :e, 'x', :n, r.id, CAST(:o AS uuid) FROM role r WHERE r.code = :r RETURNING id",
            e=f"rls93_{role}_{uuid.uuid4().hex[:6]}@polysil.in", n=f"{role} {tag}", r=role, o=office)

    readers = {
        "P's dealer": (await partner_user(p, "dealer"), 1),
        "D, P's distributor": (await partner_user(d, "distributor"), 1),
        "S, P's sub-dealer": (await partner_user(s, "sub_dealer"), 0),
        "Q, another dealer": (await partner_user(q, "dealer"), 0),
        "the DM over district A": (await staff("district_manager", office_a), 1),
        "the DM over district B": (await staff("district_manager", office_b), 0),
        "dispatch, no module row": (await staff("dispatch_manager", office_a), 0),
    }
    product = await one("SELECT id FROM product WHERE deleted_at IS NULL ORDER BY created_at LIMIT 1")
    await db.execute(text(
        "INSERT INTO partner_stock_movement (partner_id, product_id, qty, uom, kind) "
        "VALUES (CAST(:p AS uuid), CAST(:pr AS uuid), 4, 'NOS', 'adjustment')"), {"p": p, "pr": product})
    await db.execute(text(
        "INSERT INTO partner_invoice (partner_id, invoice_no, invoice_date, amount, buyer_name) "
        "VALUES (CAST(:p AS uuid), 'RLS-1', CURRENT_DATE, 10, 'Buyer')"), {"p": p})

    for who, (user, expected) in readers.items():
        await db.execute(text("SAVEPOINT reader"))
        await _as(db, user)
        stock = (await db.execute(text("SELECT count(*) FROM partner_stock_movement WHERE partner_id = CAST(:p AS uuid)"),
                                  {"p": p})).scalar_one()
        bills = (await db.execute(text("SELECT count(*) FROM partner_invoice WHERE partner_id = CAST(:p AS uuid)"),
                                  {"p": p})).scalar_one()
        await db.execute(text("ROLLBACK TO SAVEPOINT reader"))
        assert (stock, bills) == (expected, expected), who


# ── concurrency ─────────────────────────────────────────────────────────────

@dataclass
class World:
    partner: str
    dealer: str
    product: str


@pytest_asyncio.fixture
async def world(sessions: Sessions) -> AsyncIterator[World]:
    tag = uuid.uuid4().hex[:8].upper()
    s = sessions()
    partner = str((await s.execute(text(
        "INSERT INTO channel_partner (partner_type, code, name, mobile, price_tier, territory_id) "
        "SELECT 'dealer', :c, 'Concurrent Agro', :m, 'dealer', id FROM territory WHERE level = 'state' "
        "ORDER BY name LIMIT 1 RETURNING id"),
        {"c": f"PSC{tag}", "m": "9193" + f"{random.randint(0, 10**8 - 1):08d}"})).scalar_one())
    dealer = str((await s.execute(text(
        "INSERT INTO app_user (user_type, mobile, full_name, role_id, partner_id) "
        "SELECT 'partner_user', :m, 'Concurrent dealer', r.id, CAST(:p AS uuid) FROM role r WHERE r.code = 'dealer' "
        "RETURNING id"), {"m": "9192" + f"{random.randint(0, 10**8 - 1):08d}", "p": partner})).scalar_one())
    product = str((await s.execute(text(
        "INSERT INTO product (description, product_category_id, quotation_category, uom_id) "
        "SELECT CAST(:d AS citext), (SELECT id FROM product_category ORDER BY sort_order LIMIT 1), "
        "'field', (SELECT id FROM uom WHERE decimals = 0 LIMIT 1) RETURNING id"),
        {"d": f"CONCURRENT PIPE {tag}"})).scalar_one())
    await s.execute(text(
        "INSERT INTO partner_stock_movement (partner_id, product_id, qty, uom, kind, reference) "
        "VALUES (CAST(:p AS uuid), CAST(:pr AS uuid), 5, 'NOS', 'adjustment', 'Opening')"),
        {"p": partner, "pr": product})
    await s.commit()
    try:
        yield World(partner, dealer, product)
    finally:
        c = sessions()
        for stmt in ("DELETE FROM activity_event WHERE entity_type = 'channel_partner' AND entity_id = CAST(:p AS uuid)",
                     "DELETE FROM partner_invoice WHERE partner_id = CAST(:p AS uuid)",
                     "DELETE FROM partner_stock_movement WHERE partner_id = CAST(:p AS uuid)",
                     "DELETE FROM app_user WHERE id = CAST(:u AS uuid)",
                     "DELETE FROM channel_partner WHERE id = CAST(:p AS uuid)",
                     "DELETE FROM product WHERE id = CAST(:pr AS uuid)"):
            await c.execute(text(stmt), {"p": partner, "u": dealer, "pr": product})
        await c.commit()


async def _as(s: AsyncSession, user_id: str) -> None:
    await s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user_id})
    await enter_role(s, "app_role")


async def _run(s: AsyncSession, user: str, sql: str, params: dict, *, after: asyncio.Event | None,
               ready: asyncio.Event | None) -> str:
    if after is not None:
        await after.wait()
    await _as(s, user)
    try:
        await s.execute(text(sql), params)
    except DBAPIError as exc:
        await s.rollback()
        if ready is not None:
            ready.set()
        return "refused " + str(getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None))
    if ready is not None:
        ready.set()
    await asyncio.sleep(HOLD)
    await s.commit()
    return "committed"


async def test_two_sales_of_the_last_units_at_once_one_wins(sessions: Sessions, world: World) -> None:
    """5 on hand, two sales of 3: without the lock both read 5 and both commit."""
    sql = "SELECT partner_stock_record('sale', NULL, NULL, CAST(:l AS jsonb))"
    lines = {"l": f'[{{"product_id": "{world.product}", "qty": "3"}}]'}
    first = asyncio.Event()
    a, b = sessions(), sessions()
    try:
        got = await asyncio.gather(
            _run(a, world.dealer, sql, lines, after=None, ready=first),
            _run(b, world.dealer, sql, lines, after=first, ready=None))
    finally:
        await a.close()
        await b.close()
    assert got == ["committed", "refused PSKNG"]
    s = sessions()
    on_hand = (await s.execute(text("SELECT sum(qty) FROM partner_stock_movement WHERE partner_id = CAST(:p AS uuid)"),
                               {"p": world.partner})).scalar_one()
    await s.close()
    assert on_hand == 2


async def test_two_invoices_with_one_number_at_once_give_409_not_500(sessions: Sessions, world: World) -> None:
    """EC-9: the second waits on the unique index, then fails as invoice_no_taken."""
    sql = "SELECT partner_invoice_add(:n, CURRENT_DATE - 1, 100, 'Buyer', NULL, NULL)"
    first = asyncio.Event()
    a, b = sessions(), sessions()
    try:
        got = await asyncio.gather(
            _run(a, world.dealer, sql, {"n": "R-1"}, after=None, ready=first),
            _run(b, world.dealer, sql, {"n": "r-1"}, after=first, ready=None))
    finally:
        await a.close()
        await b.close()
    assert got == ["committed", "refused PSIDU"]
