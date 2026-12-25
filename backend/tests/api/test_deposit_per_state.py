"""FS-102 over the API: a partner's deposit set per state. Builds on FS-071's helpers
(tests/api/test_fs071_partner_applications.py)."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api import test_fs071_partner_applications as fs071
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key

pytestmark = pytest.mark.db

shop = fs071.shop
apps = fs071.apps
setting = fs071.setting
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]
MAPS = ("dealer_deposit_by_state", "distributor_deposit_by_state")


@pytest_asyncio.fixture
async def maps(sessions: Sessions, setting: fs071.SetSetting) -> AsyncIterator[None]:
    """Both maps empty after the test, and no setting row naming the shop's admin,
    whom the shop's teardown deletes."""
    yield
    c = sessions()
    await c.execute(text("UPDATE app_setting SET value = '{}' WHERE key = ANY(:k)"), {"k": list(MAPS)})
    await c.execute(text("UPDATE app_setting SET updated_by = NULL WHERE key = ANY(:k)"),
                    {"k": [*MAPS, *fs071.KEYS]})
    await c.commit()
    await c.close()


async def _patch(client: httpx.AsyncClient, h: dict[str, str], values: dict[str, Any]) -> httpx.Response:
    return await client.patch(f"{V1}/settings", headers={**h, **_key()}, json={"values": values})


async def _events(sessions: Sessions, app_id: str) -> dict[str, Any]:
    s = sessions()
    try:
        return {r.kind: r.payload for r in (await s.execute(text(
            "SELECT kind, payload FROM activity_event WHERE entity_type = 'dealer_application' "
            "AND entity_id = CAST(:a AS uuid)"), {"a": app_id})).all()}
    finally:
        await s.close()


async def test_the_settings_list_and_save_a_map(
        client: httpx.AsyncClient, shop: Shop, maps: None) -> None:
    admin = await endpoints._as(client, shop, "admin_sales")
    got = {x["key"]: x for x in (await client.get(f"{V1}/settings", headers=admin)).json()["data"]}
    assert all(got[k]["kind"] == "state_amounts" and got[k]["value"] == {} and got[k]["max"] == 10_000_000 for k in MAPS)
    r = await _patch(client, admin, {"dealer_deposit_by_state": {f" {shop.code.lower()} ": 50000}})
    assert r.status_code == 200, r.text
    saved = next(x for x in r.json()["data"] if x["key"] == "dealer_deposit_by_state")
    assert saved["value"] == {shop.code: 50000}


@pytest.mark.parametrize("value", [{"GJ": "50000"}, {"GJ": 50000.5}, {"GJ": True}])
async def test_a_value_of_the_wrong_type_is_refused_by_the_schema(
        client: httpx.AsyncClient, shop: Shop, maps: None, value: dict[str, Any]) -> None:
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await _patch(client, admin, {"dealer_deposit_by_state": value})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert any(k.startswith("values.dealer_deposit_by_state") for k in r.json()["error"]["fields"]), r.json()


@pytest.mark.parametrize(("value", "says"), [
    ({"XQ9": 1}, "no state XQ9"),
    ({"gj": 1, "GJ": 2}, "a state is listed twice"),
    ({"GJ": -1}, "GJ must be whole rupees, 0 to 10000000"),
    ({"GJ": 10_000_001}, "GJ must be whole rupees, 0 to 10000000"),
])
async def test_a_database_refusal_names_the_setting_and_the_code(
        client: httpx.AsyncClient, shop: Shop, maps: None, value: dict[str, Any], says: str) -> None:
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await _patch(client, admin, {"dealer_deposit_by_state": value, "dealer_deposit_amount": 100})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert r.json()["error"]["fields"] == {"dealer_deposit_by_state": says}


async def test_an_application_copies_its_states_amount_and_says_from_where(
        client: httpx.AsyncClient, shop: Shop, apps: list[str], setting: fs071.SetSetting,
        maps: None, sessions: Sessions) -> None:
    admin = await endpoints._as(client, shop, "admin_sales")
    fo = await endpoints._as(client, shop, "field_officer")
    await setting("dealer_deposit_amount", "25000")
    await setting("distributor_deposit_amount", "75000")
    plain, _, _ = await fs071._new(client, shop, fo, apps)
    assert plain["deposit"]["amount_set"] == "25000.00"
    assert (await _patch(client, admin, {"dealer_deposit_by_state": {shop.code: 50000},
                                         "distributor_deposit_by_state": {shop.code: 0}})).status_code == 200
    app, _, _ = await fs071._new(client, shop, fo, apps)
    assert app["deposit"]["amount_set"] == "50000.00"
    created = (await _events(sessions, app["id"]))["dealer_application.created"]
    assert (created["deposit_set"], created["deposit_rule"]) == ("50000.00", f"state:{shop.code}")
    assert (await _events(sessions, plain["id"]))["dealer_application.created"]["deposit_rule"] == "default"

    r = await client.patch(f"{V1}/dealer-applications/{app['id']}", headers={**fo, **_key()},
                           json={"partner_type": "distributor"})
    assert r.status_code == 200 and r.json()["data"]["deposit"]["amount_set"] == "0.00", "0 in the map: no deposit"
    changed = (await _events(sessions, app["id"]))["dealer_application.type_changed"]
    assert changed["deposit_rule"] == f"state:{shop.code}"

    assert (await _patch(client, admin, {"distributor_deposit_by_state": {}})).status_code == 200
    got = (await client.get(f"{V1}/dealer-applications/{app['id']}", headers=fo)).json()["data"]
    assert got["deposit"]["amount_set"] == "0.00", "rule 2: the map's 0 stays, not the default's 75000"


async def test_a_listed_states_code_is_locked_and_says_why(
        client: httpx.AsyncClient, shop: Shop, maps: None) -> None:
    """EC-2, plan review R-2: the flag and the refusal agree, and the refusal is a 422."""
    admin = await endpoints._as(client, shop, "admin_sales")
    state = await client.get(f"{V1}/territories/{shop.state}", headers=admin)
    assert state.status_code == 200 and state.json()["data"]["code_locked"] is False
    assert (await _patch(client, admin, {"dealer_deposit_by_state": {shop.code: 1}})).status_code == 200
    assert (await client.get(f"{V1}/territories/{shop.state}", headers=admin)).json()["data"]["code_locked"] is True
    r = await client.patch(f"{V1}/territories/{shop.state}", headers={**admin, **_key()}, json={"code": shop.code + "X"})
    assert r.status_code == 422, r.text
    assert "deposit setting" in r.json()["error"]["fields"]["code"]


async def test_a_case_only_resave_is_not_a_change(
        client: httpx.AsyncClient, shop: Shop, maps: None, sessions: Sessions) -> None:
    """Plan review R-7: the service sends the keys as the trigger stores them."""
    admin = await endpoints._as(client, shop, "admin_sales")
    assert (await _patch(client, admin, {"dealer_deposit_by_state": {shop.code: 5}})).status_code == 200
    s = sessions()
    count = "SELECT count(*) FROM activity_event WHERE kind = 'setting.changed' AND payload ->> 'key' = 'dealer_deposit_by_state'"
    before = (await s.execute(text(count))).scalar_one()
    await s.close()
    assert (await _patch(client, admin, {"dealer_deposit_by_state": {shop.code.lower(): 5}})).status_code == 200
    s = sessions()
    assert (await s.execute(text(count))).scalar_one() == before
    await s.close()
