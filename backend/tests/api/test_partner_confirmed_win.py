"""FS-105: a partner's lead is won only when the partner confirms."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api import test_order_endpoints as endpoints
from tests.api import test_rewards as rewards
from tests.api import test_subsidy_applications as subsidy
from tests.api.conftest import V1, _key

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
office = subsidy.office
fake_engine = subsidy.fake_engine
Sessions = Callable[[], AsyncSession]


async def _dealer(client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> dict[str, str]:
    """The shop's dealer user, signed in by OTP as the app does."""
    s = sessions()
    mobile = (await s.execute(text("SELECT mobile FROM app_user WHERE id = CAST(:u AS uuid)"),
                              {"u": shop.ids["dealer"]})).scalar_one()
    await s.close()
    await client.post(f"{V1}/auth/otp/request", json={"mobile": mobile})
    s = sessions()
    code = (await s.execute(text(
        "SELECT payload ->> 'code' FROM notification_outbox WHERE recipient = :m "
        "ORDER BY created_at DESC LIMIT 1"), {"m": mobile})).scalar_one()
    await s.close()
    r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": mobile, "code": code})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


async def _quoted_partner_lead(client: httpx.AsyncClient, shop: Shop) -> tuple[dict[str, Any], dict[str, Any]]:
    """A field officer's lead, quoted, with the shop's dealer assigned; the quotation not yet accepted."""
    fo = await endpoints._as(client, shop, "field_officer")
    lead = (await client.post(f"{V1}/leads", headers={**fo, **_key()}, json={
        "farmer_name": "Kiritbhai Shah", "mobile": "97" + f"{uuid.uuid4().int % 10**8:08d}",
        "territory_id": shop.district, "inquiry_type": "commercial", "mis_system": "drip",
        "village": "Vadod"})).json()["data"]
    for stage in ("contacted", "qualified"):
        r = await client.post(f"{V1}/leads/{lead['id']}/transition", json={"to_stage": stage}, headers={**fo, **_key()})
        assert r.status_code == 200, r.text
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await client.post(f"{V1}/leads/{lead['id']}/assign", json={"assigned_partner_id": shop.partner},
                          headers={**admin, **_key()})
    assert r.status_code == 200, r.text
    r = await client.post(f"{V1}/quotations", headers={**fo, **_key()}, json={
        "lead_id": lead["id"], "sales_type": "commercial",
        "place_of_supply_territory_id": shop.district, "seller_gstin_id": shop.seller,
        "price_effective_date": endpoints.AS_OF,
        "lines": [{"product_id": shop.product, "qty": "20", "discount_pct": "5"}]})
    assert r.status_code == 201, r.text
    q = r.json()["data"]
    r = await client.post(f"{V1}/quotations/{q['id']}/send", json={"channel": "none"}, headers={**fo, **_key()})
    assert r.status_code == 200, r.text
    return lead, q


async def _accept(client: httpx.AsyncClient, shop: Shop, q: dict[str, Any]) -> None:
    fo = await endpoints._as(client, shop, "field_officer")
    r = await client.post(f"{V1}/quotations/{q['id']}/transition", json={"to": "accepted"}, headers={**fo, **_key()})
    assert r.status_code == 200, r.text


async def _lead(client: httpx.AsyncClient, h: dict[str, str], lead_id: str) -> dict[str, Any]:
    r = await client.get(f"{V1}/leads/{lead_id}", headers=h)
    assert r.status_code == 200, r.text
    return dict(r.json()["data"])


async def _events(sessions: Sessions, lead_id: str) -> list[tuple[str, dict[str, Any]]]:
    s = sessions()
    try:
        rows = (await s.execute(text(
            "SELECT kind, payload FROM activity_event WHERE lead_id = CAST(:l AS uuid) "
            "AND kind IN ('lead.stage_changed', 'lead.win_requested', 'lead.win_declined', 'lead.win_withdrawn') "
            "ORDER BY occurred_at, id"), {"l": lead_id})).all()
        return [(r.kind, dict(r.payload)) for r in rows]
    finally:
        await s.close()


async def _bells(sessions: Sessions, lead_id: str, kind: str) -> list[tuple[str, Any, Any]]:
    s = sessions()
    try:
        rows = (await s.execute(text(
            "SELECT recipient_id::text AS r, read_at, actor_name FROM notification "
            "WHERE resource_type = 'lead' AND resource_id = CAST(:l AS uuid) AND kind = :k "
            "ORDER BY created_at"), {"l": lead_id, "k": kind})).all()
        return [(r.r, r.read_at, r.actor_name) for r in rows]
    finally:
        await s.close()


async def test_an_accepted_quotation_asks_the_partner_who_confirms(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """Rules 1, 2, 6; EC-5, EC-8, EC-14, B-3: the lead keeps its stage, the dealer is
    asked without being told who asked, confirms, and the lead is won."""
    lead, q = await _quoted_partner_lead(client, shop)
    await _accept(client, shop, q)
    fo = await endpoints._as(client, shop, "field_officer")
    staff_view = await _lead(client, fo, lead["id"])
    assert staff_view["stage"] == "quoted" and staff_view["win_pending"] is True
    req = staff_view["win_request"]
    assert req["via"] == "quotation" and req["requested_by"]["id"] == shop.ids["field_officer"]
    events = await _events(sessions, lead["id"])
    assert [k for k, p in events if k == "lead.win_requested"] == ["lead.win_requested"]
    assert not [p for k, p in events if k == "lead.stage_changed" and p.get("to") == "won"]
    bells = await _bells(sessions, lead["id"], "lead_win_requested")
    assert [(r, a) for r, _, a in bells] == [(shop.ids["dealer"], None)], "the dealer, not told who asked"

    dealer = await _dealer(client, shop, sessions)
    seen = await _lead(client, dealer, lead["id"])
    assert seen["win_request"]["requested_by"] is None
    timeline = (await client.get(f"{V1}/leads/{lead['id']}/timeline", headers=dealer)).json()["data"]
    asked = [e for e in timeline if e["kind"] == "lead.win_requested"]
    assert asked and asked[0]["actor"] is None and "actor_name" not in (asked[0].get("payload") or {})

    r = await client.post(f"{V1}/leads/{lead['id']}/win-confirmation", headers={**fo, **_key()},
                          json={"decision": "confirm", "requested_at": req["requested_at"]})
    assert r.status_code == 403 and r.json()["error"]["code"] == "win_confirm_partner_only", r.text
    r = await client.post(f"{V1}/leads/{lead['id']}/win-confirmation", headers={**dealer, **_key()},
                          json={"decision": "confirm", "requested_at": seen["win_request"]["requested_at"]})
    assert r.status_code == 200, r.text
    won = r.json()["data"]
    assert won["stage"] == "won" and won["win_request"] is None and won["win_pending"] is False
    confirm = [p for k, p in await _events(sessions, lead["id"]) if k == "lead.stage_changed" and p.get("to") == "won"]
    assert len(confirm) == 1 and confirm[0]["via"] == "win_confirmation" and confirm[0]["requested_at"]
    assert all(read is not None for _, read, _ in await _bells(sessions, lead["id"], "lead_win_requested"))
    s = sessions()
    assert (await s.execute(text("SELECT won_at IS NOT NULL FROM lead WHERE id = CAST(:l AS uuid)"),
                            {"l": lead["id"]})).scalar_one()
    await s.close()


async def test_withdraw_then_won_by_hand_then_declined(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """Rules 3 to 5, EC-11, EC-15, EC-18: withdraw settles the bell; the Won button
    asks again; lost is refused while it waits; a stale answer and a bare decline are
    refused; the decline reaches the requester."""
    lead, q = await _quoted_partner_lead(client, shop)
    await _accept(client, shop, q)
    fo = await endpoints._as(client, shop, "field_officer")
    dealer = await _dealer(client, shop, sessions)
    first = (await _lead(client, fo, lead["id"]))["win_request"]

    r = await client.delete(f"{V1}/leads/{lead['id']}/win-request", headers={**dealer, **_key()})
    assert r.status_code == 403, r.text
    r = await client.delete(f"{V1}/leads/{lead['id']}/win-request", headers={**fo, **_key()})
    assert r.status_code == 204, r.text
    assert all(read is not None for _, read, _ in await _bells(sessions, lead["id"], "lead_win_requested"))
    r = await client.delete(f"{V1}/leads/{lead['id']}/win-request", headers={**fo, **_key()})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_win_request", r.text

    r = await client.post(f"{V1}/leads/{lead['id']}/transition", json={"to_stage": "won"}, headers={**fo, **_key()})
    assert r.status_code == 200, r.text
    again = r.json()["data"]
    assert again["stage"] == "quoted" and again["win_request"]["via"] == "stage_change"

    r = await client.post(f"{V1}/leads/{lead['id']}/transition", headers={**fo, **_key()},
                          json={"to_stage": "lost", "lost_reason_id": str(uuid.uuid4())})
    assert r.status_code == 409 and r.json()["error"]["code"] == "win_request_open", r.text
    r = await client.post(f"{V1}/leads/{lead['id']}/win-confirmation", headers={**dealer, **_key()},
                          json={"decision": "confirm", "requested_at": first["requested_at"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "win_request_changed", r.text
    r = await client.post(f"{V1}/leads/{lead['id']}/win-confirmation", headers={**dealer, **_key()},
                          json={"decision": "decline", "requested_at": again["win_request"]["requested_at"]})
    assert r.status_code == 422, r.text
    r = await client.post(f"{V1}/leads/{lead['id']}/win-confirmation", headers={**dealer, **_key()},
                          json={"decision": "decline", "requested_at": again["win_request"]["requested_at"],
                                "remark": "The farmer bought elsewhere"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["stage"] == "quoted" and r.json()["data"]["win_request"] is None
    declined = await _bells(sessions, lead["id"], "lead_win_declined")
    assert [x[0] for x in declined] == [shop.ids["field_officer"]], "requester and owner are one person here"
    kinds = [k for k, _ in await _events(sessions, lead["id"])]
    assert kinds.count("lead.win_requested") == 2 and kinds.count("lead.win_withdrawn") == 1
    assert kinds.count("lead.win_declined") == 1


async def test_a_partner_change_clears_and_a_merge_is_refused(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """EC-1, EC-9, B-1: through the API as app_role, a partner change clears the
    request with one event; a merge of a waiting lead is refused."""
    lead, q = await _quoted_partner_lead(client, shop)
    await _accept(client, shop, q)
    admin = await endpoints._as(client, shop, "admin_sales")
    other, _ = await _quoted_partner_lead(client, shop)
    r = await client.post(f"{V1}/leads/{lead['id']}/merge", json={"into_lead_id": other["id"]},
                          headers={**admin, **_key()})
    assert r.status_code == 422 and r.json()["error"]["code"] == "merge_win_pending", r.text
    r = await client.post(f"{V1}/leads/{lead['id']}/assign", json={"assigned_partner_id": None},
                          headers={**admin, **_key()})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["win_request"] is None
    withdrawn = [p for k, p in await _events(sessions, lead["id"]) if k == "lead.win_withdrawn"]
    assert [p["reason"] for p in withdrawn] == ["partner_changed"]


async def test_the_database_refuses_what_the_service_would_not_send(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """The guard and B-2: a staff session cannot set won on a partner's lead; a direct
    request with nothing accepted is refused; a viewer without edit gets 42501."""
    lead, _q = await _quoted_partner_lead(client, shop)
    s = await rewards._as_db(sessions, shop.ids["admin_sales"])
    try:
        with pytest.raises(DBAPIError, match=r"LWPND|only by the partner"):
            await s.execute(text("UPDATE lead SET stage = 'won' WHERE id = CAST(:l AS uuid)"), {"l": lead["id"]})
    finally:
        await s.rollback()
        await s.close()
    s = await rewards._as_db(sessions, shop.ids["field_officer"])
    try:
        with pytest.raises(DBAPIError, match=r"LWBAS|no accepted quotation"):
            await s.execute(text("SELECT lead_win_request(CAST(:l AS uuid), 'quotation')"), {"l": lead["id"]})
    finally:
        await s.rollback()
        await s.close()
    s = await rewards._as_db(sessions, shop.ids["account_manager"])
    try:
        with pytest.raises(DBAPIError, match=r"42501|not permitted"):
            await s.execute(text("SELECT lead_win_request(CAST(:l AS uuid), 'stage_change')"), {"l": lead["id"]})
    finally:
        await s.rollback()
        await s.close()
    s = await rewards._as_db(sessions, shop.ids["dealer"])
    try:
        with pytest.raises(DBAPIError, match=r"42501|partner declines"):
            await s.execute(text("SELECT lead_win_withdraw(CAST(:l AS uuid))"), {"l": lead["id"]})
    finally:
        await s.rollback()
        await s.close()


async def test_an_admins_request_on_an_officers_lead_and_everything_it_holds(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """Code review F-1, F-2, F-4: the officer reads who asked; a second Won changes
    nothing; the list and its count agree; delete, a change to dealership and a
    partner's lost are refused; a decline reaches the requester and the owner, and
    settles the partner's bell."""
    lead, q = await _quoted_partner_lead(client, shop)
    await _accept(client, shop, q)
    admin = await endpoints._as(client, shop, "admin_sales")
    fo = await endpoints._as(client, shop, "field_officer")
    r = await client.delete(f"{V1}/leads/{lead['id']}/win-request", headers={**fo, **_key()})
    assert r.status_code == 204, r.text
    r = await client.post(f"{V1}/leads/{lead['id']}/transition", json={"to_stage": "won"}, headers={**admin, **_key()})
    assert r.status_code == 200 and r.json()["data"]["win_request"]["via"] == "stage_change", r.text
    asked = r.json()["data"]["win_request"]
    r = await client.post(f"{V1}/leads/{lead['id']}/transition", json={"to_stage": "won"}, headers={**admin, **_key()})
    assert r.status_code == 200 and r.json()["data"]["win_request"]["requested_at"] == asked["requested_at"]

    seen = await _lead(client, fo, lead["id"])
    assert seen["win_request"]["requested_by"]["id"] == shop.ids["admin_sales"], "F-1: the officer reads who asked"
    listed = (await client.get(f"{V1}/leads", headers=fo, params={"win_pending": "true", "q": lead["inquiry_no"]})).json()["data"]
    assert [x["id"] for x in listed] == [lead["id"]] and listed[0]["win_request"]["requested_by"] is not None
    stats = (await client.get(f"{V1}/leads/stats", headers=fo, params={"win_pending": "true", "q": lead["inquiry_no"]})).json()
    assert stats["total"] == 1, stats

    r = await client.delete(f"{V1}/leads/{lead['id']}", headers={**admin, **_key()})
    assert r.status_code == 409 and r.json()["error"]["code"] == "win_request_open", r.text
    r = await client.patch(f"{V1}/leads/{lead['id']}", json={"inquiry_type": "dealership"}, headers={**admin, **_key()})
    assert r.status_code == 409 and r.json()["error"]["code"] == "win_request_open", r.text
    dealer = await _dealer(client, shop, sessions)
    r = await client.post(f"{V1}/leads/{lead['id']}/transition", headers={**dealer, **_key()},
                          json={"to_stage": "lost", "lost_reason_id": str(uuid.uuid4())})
    assert r.status_code == 409 and r.json()["error"]["code"] == "win_request_open", r.text

    r = await client.post(f"{V1}/leads/{lead['id']}/win-confirmation", headers={**dealer, **_key()},
                          json={"decision": "decline", "requested_at": asked["requested_at"], "remark": "Not yet"})
    assert r.status_code == 200, r.text
    told = sorted(x[0] for x in await _bells(sessions, lead["id"], "lead_win_declined"))
    assert told == sorted([shop.ids["field_officer"], shop.ids["admin_sales"]])
    assert all(read is not None for _, read, _ in await _bells(sessions, lead["id"], "lead_win_requested"))


async def test_a_partners_own_win_clears_the_request(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """R-8 through the API: the dealer marks its lead won instead of confirming."""
    lead, q = await _quoted_partner_lead(client, shop)
    await _accept(client, shop, q)
    dealer = await _dealer(client, shop, sessions)
    r = await client.post(f"{V1}/leads/{lead['id']}/transition", json={"to_stage": "won"}, headers={**dealer, **_key()})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["stage"] == "won" and r.json()["data"]["win_request"] is None
    withdrawn = [p for k, p in await _events(sessions, lead["id"]) if k == "lead.win_withdrawn"]
    assert [p["reason"] for p in withdrawn] == ["won_by_partner"]
    assert all(read is not None for _, read, _ in await _bells(sessions, lead["id"], "lead_win_requested"))


async def test_a_subsidy_file_asks_the_partner_and_its_cancel_clears_the_request(
        client: httpx.AsyncClient, office: subsidy.Office, fake_engine: list[Any],
        sessions: Sessions) -> None:
    """Code review F-2: the subsidy path, by a field officer and by a State
    Co-ordinator (no leads.edit, B-2), and the cancel that takes the basis away."""
    shop = office.shop
    admin = await endpoints._as(client, shop, "admin_sales")
    for who in ("field_officer", "state_coordinator"):
        h = await subsidy._as(client, office, who)
        maker = await subsidy._as(client, office, "field_officer")
        lead = await subsidy._lead(client, office, maker)
        r = await client.post(f"{V1}/leads/{lead['id']}/assign", json={"assigned_partner_id": shop.partner},
                              headers={**admin, **_key()})
        assert r.status_code == 200, r.text
        r = await subsidy._forward(client, h, lead["id"], office)
        assert r.status_code == 201, (who, r.text)
        app = r.json()["data"]
        seen = await _lead(client, admin, lead["id"])
        assert seen["stage"] == "qualified" and seen["win_request"]["via"] == "subsidy_application", who
        if who == "field_officer":
            r = await client.post(f"{subsidy.APPS}/{app['id']}/cancel", headers={**h, **_key()},
                                  json={"reason": "Wrong category"})
            assert r.status_code == 200, r.text
            assert (await _lead(client, admin, lead["id"]))["win_request"] is None
            withdrawn = [p for k, p in await _events(sessions, lead["id"]) if k == "lead.win_withdrawn"]
            assert [p["reason"] for p in withdrawn] == ["basis_cancelled"]
        else:
            # the coordinator is the requester; the office fixture deletes them next
            r = await client.delete(f"{V1}/leads/{lead['id']}/win-request", headers={**admin, **_key()})
            assert r.status_code == 204, r.text


async def test_a_confirm_and_a_decline_at_once_one_waits_then_finds_nothing(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """EC-11, code review F-2: the row lock. The second answer waits for the first,
    then finds no open request; the lead is won once, with no decline."""
    lead, q = await _quoted_partner_lead(client, shop)
    await _accept(client, shop, q)
    s = sessions()
    at = (await s.execute(text("SELECT win_requested_at FROM lead WHERE id = CAST(:l AS uuid)"),
                          {"l": lead["id"]})).scalar_one()
    await s.close()
    first = await rewards._as_db(sessions, shop.ids["dealer"])
    second = await rewards._as_db(sessions, shop.ids["dealer"])
    try:
        assert (await first.execute(text("SELECT lead_win_confirm(CAST(:l AS uuid), :a, 'confirm', NULL)"),
                                    {"l": lead["id"], "a": at})).scalar_one() == "won"
        await second.execute(text("SET LOCAL lock_timeout = '2s'"))
        with pytest.raises(DBAPIError, match=r"55P03|lock timeout"):
            await second.execute(text("SELECT lead_win_confirm(CAST(:l AS uuid), :a, 'decline', 'no')"),
                                 {"l": lead["id"], "a": at})
        await second.rollback()
        await first.commit()
        again = await rewards._as_db(sessions, shop.ids["dealer"])
        try:
            with pytest.raises(DBAPIError, match=r"LWNRQ|no open request"):
                await again.execute(text("SELECT lead_win_confirm(CAST(:l AS uuid), :a, 'decline', 'no')"),
                                    {"l": lead["id"], "a": at})
        finally:
            await again.rollback()
            await again.close()
    finally:
        await first.close()
        await second.close()
    kinds = [k for k, _ in await _events(sessions, lead["id"])]
    assert "lead.win_declined" not in kinds

