"""Reports to (FS-099): a named manager per person, and requests that follow the chain.

Built on the order endpoints' `shop`: every role in one district office. The `line`
fixture adds a second District Manager (`dm_b`) and a second State Manager (`sm_b`)
in that office, and names Field Officer → District Manager → State Manager. The
shop's teardown deletes the extra people (they are in `shop.ids`).
"""

# ruff: noqa: E501  (long assertions kept on one line, as the order tests do)

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api import test_complaint_remedies as remedies_t
from tests.api import test_complaints as complaints_t
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import PASSWORD, V1, _key
from tests.api.test_notifications import _about, _bell
from tests.api.test_order_endpoints import Shop

pytestmark = pytest.mark.db

shop = endpoints.shop
remedies = remedies_t.remedies
__all__ = ["remedies", "shop"]

Sessions = Callable[[], AsyncSession]


async def _sql(sessions: Sessions, stmt: str, **params: Any) -> None:
    s = sessions()
    try:
        await s.execute(text(stmt), params)
        await s.commit()
    finally:
        await s.close()


async def _name(sessions: Sessions, person: str, manager: str | None) -> None:
    await _sql(sessions, "UPDATE app_user SET reports_to_user_id = CAST(:m AS uuid) WHERE id = CAST(:p AS uuid)",
               p=person, m=manager)


async def _active(sessions: Sessions, person: str, active: bool) -> None:
    await _sql(sessions, "UPDATE app_user SET is_active = :a WHERE id = CAST(:p AS uuid)", p=person, a=active)


@pytest_asyncio.fixture
async def line(shop: Shop, sessions: Sessions) -> Shop:
    tag = uuid.uuid4().hex[:8]
    s = sessions()
    hasher = PasswordHasher()
    for key, role, name in (("dm_b", "district_manager", "Industrial Dm"), ("sm_b", "state_manager", "Second Sm")):
        email = f"ord_{key}_{tag}@polysil.in"
        shop.ids[key] = str((await s.execute(text(
            "INSERT INTO app_user (user_type, email, password_hash, full_name, role_id, org_unit_id) "
            "SELECT 'staff', :e, :p, :n, r.id, CAST(:o AS uuid) FROM role r WHERE r.code = :c RETURNING id"),
            {"e": email, "p": hasher.hash(PASSWORD), "n": name, "c": role, "o": shop.office})).scalar_one())
        shop.users[key] = email
    await s.commit()
    await s.close()
    await _name(sessions, shop.ids["field_officer"], shop.ids["district_manager"])
    await _name(sessions, shop.ids["district_manager"], shop.ids["state_manager"])
    return shop


async def _dm_step(client: httpx.AsyncClient, shop: Shop) -> tuple[dict[str, Any], dict[str, Any]]:
    """A Field Officer's order, submitted and past Accounts: the DM step waits."""
    fo = await endpoints._as(client, shop, "field_officer")
    order = await endpoints._submit(client, fo, (await endpoints._create(client, fo, endpoints._direct(shop)))["id"])
    order, _step = await endpoints._until(client, shop, order, "district_manager")
    return await _waiting(client, shop, order["id"])


async def _waiting(client: httpx.AsyncClient, shop: Shop, order_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The order as its Field Officer reads it now, and the step waiting. (`_until`'s
    step is from the submit answer, before it was waiting.)"""
    r = await client.get(f"{V1}/orders/{order_id}", headers=await endpoints._as(client, shop, "field_officer"))
    assert r.status_code == 200, r.text
    order = r.json()["data"]
    return order, next(s for s in order["approval"]["steps"] if s["decision"] is None)


async def _queue(client: httpx.AsyncClient, h: dict[str, str]) -> dict[str, dict[str, Any]]:
    r = await client.get(f"{V1}/approvals/pending", headers=h)
    assert r.status_code == 200, r.text
    return {row["step_id"]: row for row in r.json()["data"]}


# ── approvals follow the chain ───────────────────────────────────────────────

async def test_the_order_waits_on_the_named_dm_and_the_other_dm_is_refused(
        client: httpx.AsyncClient, line: Shop) -> None:
    shop = line
    order, step = await _dm_step(client, shop)
    assert step["waiting_on_person"] == {"id": shop.ids["district_manager"], "full_name": "District Manager"}, step
    assert not step["stalled"]
    dm_a, dm_b = await endpoints._as(client, shop, "district_manager"), await endpoints._as(client, shop, "dm_b")
    assert step["id"] in await _queue(client, dm_a)
    assert step["id"] not in await _queue(client, dm_b), "the other DM's inbox does not hold it"
    assert _about(await _bell(client, dm_b), order["id"]) == [], "nor their bell"
    (bell,) = _about(await _bell(client, dm_a), order["id"])
    assert bell["kind"] == "approval_requested"
    r = await endpoints._decide(client, dm_b, step["id"])
    assert r.status_code == 403, r.text
    r = await endpoints._decide(client, dm_a, step["id"])
    assert r.status_code == 200, r.text


async def test_a_deactivated_dm_hands_the_step_to_their_sm(
        client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    """Rule 5: skip up the chain, at once, with no repair."""
    shop = line
    _order, step = await _dm_step(client, shop)
    await _active(sessions, shop.ids["district_manager"], False)
    sm, sm_b = await endpoints._as(client, shop, "state_manager"), await endpoints._as(client, shop, "sm_b")
    mine = await _queue(client, sm)
    assert step["id"] in mine, "EC-3: in the SM's own inbox, though the step is a DM's"
    assert mine[step["id"]]["waiting_on_person"]["id"] == shop.ids["state_manager"]
    assert mine[step["id"]]["role"] == "district_manager", "the step keeps its role"
    assert step["id"] not in await _queue(client, sm_b), "the other SM is not named"
    r = await endpoints._decide(client, await endpoints._as(client, shop, "dm_b"), step["id"])
    assert r.status_code == 403, "the other DM is never the fallback"
    r = await endpoints._decide(client, sm_b, step["id"])
    assert r.status_code == 403, "same level as the named SM"
    r = await endpoints._decide(client, sm, step["id"])
    assert r.status_code == 200, r.text
    assert r.json()["data"]["approval"]["steps"][1]["decided_role"] == "state_manager"


async def test_an_unavailable_dm_who_names_nobody_escalates_past_the_other_dm(
        client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    """Rule 5.5, GAP-635: the floor. Any SM over the district decides; the other DM
    does not."""
    shop = line
    await _name(sessions, shop.ids["district_manager"], None)
    order, step = await _dm_step(client, shop)
    await _active(sessions, shop.ids["district_manager"], False)
    admin = await endpoints._as(client, shop, "admin_sales")
    got = (await client.get(f"{V1}/orders/{order['id']}", headers=admin)).json()["data"]
    waiting = got["approval"]["steps"][1]
    assert waiting["stalled"] and waiting["waiting_on_person"] is None, waiting
    assert (await endpoints._decide(client, await endpoints._as(client, shop, "dm_b"), step["id"])).status_code == 403
    sm_b = await endpoints._as(client, shop, "sm_b")
    assert step["id"] in await _queue(client, sm_b), "shown as stalled to the managers above"
    assert (await endpoints._decide(client, sm_b, step["id"])).status_code == 200


async def test_nobody_named_keeps_todays_rule(client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    shop = line
    await _name(sessions, shop.ids["field_officer"], None)
    _order, step = await _dm_step(client, shop)
    assert step["waiting_on_person"] is None
    dm_b = await endpoints._as(client, shop, "dm_b")
    assert step["id"] in await _queue(client, dm_b)
    assert (await endpoints._decide(client, dm_b, step["id"])).status_code == 200, "any DM, as before"


async def test_the_md_is_never_named_for_another_level_five_role(
        client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    """EC-1: the RM names Admin-Sales; the MD step is still the MD's, by role."""
    shop = line
    for role, cap in (("district_manager", "1"), ("state_manager", "2"), ("regional_manager", "3")):
        await _sql(sessions, "INSERT INTO approval_threshold (doc_type, role_id, territory_id, max_amount) "
                   "SELECT 'sales_order', r.id, CAST(:s AS uuid), CAST(:m AS numeric) FROM role r WHERE r.code = :c",
                   s=shop.state, m=cap, c=role)
    await _name(sessions, shop.ids["state_manager"], shop.ids["regional_manager"])
    await _name(sessions, shop.ids["regional_manager"], shop.ids["admin_sales"])
    fo = await endpoints._as(client, shop, "field_officer")
    order = await endpoints._submit(client, fo, (await endpoints._create(client, fo, endpoints._direct(shop)))["id"])
    assert [s["role"] for s in order["approval"]["steps"]] == [
        "account_manager", "district_manager", "state_manager", "regional_manager", "md_ceo", "dispatch_manager"]
    order, _step = await endpoints._until(client, shop, order, "md_ceo")
    order, step = await _waiting(client, shop, order["id"])
    assert step["role"] == "md_ceo" and not step["stalled"], step
    assert step["waiting_on_person"] is None, "Admin-Sales cannot decide an MD step"
    r = await endpoints._decide(client, await endpoints._as(client, shop, "admin_sales"), step["id"])
    assert r.status_code == 403
    r = await endpoints._decide(client, await endpoints._as(client, shop, "md_ceo"), step["id"])
    assert r.status_code == 200, r.text


async def test_a_replacement_waits_on_the_named_sm(
        client: httpx.AsyncClient, line: Shop, remedies: Shop, sessions: Sessions) -> None:
    """FS-049's chain (SM, RM, MD, Dispatch) follows the complaint owner's line."""
    shop = line
    await _name(sessions, shop.ids["district_manager"], shop.ids["sm_b"])
    _c, order = await remedies_t._replacement(client, shop, managers=False)
    first = order["approval"]["steps"][0]
    assert first["role"] == "state_manager" and first["waiting_on_person"]["id"] == shop.ids["sm_b"], first
    r = await remedies_t._decide(client, await endpoints._as(client, shop, "state_manager"), first["id"])
    assert r.status_code == 403, "the SM not named"
    r = await remedies_t._decide(client, await endpoints._as(client, shop, "sm_b"), first["id"])
    assert r.status_code == 200, r.text


# ── the complaint check follows the chain ────────────────────────────────────

async def test_the_complaint_check_is_the_named_dms(client: httpx.AsyncClient, line: Shop) -> None:
    shop = line
    fo = await endpoints._as(client, shop, "field_officer")
    c = await complaints_t._create(client, shop, fo)
    assert (await complaints_t._post(client, fo, f"/{c['id']}/submit")).status_code == 200
    dm_a, dm_b = await endpoints._as(client, shop, "district_manager"), await endpoints._as(client, shop, "dm_b")
    seen = await remedies_t._get(client, dm_b, c["id"])
    assert seen["checker"] == {"id": shop.ids["district_manager"], "full_name": "District Manager"}
    assert seen["can"]["check"] is False
    assert [n["kind"] for n in _about(await _bell(client, dm_a), c["id"])] == ["complaint_to_check"]
    assert _about(await _bell(client, dm_b), c["id"]) == []
    r = await complaints_t._post(client, dm_b, f"/{c['id']}/check", {"decision": "approve", "remark": "Genuine"})
    assert r.status_code == 403, r.text
    r = await complaints_t._post(client, dm_a, f"/{c['id']}/check", {"decision": "approve", "remark": "Genuine"})
    assert r.status_code == 200, r.text


# ── the user endpoints ───────────────────────────────────────────────────────

async def test_an_admin_names_clears_and_is_refused_a_bad_pick(client: httpx.AsyncClient, line: Shop) -> None:
    shop = line
    admin = await endpoints._as(client, shop, "admin_sales")
    fo = shop.ids["field_officer"]
    r = await client.patch(f"{V1}/users/{fo}", headers={**admin, **_key()}, json={"reports_to_user_id": shop.ids["dm_b"]})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["reports_to"] == {"id": shop.ids["dm_b"], "full_name": "Industrial Dm"}
    assert r.json()["data"]["reports_to_active"] is True
    # a peer is not higher
    r = await client.patch(f"{V1}/users/{shop.ids['dm_b']}", headers={**admin, **_key()},
                           json={"reports_to_user_id": shop.ids["district_manager"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "reports_to_invalid", r.text
    assert "higher level" in r.json()["error"]["fields"]["reports_to_user_id"]
    # a line role never reports to a functional one
    r = await client.patch(f"{V1}/users/{fo}", headers={**admin, **_key()},
                           json={"reports_to_user_id": shop.ids["qc_manager"]})
    assert r.status_code == 422 and "functional" in r.json()["error"]["fields"]["reports_to_user_id"], r.text
    # EC-9: never your own
    r = await client.patch(f"{V1}/users/{shop.ids['admin_sales']}", headers={**admin, **_key()},
                           json={"reports_to_user_id": shop.ids["md_ceo"]})
    assert r.status_code == 422 and "reports_to_user_id" in r.json()["error"]["fields"], r.text
    r = await client.patch(f"{V1}/users/{fo}", headers={**admin, **_key()}, json={"reports_to_user_id": None})
    assert r.status_code == 200 and r.json()["data"]["reports_to"] is None, r.text


async def test_a_role_change_that_breaks_a_line_names_who_to_re_point(
        client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    shop = line
    admin = await endpoints._as(client, shop, "admin_sales")
    dm = shop.ids["district_manager"]
    r = await client.patch(f"{V1}/users/{dm}", headers={**admin, **_key()},
                           json={"role": "field_officer", "territory_ids": [shop.district]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "reports_to_broken", r.text
    assert "Field Officer" in r.json()["error"]["fields"]["role"]
    # EC-5: a name fix saves although the named manager is inactive
    await _active(sessions, shop.ids["state_manager"], False)
    r = await client.patch(f"{V1}/users/{dm}", headers={**admin, **_key()},
                           json={"full_name": "District Manager A", "reports_to_user_id": shop.ids["state_manager"]})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["reports_to_active"] is False


async def test_the_choices_offer_who_fits_and_refuse_a_dealer(client: httpx.AsyncClient, line: Shop) -> None:
    shop = line
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await client.get(f"{V1}/users/reports-to-choices", headers=admin, params={
        "role": "district_manager", "org_unit_id": shop.office, "user_id": shop.ids["district_manager"]})
    assert r.status_code == 200, r.text
    got = {c["id"] for c in r.json()["data"]}
    assert {shop.ids["state_manager"], shop.ids["sm_b"], shop.ids["regional_manager"]} <= got
    assert not got & {shop.ids["district_manager"], shop.ids["dm_b"], shop.ids["field_officer"], shop.ids["qc_manager"]}
    levels = [c["level"] for c in r.json()["data"]]
    assert levels == sorted(levels)
    dealer = await endpoints._as(client, shop, "field_officer")
    r = await client.get(f"{V1}/users/reports-to-choices", headers=dealer, params={
        "role": "field_officer", "org_unit_id": shop.office})
    assert r.status_code == 403, "a Field Officer holds no users.create or users.edit"


async def test_the_org_chart_follows_the_named_manager(client: httpx.AsyncClient, line: Shop) -> None:
    shop = line
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await client.get(f"{V1}/users/org-chart", headers=admin, params={"user_id": shop.ids["field_officer"]})
    assert r.status_code == 200, r.text
    managers = r.json()["data"]["managers"]
    assert [p["id"] for p in managers[0]] == [shop.ids["district_manager"]], "one named manager, not both DMs"
    dm = await endpoints._as(client, shop, "dm_b")
    r = await client.get(f"{V1}/users/org-chart", headers=dm)
    assert r.status_code == 200, r.text
    assert shop.ids["field_officer"] not in {p["id"] for p in r.json()["data"]["people"]}, "not below the other DM"


# ── code review F-1, F-5, F-6, F-7 ───────────────────────────────────────────

async def test_your_own_id_in_upper_case_is_still_your_own(client: httpx.AsyncClient, line: Shop) -> None:
    """F-1: the path accepts upper case; the self check compares ids as ids."""
    shop = line
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await client.patch(f"{V1}/users/{shop.ids['admin_sales'].upper()}", headers={**admin, **_key()},
                           json={"reports_to_user_id": shop.ids["md_ceo"]})
    assert r.status_code == 422 and "reports_to_user_id" in r.json()["error"]["fields"], r.text


async def test_a_discount_approval_waits_on_the_named_sm(client: httpx.AsyncClient, line: Shop,
                                                         sessions: Sessions) -> None:
    """F-5: the quotations module in the walk. 12 % needs a State Manager; the DM in
    the chain cannot decide it and is passed without raising the floor."""
    from tests.api import test_quotation_approval as qa

    shop = line
    await _name(sessions, shop.ids["district_manager"], shop.ids["sm_b"])
    fo = await endpoints._as(client, shop, "field_officer")
    q = await qa._draft(client, shop, fo, "12")
    r = await qa._ask(client, fo, q["id"])
    assert r.status_code == 200, r.text
    (step,) = r.json()["data"]["approval"]["steps"]
    assert step["role"] == "state_manager" and step["waiting_on_person"]["id"] == shop.ids["sm_b"], step
    r = await endpoints._decide(client, await endpoints._as(client, shop, "state_manager"), step["id"])
    assert r.status_code == 403, "the SM not named"
    r = await endpoints._decide(client, await endpoints._as(client, shop, "sm_b"), step["id"])
    assert r.status_code == 200, r.text


async def test_a_refund_waits_on_the_named_dm(client: httpx.AsyncClient, line: Shop, remedies: Shop) -> None:
    """F-5: the complaints module in the walk."""
    shop = line
    c = await remedies_t._qc_approved(client, shop)
    r = await remedies_t._remedy(client, await endpoints._as(client, shop, "qc_manager"), c["id"], **remedies_t._refund())
    assert r.status_code == 200, r.text
    step = r.json()["data"]["remedy"]["refund"]["approval"]["steps"][0]
    assert step["role"] == "district_manager" and step["waiting_on_person"]["id"] == shop.ids["district_manager"], step
    r = await remedies_t._decide(client, await endpoints._as(client, shop, "dm_b"), step["id"])
    assert r.status_code == 403, r.text


async def test_an_escalated_step_at_submit_tells_the_managers_above_only(
        client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    """F-6: the bell's floor branch. The DM is away and names nobody before the order
    reaches them: both SMs are told, not the other DM and not the RM."""
    shop = line
    await _name(sessions, shop.ids["district_manager"], None)
    await _active(sessions, shop.ids["district_manager"], False)
    order, step = await _dm_step(client, shop)
    assert step["stalled"] and step["waiting_on_person"] is None, step
    for who, told in (("state_manager", True), ("sm_b", True), ("dm_b", False), ("regional_manager", False)):
        got = _about(await _bell(client, await endpoints._as(client, shop, who)), order["id"])
        assert bool(got) is told, (who, got)


async def test_a_new_user_with_a_manager_and_a_bad_pick(client: httpx.AsyncClient, line: Shop) -> None:
    """F-7: the create path."""
    shop = line
    admin = await endpoints._as(client, shop, "admin_sales")
    body = {"user_type": "staff", "full_name": "New Officer", "role": "field_officer",
            "org_unit_id": shop.office, "territory_ids": [shop.district], "password": "Temporary-pass-1",
            "reports_to_user_id": shop.ids["dm_b"]}
    r = await client.post(f"{V1}/users", headers={**admin, **_key()},
                          json={**body, "email": f"rt_new_{uuid.uuid4().hex[:8]}@polysil.in",
                                "reports_to_user_id": shop.ids["field_officer"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "reports_to_invalid", r.text
    r = await client.post(f"{V1}/users", headers={**admin, **_key()},
                          json={**body, "email": f"rt_new_{uuid.uuid4().hex[:8]}@polysil.in"})
    assert r.status_code == 201, r.text
    made = r.json()["data"]
    shop.ids["new_officer"] = made["id"]
    assert made["reports_to"] == {"id": shop.ids["dm_b"], "full_name": "Industrial Dm"}


async def test_a_dealer_gets_no_choices(line: Shop, sessions: Sessions) -> None:
    """F-7, EC-15: a partner caller is refused before the database is asked."""
    from api.errors import ForbiddenError
    from api.services import users as users_service
    from tests.api.test_order_partners import _as_dealer

    s, dealer = await _as_dealer(sessions, line)
    try:
        with pytest.raises(ForbiddenError):
            await users_service.reports_to_choices(s, dealer, role="field_officer",
                                                   org_unit_id=line.office, user_id=None)
    finally:
        await s.rollback()
        await s.close()


async def test_the_org_chart_reads_past_an_inactive_named_manager(
        client: httpx.AsyncClient, line: Shop, sessions: Sessions) -> None:
    """F-7, rule 10: the DM is deactivated; the officer shows under the SM."""
    shop = line
    await _active(sessions, shop.ids["district_manager"], False)
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await client.get(f"{V1}/users/org-chart", headers=admin, params={"user_id": shop.ids["field_officer"]})
    assert r.status_code == 200, r.text
    assert [p["id"] for p in r.json()["data"]["managers"][0]] == [shop.ids["state_manager"]]
