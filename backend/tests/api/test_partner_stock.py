"""FS-092 over the API: a dealer's own stock and invoices. Receipts from dispatches
and their voids, typed sales and adjustments, who reads and who may not write,
invoices with their files, and the exports."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import datetime as dt
import random
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api import test_complaints as complaints_t
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]
JPEG = complaints_t.JPEG


@dataclass
class World:
    distributor: str          # the shop dealer's parent
    distributor_user: str
    other: str                # a dealer in another district, under nobody
    other_user: str
    other_district: str
    storage: complaints_t._Counting


def _mobile() -> str:
    return "9194" + f"{random.randint(0, 10**8 - 1):08d}"


@pytest_asyncio.fixture
async def world(shop: Shop, sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[World]:
    storage = complaints_t._Counting()
    monkeypatch.setattr("api.routers.documents.get_storage", lambda *a, **k: storage)
    tag = uuid.uuid4().hex[:6].upper()
    s = sessions()
    other_district = str((await s.execute(text(
        "INSERT INTO territory (level, name, parent_id) VALUES ('district', :n, CAST(:p AS uuid)) RETURNING id"),
        {"n": f"ps_other_{tag}", "p": shop.state})).scalar_one())
    distributor = str((await s.execute(text(
        "INSERT INTO channel_partner (partner_type, code, name, mobile, territory_id, price_tier) "
        "VALUES ('distributor', :c, 'Patel Distributors', :m, CAST(:t AS uuid), 'distributor') RETURNING id"),
        {"c": f"PSD{tag}", "m": _mobile(), "t": shop.state})).scalar_one())
    await s.execute(text("UPDATE channel_partner SET parent_id = CAST(:d AS uuid) WHERE id = CAST(:p AS uuid)"),
                    {"d": distributor, "p": shop.partner})
    other = str((await s.execute(text(
        "INSERT INTO channel_partner (partner_type, code, name, mobile, territory_id, price_tier) "
        "VALUES ('dealer', :c, 'Other Agro', :m, CAST(:t AS uuid), 'dealer') RETURNING id"),
        {"c": f"PSO{tag}", "m": _mobile(), "t": other_district})).scalar_one())
    users = {}
    for partner, role in ((distributor, "distributor"), (other, "dealer")):
        users[partner] = str((await s.execute(text(
            "INSERT INTO app_user (user_type, mobile, full_name, role_id, partner_id) "
            "SELECT 'partner_user', :m, :n, r.id, CAST(:p AS uuid) FROM role r WHERE r.code = :r RETURNING id"),
            {"m": _mobile(), "n": f"{role} user", "p": partner, "r": role})).scalar_one())
    await s.commit()
    try:
        yield World(distributor, users[distributor], other, users[other], other_district, storage)
    finally:
        c = sessions()
        partners = [shop.partner, distributor, other]
        people = [*shop.ids.values(), *users.values()]
        for stmt in (
            "DELETE FROM activity_event WHERE kind IN ('document.added', 'document.removed') AND actor_id = ANY(CAST(:u AS uuid[]))",
            "DELETE FROM record_document WHERE record_type = 'partner_invoice' AND record_id IN (SELECT id FROM partner_invoice WHERE partner_id = ANY(CAST(:ps AS uuid[])))",
            "DELETE FROM partner_invoice WHERE partner_id = ANY(CAST(:ps AS uuid[]))",
            "DELETE FROM partner_stock_movement WHERE partner_id = ANY(CAST(:ps AS uuid[]))",
            "DELETE FROM activity_event WHERE entity_type = 'channel_partner' AND entity_id = ANY(CAST(:ps AS uuid[]))",
            "DELETE FROM idempotency_record WHERE user_id = ANY(CAST(:u AS uuid[]))",
            "DELETE FROM session WHERE user_id = ANY(CAST(:nu AS uuid[]))",
            "DELETE FROM app_user WHERE id = ANY(CAST(:nu AS uuid[]))",
            "UPDATE channel_partner SET parent_id = NULL WHERE id = CAST(:p AS uuid)",
            "DELETE FROM channel_partner WHERE id IN (CAST(:d AS uuid), CAST(:o AS uuid))",
            "DELETE FROM territory WHERE id = CAST(:od AS uuid)",
        ):
            await c.execute(text(stmt), {"u": people, "ps": partners, "nu": list(users.values()),
                                         "p": shop.partner, "d": distributor, "o": other, "od": other_district})
        await c.commit()


async def _partner_h(client: httpx.AsyncClient, sessions: Sessions, user_id: str) -> dict[str, str]:
    s = sessions()
    mobile = str((await s.execute(text("SELECT mobile FROM app_user WHERE id = CAST(:u AS uuid)"),
                                  {"u": user_id})).scalar_one())
    await s.close()
    await client.post(f"{V1}/auth/otp/request", json={"mobile": mobile})
    c = sessions()
    code = (await c.execute(text(
        "SELECT payload ->> 'code' FROM notification_outbox WHERE recipient = :m ORDER BY created_at DESC LIMIT 1"),
        {"m": mobile})).scalar_one()
    await c.execute(text("DELETE FROM notification_outbox WHERE recipient = :m"), {"m": mobile})
    await c.commit()
    await c.close()
    r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": mobile, "code": code})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


async def _record(client: httpx.AsyncClient, h: dict[str, str], kind: str, lines: list[tuple[str, str]],
                  reference: str | None = None, key: dict[str, str] | None = None) -> httpx.Response:
    return await client.post(f"{V1}/partner-stock/movements", headers={**h, **(key or _key())}, json={
        "kind": kind, "reference": reference, "lines": [{"product_id": p, "qty": q} for p, q in lines]})


async def _on_hand(client: httpx.AsyncClient, h: dict[str, str], partner: str | None, product: str) -> str | None:
    params = {"product_id": product, **({"partner_id": partner} if partner else {})}
    r = await client.get(f"{V1}/partner-stock", headers=h, params=params)
    assert r.status_code == 200, r.text
    rows = r.json()["data"]
    return rows[0]["on_hand"] if rows else None


async def _dispatched_order(client: httpx.AsyncClient, shop: Shop, qty: str, body: dict | None = None,
                            **over: object) -> tuple[dict, dict]:
    fo = await endpoints._as(client, shop, "field_officer")
    draft = await endpoints._create(client, fo, body or endpoints._direct(shop, qty="10", **over))
    order = await endpoints._approve_all(client, shop, await endpoints._submit(client, fo, draft["id"]))
    hd = await endpoints._as(client, shop, "dispatch_manager")
    r = await client.post(f"{V1}/orders/{order['id']}/dispatches", headers={**hd, **_key()}, json={
        "dc_no": "DC-PS", "dispatched_at": dt.datetime.now(dt.UTC).isoformat(),
        "lines": [{"order_line_id": order["lines"][0]["id"], "qty": qty}]})
    assert r.status_code == 201, r.text
    return order, r.json()["data"]


# ── receipts from dispatches ─────────────────────────────────────────────────

async def test_a_dispatch_on_the_dealers_own_order_is_a_receipt_and_a_void_reverses_it(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    order, dispatch = await _dispatched_order(client, shop, "4", partner_id=shop.partner)
    assert await _on_hand(client, dealer, None, shop.product) == "4"
    led = (await client.get(f"{V1}/partner-stock/movements", headers=dealer)).json()["data"]
    assert [(m["kind"], m["qty"], m["order"], m["dispatch_no"] is not None, m["created_by"]) for m in led] == [
        ("receipt", "4", order["order_no"], True, None)]
    # the dealer sells 3, so the void takes it below zero, and nothing stops a void
    assert (await _record(client, dealer, "sale", [(shop.product, "3")])).status_code == 201
    hd = await endpoints._as(client, shop, "dispatch_manager")
    r = await client.post(f"{V1}/dispatches/{dispatch['id']}/void", headers={**hd, **_key()}, json={"remark": "Wrong DC"})
    assert r.status_code == 200, r.text
    assert await _on_hand(client, dealer, None, shop.product) == "-3"
    kinds = [m["kind"] for m in (await client.get(f"{V1}/partner-stock/movements", headers=dealer)).json()["data"]]
    assert kinds == ["receipt_void", "sale", "receipt"]


async def test_a_direct_sale_a_farmers_order_and_a_sample_write_nothing(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    """D1 (GAP-603): each arm of the trigger's condition, one order each (code review F-4)."""
    await _dispatched_order(client, shop, "2")                       # no partner: a direct sale
    fo = await endpoints._as(client, shop, "field_officer")
    q = await endpoints._accepted_quotation(client, shop, fo, partner_id=shop.partner)
    farmer, _ = await _dispatched_order(client, shop, "2", body={"quotation_ids": [q["id"]]})
    await _dispatched_order(client, shop, "1", order_type="sample", partner_id=shop.partner)
    s = sessions()
    # the approver who answered last (dispatch) cannot see leads, so read the row itself
    row = (await s.execute(text("SELECT lead_id IS NOT NULL AS has_lead, partner_id::text FROM sales_order "
                                "WHERE id = CAST(:o AS uuid)"), {"o": farmer["id"]})).one()
    assert row.has_lead and row.partner_id == shop.partner, "a farmer's order naming the dealer"
    n = (await s.execute(text("SELECT count(*) FROM partner_stock_movement WHERE product_id = CAST(:p AS uuid)"),
                         {"p": shop.product})).scalar_one()
    await s.close()
    assert n == 0


async def test_the_void_reverses_into_the_stored_partner_even_if_the_order_moved(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    """EC-6: the order is frozen after submit; if the owner moves it anyway, the void
    still reverses where the receipt went."""
    _, dispatch = await _dispatched_order(client, shop, "5", partner_id=shop.partner)
    s = sessions()
    await s.execute(text("ALTER TABLE sales_order DISABLE TRIGGER USER"))
    await s.execute(text("UPDATE sales_order SET partner_id = CAST(:o AS uuid) WHERE id = "
                         "(SELECT sales_order_id FROM dispatch WHERE id = CAST(:d AS uuid))"),
                    {"o": world.other, "d": dispatch["id"]})
    await s.execute(text("ALTER TABLE sales_order ENABLE TRIGGER USER"))
    await s.commit()
    hd = await endpoints._as(client, shop, "dispatch_manager")
    r = await client.post(f"{V1}/dispatches/{dispatch['id']}/void", headers={**hd, **_key()}, json={"remark": "x"})
    assert r.status_code == 200, r.text
    rows = (await s.execute(text("SELECT partner_id::text, kind::text, qty FROM partner_stock_movement "
                                 "WHERE product_id = CAST(:p AS uuid) ORDER BY created_at"), {"p": shop.product})).all()
    await s.execute(text("ALTER TABLE sales_order DISABLE TRIGGER USER"))
    await s.execute(text("UPDATE sales_order SET partner_id = CAST(:p AS uuid) WHERE id = "
                         "(SELECT sales_order_id FROM dispatch WHERE id = CAST(:d AS uuid))"),
                    {"p": shop.partner, "d": dispatch["id"]})
    await s.execute(text("ALTER TABLE sales_order ENABLE TRIGGER USER"))
    await s.commit()
    await s.close()
    assert [(r.partner_id, r.kind) for r in rows] == [(shop.partner, "receipt"), (shop.partner, "receipt_void")]


# ── typed movements ─────────────────────────────────────────────────────────

async def test_a_dealer_records_an_opening_and_sales_and_is_refused_below_zero(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    r = await _record(client, dealer, "adjustment", [(shop.product, "10")], reference="Opening")
    assert r.status_code == 201, r.text
    assert r.json()["data"]["movements"][0]["on_hand_after"] == "10"
    r = await _record(client, dealer, "sale", [(shop.product, "4")], reference="INV-1")
    assert r.status_code == 201 and r.json()["data"]["movements"][0]["qty"] == "-4", r.text
    key = _key()
    r = await _record(client, dealer, "sale", [(shop.product, "7")], key=key)
    assert r.status_code == 409 and r.json()["error"]["code"] == "negative_stock", r.text
    assert "lines.0.qty" in r.json()["error"]["fields"]
    # the refusal is stored against its key: the same key replays it (EC-11)
    again = await _record(client, dealer, "sale", [(shop.product, "7")], key=key)
    assert again.status_code == 409
    r = await _record(client, dealer, "adjustment", [(shop.product, "-6")])
    assert r.status_code == 201 and r.json()["data"]["movements"][0]["on_hand_after"] == "0"


async def test_the_line_rules(client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    r = await _record(client, dealer, "adjustment", [(shop.product, "1.5")])   # the shop's unit has no decimals
    assert r.status_code == 422 and r.json()["error"]["code"] == "qty_precision", r.text
    assert "lines.0.qty" in r.json()["error"]["fields"]
    for kind, qty in (("sale", "0"), ("sale", "-2"), ("adjustment", "0")):
        r = await _record(client, dealer, kind, [(shop.product, qty)])
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error", (kind, qty, r.text)
    r = await _record(client, dealer, "adjustment", [(shop.product, "1"), (shop.product, "2")])
    assert r.status_code == 422 and "lines.1.product_id" in r.json()["error"]["fields"], r.text


async def test_a_switched_off_product_can_be_sold_but_not_taken_in(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    assert (await _record(client, dealer, "adjustment", [(shop.product, "5")])).status_code == 201
    s = sessions()
    await s.execute(text("UPDATE product SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": shop.product})
    await s.commit()
    try:
        r = await _record(client, dealer, "adjustment", [(shop.product, "1")])
        assert r.status_code == 409 and r.json()["error"]["code"] == "product_inactive", r.text
        assert (await _record(client, dealer, "sale", [(shop.product, "2")])).status_code == 201
    finally:
        await s.execute(text("UPDATE product SET is_active = true WHERE id = CAST(:p AS uuid)"), {"p": shop.product})
        await s.commit()
        await s.close()


# ── who reads, who writes ────────────────────────────────────────────────────

async def test_staff_and_the_distributor_read_and_never_write(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    assert (await _record(client, dealer, "adjustment", [(shop.product, "8")])).status_code == 201
    dm = await endpoints._as(client, shop, "district_manager")
    assert await _on_hand(client, dm, shop.partner, shop.product) == "8"
    # the recorder's name reaches a manager whose users scope does not (code review F-3)
    led = (await client.get(f"{V1}/partner-stock/movements", headers=dm, params={"partner_id": shop.partner})).json()["data"]
    assert led[0]["created_by"] == {"id": shop.ids["dealer"], "full_name": "Bhavesh Shah"}
    s = sessions()
    events = (await s.execute(text(
        "SELECT payload FROM activity_event WHERE kind = 'partner_stock.recorded' AND entity_id = CAST(:p AS uuid)"),
        {"p": shop.partner})).scalars().all()
    await s.close()
    assert events == [{"kind": "adjustment", "lines": 1}], "ids, kind and count only (rule 7, ADR-045)"
    r = await client.get(f"{V1}/partner-stock", headers=dm)
    assert r.status_code == 422 and "partner_id" in r.json()["error"]["fields"], "staff name the partner"
    assert (await _record(client, dm, "adjustment", [(shop.product, "1")])).status_code == 403
    dist = await _partner_h(client, sessions, world.distributor_user)
    assert await _on_hand(client, dist, shop.partner, shop.product) == "8", "a distributor reads its dealer"
    # a distributor's write lands in its own books, never the dealer's
    assert (await _record(client, dist, "adjustment", [(shop.product, "3")])).status_code == 201
    assert await _on_hand(client, dealer, None, shop.product) == "8"
    assert await _on_hand(client, dist, None, shop.product) == "3"


async def test_another_dealer_and_another_districts_manager_get_404(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    other = await _partner_h(client, sessions, world.other_user)
    for path in ("/partner-stock", "/partner-stock/movements", "/partner-invoices"):
        r = await client.get(f"{V1}{path}", headers=other, params={"partner_id": shop.partner})
        assert r.status_code == 404, (path, r.text)
    dm = await endpoints._as(client, shop, "district_manager")
    r = await client.get(f"{V1}/partner-stock", headers=dm, params={"partner_id": world.other})
    assert r.status_code == 404, "the other district's dealer is outside the DM's area"
    # and RLS alone hides the rows, whatever the service asks
    s = sessions()
    await s.execute(text(
        "INSERT INTO partner_stock_movement (partner_id, product_id, qty, uom, kind) "
        "SELECT CAST(:o AS uuid), CAST(:p AS uuid), 1, 'NOS', 'adjustment'"), {"o": world.other, "p": shop.product})
    await s.commit()
    await s.close()
    led = (await client.get(f"{V1}/partner-stock/movements", headers=dm, params={"partner_id": shop.partner})).json()["data"]
    assert all(m["partner"]["id"] == shop.partner for m in led)


# ── invoices ────────────────────────────────────────────────────────────────

def _invoice(no: str = "INV-101", **over: object) -> dict[str, object]:
    body: dict[str, object] = {"invoice_no": no, "invoice_date": dt.date.today().isoformat(), "amount": "11800.00",
                               "buyer_name": "Ramesh Patel", "buyer_mobile": "98765 43210"}
    body.update(over)
    return body


async def test_a_dealer_adds_finds_files_and_voids_an_invoice(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    r = await client.post(f"{V1}/partner-invoices", headers={**dealer, **_key()}, json=_invoice())
    assert r.status_code == 201, r.text
    inv = r.json()["data"]
    assert inv["buyer_mobile"] == "+919876543210" and inv["status"] == "active" and inv["file"] is None
    for no in ("inv-101", " INV-101 "):
        r = await client.post(f"{V1}/partner-invoices", headers={**dealer, **_key()}, json=_invoice(no))
        assert r.status_code == 409 and r.json()["error"]["code"] == "invoice_no_taken", (no, r.text)
    future = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    for body in (_invoice("X1", invoice_date=future), _invoice("X2", amount="0"), _invoice("X3", amount="10.005")):
        r = await client.post(f"{V1}/partner-invoices", headers={**dealer, **_key()}, json=body)
        assert r.status_code == 422, (body, r.text)
    form = {"record_type": "partner_invoice", "record_id": inv["id"], "doc_type": "invoice"}
    r = await client.post(f"{V1}/documents", headers={**dealer, **_key()}, data=form,
                          files={"file": ("inv.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 201, r.text
    bad = {**form, "doc_type": "delivery_challan"}
    r = await client.post(f"{V1}/documents", headers={**dealer, **_key()}, data=bad,
                          files={"file": ("dc.jpg", JPEG + b"x", "image/jpeg")})
    assert r.status_code == 422, r.text
    found = (await client.get(f"{V1}/partner-invoices", headers=dealer, params={"q": "ramesh"})).json()["data"]
    assert [x["id"] for x in found] == [inv["id"]] and found[0]["file"]["filename"]
    by_mobile = (await client.get(f"{V1}/partner-invoices", headers=dealer, params={"q": "43210"})).json()["data"]
    assert [x["id"] for x in by_mobile] == [inv["id"]]
    stray = (await client.get(f"{V1}/partner-invoices", headers=dealer, params={"q": "A1"})).json()["data"]
    assert stray == [], "a digit in a word does not search mobiles (code review F-6)"
    dm = await endpoints._as(client, shop, "district_manager")
    staff_view = (await client.get(f"{V1}/partner-invoices", headers=dm, params={"partner_id": shop.partner})).json()["data"]
    assert [x["id"] for x in staff_view] == [inv["id"]]
    r = await client.get(f"{V1}/documents", headers=dm, params={"record_type": "partner_invoice", "record_id": inv["id"]})
    assert r.status_code == 200 and len(r.json()["data"]) == 1, "staff read the file"
    r = await client.post(f"{V1}/documents", headers={**dm, **_key()}, data=form,
                          files={"file": ("x.jpg", JPEG + b"y", "image/jpeg")})
    assert r.status_code == 403, "staff never write a partner's books"
    other = await _partner_h(client, sessions, world.other_user)
    r = await client.post(f"{V1}/documents", headers={**other, **_key()}, data=form,
                          files={"file": ("x.jpg", JPEG + b"z", "image/jpeg")})
    assert r.status_code == 404, "another dealer cannot see the invoice"
    r = await client.post(f"{V1}/partner-invoices/{inv['id']}/void", headers={**dm, **_key()}, json={"reason": "x"})
    assert r.status_code == 403
    r = await client.post(f"{V1}/partner-invoices/{inv['id']}/void", headers={**dealer, **_key()}, json={"reason": "Typed twice"})
    assert r.status_code == 200 and r.json()["data"]["status"] == "voided", r.text
    r = await client.post(f"{V1}/partner-invoices/{inv['id']}/void", headers={**dealer, **_key()}, json={"reason": "again"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_voided"
    r = await client.post(f"{V1}/documents", headers={**dealer, **_key()}, data=form,
                          files={"file": ("late.jpg", JPEG + b"w", "image/jpeg")})
    assert r.status_code == 409 and r.json()["error"]["code"] == "record_closed", r.text
    assert (await client.get(f"{V1}/partner-invoices", headers=dealer)).json()["data"] == []
    assert len((await client.get(f"{V1}/partner-invoices", headers=dealer, params={"include_voided": "true"})).json()["data"]) == 1
    # the number is free again once voided
    r = await client.post(f"{V1}/partner-invoices", headers={**dealer, **_key()}, json=_invoice())
    assert r.status_code == 201, r.text
    s = sessions()
    events = (await s.execute(text(
        "SELECT kind, payload FROM activity_event WHERE entity_type = 'channel_partner' AND entity_id = CAST(:p AS uuid) "
        "AND kind LIKE 'partner_invoice.%' OR (kind = 'document.added' AND payload->>'record_id' = :i)"),
        {"p": shop.partner, "i": inv["id"]})).all()
    await s.close()
    assert {e.kind for e in events} == {"partner_invoice.created", "partner_invoice.voided", "document.added"}
    assert all("amount" not in e.payload and "buyer_name" not in e.payload for e in events)


async def test_a_colleague_removes_a_file_and_nobody_removes_one_after_the_void(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    s = sessions()
    colleague_id = str((await s.execute(text(
        "INSERT INTO app_user (user_type, mobile, full_name, role_id, partner_id) "
        "SELECT 'partner_user', :m, 'Colleague', r.id, CAST(:p AS uuid) FROM role r WHERE r.code = 'dealer' RETURNING id"),
        {"m": _mobile(), "p": shop.partner})).scalar_one())
    await s.commit()
    try:
        colleague = await _partner_h(client, sessions, colleague_id)
        inv = (await client.post(f"{V1}/partner-invoices", headers={**dealer, **_key()}, json=_invoice("C-1"))).json()["data"]
        form = {"record_type": "partner_invoice", "record_id": inv["id"], "doc_type": "invoice"}
        doc = (await client.post(f"{V1}/documents", headers={**dealer, **_key()}, data=form,
                                 files={"file": ("a.jpg", JPEG, "image/jpeg")})).json()["data"]
        r = await client.delete(f"{V1}/documents/{doc['id']}", headers={**colleague, **_key()})
        assert r.status_code in (200, 204), r.text
        removed = (await s.execute(text(
            "SELECT entity_type, entity_id::text FROM activity_event WHERE kind = 'document.removed' "
            "AND payload->>'document_id' = :d"), {"d": doc["id"]})).all()
        await s.commit()
        assert [tuple(x) for x in removed] == [("channel_partner", shop.partner)], "on the partner's timeline (EC-4)"
        # the colleague reads the uploader's name on the invoice (code review F-3)
        mine = (await client.get(f"{V1}/partner-invoices", headers=colleague)).json()["data"]
        assert mine[0]["created_by"]["full_name"] == "Bhavesh Shah"
        doc = (await client.post(f"{V1}/documents", headers={**dealer, **_key()}, data=form,
                                 files={"file": ("b.jpg", JPEG + b"b", "image/jpeg")})).json()["data"]
        await client.post(f"{V1}/partner-invoices/{inv['id']}/void", headers={**dealer, **_key()}, json={"reason": "x"})
        r = await client.delete(f"{V1}/documents/{doc['id']}", headers={**dealer, **_key()})
        assert r.status_code == 409 and r.json()["error"]["code"] == "record_closed", r.text
    finally:
        for stmt in ("DELETE FROM idempotency_record WHERE user_id = CAST(:u AS uuid)",
                     "DELETE FROM activity_event WHERE actor_id = CAST(:u AS uuid)",
                     "DELETE FROM session WHERE user_id = CAST(:u AS uuid)"):
            await s.execute(text(stmt), {"u": colleague_id})
        await s.execute(text("UPDATE record_document SET deleted_by = NULL WHERE deleted_by = CAST(:u AS uuid)"), {"u": colleague_id})
        await s.execute(text("DELETE FROM app_user WHERE id = CAST(:u AS uuid)"), {"u": colleague_id})
        await s.commit()
        await s.close()


# ── exports ─────────────────────────────────────────────────────────────────

async def test_the_three_exports_follow_their_lists(
        client: httpx.AsyncClient, shop: Shop, world: World, sessions: Sessions) -> None:
    dealer = await _partner_h(client, sessions, shop.ids["dealer"])
    assert (await _record(client, dealer, "adjustment", [(shop.product, "2")], reference="Opening")).status_code == 201
    await client.post(f"{V1}/partner-invoices", headers={**dealer, **_key()}, json=_invoice("E-1"))
    dm = await endpoints._as(client, shop, "district_manager")
    for path in ("/partner-stock/export", "/partner-stock/movements/export", "/partner-invoices/export"):
        r = await client.get(f"{V1}{path}", headers=dm, params={"partner_id": shop.partner, "format": "csv"})
        assert r.status_code == 200, (path, r.text)
        assert len(r.text.strip().splitlines()) == 2, (path, r.text)
        other = await _partner_h(client, sessions, world.other_user)
        r = await client.get(f"{V1}{path}", headers=other, params={"partner_id": shop.partner, "format": "csv"})
        assert r.status_code == 404, path
