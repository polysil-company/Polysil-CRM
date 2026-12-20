"""FS-109 Part A (BE-039): a quotation for a dealer as the buyer, with no lead.

Built on the order tests' shop: a district with its office and staff, a product on a
farmer list at 100 and a dealer list at 90, and the dealer Shah Irrigation in the
district. Everything runs over the API as the field officer, except the dealer's
state changes, which a test makes directly as the owner.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key

shop = endpoints.shop
Shop = endpoints.Shop
AS_OF = endpoints.AS_OF

pytestmark = pytest.mark.db

Sessions = Callable[[], AsyncSession]


def _body(shop: Shop, **over: object) -> dict[str, object]:
    body: dict[str, object] = {
        "partner_id": shop.partner, "seller_gstin_id": shop.seller, "price_effective_date": AS_OF,
        "lines": [{"product_id": shop.product, "qty": "10"}],
    }
    body.update(over)
    return body


async def _new(client: httpx.AsyncClient, h: dict[str, str], body: dict[str, object]
               ) -> httpx.Response:
    return await client.post(f"{V1}/quotations", json=body, headers={**h, **_key()})


async def _made(client: httpx.AsyncClient, h: dict[str, str], body: dict[str, object]) -> dict:
    r = await _new(client, h, body)
    assert r.status_code == 201, r.text
    return r.json()["data"]


async def _post(client: httpx.AsyncClient, h: dict[str, str], path: str,
                body: dict[str, object]) -> httpx.Response:
    return await client.post(f"{V1}/quotations/{path}", json=body, headers={**h, **_key()})


async def _owner_sql(sessions: Sessions, sql: str, **params: object) -> None:
    s = sessions()
    try:
        await s.execute(text(sql), params)
        await s.commit()
    finally:
        await s.close()


def _code(r: httpx.Response) -> str:
    return str(r.json()["error"]["code"])


async def test_a_dealer_quotation_takes_the_dealer_as_party_tier_and_territory(
        client: httpx.AsyncClient, shop: Shop) -> None:
    """A1, A5 to A7: no lead; the party, the place of supply and the territory come
    from the dealer, priced at the dealer tier (90, not the farmer's 100)."""
    fo = await endpoints._as(client, shop, "field_officer")
    q = await _made(client, fo, _body(shop))
    assert q["lead"] is None and q["buyer"] == "partner"
    assert q["sales_type"] == "commercial"
    assert q["party"]["name"] == "Shah Irrigation"
    assert q["partner"]["id"] == shop.partner
    assert q["owner"]["id"] == shop.ids["field_officer"]
    assert {line["rate"] for line in q["lines"]} == {"90.00"}

    listed = (await client.get(f"{V1}/quotations", params={"buyer": "partner",
                                                           "partner_id": shop.partner},
                               headers=fo)).json()["data"]
    assert [x["id"] for x in listed] == [q["id"]] and listed[0]["buyer"] == "partner"
    farmers = (await client.get(f"{V1}/quotations", params={"buyer": "farmer",
                                                            "partner_id": shop.partner},
                                headers=fo)).json()["data"]
    assert q["id"] not in [x["id"] for x in farmers]


async def test_the_refusals_at_create(client: httpx.AsyncClient, shop: Shop,
                                      sessions: Sessions) -> None:
    fo = await endpoints._as(client, shop, "field_officer")
    no_buyer = _body(shop)
    del no_buyer["partner_id"]
    r = await _new(client, fo, no_buyer)
    assert r.status_code == 422 and _code(r) == "lead_or_partner_required", r.text
    r = await _new(client, fo, _body(shop, partner_id=None))
    assert r.status_code == 422 and _code(r) == "lead_or_partner_required", r.text
    for kind in ("subsidised", "export"):
        r = await _new(client, fo, _body(shop, sales_type=kind))
        assert r.status_code == 422 and _code(r) == "sales_type_needs_lead", (kind, r.text)

    # A5, EC-9: a record a quotation cannot store is a 422 naming the party field
    await _owner_sql(sessions, "UPDATE channel_partner SET address = :a "
                               "WHERE id = CAST(:p AS uuid)", a="x" * 600, p=shop.partner)
    r = await _new(client, fo, _body(shop))
    assert r.status_code == 422 and "party.address" in r.json()["error"]["fields"], r.text
    await _owner_sql(sessions, "UPDATE channel_partner SET mobile = NULL, address = NULL "
                               "WHERE id = CAST(:p AS uuid)", p=shop.partner)
    r = await _new(client, fo, _body(shop))
    assert r.status_code == 422 and "party.mobile" in r.json()["error"]["fields"], r.text
    typed = await _made(client, fo, _body(shop, party={"name": "Shah Irrigation, Gondal",
                                                       "mobile": "9876543210"}))
    assert typed["party"]["name"] == "Shah Irrigation, Gondal"

    # A3: closed is refused at create
    await _owner_sql(sessions, "UPDATE channel_partner SET is_active = false "
                               "WHERE id = CAST(:p AS uuid)", p=shop.partner)
    r = await _new(client, fo, _body(shop, party={"name": "x", "mobile": "9876543210"}))
    assert r.status_code == 422 and _code(r) == "partner_not_readable", r.text


async def test_a_dealer_outside_the_officers_area_is_refused(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """A3: the field officer reads the dealers of its own office's area only."""
    tag = uuid.uuid4().hex[:6]
    s = sessions()
    try:
        far = str((await s.execute(text(
            "INSERT INTO territory (level, name, parent_id) VALUES ('district', :n, "
            "CAST(:p AS uuid)) RETURNING id"), {"n": f"far_{tag}", "p": shop.state})).scalar_one())
        other = str((await s.execute(text(
            "INSERT INTO channel_partner (partner_type, code, name, mobile, territory_id, "
            "price_tier) VALUES ('dealer', :c, 'Far Dealer', '919800000001', CAST(:t AS uuid), "
            "'dealer') RETURNING id"), {"c": f"FAR{tag}".upper(), "t": far})).scalar_one())
        await s.commit()
    finally:
        await s.close()
    try:
        fo = await endpoints._as(client, shop, "field_officer")
        r = await _new(client, fo, _body(shop, partner_id=other))
        assert r.status_code == 422 and _code(r) == "partner_not_readable", r.text
    finally:
        await _owner_sql(sessions, "DELETE FROM channel_partner WHERE id = CAST(:p AS uuid)",
                         p=other)
        await _owner_sql(sessions, "DELETE FROM territory WHERE id = CAST(:t AS uuid)", t=far)


async def test_the_buyer_is_fixed_and_the_type_stays_commercial_or_industrial(
        client: httpx.AsyncClient, shop: Shop) -> None:
    fo = await endpoints._as(client, shop, "field_officer")
    q = await _made(client, fo, _body(shop))
    url = f"{V1}/quotations/{q['id']}"
    for change in ({"partner_id": None}, {"partner_id": str(uuid.uuid4())}):
        r = await client.patch(url, json=change, headers={**fo, **_key()})
        assert r.status_code == 422 and _code(r) == "buyer_fixed", (change, r.text)
    r = await client.patch(url, json={"sales_type": "export"}, headers={**fo, **_key()})
    assert r.status_code == 422 and _code(r) == "sales_type_needs_lead", r.text
    r = await client.patch(url, json={"partner_id": shop.partner.upper(), "terms": "30 days"},
                           headers={**fo, **_key()})
    assert r.status_code == 200 and r.json()["data"]["terms"] == "30 days", r.text
    calc = {"system_type": "drip", "installation_rate_per_ha": "2000",
            "crops": [{"crop": "Cotton", "area": "1.5", "lateral_spacing": "1.2", "lines": []}],
            "head_lines": []}
    r = await client.put(f"{url}/subsidy", json={"category_code": "general", "calculation": calc},
                         headers={**fo, **_key()})
    assert r.status_code == 422 and _code(r) == "sales_type_needs_lead", r.text


async def test_send_answer_and_revise_move_no_lead(client: httpx.AsyncClient, shop: Shop,
                                                    sessions: Sessions) -> None:
    """A9, A10, A14: numbered from the dealer's state; the events carry no lead and
    lead_stage_before null; a revision keeps the dealer and the territory."""
    fo = await endpoints._as(client, shop, "field_officer")
    q = await _made(client, fo, _body(shop))
    r = await _post(client, fo, f"{q['id']}/send", {"channel": "none"})
    assert r.status_code == 200, r.text
    sent = r.json()["data"]
    assert shop.code in sent["quote_no"], sent["quote_no"]
    r = await _post(client, fo, f"{q['id']}/transition", {"to": "negotiation"})
    assert r.status_code == 200, r.text
    dm = await endpoints._as(client, shop, "district_manager")
    r = await _post(client, dm, f"{q['id']}/revise", {"price_effective_date": AS_OF})
    assert r.status_code in (200, 201), r.text
    rev = r.json()["data"]
    assert rev["lead"] is None and rev["partner"]["id"] == shop.partner and rev["version"] == 2
    assert rev["owner"]["id"] == shop.ids["field_officer"], "A14: the source owner stays"
    s = sessions()
    try:
        events = (await s.execute(text(
            "SELECT kind, lead_id, payload->>'lead_stage_before' AS before FROM activity_event "
            "WHERE entity_type = 'quotation' AND entity_id = CAST(:q AS uuid) ORDER BY id"),
            {"q": q["id"]})).all()
    finally:
        await s.close()
    kinds = [e.kind for e in events]
    assert {"quotation.created", "quotation.sent", "quotation.negotiation"} <= set(kinds), kinds
    assert all(e.lead_id is None for e in events)
    assert all(e.before is None for e in events if e.kind in ("quotation.sent",
                                                              "quotation.negotiation"))


async def test_a_closed_dealer_stops_the_quotation_but_its_draft_can_go(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """A13."""
    fo = await endpoints._as(client, shop, "field_officer")
    q = await _made(client, fo, _body(shop))
    sent = await _made(client, fo, _body(shop))
    r = await _post(client, fo, f"{sent['id']}/send", {"channel": "none"})
    assert r.status_code == 200, r.text
    accepted = await _accepted(client, fo, shop)
    await _owner_sql(sessions, "UPDATE channel_partner SET is_active = false "
                               "WHERE id = CAST(:p AS uuid)", p=shop.partner)
    r = await _post(client, fo, f"{q['id']}/send", {"channel": "none"})
    assert r.status_code == 422 and _code(r) == "partner_closed", r.text
    for path, body in ((f"{sent['id']}/transition", {"to": "accepted"}),
                       (f"{sent['id']}/revise", {"price_effective_date": AS_OF})):
        r = await _post(client, fo, path, body)
        assert r.status_code == 422 and _code(r) == "partner_closed", (path, r.text)
    r = await client.post(f"{V1}/orders", json={"quotation_ids": [accepted["id"]]},
                          headers={**fo, **_key()})
    assert r.status_code == 422 and _code(r) == "partner_closed", r.text
    admin = await endpoints._as(client, shop, "admin_sales")   # holds quotations.delete
    r = await client.request("DELETE", f"{V1}/quotations/{q['id']}", json={},
                             headers={**admin, **_key()})
    assert r.status_code in (200, 204), r.text


async def _accepted(client: httpx.AsyncClient, h: dict[str, str], shop: Shop,
                    **over: object) -> dict:
    q = await _made(client, h, _body(shop, **over))
    for path, body in (("send", {"channel": "none"}), ("transition", {"to": "accepted"})):
        r = await _post(client, h, f"{q['id']}/{path}", body)
        assert r.status_code == 200, r.text
    return dict(r.json()["data"])


async def test_an_order_from_dealer_quotations(client: httpx.AsyncClient, shop: Shop) -> None:
    """A15, A16: one quotation gives its party and owner; two with the same party
    give that party and the caller as owner; a farmer's quotation with them is
    refused."""
    fo = await endpoints._as(client, shop, "field_officer")
    one = await _accepted(client, fo, shop)
    order = await endpoints._create(client, fo, {"quotation_ids": [one["id"]]})
    assert order["lead"] is None and order["partner"]["id"] == shop.partner
    assert order["party"]["name"] == "Shah Irrigation"
    assert order["owner"]["id"] == shop.ids["field_officer"]

    a = await _accepted(client, fo, shop)
    b = await _accepted(client, fo, shop)
    dm = await endpoints._as(client, shop, "district_manager")
    order = await endpoints._create(client, dm, {"quotation_ids": [a["id"], b["id"]]})
    assert order["lead"] is None and len(order["lines"]) == 2
    assert order["party"]["name"] == "Shah Irrigation"
    assert order["owner"]["id"] == shop.ids["district_manager"], "several: the caller owns it"

    typed = await _accepted(client, fo, shop, party={"name": "Shah Irrigation, Gondal",
                                                     "mobile": "9876543210"})
    d = await _accepted(client, fo, shop)
    order = await endpoints._create(client, fo, {"quotation_ids": [typed["id"], d["id"]]})
    assert order["party"]["name"] == "Shah Irrigation", "differing parties: the dealer's record"

    farmer = await endpoints._accepted_quotation(client, shop, fo)   # a direct sale
    c = await _accepted(client, fo, shop)
    r = await client.post(f"{V1}/orders", json={"quotation_ids": [c["id"], farmer["id"]]},
                          headers={**fo, **_key()})
    assert r.status_code == 422 and _code(r) == "buyer_mixed", r.text


async def test_a_dealer_in_an_uncoded_state_is_refused_at_create(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """A9 (EC-15): refused when made, not first at send."""
    tag = uuid.uuid4().hex[:6]
    s = sessions()
    try:
        state = str((await s.execute(text(
            "INSERT INTO territory (level, name) VALUES ('state', :n) RETURNING id"),
            {"n": f"uncoded_{tag}"})).scalar_one())
        other = str((await s.execute(text(
            "INSERT INTO channel_partner (partner_type, code, name, mobile, territory_id, "
            "price_tier) VALUES ('distributor', :c, 'Uncoded Dist', '919800000002', "
            "CAST(:t AS uuid), 'distributor') RETURNING id"),
            {"c": f"UNC{tag}".upper(), "t": state})).scalar_one())
        await s.commit()
    finally:
        await s.close()
    try:
        admin = await endpoints._as(client, shop, "admin_sales")   # partners: global
        r = await _new(client, admin, _body(shop, partner_id=other))
        assert r.status_code == 422 and _code(r) == "territory_without_state_code", r.text
        assert "lead" not in r.json()["error"]["message"].lower()
    finally:
        await _owner_sql(sessions, "DELETE FROM channel_partner WHERE id = CAST(:p AS uuid)",
                         p=other)
        await _owner_sql(sessions, "DELETE FROM territory WHERE id = CAST(:t AS uuid)", t=state)


async def test_a_dealer_login_orders_only_its_own_purchase() -> None:
    """A17 (GAP-679): refused before anything is read, so no database is needed."""
    from types import SimpleNamespace

    from api.authz.predicate import Caller
    from api.errors import ValidationFailed
    from api.schemas.orders import OrderCreate
    from api.services import orders as order_service

    mine, theirs = str(uuid.uuid4()), str(uuid.uuid4())
    row = SimpleNamespace(id=uuid.uuid4(), lead_id=None, partner_id=theirs)
    distributor = Caller(str(uuid.uuid4()), None, mine, scopes={"sales_orders": "partner_subtree"},
                         user_type="partner_user")
    body = OrderCreate(order_type="commercial", quotation_ids=[str(row.id)])
    with pytest.raises(ValidationFailed) as refused:
        await order_service._from_partner_buys(None, distributor, body, [row],  # type: ignore[arg-type]
                                               [str(row.id)], None)
    assert refused.value.code == "buyer_not_you"


async def test_once_a_dealer_has_named_staff_only_they_quote_for_it(
        client: httpx.AsyncClient, shop: Shop) -> None:
    """FS-110 Part B (60.6; code review F-1, F-8): the trigger's refusal is a 403
    not_dealer_employee over the API, and a named employee goes through."""
    admin = await endpoints._as(client, shop, "admin_sales")
    fo = await endpoints._as(client, shop, "field_officer")
    draft = await _made(client, fo, _body(shop))      # before anyone is named
    r = await client.patch(f"{V1}/partners/{shop.partner}", headers={**admin, **_key()},
                           json={"employee_ids": [shop.ids["district_manager"]]})
    assert r.status_code == 200, r.text

    r = await _new(client, fo, _body(shop))
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_dealer_employee", r.text
    r = await _post(client, fo, f"{draft['id']}/send", {"channel": "none"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_dealer_employee", r.text

    dm = await endpoints._as(client, shop, "district_manager")
    r = await _new(client, dm, _body(shop))
    assert r.status_code == 201, r.text
