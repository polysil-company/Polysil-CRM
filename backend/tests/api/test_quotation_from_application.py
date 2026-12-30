"""FS-112 rev 2: a quotation made from a subsidy application is saved with its subsidy."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.errors import NotFoundError, ValidationFailed
from api.schemas.subsidy import CalculateRequest
from api.services import quotation_subsidy, rate_lock
from api.services.clock import today_ist
from tests.api import test_order_endpoints as endpoints
from tests.api import test_subsidy_applications as apps_t
from tests.api.conftest import _key
from tests.api.test_subsidised_quotations import Q, _code
from tests.api.test_subsidy_applications import Office, _app, _as, _lead

pytestmark = pytest.mark.db

shop = endpoints.shop
office = apps_t.office
fake_engine = apps_t.fake_engine
Sessions = Callable[[], AsyncSession]
FIELD = "subsidy_application_id"
OWN_DATE = ("UPDATE subsidy_application SET calculation_request = "
            "jsonb_set(calculation_request, '{as_of}', '\"2020-01-01\"') WHERE id = CAST(:a AS uuid)")


def _body(o: Office, lead_id: str, app_id: str, **over: Any) -> dict[str, Any]:
    return {"lead_id": lead_id, "sales_type": "subsidised", FIELD: app_id,
            "place_of_supply_territory_id": o.shop.district, "seller_gstin_id": o.shop.seller,
            "price_effective_date": endpoints.AS_OF,
            "lines": [{"product_id": o.shop.product, "qty": "20", "discount_pct": "5"}], **over}


async def _post(client: httpx.AsyncClient, h: dict[str, str], body: dict[str, Any],
                key: dict[str, str] | None = None) -> httpx.Response:
    return await client.post(Q, headers={**h, **(key or _key())}, json=body)


async def _run(sessions: Sessions, sql: str, **params: Any) -> Any:
    s = sessions()
    try:
        got = await s.execute(text(sql), params)
        rows = got.all() if got.returns_rows else None
        await s.commit()
        return rows
    finally:
        await s.close()


def _not_filled(q: dict[str, Any]) -> str:
    """The one reason, of a draft saved without its subsidy."""
    assert q["subsidy"] is None and q["lines"], q
    said = [w for w in q["warnings"] if w.startswith("subsidy_not_filled: ")]
    assert len(said) == 1, q["warnings"]
    reason = said[0].removeprefix("subsidy_not_filled: ")
    assert "Some fields need correcting" not in reason and "calculation." not in reason, reason
    return reason


async def test_the_quotation_is_saved_with_the_applications_subsidy(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    """Rules 1 to 4 and 6: the application's design and category, at the list's rate on
    the quotation's date, ready to send with no second step. The application keeps its own."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    # the price moved since: the quotation's date reads the 2020 list
    await _run(sessions, "UPDATE price_list_item SET rate = rate + 1.25 WHERE product_id IN (CAST(:p AS uuid), CAST(:f AS uuid)) "
               "AND price_list_id IN (SELECT id FROM price_list WHERE name LIKE 'order list %')",
               p=office.lateral, f=office.filter)
    # and the application has a date of its own
    await _run(sessions, OWN_DATE, a=app["id"])
    # and a unit cost table of its own, which the quotation keeps (FS-119)
    await _run(sessions, OWN_DATE.replace("{as_of}", "{unit_cost_as_of}").replace("2020-01-01", "2020-02-01"),
               a=app["id"])
    lead = app["lead"]["id"]
    key = _key()
    r = await _post(client, fo, _body(office, lead, app["id"].upper()), key)
    assert r.status_code == 201, r.text
    q = r.json()["data"]
    s = q["subsidy"]
    assert (s["scheme"], s["category"]["code"], s["subsidy"], s["farmer_share"]) == \
        ("GGRC", "small_farmer", "70000.50", "17500.25")
    assert not [w for w in q["warnings"] if w.startswith(("subsidy_not_filled", "subsidy_differs"))]
    assert any(w.startswith("calculation_total_differs") for w in q["warnings"]), "still told"

    ran = fake_engine[-1]
    assert ran.as_of == dt.date.fromisoformat(endpoints.AS_OF)
    assert ran.unit_cost_as_of == dt.date(2020, 2, 1) and s["unit_cost_as_of"] == "2020-02-01"
    line = ran.crops[0].lines[0]
    assert (str(line.rate), str(line.qty), line.uom) == ("13.75", "100", "MTR")
    assert str(ran.head_lines[0].rate) == "3501.25"
    kept = await _run(sessions, "SELECT calculation_request->'crops'->0->'lines'->0->>'rate' AS rate "
                      "FROM subsidy_application WHERE id = CAST(:a AS uuid)", a=app["id"])
    assert kept[0].rate == "12.50", "the application is not changed"
    kinds = [r.kind for r in await _run(
        sessions, "SELECT kind FROM activity_event WHERE entity_id = CAST(:q AS uuid)", q=q["id"])]
    assert sorted(kinds) == ["quotation.created", "quotation.subsidy_set"], kinds

    again = await _post(client, fo, _body(office, lead, app["id"].upper()), key)
    assert again.status_code == 201 and again.json()["data"] == q, "a replay answers the same"
    r = await client.post(f"{Q}/{q['id']}/send", headers={**fo, **_key()}, json={"channel": "none"})
    assert r.status_code == 200, r.text


async def test_a_wrong_application_is_refused_and_saves_nothing(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    lead, other = app["lead"]["id"], await _lead(client, office, fo)
    dealer = _body(office, lead, app["id"], partner_id=office.shop.partner, sales_type="commercial")
    del dealer["lead_id"]
    cases = [(_body(office, other["id"], app["id"]), "application_of_another_lead"),
             (_body(office, lead, str(uuid.uuid4())), "application_not_readable"),
             (_body(office, lead, app["id"], sales_type="commercial"), "not_subsidised"),
             (dealer, "not_subsidised")]
    for body, code in cases:
        r = await _post(client, fo, body)
        assert r.status_code == 422 and _code(r) == code, (code, r.text)
        assert FIELD in r.json()["error"]["fields"]
    await _run(sessions, "UPDATE subsidy_application SET status = 'cancelled', cancel_reason = 'test' "
               "WHERE id = CAST(:a AS uuid)", a=app["id"])
    r = await _post(client, fo, _body(office, lead, app["id"]))
    assert r.status_code == 422 and _code(r) == "application_cancelled", r.text
    left = await _run(sessions, "SELECT count(*) AS n FROM quotation WHERE territory_id = CAST(:t AS uuid)",
                      t=office.shop.district)
    assert left[0].n == 0


async def test_an_application_the_caller_cannot_see_is_not_used(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    """The negative case: the field officer still sees the lead, not the application."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    await _run(sessions, "UPDATE subsidy_application SET owner_user_id = CAST(:u AS uuid), "
               "owner_org_unit_id = (SELECT id FROM org_unit WHERE parent_id IS NULL LIMIT 1) "
               "WHERE id = CAST(:a AS uuid)", u=office.stranger_id, a=app["id"])
    seen = await client.get(f"{apps_t.APPS}/{app['id']}", headers=fo)
    assert seen.status_code == 404, "the set-up hides it"
    r = await _post(client, fo, _body(office, app["lead"]["id"], app["id"]))
    assert r.status_code == 422 and _code(r) == "application_not_readable", r.text


async def test_a_design_that_cannot_be_calculated_still_saves_the_draft(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule 5, one application through each cause; every reason names what to look at."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    body = _body(office, app["lead"]["id"], app["id"])
    ran = len(fake_engine)

    async def reason(**over: Any) -> str:
        r = await _post(client, fo, {**body, **over})
        assert r.status_code == 201, r.text
        q = r.json()["data"]
        kinds = await _run(sessions, "SELECT kind FROM activity_event WHERE entity_id = CAST(:q AS uuid)", q=q["id"])
        assert [k.kind for k in kinds] == ["quotation.created"]
        return _not_filled(q)

    async def stored(sql: str, **params: Any) -> None:
        await _run(sessions, f"UPDATE subsidy_application SET {sql} WHERE id = CAST(:a AS uuid)", a=app["id"], **params)

    # a unit changed since: the stored quantity is in the old one, so it is never re-read
    unit = "UPDATE product SET uom_id = (SELECT id FROM uom WHERE code = :u) WHERE id = CAST(:p AS uuid)"
    await _run(sessions, unit, u="NOS.", p=office.lateral)
    assert await reason() == "16 mm lateral: This item is sold per NOS."
    await _run(sessions, unit, u="MTR", p=office.lateral)

    await _run(sessions, "DELETE FROM price_list_item WHERE product_id = CAST(:p AS uuid) "
               "AND price_list_id IN (SELECT id FROM price_list WHERE name LIKE 'order list %')",
               p=office.lateral)
    assert (await reason()).startswith("16 mm lateral: No price on 2020-06-15")

    before = (await _run(sessions, "SELECT CAST(calculation_request AS text) AS c FROM subsidy_application "
                         "WHERE id = CAST(:a AS uuid)", a=app["id"]))[0].c
    await stored("calculation_request = calculation_request || CAST(:x AS jsonb)", x='{"old_key": "SECRET-9"}')
    old = await reason()
    assert "older format" in old and "SECRET" not in old
    await stored("calculation_request = CAST(:x AS jsonb) #- '{head_lines,0,product_id}'", x=before)
    assert (await reason()).startswith("Screen filter: Pick the item from the price list")
    await stored("calculation_request = CAST(:x AS jsonb) || CAST('{\"scheme\": \"CG\"}' AS jsonb)", x=before)
    assert await reason() == "This lead's scheme is GGRC."
    await stored("calculation_request = CAST(:x AS jsonb)", x=before)
    # the shop's own product on a list in force now, so the quotation itself is priced
    await _run(sessions, "INSERT INTO price_list_item (price_list_id, product_id, rate) SELECT id, CAST(:p AS uuid), 100 "
               "FROM price_list WHERE state_territory_id = CAST(:s AS uuid) AND name LIKE 'subsidy list %'",
               p=office.shop.product, s=office.shop.state)
    try:
        ahead = await reason(price_effective_date=(today_ist() + dt.timedelta(days=2)).isoformat())
    finally:
        # it was priced on the office's own list, which the office's teardown deletes first
        await _run(sessions, "DELETE FROM quotation WHERE lead_id = CAST(:l AS uuid) AND price_effective_date > DATE '2021-01-01'",
                   l=app["lead"]["id"])
    assert "price date is in the future" in ahead
    await _run(sessions, "UPDATE lead SET mis_system_id = (SELECT id FROM mis_system WHERE code = 'sprinkler') "
               "WHERE id = CAST(:l AS uuid)", l=app["lead"]["id"])
    assert await reason() == "The lead's system is sprinkler."
    await _run(sessions, "UPDATE lead SET mis_system_id = (SELECT id FROM mis_system WHERE code = 'drip') "
               "WHERE id = CAST(:l AS uuid)", l=app["lead"]["id"])
    assert len(fake_engine) == ran, "all refused before the calculation"


async def test_a_date_with_no_masters_still_saves_the_draft(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        monkeypatch: pytest.MonkeyPatch) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)

    async def none_then(db: AsyncSession, req: CalculateRequest) -> None:
        raise NotFoundError(f"No drip categories are in force on {req.as_of}.")
    monkeypatch.setattr(quotation_subsidy.engine, "calculate", none_then)
    r = await _post(client, fo, _body(office, app["lead"]["id"], app["id"]))
    assert r.status_code == 201, r.text
    assert _not_filled(r.json()["data"]) == "No drip categories are in force on 2020-06-15."


async def test_the_design_is_priced_as_the_quotation_is(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    """Rule 2: the automatic list, a chosen one and the dealer's each give their own rate."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    lead, shop = app["lead"]["id"], office.shop
    items = {shop.product: "90", office.lateral: "20", office.filter: "4000"}
    subsidised = (await _run(
        sessions, "INSERT INTO price_list (name, state_territory_id, channel_tier, sales_type, status, published_at, "
        "effective_from, effective_to) VALUES (:n, CAST(:s AS uuid), 'farmer', 'subsidised', 'published', now(), "
        "DATE '2020-01-01', DATE '2021-01-01') RETURNING id::text AS id",
        n=f"typed {uuid.uuid4().hex[:6]}", s=shop.state))[0].id
    lists = {r.name.rsplit(" ", 1)[0]: r.id for r in await _run(
        sessions, "SELECT id::text AS id, name::text AS name FROM price_list WHERE state_territory_id = CAST(:s AS uuid)", s=shop.state)}
    add = "INSERT INTO price_list_item (price_list_id, product_id, rate) VALUES (CAST(:l AS uuid), CAST(:p AS uuid), CAST(:r AS numeric))"
    for product, rate in items.items():
        await _run(sessions, add, l=subsidised, p=product, r=rate)
    for product, rate in ((office.lateral, "11"), (office.filter, "3000")):
        await _run(sessions, add, l=lists["order dealer list"], p=product, r=rate)

    for over, lateral, head in (({"partner_id": None}, "20.00", "4000.00"),
                                ({"partner_id": None, "chosen_price_list_id": lists["order list"]}, "12.50", "3500.00"),
                                ({"partner_id": shop.partner}, "11.00", "3000.00")):
        r = await _post(client, fo, _body(office, lead, app["id"], **over))
        assert r.status_code == 201 and r.json()["data"]["subsidy"], (over, r.text)
        ran = fake_engine[-1]
        assert (str(ran.crops[0].lines[0].rate), str(ran.head_lines[0].rate)) == (lateral, head), over


async def test_another_states_scheme_keeps_its_typed_rates_on_the_quotations_date(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rules 2 and 3 where no price list binds the lines (CG, RJ, UP, AP): nothing else
    puts the quotation's date on the calculation there."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    await _run(sessions, OWN_DATE, a=app["id"])
    await _run(sessions, "UPDATE price_list_item SET rate = 99 WHERE product_id = CAST(:p AS uuid)", p=office.lateral)
    monkeypatch.setattr(rate_lock, "LOCKED_SCHEMES", frozenset())
    r = await _post(client, fo, _body(office, app["lead"]["id"], app["id"]))
    assert r.status_code == 201 and r.json()["data"]["subsidy"], r.text
    ran = fake_engine[-1]
    assert ran.as_of == dt.date.fromisoformat(endpoints.AS_OF)
    assert str(ran.crops[0].lines[0].rate) == "12.50"


async def test_the_farmers_own_pvc_travels_with_the_design(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest]) -> None:
    """FS-117: the table is stored with an application, read back as it was sent, and used by
    the quotation made from it. A design without one has no key, and the engine sees none."""
    fo = await _as(client, office, "field_officer")
    pipes = [{"size_mm": 63, "qty": "45", "rate": "85.50"}, {"size_mm": 90, "qty": "120", "rate": "160"}]
    for table in (pipes, None):
        lead = await _lead(client, office, fo)
        calc = {**apps_t._calc(office), "pvc_existing": True, **({"existing_pvc": table} if table else {})}
        r = await client.post(apps_t.APPS, headers={**fo, **_key()}, json={
            "lead_id": lead["id"], "category_code": "small_farmer", "calculation": calc})
        assert r.status_code == 201, r.text
        app = r.json()["data"]
        r = await client.get(f"{apps_t.APPS}/{app['id']}/calculation-request", headers=fo)
        design = r.json()["data"]["calculation"]
        assert design["pvc_existing"] is True and design.get("existing_pvc", "absent") == (table or "absent")
        r = await _post(client, fo, _body(office, lead["id"], app["id"]))
        assert r.status_code == 201 and r.json()["data"]["subsidy"], r.text
        used = fake_engine[-1].existing_pvc
        assert (used and [p.model_dump(mode="json") for p in used]) == table


async def test_a_category_that_no_longer_applies_and_a_moved_figure_are_told(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    lead = app["lead"]["id"]
    await _run(sessions, "UPDATE subsidy_application SET farmer_share = farmer_share + 1 WHERE id = CAST(:a AS uuid)", a=app["id"])
    q = (await _post(client, fo, _body(office, lead, app["id"]))).json()["data"]
    assert q["subsidy"]["farmer_share"] == "17500.25"
    told = [w for w in q["warnings"] if w.startswith("subsidy_differs_from_application: ")]
    assert len(told) == 1 and not any(c.isdigit() for c in told[0]), "no figure of the application's"

    await _run(sessions, "UPDATE subsidy_application SET category_code = 'general' WHERE id = CAST(:a AS uuid)", a=app["id"])
    q = (await _post(client, fo, _body(office, lead, app["id"]))).json()["data"]
    assert _not_filled(q) == "The farmer's category: over the cap for this crop."


async def test_an_application_on_a_merged_lead_is_the_survivors(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    survivor = await _lead(client, office, fo)
    # the row a merge leaves behind; the merge itself is the lead tests' business
    await _run(sessions, "UPDATE lead SET stage = 'merged', merged_into_id = CAST(:s AS uuid) "
               "WHERE id = CAST(:l AS uuid)", s=survivor["id"], l=app["lead"]["id"])
    r = await _post(client, fo, _body(office, survivor["id"], app["id"]))
    assert r.status_code == 201, r.text
    assert r.json()["data"]["subsidy"]["subsidy"] == "70000.50"


async def test_a_fault_is_not_reported_as_a_design_problem(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only a refused rule keeps the draft: a database fault fails the request whole."""
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)

    async def broken(db: AsyncSession, req: CalculateRequest) -> None:
        await db.execute(text("SELECT 1 / 0"))
    monkeypatch.setattr(quotation_subsidy.engine, "calculate", broken)
    body = _body(office, app["lead"]["id"], app["id"])
    try:
        r = await _post(client, fo, body)
        assert r.status_code == 500, r.text
    except Exception as exc:                # the test client re-raises what the server did
        assert "division by zero" in str(exc), exc
    left = await _run(sessions, "SELECT count(*) AS n FROM quotation WHERE lead_id = CAST(:l AS uuid)", l=app["lead"]["id"])
    assert left[0].n == 0


def test_a_reason_is_one_sentence_that_names_the_item() -> None:
    req = CalculateRequest.model_validate({"system_type": "drip", "crops": [
        {"crop": "Cotton", "area": "1", "lateral_spacing": "1.2", "lines": [
            {"description": "PVC pipe", "uom": "MTR", "rate": "1", "qty": "1"}]}],
        "head_lines": [{"description": "Filter", "uom": "NOS.", "rate": "1", "qty": "1"}]})
    line, head = "calculation.crops[0].lines[0].product_id", "calculation.head_lines[0].rate"
    reason = quotation_subsidy._reason
    assert reason(ValidationFailed(fields={line: "No price.", head: "x"}), req) == "PVC pipe: No price, and 1 more."
    assert reason(ValidationFailed(fields={line: "PVC Pipe is no longer sold."}), req) == "PVC Pipe is no longer sold."
    assert reason(ValidationFailed(fields={"calculation.system_type": "the lead's system is drip"}), req) == "The lead's system is drip."
    assert reason(ValidationFailed("No subsidy scheme covers this.", fields={"lead_id": "no scheme"}), None) == "No subsidy scheme covers this."
