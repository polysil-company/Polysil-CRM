"""Offices, territories and partners, against the real app and the real database
(FS-006 section 4). Reuses the committed administrator of the people tests, whose
teardown removes everything created under it.

Partners are the one scoped table here, so the partner-caller path is driven end
to end: a dealer's user signs in by OTP, sees its own subtree, edits its contact
details, and is refused on credit terms and on close.
"""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.domain import identity
from tests.api.conftest import Admin, Staff, _auth, _key, _staff_body

pytestmark = pytest.mark.db

V1 = "/api/v1"


async def _post(client: httpx.AsyncClient, h: dict[str, str], path: str, body: dict | None,
                expect: int = 201) -> dict:
    r = await client.post(f"{V1}{path}", json=body, headers={**h, **_key()})
    assert r.status_code == expect, r.text
    return r.json()


async def _read_code(sessions: Callable[[], AsyncSession], mobile: str) -> str:
    s = sessions()
    code = (await s.execute(text(
        "SELECT payload ->> 'code' FROM notification_outbox WHERE recipient = :m "
        "ORDER BY created_at DESC LIMIT 1"), {"m": mobile})).scalar_one()
    await s.rollback()
    return str(code)


# ── offices ──────────────────────────────────────────────────────────────────

async def test_offices_are_created_moved_closed_and_reopened(
        client: httpx.AsyncClient, admin: Admin, staff: Staff) -> None:
    h = await _auth(client, admin.user)
    tag = uuid.uuid4().hex[:6]
    region = (await _post(client, h, "/org-units", {
        "name": f"Region {tag}", "role_level": 4, "parent_id": admin.user.org_unit_id}))["data"]
    assert region["parent"]["id"] == admin.user.org_unit_id and region["is_open"] is True
    assert region["active_users"] == 0 and region["territory"] is None
    district = (await _post(client, h, "/org-units", {
        "name": f"District {tag}", "role_level": 2, "parent_id": region["id"],
        "territory_id": admin.territory_id}))["data"]
    assert district["territory"]["id"] == admin.territory_id
    dup = await client.post(f"{V1}/org-units", json={
        "name": f"  district {tag} ", "role_level": 2, "parent_id": region["id"]},
        headers={**h, **_key()})
    assert dup.status_code == 422 and "name" in dup.json()["error"]["fields"]

    # the tree with counts, readable by a plain staff user; writes need masters.edit
    dm = await _auth(client, staff)
    listed = await client.get(f"{V1}/org-units", params={"parent_id": region["id"]}, headers=dm)
    assert listed.status_code == 200
    assert [o["id"] for o in listed.json()["data"]] == [district["id"]]
    assert (await client.post(f"{V1}/org-units", json={"name": "x", "role_level": 1},
                              headers={**dm, **_key()})).status_code == 403

    # a move under its own descendant is refused; a real move takes
    cycle = await client.patch(f"{V1}/org-units/{region['id']}", json={"parent_id": district["id"]},
                               headers={**h, **_key()})
    assert cycle.status_code == 422 and "parent_id" in cycle.json()["error"]["fields"], cycle.text
    moved = await client.patch(f"{V1}/org-units/{district['id']}",
                               json={"parent_id": admin.user.org_unit_id, "name": f"Moved {tag}"},
                               headers={**h, **_key()})
    assert moved.status_code == 200
    assert moved.json()["data"]["parent"]["id"] == admin.user.org_unit_id

    # an office with an active person cannot close; move them and it can
    person = (await client.post(f"{V1}/users", json=_staff_body(admin, org_unit_id=district["id"]),
                                headers={**h, **_key()})).json()["data"]
    counted = await client.get(f"{V1}/org-units/{district['id']}", headers=h)
    assert counted.json()["data"]["active_users"] == 1
    refused = await client.post(f"{V1}/org-units/{district['id']}/close", headers={**h, **_key()})
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["fields"] == {"id": "active users are anchored here"}
    assert (await client.patch(f"{V1}/users/{person['id']}",
                               json={"org_unit_id": admin.user.org_unit_id},
                               headers={**h, **_key()})).status_code == 200
    closed = await client.post(f"{V1}/org-units/{district['id']}/close", headers={**h, **_key()})
    assert closed.status_code == 200 and closed.json()["data"]["is_open"] is False
    assert closed.json()["data"]["closed_at"] is not None
    again = await client.post(f"{V1}/org-units/{district['id']}/close", headers={**h, **_key()})
    assert again.status_code == 200
    # nobody can be created into a closed office
    into = await client.post(f"{V1}/users", json=_staff_body(admin, org_unit_id=district["id"]),
                             headers={**h, **_key()})
    assert into.status_code == 422 and "org_unit_id" in into.json()["error"]["fields"]
    reopened = await client.post(f"{V1}/org-units/{district['id']}/reopen",
                                 headers={**h, **_key()})
    assert reopened.status_code == 200 and reopened.json()["data"]["is_open"] is True
    only_closed = await client.get(f"{V1}/org-units", params={"is_open": "false", "q": tag},
                                   headers=h)
    assert only_closed.json()["data"] == []


async def test_the_system_office_is_not_listed_or_assignable(
        client: httpx.AsyncClient, admin: Admin) -> None:
    """The System principal's office carries jobs and intake, never a person."""
    system = identity.SYSTEM_ORG_UNIT_ID
    h = await _auth(client, admin.user)
    listed = await client.get(f"{V1}/org-units", params={"limit": 100}, headers=h)
    assert listed.status_code == 200
    assert system not in [o["id"] for o in listed.json()["data"]]
    named = await client.get(f"{V1}/org-units", params={"q": "System"}, headers=h)
    assert system not in [o["id"] for o in named.json()["data"]]

    person = await client.post(f"{V1}/users", json=_staff_body(admin, org_unit_id=system),
                               headers={**h, **_key()})
    assert person.status_code == 422, person.text
    assert person.json()["error"]["fields"] == {"org_unit_id": "not found or closed"}
    office = await client.post(f"{V1}/org-units", json={
        "name": f"Under system {uuid.uuid4().hex[:6]}", "role_level": 2, "parent_id": system},
        headers={**h, **_key()})
    assert office.status_code == 422, office.text
    assert "parent_id" in office.json()["error"]["fields"]


# ── territories ──────────────────────────────────────────────────────────────

async def test_territories_follow_the_level_order_and_lock_a_numbered_code(
        client: httpx.AsyncClient, admin: Admin) -> None:
    h = await _auth(client, admin.user)
    tag = uuid.uuid4().hex[:6]
    wrong = await client.post(f"{V1}/territories", json={
        "name": f"v_{tag}", "level": "village", "parent_id": admin.territory_id},
        headers={**h, **_key()})
    assert wrong.status_code == 422
    assert wrong.json()["error"]["fields"] == {"parent_id": "a village sits under a taluka"}
    taluka = (await _post(client, h, "/territories", {
        "name": f"Gondal {tag}", "level": "taluka", "parent_id": admin.territory_id,
        "code": f"g{tag[:3]}"}))["data"]
    assert taluka["code"] == f"G{tag[:3]}".upper() and taluka["code_locked"] is False
    assert taluka["parent"]["id"] == admin.territory_id
    dup = await client.post(f"{V1}/territories", json={
        "name": f"gondal {tag}", "level": "taluka", "parent_id": admin.territory_id},
        headers={**h, **_key()})
    assert dup.status_code == 422 and "name" in dup.json()["error"]["fields"]
    renamed = await client.patch(f"{V1}/territories/{taluka['id']}",
                                 json={"name": f"Gondal T {tag}", "code": None},
                                 headers={**h, **_key()})
    assert renamed.status_code == 200 and renamed.json()["data"]["code"] is None

    # the admin's state has no lead yet: its code may still change, and change back
    state_id = (await client.get(f"{V1}/territories/{admin.territory_id}", headers=h)
                ).json()["data"]["parent"]["id"]
    before = await client.get(f"{V1}/territories/{state_id}", headers=h)
    assert before.json()["data"]["code_locked"] is False
    r = await client.post(f"{V1}/leads", json={
        "farmer_name": "Rameshbhai Patel", "mobile": "98" + f"{uuid.uuid4().int % 10**8:08d}",
        "territory_id": admin.territory_id, "inquiry_type": "commercial", "mis_system": "drip",
    }, headers={**h, **_key()})
    assert r.status_code == 201, r.text
    after = await client.get(f"{V1}/territories/{state_id}", headers=h)
    assert after.json()["data"]["code_locked"] is True
    locked = await client.patch(f"{V1}/territories/{state_id}", json={"code": "ZZZZ"},
                                headers={**h, **_key()})
    assert locked.status_code == 422, locked.text
    assert locked.json()["error"]["fields"] == {
        "code": "cannot change: leads are numbered under it"}
    listed = await client.get(f"{V1}/territories", params={"level": "state", "q": admin.state_code},
                              headers=h)
    assert [t["code_locked"] for t in listed.json()["data"] if t["id"] == state_id] == [True]


# ── partners ─────────────────────────────────────────────────────────────────

async def test_staff_manage_partners_and_a_dealer_edits_only_its_contact_details(
        client: httpx.AsyncClient, admin: Admin, sessions: Callable[[], AsyncSession]) -> None:
    h = await _auth(client, admin.user)
    tag = uuid.uuid4().hex[:6].upper()
    wrong = await client.post(f"{V1}/partners", json={
        "parent_id": admin.dealer_id, "partner_type": "distributor", "code": f"X-{tag}",
        "name": "Wrong", "territory_id": admin.territory_id}, headers={**h, **_key()})
    assert wrong.status_code == 422 and "partner_type" in wrong.json()["error"]["fields"]
    sub = (await _post(client, h, "/partners", {
        "parent_id": admin.dealer_id, "partner_type": "sub_dealer", "code": f"SUB-{tag}",
        "name": "Patel Agro", "territory_id": admin.territory_id, "mobile": "98765 43210",
        "contact_name": f"Kishor Bhatt {tag}",
        "gstin": "24aaaaa0000a1z5", "credit_limit": "25000.00", "payment_terms_days": 15,
        "is_gst_registered": True}))["data"]
    assert sub["price_tier"] == "sub_dealer" and sub["mobile"] == "919876543210"
    assert sub["gstin"] == "24AAAAA0000A1Z5" and sub["credit_limit"] == "25000.00"
    assert sub["parent"]["id"] == admin.dealer_id and sub["users"] == 0
    # a person's name finds their firm, in the lead picker and the list (re-walk R-8)
    for path in ("/lookups/partners", "/partners"):
        found = await client.get(f"{V1}{path}", params={"q": f"kishor bhatt {tag}"}, headers=h)
        assert [p["id"] for p in found.json()["data"]] == [sub["id"]], (path, found.text)
    bad = await client.post(f"{V1}/partners", json={
        "parent_id": admin.dealer_id, "partner_type": "sub_dealer", "code": f"SUB2-{tag}",
        "name": "Bad GST", "territory_id": admin.territory_id, "gstin": "nope"},
        headers={**h, **_key()})
    assert bad.status_code == 422 and bad.json()["error"]["fields"] == {"gstin": "not a GSTIN"}
    dup = await client.post(f"{V1}/partners", json={
        "parent_id": admin.dealer_id, "partner_type": "sub_dealer", "code": f"sub-{tag}",
        "name": "Dup", "territory_id": admin.territory_id}, headers={**h, **_key()})
    assert dup.status_code == 422 and dup.json()["error"]["fields"] == {"code": "already in use"}

    # a wrong code is put right; the history keeps the old one
    async def recode(code: str | None, who: dict[str, str] = h) -> httpx.Response:
        return await client.patch(f"{V1}/partners/{sub['id']}", json={"code": code},
                                  headers={**who, **_key()})
    moved = await recode(f" UP-{tag} ")
    assert moved.status_code == 200 and moved.json()["data"]["code"] == f"UP-{tag}", moved.text
    s = sessions()
    payload = (await s.execute(text(
        "SELECT payload FROM activity_event WHERE entity_id = CAST(:p AS uuid) "
        "AND kind = 'partner.updated'"), {"p": sub["id"]})).scalar_one()
    await s.close()
    assert payload == {"fields": ["code"], "code": f"UP-{tag}", "old_code": f"SUB-{tag}"}
    dealer = await client.get(f"{V1}/partners/{admin.dealer_id}", headers=h)
    dealer_code = dealer.json()["data"]["code"]
    for wrong_code, why in ((dealer_code.lower(), "already in use"), (None, "cannot be cleared")):
        r = await recode(wrong_code)
        assert r.status_code == 422 and r.json()["error"]["fields"] == {"code": why}, r.text
    assert (await recode("  ")).status_code == 422
    # the automatic numbers read their own prefix in capitals only
    assert (await recode(f"dlr-zz-{tag.lower()}")).json()["data"]["code"] == f"DLR-ZZ-{tag}"

    # the dealer's user, created through People, signs in by OTP
    mobile = "97" + f"{uuid.uuid4().int % 10**8:08d}"
    dealer_user = (await _post(client, h, "/users", {
        "user_type": "partner_user", "full_name": "Chirag Patel", "mobile": mobile,
        "partner_id": admin.dealer_id}))["data"]
    assert (await client.get(f"{V1}/partners/{admin.dealer_id}", headers=h)
            ).json()["data"]["users"] == 1
    await client.post(f"{V1}/auth/otp/request", json={"mobile": "91" + mobile})
    code = await _read_code(sessions, "91" + mobile)
    r = await client.post(f"{V1}/auth/otp/verify", json={"mobile": "91" + mobile, "code": code})
    assert r.status_code == 200, r.text
    d = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
    mine = await client.get(f"{V1}/partners", headers=d)
    assert mine.status_code == 200, mine.text
    assert {p["id"] for p in mine.json()["data"]} == {admin.dealer_id, sub["id"]}
    assert all(p["credit_limit"] is None for p in mine.json()["data"])
    assert (await client.get(f"{V1}/partners/{admin.distributor_id}", headers=d)).status_code == 404
    ok = await client.patch(f"{V1}/partners/{admin.dealer_id}", json={"contact_name": "Chirag"},
                            headers={**d, **_key()})
    assert ok.status_code == 200 and ok.json()["data"]["contact_name"] == "Chirag"
    own_code = await client.patch(f"{V1}/partners/{admin.dealer_id}", json={"code": f"MINE-{tag}"},
                                  headers={**d, **_key()})
    assert own_code.status_code == 422 and own_code.json()["error"]["fields"] == {
        "code": "a partner may edit its contact details only"}
    refused = await client.patch(f"{V1}/partners/{admin.dealer_id}", json={"credit_limit": "1"},
                                 headers={**d, **_key()})
    assert refused.status_code == 422
    assert refused.json()["error"]["fields"] == {
        "credit_limit": "a partner may edit its contact details only"}
    assert (await client.post(f"{V1}/partners/{admin.dealer_id}/close",
                              headers={**d, **_key()})).status_code == 403
    grandchild = await client.post(f"{V1}/partners", json={
        "parent_id": sub["id"], "partner_type": "sub_dealer", "code": f"GC-{tag}",
        "name": "Too deep", "territory_id": admin.territory_id}, headers={**d, **_key()})
    assert grandchild.status_code == 422, grandchild.text

    # staff close the dealer: its user is signed out and inactive; reopen restores nobody
    closed = await client.post(f"{V1}/partners/{admin.dealer_id}/close", headers={**h, **_key()})
    assert closed.status_code == 200, closed.text
    assert closed.json()["data"]["is_active"] is False
    assert closed.json()["data"]["users"] == 0 and closed.json()["data"]["users_inactive"] == 1
    assert (await client.get(f"{V1}/partners", headers=d)).status_code == 401
    person = await client.get(f"{V1}/users/{dealer_user['id']}", headers=h)
    assert person.json()["data"]["is_active"] is False
    reopened = await client.post(f"{V1}/partners/{admin.dealer_id}/reopen",
                                 headers={**h, **_key()})
    assert reopened.status_code == 200 and reopened.json()["data"]["is_active"] is True
    assert reopened.json()["data"]["users_inactive"] == 1
    back = await client.patch(f"{V1}/users/{dealer_user['id']}", json={"is_active": True},
                              headers={**h, **_key()})
    assert back.status_code == 200 and back.json()["data"]["is_active"] is True


# ── FS-085: the office picker's sort and area filter, a territory's LGD code ──

async def test_org_units_sort_by_name_and_filter_by_area(
        client: httpx.AsyncClient, admin: Admin, sessions: Callable[[], AsyncSession]) -> None:
    h = await _auth(client, admin.user)
    tag = uuid.uuid4().hex[:6]
    code = "Y" + tag[:4].upper()
    state = (await _post(client, h, "/territories", {
        "name": f"fs85 state {tag}", "level": "state", "code": code}))["data"]
    d1, d2 = [(await _post(client, h, "/territories", {
        "name": f"fs85 {n} {tag}", "level": "district", "parent_id": state["id"],
        "lgd_code": lgd}))["data"] for n, lgd in (("one", "9101"), ("two", None))]
    s = sessions()
    assert (await s.execute(text("SELECT lgd_code FROM territory WHERE id = CAST(:t AS uuid)"),
                            {"t": d1["id"]})).scalar() == "9101", "POST /territories keeps lgd_code"
    await s.rollback()
    await s.close()

    async def office(name: str, level: int, parent: str, territory: str | None) -> str:
        body = {"name": f"fs85 {tag} {name}", "role_level": level, "parent_id": parent,
                "territory_id": territory}
        return str((await _post(client, h, "/org-units", body))["data"]["id"])
    region = await office("e region", 4, admin.user.org_unit_id, None)
    st = await office("d state", 3, region, state["id"])
    area = await office("A area", 2, st, None)
    one = await office("c one", 2, area, d1["id"])
    two = await office("B two", 2, st, d2["id"])

    async def page(params: dict[str, str]) -> dict:
        r = await client.get(f"{V1}/org-units", params={"q": tag, **params}, headers=h)
        assert r.status_code == 200, r.text
        return dict(r.json())

    # A to Z, case-insensitively, paged by name
    first = await page({"sort": "name", "territory_id": state["id"], "limit": "2"})
    assert [o["id"] for o in first["data"]] == [area, two]
    rest = await page({"sort": "name", "territory_id": state["id"], "limit": "2",
                       "cursor": first["meta"]["next_cursor"]})
    assert [o["id"] for o in rest["data"]] == [one, st]
    last = await page({"sort": "name", "territory_id": state["id"], "limit": "2",
                       "cursor": rest["meta"]["next_cursor"]})
    assert [o["id"] for o in last["data"]] == [region], "a region over this one state is inside it"
    assert last["meta"]["next_cursor"] is None
    # one district: its office only; the area holds the other district, so it is out
    assert [o["id"] for o in (await page({"territory_id": d2["id"]}))["data"]] == [two]
    # Polysil HQ and the admin's own office are never inside the new state
    everything = await client.get(f"{V1}/org-units", headers=h,
                                  params={"territory_id": state["id"], "limit": "100"})
    ids = {o["id"] for o in everything.json()["data"]}
    assert identity.SYSTEM_ORG_UNIT_ID not in ids and admin.user.org_unit_id not in ids
    from api.config import get_settings
    assert get_settings().root_org_unit_id not in ids
    # the default order is unchanged: newest first
    assert [o["id"] for o in (await page({}))["data"]][:2] == [two, one]
    bad = await client.get(f"{V1}/org-units", params={"sort": "name", "cursor": "%%%"}, headers=h)
    assert bad.status_code == 422, bad.text
    # a cursor that decodes but carries no uuid is a 422 too, not a 500
    forged = base64.urlsafe_b64encode(json.dumps(["a", "not-a-uuid"]).encode()).decode()
    bad = await client.get(f"{V1}/org-units", params={"sort": "name", "cursor": forged}, headers=h)
    assert bad.status_code == 422, bad.text

    # a region spanning two states is inside neither (code review F-6)
    other = (await _post(client, h, "/territories", {
        "name": f"fs85 other {tag}", "level": "state", "code": "Z" + tag[:4].upper()}))["data"]
    wide = await office("f wide", 4, admin.user.org_unit_id, None)
    await office("g in first", 2, wide, d2["id"])
    await office("h in other", 3, wide, other["id"])
    for t in (state["id"], other["id"]):
        r = await client.get(f"{V1}/org-units", headers=h,
                             params={"territory_id": t, "limit": "100"})
        assert wide not in {o["id"] for o in r.json()["data"]}
