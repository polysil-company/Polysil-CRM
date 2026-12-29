"""FS-118: a subsidised quotation carries its calculation's installation with GST, and
the order made from it carries the same row.

The goods are 1,900.00 at 5 % (1,995.00). The fake calculation has installation 4,500.00,
so the row is 4,500.00 + 112.50 + 112.50 = 4,725.00 and the document 6,720.00.
"""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.subsidy import CalculateRequest, CalculateResponse
from api.services import quotation_subsidy
from tests.api import test_order_endpoints as endpoints
from tests.api import test_subsidy_applications as apps_t
from tests.api.conftest import V1, _key
from tests.api.test_quotation_from_application import _body, _post, _run
from tests.api.test_subsidised_quotations import Q, _code, _put, _quotation
from tests.api.test_subsidy_applications import Office, _app, _as

pytestmark = pytest.mark.db

shop = endpoints.shop
office = apps_t.office
fake_engine = apps_t.fake_engine
Sessions = Callable[[], AsyncSession]
H = dict[str, str]

ROW = {"amount": "4500.00", "gst_slab_chosen": False, "cgst": "112.50", "sgst": "112.50",
       "igst": "0.00", "total": "4725.00"}


def _has(doc: dict[str, Any], total: str = "6720.00") -> None:
    row = doc["installation"]
    assert row is not None, doc["warnings"]
    assert {k: row[k] for k in ROW} == ROW and row["gst_slab"].startswith("5")
    assert doc["freight"] is None and doc["fittings"] is None
    t = doc["totals"]
    assert (t["gross"], t["installation"], t["total"]) == ("2000.00", "4500.00", total), t
    assert t["taxable"] == "6400.00" and not [w for w in doc["warnings"] if w.startswith("gst_choice_cleared")]


def _none(doc: dict[str, Any]) -> None:
    assert doc["installation"] is None and doc["totals"]["installation"] == "0.00"
    assert doc["totals"]["total"] == "1995.00", doc["totals"]


@pytest_asyncio.fixture
async def elsewhere(sessions: Sessions) -> AsyncIterator[str]:
    """A seller registered in another state. Asked for before `office`, so it goes last."""
    tag = uuid.uuid4().hex[:8]
    code = "Z" + tag[:3].upper()
    state = (await _run(sessions, "INSERT INTO territory (level, name, code) VALUES ('state', :n, :c) RETURNING id",
                        n=f"fs118_state_{tag}", c=code))[0].id
    seller = (await _run(
        sessions, "INSERT INTO seller_gstin (gstin, legal_name, state_territory_id, effective_from) "
        "VALUES (:g, 'Polysil Elsewhere', :s, DATE '2019-01-01') RETURNING id",
        g=f"38ABZDE{random.randint(1000, 9999)}F1Z{random.randint(1, 9)}", s=state))[0].id
    yield str(seller)
    await _run(sessions, "DELETE FROM seller_gstin WHERE id = :s", s=seller)
    await _run(sessions, "DELETE FROM territory WHERE id = :s", s=state)


@pytest.fixture
def blocks(monkeypatch: pytest.MonkeyPatch, fake_engine: list[CalculateRequest]) -> dict[str, str]:
    """What the next calculation's total holds over the fake's own figures."""
    over: dict[str, str] = {}

    async def calculate(db: AsyncSession, req: CalculateRequest) -> CalculateResponse:
        data = apps_t._fake_response(req).model_dump()
        data["total"]["blocks"].update(over)
        return CalculateResponse.model_validate(data)
    monkeypatch.setattr(apps_t.service.engine, "calculate", calculate)
    return over


@contextmanager
def _before_the_release(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The code as it was: the calculation is stored, and no installation is read from it."""
    async def none(db: AsyncSession, quotation_id: str) -> dict[str, Any]:
        return {}
    with monkeypatch.context() as m:
        m.setattr(quotation_subsidy, "held_charges", none)
        yield


async def _saved(client: httpx.AsyncClient, o: Office, h: H) -> dict[str, Any]:
    q = await _quotation(client, o, h)
    _none(q)
    r = await _put(client, h, q["id"], o)
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()["data"]
    return data


async def _ok(r: httpx.Response, status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, r.text
    data: dict[str, Any] = r.json()["data"]
    return data


async def _accept(client: httpx.AsyncClient, h: H, qid: str) -> None:
    for path, body in (("send", {"channel": "none"}), ("transition", {"to": "accepted"})):
        await _ok(await client.post(f"{Q}/{qid}/{path}", headers={**h, **_key()}, json=body))


async def test_from_an_application_to_the_submitted_order(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """Rules 3, 6 and 10, EC-2: the row is on the draft, the sent quotation, the order,
    and the order's submit; the farmer still owes the scheme's share."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    q = await _ok(await _post(client, fo, _body(office, app["lead"]["id"], app["id"])), 201)
    _has(q)
    assert not [w for w in q["warnings"] if w.startswith("installation_")]
    await _accept(client, fo, q["id"])
    order = await endpoints._create(client, fo, {"order_type": "subsidised", "quotation_ids": [q["id"]]})
    _has(order)
    assert order["subsidy"]["material_amount"] == "95000.75" and order["payable"] == "6720.00"
    # EC-1: an edit of the order that says nothing of the charge, or null, keeps it
    order = await _ok(await client.patch(f"{V1}/orders/{order['id']}", headers={**fo, **_key()},
                                         json={"remarks": "Call first", "installation": None}))
    _has(order)
    lines = [{"product_id": office.shop.product, "qty": "20", "discount_pct": "5"}]
    order = await _ok(await client.put(f"{V1}/orders/{order['id']}/lines", headers={**fo, **_key()},
                                       json={"lines": lines, "installation": None}))
    _has(order)
    _has(await endpoints._submit(client, fo, order["id"]))


async def test_every_save_of_the_draft_keeps_the_row(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """EC-1, EC-5, EC-7: the same total each time, never doubled and never dropped."""
    fo = await _as(client, office, "field_officer")
    q = await _saved(client, office, fo)
    _has(q)
    _has(await _ok(await _put(client, fo, q["id"], office)))
    one = f"{Q}/{q['id']}"
    for body in ({"terms": "Net 30"}, {"installation": None}):
        _has(await _ok(await client.patch(one, headers={**fo, **_key()}, json=body)))
    lines = [{"product_id": office.shop.product, "qty": "20", "discount_pct": "5"}]
    _has(await _ok(await client.put(f"{one}/lines", headers={**fo, **_key()},
                                    json={"lines": lines, "installation": None})))
    # a dealer brings its own price for the goods, and the installation is the calculation's
    got = await _ok(await client.patch(one, headers={**fo, **_key()}, json={"partner_id": office.shop.partner}))
    assert (got["totals"]["gross"], got["totals"]["installation"], got["totals"]["total"]) == \
        ("1800.00", "4500.00", "6520.50")


async def test_a_recalculation_moves_the_row_and_none_removes_it(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """Rules 3 and 5a, EC-10: the GST is worked out on the rounded amount, and only a real
    difference is told."""
    fo = await _as(client, office, "field_officer")
    q = await _saved(client, office, fo)
    blocks.update(installation="1170.20", cgst_c="29.25", sgst_c="29.25")
    got = await _ok(await _put(client, fo, q["id"], office))
    assert (got["installation"]["cgst"], got["installation"]["total"]) == ("29.26", "1228.72")
    assert got["totals"]["total"] == "3223.72"
    assert not [w for w in got["warnings"] if w.startswith("installation_gst_differs")]
    blocks.update(cgst_c="105.32", sgst_c="105.32")                       # EC-11: 9 + 9
    got = await _ok(await _put(client, fo, q["id"], office))
    assert [w for w in got["warnings"] if w.startswith("installation_gst_differs")]
    blocks.update(installation="0", cgst_c="0", sgst_c="0")
    _none(await _ok(await _put(client, fo, q["id"], office)))


async def test_the_goods_are_not_priced_again_by_a_subsidy_save(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str], sessions: Sessions) -> None:
    """EC-7: a rate moved since. The header still adds up to its own stored lines."""
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)
    await _run(sessions, "UPDATE price_list_item SET rate = rate + 7 WHERE product_id = CAST(:p AS uuid)",
               p=office.shop.product)
    got = await _ok(await _put(client, fo, q["id"], office))
    _has(got)
    assert got["lines"][0]["gross"] == got["totals"]["gross"]


async def test_out_of_state_it_is_one_igst(
        client: httpx.AsyncClient, elsewhere: str, office: Office, blocks: dict[str, str]) -> None:
    """Rule 5a: the calculation says CGST and SGST, the document one IGST of the same sum."""
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)
    one = f"{Q}/{q['id']}"
    q = await _ok(await client.patch(one, headers={**fo, **_key()}, json={"seller_gstin_id": elsewhere}))
    assert (q["totals"]["cgst"], q["totals"]["igst"]) == ("0.00", "95.00")
    q = await _ok(await _put(client, fo, q["id"], office))
    row, t = q["installation"], q["totals"]
    assert (row["cgst"], row["sgst"], row["igst"], row["total"]) == ("0.00", "0.00", "225.00", "4725.00")
    assert (t["cgst"], t["sgst"], t["igst"], t["total"]) == ("0.00", "0.00", "320.00", "6720.00")
    assert not [w for w in q["warnings"] if w.startswith("installation_")]
    await _accept(client, fo, q["id"])
    order = await endpoints._create(client, fo, {"order_type": "subsidised", "quotation_ids": [q["id"]]})
    assert (order["installation"]["igst"], order["totals"]["igst"]) == ("225.00", "320.00")


async def test_nobody_types_it(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """Rule 2a, EC-4: every way in."""
    fo = await _as(client, office, "field_officer")
    q = await _saved(client, office, fo)
    typed = {"installation": {"amount": "1.00"}}
    line = {"product_id": office.shop.product, "qty": "20", "discount_pct": "5"}
    where = {"place_of_supply_territory_id": office.shop.district, "seller_gstin_id": office.shop.seller}
    head = {**fo}
    asked = [
        await client.post(Q, headers={**head, **_key()}, json={
            "lead_id": q["lead"]["id"], "sales_type": "subsidised", **where,
            "price_effective_date": endpoints.AS_OF, "lines": [line], **typed}),
        await client.patch(f"{Q}/{q['id']}", headers={**head, **_key()}, json=typed),
        await client.put(f"{Q}/{q['id']}/lines", headers={**head, **_key()}, json={"lines": [line], **typed}),
        await client.post(f"{V1}/pricing/quote-lines", headers=head, json={
            "sales_type": "subsidised", **where, "as_of": endpoints.AS_OF, "lines": [line], **typed}),
        await client.post(f"{V1}/orders", headers={**head, **_key()}, json={
            "order_type": "subsidised", **where, "price_effective_date": endpoints.AS_OF, "lines": [line],
            "party": {"name": "Ramesh", "mobile": "9876543210", "address": "Vadod"},
            "subsidy": {"lead_ids": [q["lead"]["id"]], "subsidy_amount": "100.00"}, **typed}),
    ]
    await _accept(client, fo, q["id"])
    asked.append(await client.post(f"{V1}/orders", headers={**head, **_key()}, json={
        "order_type": "subsidised", "quotation_ids": [q["id"]], **typed}))
    order = await endpoints._create(client, fo, {"order_type": "subsidised", "quotation_ids": [q["id"]]})
    asked += [await client.patch(f"{V1}/orders/{order['id']}", headers={**head, **_key()}, json=typed),
              await client.put(f"{V1}/orders/{order['id']}/lines", headers={**head, **_key()},
                               json={"lines": [line], **typed})]
    for i, r in enumerate(asked):
        assert (r.status_code, _code(r)) == (422, "charge_not_allowed"), (i, r.text)
        assert "installation" in r.json()["error"]["fields"], i
    _has(await _ok(await client.get(f"{V1}/orders/{order['id']}", headers=fo)))


async def test_a_revision_takes_the_row_with_the_block(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule 4, EC-6: carried, not carried, and a source from before that had no row."""
    fo = await _as(client, office, "field_officer")
    q = await _saved(client, office, fo)
    await _ok(await client.post(f"{Q}/{q['id']}/send", headers={**fo, **_key()}, json={"channel": "none"}))
    revise = {"price_effective_date": endpoints.AS_OF}
    two = await _ok(await client.post(f"{Q}/{q['id']}/revise", headers={**fo, **_key()}, json=revise), 201)
    _has(two)
    assert not [w for w in two["warnings"] if w.startswith(("repriced", "installation_"))], two["warnings"]

    await _ok(await client.post(f"{Q}/{two['id']}/send", headers={**fo, **_key()}, json={"channel": "none"}))
    three = await _ok(await client.post(f"{Q}/{two['id']}/revise", headers={**fo, **_key()},
                                        json={"price_effective_date": "2020-06-16"}), 201)
    assert [w for w in three["warnings"] if w.startswith("subsidy_not_carried")] and three["subsidy"] is None
    _none(three)

    _has(await _ok(await _put(client, fo, three["id"], office)))
    with _before_the_release(monkeypatch):
        _none(await _ok(await _put(client, fo, three["id"], office)))
        await _ok(await client.post(f"{Q}/{three['id']}/send", headers={**fo, **_key()}, json={"channel": "none"}))
    four = await _ok(await client.post(f"{Q}/{three['id']}/revise", headers={**fo, **_key()},
                                       json={"price_effective_date": "2020-06-16"}), 201)
    _has(four)
    assert [w for w in four["warnings"] if w.startswith("installation_added")]


async def test_a_draft_from_before_is_healed_by_any_save_and_never_sent_short(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule 9, EC-8."""
    fo = await _as(client, office, "field_officer")
    with _before_the_release(monkeypatch):
        q = await _saved(client, office, fo)
    _none(q)
    one = f"{Q}/{q['id']}"
    for path, body in (("send", {"channel": "none"}), ("request-approval", {"remark": "Season order"})):
        r = await client.post(f"{one}/{path}", headers={**fo, **_key()}, json=body)
        assert (r.status_code, _code(r)) == (422, "installation_not_current"), r.text
    _has(await _ok(await client.patch(one, headers={**fo, **_key()}, json={"terms": "Net 30"})))
    await _accept(client, fo, q["id"])


async def test_an_old_draft_with_no_line_can_still_be_edited(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str], sessions: Sessions) -> None:
    """Code review F-3: the row needs a goods line, and comes with the first one."""
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)
    await _run(sessions, "DELETE FROM quotation_line WHERE quotation_id = CAST(:q AS uuid)", q=q["id"])
    await _run(sessions, "UPDATE quotation SET gross = 0, discount = 0, taxable = 0, cgst = 0, sgst = 0, "
               "igst = 0, total = 0 WHERE id = CAST(:q AS uuid)", q=q["id"])
    one = f"{Q}/{q['id']}"
    for r in (await _put(client, fo, q["id"], office),
              await client.patch(one, headers={**fo, **_key()}, json={"terms": "Net 30"})):
        got = await _ok(r)
        assert got["installation"] is None and got["totals"]["total"] == "0.00"
    lines = [{"product_id": office.shop.product, "qty": "20", "discount_pct": "5"}]
    _has(await _ok(await client.put(f"{one}/lines", headers={**fo, **_key()}, json={"lines": lines})))


async def test_an_order_of_a_quotation_accepted_before_has_none_and_says_so(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule 6a."""
    fo = await _as(client, office, "field_officer")
    with _before_the_release(monkeypatch):
        q = await _saved(client, office, fo)
        await _accept(client, fo, q["id"])
    order = await endpoints._create(client, fo, {"order_type": "subsidised", "quotation_ids": [q["id"]]})
    _none(order)
    assert [w for w in order["warnings"] if w.startswith("installation_not_on_quotation")]


async def test_a_commercial_draft_turned_subsidised_waits_for_the_calculation(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """Rule 8a, EC-12."""
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)
    one = f"{Q}/{q['id']}"
    q = await _ok(await client.patch(one, headers={**fo, **_key()}, json={
        "sales_type": "commercial", "installation": {"amount": "10000.00"}, "freight": {"amount": "50.00"}}))
    assert q["installation"]["cgst"] == "900.00", "18 % there"
    q = await _ok(await client.patch(one, headers={**fo, **_key()}, json={"sales_type": "subsidised"}))
    _none(q)
    assert [w for w in q["warnings"] if w.startswith("gst_choice_cleared")]
    _has(await _ok(await _put(client, fo, q["id"], office)))


async def test_a_moved_total_ends_a_discount_approval_and_the_same_total_does_not(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """Rule 3b, EC-3: pending is cancelled and can be asked again; given is void."""
    fo = await _as(client, office, "field_officer")
    dm = await _as(client, office, "district_manager")
    q = await _saved(client, office, fo)
    one = f"{Q}/{q['id']}"
    lines = [{"product_id": office.shop.product, "qty": "20", "discount_pct": "8"}]
    await _ok(await client.put(f"{one}/lines", headers={**fo, **_key()}, json={"lines": lines}))
    ask = {"remark": "Season order"}

    def told(d: dict[str, Any]) -> list[str]:
        return [w for w in d["warnings"] if w.startswith("discount_approval_cancelled")]

    await _ok(await client.post(f"{one}/request-approval", headers={**fo, **_key()}, json=ask))
    got = await _ok(await _put(client, fo, q["id"], office))
    assert got["discount"]["send_gate"] == "pending" and not told(got)
    blocks.update(installation="5000.00", cgst_c="125", sgst_c="125")
    got = await _ok(await _put(client, fo, q["id"], office))
    assert (got["discount"]["send_gate"], got["approval"]["status"]) == ("required", "cancelled") and told(got)

    asked = await _ok(await client.post(f"{one}/request-approval", headers={**fo, **_key()}, json=ask))
    step = asked["approval"]["steps"][0]["id"]
    await _ok(await client.post(f"{V1}/approvals/steps/{step}/decision", headers={**dm, **_key()},
                                json={"decision": "approve", "remark": "ok"}))
    got = await _ok(await _put(client, fo, q["id"], office))
    assert got["discount"]["send_gate"] == "approved" and not told(got)
    blocks.update(installation="0", cgst_c="0", sgst_c="0")
    got = await _ok(await _put(client, fo, q["id"], office))
    assert got["discount"]["send_gate"] == "void" and told(got)


def test_a_rate_beyond_the_other_rates_limits_is_a_field_error() -> None:
    """Code review F-2: it overflowed the stored cost, a 500."""
    crop = {"crop": "Cotton", "area": "1", "lines": []}
    for over in ({"installation_rate_per_ha": "1000000000000"}, {"installation_rate_per_ha": "1E27"},
                 {"sump": {"rate_per_ha": "1000000000000"}}):
        with pytest.raises(ValidationError, match="rate_per_ha may not exceed"):
            CalculateRequest.model_validate({"system_type": "drip", "crops": [crop], **over})


async def test_an_impossible_amount_is_a_field_error_and_keeps_the_draft(
        client: httpx.AsyncClient, office: Office, blocks: dict[str, str]) -> None:
    """The rate per hectare has no upper limit, so a mistyped one must not be a 500."""
    fo = await _as(client, office, "field_officer")
    q = await _saved(client, office, fo)
    app = await _app(client, office, fo)
    for amount, code in (("10000000000.00", "charge_amount_invalid"), ("9999999999.00", "document_total_too_large")):
        blocks.update(installation=amount)
        r = await _put(client, fo, q["id"], office)
        assert (r.status_code, _code(r)) == (422, code), r.text
        assert "calculation.installation_rate_per_ha" in r.json()["error"]["fields"]
    _has(await _ok(await client.get(f"{Q}/{q['id']}", headers=fo)))
    got = await _ok(await _post(client, fo, _body(office, app["lead"]["id"], app["id"])), 201)
    assert got["subsidy"] is None and [w for w in got["warnings"] if w.startswith("subsidy_not_filled")]
    _none(got)
