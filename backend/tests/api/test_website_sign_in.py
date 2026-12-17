# ruff: noqa: E501, F811  (request bodies and assertions; the fixture is imported)

"""FS-096 over the API: a number new to the CRM signs in on the website, gives a
name and place, and becomes a lead; the farmer's complaint, new request and
feedback. The definers are in tests/db/test_migration_097.py."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.integrations import cache
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key
from tests.api.test_customers import _cleanup, _mobile
from tests.api.test_portal import _forget, portal_on  # noqa: F401  (the fixture)

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]
WEB = {"purpose": "website"}


@pytest_asyncio.fixture(autouse=True)
async def _fresh_address() -> AsyncIterator[None]:
    """Every request here comes from one address, and its website bucket (10 an
    hour) outlives a test."""
    async def clear() -> None:
        r = cache.get_redis()
        async for key in r.scan_iter("otp:web-ip:*"):
            await r.delete(key)
    await clear()
    yield
    await clear()


async def _code(sessions: Sessions, m: str) -> str | None:
    s = sessions()
    try:
        return (await s.execute(text(
            "SELECT payload ->> 'code' FROM notification_outbox WHERE recipient = :m "
            "AND template_key = 'auth.otp' ORDER BY created_at DESC LIMIT 1"), {"m": m})).scalar_one_or_none()
    finally:
        await s.close()


async def _web_sign_in(client: httpx.AsyncClient, sessions: Sessions, mobile10: str) -> dict[str, str]:
    m = "91" + mobile10
    r = await client.post(f"{V1}/auth/otp/request", json={"mobile": m, **WEB})
    assert r.status_code == 202, r.text
    code = await _code(sessions, m)
    assert code, "a new number gets a website code"
    r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": m, "code": code, **WEB})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


async def _wipe(sessions: Sessions, mobiles: list[str]) -> None:
    """What the farmer made, before the account and the customer go; the shop's
    teardown removes the leads and complaints of its district."""
    s = sessions()
    e164 = ["+91" + m for m in mobiles]
    users = "(SELECT id FROM app_user WHERE mobile = ANY(:n) AND user_type = 'consumer')"
    for stmt in (
            "DELETE FROM rating WHERE customer_id IN (SELECT id FROM customer WHERE mobile = ANY(:e))",
            f"DELETE FROM notification_outbox WHERE template_key LIKE 'complaint.%' AND payload->>'complaint_no' IN (SELECT complaint_no::text FROM complaint WHERE raised_by IN {users})",
            f"DELETE FROM activity_event WHERE entity_type = 'complaint' AND entity_id IN (SELECT id FROM complaint WHERE raised_by IN {users})",
            f"DELETE FROM complaint WHERE raised_by IN {users}",
            "DELETE FROM activity_event WHERE customer_id IN (SELECT id FROM customer WHERE mobile = ANY(:e))"):
        await s.execute(text(stmt), {"n": ["91" + m for m in mobiles], "e": e164})
    await s.commit()
    await s.close()
    await _forget(sessions, mobiles)
    await _cleanup(sessions, mobiles)


async def test_a_new_number_signs_in_gives_a_name_and_becomes_a_lead(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    m = _mobile()
    try:
        h = await _web_sign_in(client, sessions, m)
        me = (await client.get(f"{V1}/auth/me", headers=h)).json()["data"]
        assert (me["full_name"], me["user_type"]) == ("", "consumer")
        pm = (await client.get(f"{V1}/portal/me", headers=h)).json()["data"]
        assert (pm["name"], pm["profile_complete"]) == ("", False)

        r = await client.post(f"{V1}/portal/complaints", json={"description": "x"}, headers={**h, **_key()})
        assert r.status_code == 409 and r.json()["error"]["code"] == "profile_required", r.text

        lists = (await client.get(f"{V1}/portal/lookups", headers=h)).json()["data"]
        assert lists["crops"] and lists["mis_systems"] and "commercial" in lists["inquiry_types"]

        body = {"name": "Kanubhai Rathod", "territory_id": shop.district, "village": "Vadod",
                "crops": [], "note": "Drip for 3 acres of cotton", "mis_system": "drip"}
        r = await client.post(f"{V1}/portal/profile", json=body, headers={**h, **_key()})
        assert r.status_code == 200, r.text
        assert (r.json()["data"]["name"], r.json()["data"]["profile_complete"]) == ("Kanubhai Rathod", True)
        assert (await client.get(f"{V1}/auth/me", headers=h)).json()["data"]["full_name"] == "Kanubhai Rathod"
        r = await client.post(f"{V1}/portal/profile", json=body, headers={**h, **_key()})
        assert r.status_code == 409 and r.json()["error"]["code"] == "profile_complete", r.text

        mine = (await client.get(f"{V1}/portal/enquiries", headers=h)).json()["data"]
        assert len(mine) == 1, "the farmer sees the request at once"
        admin = await endpoints._as(client, shop, "admin_sales")
        r = await client.get(f"{V1}/leads", headers=admin, params={"q": "+91" + m})
        found = [x for x in r.json()["data"] if x["inquiry_no"] == mine[0]["inquiry_no"]]
        assert found and found[0]["source"] == "website", r.text

        # signing in again goes straight in, as the same farmer
        h2 = await _web_sign_in(client, sessions, m)
        assert (await client.get(f"{V1}/portal/me", headers=h2)).json()["data"]["profile_complete"] is True
    finally:
        await _wipe(sessions, [m])


async def test_a_code_without_the_website_purpose_makes_no_account(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    m = _mobile()
    try:
        r = await client.post(f"{V1}/auth/otp/request", json={"mobile": "91" + m})
        assert r.status_code == 202
        assert await _code(sessions, "91" + m) is None, "an unknown number, today's rule"
        await client.post(f"{V1}/auth/otp/request", json={"mobile": "91" + m, **WEB})
        code = await _code(sessions, "91" + m)
        r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": "91" + m, "code": code})
        assert r.status_code == 401, "without the purpose, no account"
        s = sessions()
        made = (await s.execute(text("SELECT count(*) FROM customer WHERE mobile = :m"), {"m": "+91" + m})).scalar_one()
        await s.close()
        assert made == 0
    finally:
        await _wipe(sessions, [m])


async def test_a_dealer_signs_in_as_itself_from_the_website(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    s = sessions()
    dealer_mobile = str((await s.execute(text("SELECT mobile FROM app_user WHERE id = CAST(:u AS uuid)"),
                                         {"u": shop.ids["dealer"]})).scalar_one())
    await s.close()
    r = await client.post(f"{V1}/auth/otp/request", json={"mobile": dealer_mobile, **WEB})
    assert r.status_code == 202
    code = await _code(sessions, dealer_mobile)
    r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": dealer_mobile, "code": code, **WEB})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
    me = (await client.get(f"{V1}/auth/me", headers=h)).json()["data"]
    assert me["user_type"] == "partner_user" and me["id"] == shop.ids["dealer"]


async def test_the_farmers_complaint_request_and_feedback(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    m = _mobile()
    try:
        h = await _web_sign_in(client, sessions, m)
        r = await client.post(f"{V1}/portal/profile", headers={**h, **_key()}, json={
            "name": "Jayaben Solanki", "territory_id": shop.district, "village": "Vadod", "crops": []})
        assert r.status_code == 200, r.text

        r = await client.post(f"{V1}/portal/complaints", headers={**h, **_key()},
                              json={"order_no": None, "description": "The filter leaks at the joint"})
        assert r.status_code == 201, r.text
        complaint_no = r.json()["data"]["complaint_no"]
        listed = (await client.get(f"{V1}/portal/complaints", headers=h)).json()["data"]
        assert [x["complaint_no"] for x in listed] == [complaint_no]
        r = await client.post(f"{V1}/portal/complaints", headers={**h, **_key()},
                              json={"order_no": "SO/XX/2026-27/99999", "description": "x"})
        assert r.status_code == 422 and r.json()["error"]["code"] == "order_not_yours", r.text

        r = await client.post(f"{V1}/portal/enquiries", headers={**h, **_key()},
                              json={"land_hectares": "1.5", "note": "For the new plot"})
        assert r.status_code == 201, r.text
        r = await client.post(f"{V1}/portal/enquiries", headers={**h, **_key()}, json={"note": "again"})
        assert r.status_code == 201, "the profile's lead and two requests a day"
        second = r.json()["data"]
        r = await client.post(f"{V1}/portal/enquiries", headers={**h, **_key()}, json={"note": "third"})
        assert r.status_code == 200 and r.json()["data"]["inquiry_no"] == second["inquiry_no"], "past the cap"
        assert r.json()["data"]["created"] is False

        r = await client.post(f"{V1}/portal/feedback", headers={**h, **_key()},
                              json={"score": 5, "message": "Helpful officer"})
        assert r.status_code == 201, r.text
        admin = await endpoints._as(client, shop, "admin_sales")
        rows = (await client.get(f"{V1}/ratings", headers=admin, params={"target": "general"})).json()["data"]
        mine = [x for x in rows if x["id"] == r.json()["data"]["id"]]
        assert mine and mine[0]["customer"]["name"] == "Jayaben Solanki", rows[:2]
    finally:
        await _wipe(sessions, [m])


async def test_a_code_issued_to_an_account_makes_none_after_the_account_goes(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    """Rule 5's Redis half (code review F-4): only a code issued as 'website' makes
    an account. A code issued to a known number carries no mark, so verifying it
    after that account is gone makes nothing."""
    m = _mobile()
    try:
        await _web_sign_in(client, sessions, m)
        r = await client.post(f"{V1}/auth/otp/request", json={"mobile": "91" + m, **WEB})
        assert r.status_code == 202
        code = await _code(sessions, "91" + m)
        await _wipe(sessions, [m])
        r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": "91" + m, "code": code, **WEB})
        assert r.status_code == 401, r.text
        s = sessions()
        made = (await s.execute(text("SELECT count(*) FROM customer WHERE mobile = :m"), {"m": "+91" + m})).scalar_one()
        await s.close()
        assert made == 0
    finally:
        await _wipe(sessions, [m])


async def test_the_profile_is_undone_when_its_lead_fails(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    """Edge case 14: the profile and the lead are one transaction, and the farmer's
    claim is back after the intake principal's failed call."""
    m = _mobile()
    try:
        h = await _web_sign_in(client, sessions, m)
        r = await client.post(f"{V1}/portal/profile", headers={**h, **_key()}, json={
            "name": "Hirabhai Vasava", "territory_id": shop.district, "crops": [], "mis_system": "nonsense"})
        assert r.status_code == 422, r.text
        pm = (await client.get(f"{V1}/portal/me", headers=h)).json()["data"]
        assert (pm["name"], pm["profile_complete"]) == ("", False)
        r = await client.post(f"{V1}/portal/profile", headers={**h, **_key()}, json={
            "name": "Hirabhai Vasava", "territory_id": shop.district, "crops": []})
        assert r.status_code == 200, r.text
    finally:
        await _wipe(sessions, [m])


async def test_one_address_gets_ten_website_codes_an_hour(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions, portal_on: None) -> None:
    """Code review F-3: one script cannot spend the hour's codes for everyone."""
    mobiles = [_mobile() for _ in range(11)]
    try:
        for m in mobiles:
            r = await client.post(f"{V1}/auth/otp/request", json={"mobile": "91" + m, **WEB})
            assert r.status_code == 202
        sent = [await _code(sessions, "91" + m) for m in mobiles]
        assert all(sent[:10]) and sent[10] is None
    finally:
        await _wipe(sessions, mobiles)
