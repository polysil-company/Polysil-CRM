"""A price list chosen on a quotation or an order (FS-098).

Built on the order endpoints' `shop` (a coded state, its farmer list at 100.00 and
its dealer list at 90.00, priced on 2020-06-15). The `lists` fixture adds lists in
the shop's state, so the shop's teardown removes them:

| key | scope | rate | note |
|---|---|---|---|
| C | commercial, farmer | 90.00 | the automatic winner for a commercial farmer document |
| D | commercial, dealer | 60.00 | another tier for a farmer document |
| I | industrial, farmer | 80.00 | another sale type |
| S | subsidised, farmer | 70.00 | |
| E | industrial, every tier | none | holds no product |
| F1 | commercial, every tier | 95.00 | ended 2020-06-01 |
| F2 | commercial, every tier | 96.00 | from 2020-06-01, F1's successor |
| Z | subsidised, every tier | 65.00 | switched off |
"""

# ruff: noqa: E501  (long assertions kept on one line, as the order tests do)

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import get_settings
from api.errors import ForbiddenError
from api.routers import pricing as pricing_router
from api.schemas.orders import OrderCreate, OrderLinesReplace, OrderPatch
from api.services import orders as order_service
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key
from tests.api.test_order_endpoints import AS_OF, Shop
from tests.api.test_order_partners import _as_dealer

pytestmark = pytest.mark.db

shop = endpoints.shop
__all__ = ["shop"]

Sessions = Callable[[], AsyncSession]


@dataclass
class Lists:
    shop: Shop
    ids: dict[str, str]
    names: dict[str, str]


async def _list(s: AsyncSession, shop: Shop, *, sales_type: str, tier: str | None,
                rate: str | None, frm: str = "2020-01-01", to: str = "2021-01-01",
                active: bool = True) -> tuple[str, str]:
    name = f"FS-098 {sales_type} {tier or 'all'} {uuid.uuid4().hex[:6]}"
    list_id = str((await s.execute(text(
        "INSERT INTO price_list (name, state_territory_id, channel_tier, sales_type, status, "
        "  published_at, effective_from, effective_to, is_active) "
        "VALUES (:n, CAST(:s AS uuid), CAST(:t AS channel_tier), :st, 'published', now(), "
        "  CAST(:f AS date), CAST(:to AS date), :a) RETURNING id"),
        {"n": name, "s": shop.state, "t": tier, "st": sales_type,
         "f": dt.date.fromisoformat(frm), "to": dt.date.fromisoformat(to),
         "a": active})).scalar_one())
    if rate is not None:
        await s.execute(text("INSERT INTO price_list_item (price_list_id, product_id, rate) "
                             "VALUES (CAST(:l AS uuid), CAST(:p AS uuid), CAST(:r AS numeric))"),
                        {"l": list_id, "p": shop.product, "r": rate})
    return list_id, name


@pytest_asyncio.fixture
async def lists(shop: Shop, sessions: Sessions) -> Lists:
    s = sessions()
    spec: dict[str, dict[str, object]] = {
        "C": {"sales_type": "commercial", "tier": "farmer", "rate": "90.00"},
        "D": {"sales_type": "commercial", "tier": "dealer", "rate": "60.00"},
        "I": {"sales_type": "industrial", "tier": "farmer", "rate": "80.00"},
        "S": {"sales_type": "subsidised", "tier": "farmer", "rate": "70.00"},
        "E": {"sales_type": "industrial", "tier": None, "rate": None},
        "F1": {"sales_type": "commercial", "tier": None, "rate": "95.00", "to": "2020-06-01"},
        "F2": {"sales_type": "commercial", "tier": None, "rate": "96.00", "frm": "2020-06-01"},
        "Z": {"sales_type": "subsidised", "tier": None, "rate": "65.00", "active": False}}
    ids, names = {}, {}
    for key, kw in spec.items():
        ids[key], names[key] = await _list(s, shop, **kw)  # type: ignore[arg-type]
    await s.commit()
    await s.close()
    return Lists(shop, ids, names)


def _err(r: httpx.Response) -> dict:
    return r.json()["error"]


async def _preview(client: httpx.AsyncClient, h: dict[str, str], shop: Shop,
                   **over: object) -> httpx.Response:
    body: dict[str, object] = {
        "as_of": AS_OF, "place_of_supply_territory_id": shop.district,
        "seller_gstin_id": shop.seller, "sales_type": "commercial",
        "lines": [{"product_id": shop.product, "qty": "10"}]}
    body.update(over)
    return await client.post(f"{V1}/pricing/quote-lines", headers=h, json=body)


# ── the preview ──────────────────────────────────────────────────────────────

async def test_the_preview_prices_every_line_from_the_chosen_list(
        client: httpx.AsyncClient, lists: Lists) -> None:
    """Rules 2 and 3: another sale type is allowed and warns; without a choice the
    commercial list wins as before (rule 7)."""
    h = await endpoints._as(client, lists.shop, "field_officer")
    r = await _preview(client, h, lists.shop)
    assert r.json()["data"]["lines"][0]["rate"] == "90.00", r.text
    r = await _preview(client, h, lists.shop, chosen_price_list_id=lists.ids["I"])
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert (data["lines"][0]["rate"], data["lines"][0]["price_list_id"]) == ("80.00", lists.ids["I"])
    assert any(w.startswith("price_list_other_sale_type") for w in data["warnings"]), data["warnings"]


async def test_a_product_the_chosen_list_lacks_refuses_the_line(
        client: httpx.AsyncClient, lists: Lists) -> None:
    h = await endpoints._as(client, lists.shop, "field_officer")
    r = await _preview(client, h, lists.shop, chosen_price_list_id=lists.ids["E"])
    assert r.status_code == 422 and _err(r)["code"] == "product_not_priced", r.text
    assert lists.names["E"] in _err(r)["fields"]["lines[0].product_id"]


@pytest.mark.parametrize(("key", "sales_type", "why"), [
    ("D", "commercial", "another tier"),
    ("F1", "commercial", "not in force"),
    ("C", "subsidised", "subsidy list"),
    ("I", "subsidised", "subsidy list"),
])
async def test_a_list_that_does_not_apply_is_refused_on_its_field(
        client: httpx.AsyncClient, lists: Lists, key: str, sales_type: str, why: str) -> None:
    """Rules 1 and 2 (owner, 6 Dec: a subsidised document takes a subsidy or a general
    list). Refused as the list, never as every product unpriced (rule 4d)."""
    h = await endpoints._as(client, lists.shop, "field_officer")
    r = await _preview(client, h, lists.shop, sales_type=sales_type,
                       chosen_price_list_id=lists.ids[key])
    assert r.status_code == 422 and _err(r)["code"] == "price_list_not_applicable", r.text
    assert why in _err(r)["fields"]["chosen_price_list_id"]


async def test_an_ended_list_names_its_successor(client: httpx.AsyncClient, lists: Lists) -> None:
    """EC-5 (GAP-626)."""
    h = await endpoints._as(client, lists.shop, "field_officer")
    r = await _preview(client, h, lists.shop, chosen_price_list_id=lists.ids["F1"])
    assert lists.names["F2"] in _err(r)["message"], r.text


async def test_the_preview_does_not_refuse_a_switched_off_list(
        client: httpx.AsyncClient, lists: Lists) -> None:
    """Rule 2c is the save's: the preview cannot tell a stored choice from a new one."""
    h = await endpoints._as(client, lists.shop, "field_officer")
    r = await _preview(client, h, lists.shop, chosen_price_list_id=lists.ids["Z"])
    assert r.status_code == 200 and r.json()["data"]["lines"][0]["rate"] == "65.00", r.text


# ── the picker ───────────────────────────────────────────────────────────────

async def test_the_picker_offers_what_may_be_chosen(client: httpx.AsyncClient, lists: Lists) -> None:
    """Published, switched on, in force, the state and the tier; the document's own
    sale type first (plan review B-3, rule 2c)."""
    h = await endpoints._as(client, lists.shop, "field_officer")
    q = {"place_of_supply_territory_id": lists.shop.district, "as_of": AS_OF,
         "sales_type": "commercial"}
    r = await client.get(f"{V1}/pricing/price-list-choices", headers=h, params=q)
    assert r.status_code == 200, r.text
    got = {c["id"]: c for c in r.json()["data"]}
    ours = dict(lists.ids)
    assert {ours[k] for k in ("C", "I", "S", "E", "F2")} <= got.keys()
    assert not {ours[k] for k in ("D", "F1", "Z")} & got.keys()
    assert got[ours["C"]]["matches_sale_type"] and not got[ours["I"]]["matches_sale_type"]
    assert got[ours["C"]]["item_count"] == 1
    first_other = next(i for i, c in enumerate(r.json()["data"]) if not c["matches_sale_type"])
    assert all(c["matches_sale_type"] for c in r.json()["data"][:first_other])

    r = await client.get(f"{V1}/pricing/price-list-choices", headers=h,
                         params={**q, "sales_type": "subsidised"})
    sub = {c["id"] for c in r.json()["data"]}
    assert ours["S"] in sub and not {ours["C"], ours["I"], ours["E"], ours["F2"]} & sub


# ── quotations ───────────────────────────────────────────────────────────────

async def _lead(client: httpx.AsyncClient, shop: Shop, h: dict[str, str]) -> str:
    lead = (await client.post(f"{V1}/leads", headers={**h, **_key()}, json={
        "farmer_name": "Kiritbhai Shah", "mobile": "97" + f"{uuid.uuid4().int % 10**8:08d}",
        "territory_id": shop.district, "inquiry_type": "commercial", "mis_system": "drip",
        "village": "Vadod"})).json()["data"]
    for stage in ("contacted", "qualified"):
        r = await client.post(f"{V1}/leads/{lead['id']}/transition", json={"to_stage": stage},
                              headers={**h, **_key()})
        assert r.status_code == 200, r.text
    return str(lead["id"])


async def _quotation(client: httpx.AsyncClient, shop: Shop, h: dict[str, str],
                     **over: object) -> httpx.Response:
    body: dict[str, object] = {
        "lead_id": await _lead(client, shop, h), "sales_type": "commercial",
        "place_of_supply_territory_id": shop.district, "seller_gstin_id": shop.seller,
        "price_effective_date": AS_OF,
        "lines": [{"product_id": shop.product, "qty": "20"}]}
    body.update(over)
    return await client.post(f"{V1}/quotations", headers={**h, **_key()}, json=body)


async def test_a_quotation_keeps_its_choice_through_edits_send_and_revise(
        client: httpx.AsyncClient, lists: Lists) -> None:
    """Rules 4, 4e and 5, EC-3."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    r = await _quotation(client, shop, h, chosen_price_list_id=lists.ids["I"])
    assert r.status_code == 201, r.text
    q = r.json()["data"]
    assert q["lines"][0]["rate"] == "80.00"
    assert q["chosen_price_list"] == {"id": lists.ids["I"], "name": lists.names["I"]}
    url = f"{V1}/quotations/{q['id']}"
    reread = (await client.get(url, headers=h)).json()["data"]
    assert any(w.startswith("price_list_other_sale_type") for w in reread["warnings"]), "on read"

    r = await client.patch(url, headers={**h, **_key()}, json={"terms": "30 days"})
    assert r.json()["data"]["lines"][0]["rate"] == "80.00", "omitted keeps"
    r = await client.patch(url, headers={**h, **_key()}, json={"chosen_price_list_id": None})
    assert (r.json()["data"]["lines"][0]["rate"], r.json()["data"]["chosen_price_list"]) == ("90.00", None)
    r = await client.patch(url, headers={**h, **_key()}, json={"chosen_price_list_id": lists.ids["I"]})
    assert r.json()["data"]["lines"][0]["rate"] == "80.00", r.text

    # a date past the list's end names the date and the list
    r = await client.patch(url, headers={**h, **_key()}, json={"price_effective_date": "2021-02-01"})
    assert r.status_code == 422 and _err(r)["code"] == "price_list_not_applicable", r.text
    assert {"price_effective_date", "chosen_price_list_id"} <= _err(r)["fields"].keys()
    # a subsidised type refuses an industrial list, naming the type
    r = await client.patch(url, headers={**h, **_key()}, json={"sales_type": "subsidised"})
    assert r.status_code == 422 and {"sales_type", "chosen_price_list_id"} <= _err(r)["fields"].keys(), r.text

    r = await client.post(f"{url}/send", headers={**h, **_key()}, json={"channel": "none"})
    assert r.status_code == 200 and r.json()["data"]["lines"][0]["rate"] == "80.00", r.text

    # revise: today is past the list's end, so the kept choice is refused on its field
    r = await client.post(f"{url}/revise", headers={**h, **_key()}, json={})
    assert r.status_code == 422 and "chosen_price_list_id" in _err(r)["fields"], r.text
    r = await client.post(f"{url}/revise", headers={**h, **_key()},
                          json={"price_effective_date": AS_OF})
    assert r.status_code == 201, r.text
    revised = r.json()["data"]
    assert (revised["chosen_price_list"]["id"], revised["lines"][0]["rate"]) == (lists.ids["I"], "80.00")


async def test_a_switched_off_list_is_refused_as_a_new_choice(
        client: httpx.AsyncClient, lists: Lists) -> None:
    h = await endpoints._as(client, lists.shop, "field_officer")
    r = await _quotation(client, lists.shop, h, chosen_price_list_id=lists.ids["Z"])
    assert r.status_code == 422 and "switched off" in _err(r)["fields"]["chosen_price_list_id"], r.text


# ── orders ───────────────────────────────────────────────────────────────────

async def test_a_direct_order_with_a_choice_shows_it_to_the_approver(
        client: httpx.AsyncClient, lists: Lists) -> None:
    """Rule 2a (owner, 6 Dec): no approval of its own, and the inbox names the list."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    order = await endpoints._create(client, h, endpoints._direct(
        shop, chosen_price_list_id=lists.ids["I"]))
    assert order["lines"][0]["rate"] == "80.00"
    assert order["chosen_price_list"]["id"] == lists.ids["I"]
    order = await endpoints._submit(client, h, order["id"])
    first = order["approval"]["steps"][0]["role"]
    inbox = (await client.get(f"{V1}/approvals/pending",
                              headers=await endpoints._as(client, shop, first))).json()["data"]
    row = next(x for x in inbox if x["document"]["id"] == order["id"])
    assert row["document"]["chosen_price_list"] == {"id": lists.ids["I"], "name": lists.names["I"]}


async def _dealer_quotation(client: httpx.AsyncClient, shop: Shop, h: dict[str, str],
                            chosen: str | None) -> dict:
    body: dict[str, object] = {"partner_id": shop.partner}
    if chosen:
        body["chosen_price_list_id"] = chosen
    r = await _quotation(client, shop, h, **body)
    assert r.status_code == 201, r.text
    q = r.json()["data"]
    for path, b in (("send", {"channel": "none"}), ("transition", {"to": "accepted"})):
        r = await client.post(f"{V1}/quotations/{q['id']}/{path}", json=b, headers={**h, **_key()})
        assert r.status_code == 200, r.text
    return dict(r.json()["data"])


async def test_an_order_from_quotations_takes_their_choice(
        client: httpx.AsyncClient, lists: Lists) -> None:
    """Rule 6, EC-7: an echo passes; another list, or null, is refused; quotations
    that disagree are refused, naming each."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    chosen = await _dealer_quotation(client, shop, h, lists.ids["D"])
    automatic = await _dealer_quotation(client, shop, h, None)
    r = await client.post(f"{V1}/orders", headers={**h, **_key()},
                          json={"quotation_ids": [chosen["id"], automatic["id"]]})
    assert r.status_code == 422 and _err(r)["code"] == "quotations_disagree", r.text
    assert chosen["quote_no"] in _err(r)["message"] and automatic["quote_no"] in _err(r)["message"]
    for other in (lists.ids["C"], None):
        r = await client.post(f"{V1}/orders", headers={**h, **_key()},
                              json={"quotation_ids": [chosen["id"]], "chosen_price_list_id": other})
        assert r.status_code == 422 and _err(r)["code"] == "quotations_disagree", r.text
    order = await endpoints._create(client, h, {"quotation_ids": [chosen["id"]],
                                                "chosen_price_list_id": lists.ids["D"]})
    assert (order["chosen_price_list"]["id"], order["lines"][0]["rate"]) == (lists.ids["D"], "60.00")
    r = await client.patch(f"{V1}/orders/{order['id']}", headers={**h, **_key()},
                           json={"chosen_price_list_id": None})
    assert r.status_code == 422 and _err(r)["code"] == "quotations_disagree", r.text


async def test_only_staff_change_a_choice_and_a_dealer_edits_around_it(
        client: httpx.AsyncClient, lists: Lists, sessions: Sessions) -> None:
    """Rule 2b, plan review B-2: a dealer's echo and its own edits pass; a change is 403."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    order = await endpoints._create(client, h, endpoints._direct(
        shop, partner_id=shop.partner, chosen_price_list_id=lists.ids["D"]))
    assert order["lines"][0]["rate"] == "60.00"
    s, dealer = await _as_dealer(sessions, shop)
    try:
        out = await order_service.patch_order(
            s, dealer, order["id"], OrderPatch(remarks="Deliver by Friday",
                                               chosen_price_list_id=lists.ids["D"]),
            get_settings())
        assert out.chosen_price_list is not None and out.lines[0].rate == "60.00"
        with pytest.raises(ForbiddenError) as refused:
            await order_service.patch_order(s, dealer, order["id"],
                                             OrderPatch(chosen_price_list_id=None), get_settings())
        assert refused.value.code == "price_list_staff_only"
        with pytest.raises(ForbiddenError):
            await order_service.create_order(s, dealer, OrderCreate.model_validate(
                endpoints._direct(shop, chosen_price_list_id=lists.ids["D"])), get_settings())
    finally:
        await s.rollback()
        await s.close()


async def test_the_picker_is_empty_for_a_dealer(lists: Lists, sessions: Sessions) -> None:
    from api.services import pricing

    s, _dealer = await _as_dealer(sessions, lists.shop)
    try:
        assert await pricing.price_list_choices(
            s, staff=False, place_of_supply_territory_id=lists.shop.district,
            partner_id=None, as_of=None, sales_type="commercial", seller_gstin_id=None) == []
    finally:
        await s.rollback()
        await s.close()


# ── code review F-2 to F-4, F-6, F-7, F-9 ─────────────────────────────────────

async def test_replacing_lines_keeps_the_choice(client: httpx.AsyncClient, lists: Lists,
                                                sessions: Sessions) -> None:
    """F-2: PUT lines re-prices from the stored choice, on a quotation and, by a
    dealer, on an order a staff member chose for it."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    q = (await _quotation(client, shop, h, chosen_price_list_id=lists.ids["I"])).json()["data"]
    r = await client.put(f"{V1}/quotations/{q['id']}/lines", headers={**h, **_key()},
                         json={"lines": [{"product_id": shop.product, "qty": "30"}]})
    assert r.status_code == 200, r.text
    assert (r.json()["data"]["lines"][0]["rate"], r.json()["data"]["chosen_price_list"]["id"]) == ("80.00", lists.ids["I"])

    order = await endpoints._create(client, h, endpoints._direct(
        shop, partner_id=shop.partner, chosen_price_list_id=lists.ids["D"]))
    s, dealer = await _as_dealer(sessions, shop)
    try:
        out = await order_service.replace_lines(s, dealer, order["id"], OrderLinesReplace.model_validate(
            {"lines": [{"product_id": shop.product, "qty": "12"}]}), get_settings())
        assert out.lines[0].rate == "60.00" and out.chosen_price_list is not None
        assert out.chosen_price_list.id == lists.ids["D"]
        # F-6: an echo spelled in upper case is still an echo
        out = await order_service.patch_order(s, dealer, order["id"], OrderPatch(
            chosen_price_list_id=lists.ids["D"].upper()), get_settings())
        assert out.chosen_price_list is not None
    finally:
        await s.rollback()
        await s.close()


async def test_the_picker_route_gives_a_dealer_nothing(lists: Lists, sessions: Sessions) -> None:
    """F-3: the router decides who is staff, not only the service."""
    s, dealer = await _as_dealer(sessions, lists.shop)
    try:
        got = await pricing_router.price_list_choices(
            db=s, caller=dealer, place_of_supply_territory_id=lists.shop.district,
            partner_id=None, as_of=None, sales_type="commercial", seller_gstin_id=None)
        assert got.data == []
    finally:
        await s.rollback()
        await s.close()


async def test_the_picker_follows_the_partner_and_an_exports_seller(
        client: httpx.AsyncClient, lists: Lists, sessions: Sessions) -> None:
    """F-4: a dealer's document is offered the dealer list; an export is offered the
    seller's state's lists, whatever the ship-to."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    base = {"place_of_supply_territory_id": shop.district, "as_of": AS_OF, "sales_type": "commercial"}
    plain = {c["id"] for c in (await client.get(f"{V1}/pricing/price-list-choices", headers=h, params=base)).json()["data"]}
    dealer = {c["id"] for c in (await client.get(f"{V1}/pricing/price-list-choices", headers=h,
                                                 params={**base, "partner_id": shop.partner})).json()["data"]}
    assert lists.ids["D"] in dealer and lists.ids["D"] not in plain
    assert lists.ids["C"] in plain and lists.ids["C"] not in dealer, "a farmer-tier list is not a dealer's"

    s = sessions()
    elsewhere = str((await s.execute(text(
        "SELECT id FROM territory WHERE level = 'state' AND id <> CAST(:s AS uuid) AND deleted_at IS NULL LIMIT 1"),
        {"s": shop.state})).scalar_one())
    await s.close()
    r = await client.get(f"{V1}/pricing/price-list-choices", headers=h, params={
        **base, "place_of_supply_territory_id": elsewhere, "sales_type": "export",
        "seller_gstin_id": shop.seller})
    assert r.status_code == 200, r.text
    assert lists.ids["F2"] in {c["id"] for c in r.json()["data"]}, "the seller's state"
    r = await client.get(f"{V1}/pricing/price-list-choices", headers=h,
                         params={**base, "place_of_supply_territory_id": elsewhere})
    assert lists.ids["F2"] not in {c["id"] for c in r.json()["data"]}, "another state's ship-to"


async def test_a_refused_new_choice_names_only_its_own_field(
        client: httpx.AsyncClient, lists: Lists) -> None:
    """F-7: the date sent beside a switched-off list is not blamed."""
    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    q = (await _quotation(client, shop, h)).json()["data"]
    r = await client.patch(f"{V1}/quotations/{q['id']}", headers={**h, **_key()},
                           json={"price_effective_date": "2020-06-20", "chosen_price_list_id": lists.ids["Z"]})
    assert r.status_code == 422 and set(_err(r)["fields"]) == {"chosen_price_list_id"}, r.text


async def test_a_submitted_orders_choice_is_frozen(client: httpx.AsyncClient, lists: Lists,
                                                   sessions: Sessions) -> None:
    """F-9: 013's freeze, run rather than read."""
    from sqlalchemy.exc import DBAPIError

    shop, h = lists.shop, await endpoints._as(client, lists.shop, "field_officer")
    order = await endpoints._create(client, h, endpoints._direct(shop, chosen_price_list_id=lists.ids["I"]))
    await endpoints._submit(client, h, order["id"])
    s = sessions()
    try:
        with pytest.raises(DBAPIError) as err:
            await s.execute(text("UPDATE sales_order SET chosen_price_list_id = NULL WHERE id = CAST(:o AS uuid)"),
                            {"o": order["id"]})
        assert "23514" in str(err.value) or "cannot change" in str(err.value), err.value
    finally:
        await s.rollback()
        await s.close()
