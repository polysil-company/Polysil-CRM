"""FS-107: team targets on GET /targets/achievement: the team filter and rows by team."""

# ruff: noqa: E501  (inline params)

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.errors import ValidationFailed
from api.services import targets as targets_service
from tests.api import test_order_endpoints as endpoints
from tests.api import test_targets as tt
from tests.api.conftest import V1

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
_forget_targets = tt._forget_targets
URL = f"{V1}/targets/achievement"


async def _get(client: httpx.AsyncClient, h: dict[str, str], **params: Any) -> dict[str, Any]:
    r = await client.get(URL, headers=h, params={"month": tt._month(), **params})
    assert r.status_code == 200, r.text
    return dict(r.json()["data"])


async def _targets(client: httpx.AsyncClient, shop: Shop) -> dict[str, str]:
    """Orders targets: field officer 4, district manager 6, state manager 10."""
    admin = await endpoints._as(client, shop, "admin_sales")
    for who, n in (("field_officer", 4), ("district_manager", 6), ("state_manager", 10)):
        assert (await tt._put(client, admin, shop.ids[who], orders=n)).status_code == 200, who
    return admin


async def test_team_of_narrows_the_rows_and_the_totals(client: httpx.AsyncClient, shop: Shop) -> None:
    """Rule 2: the chain chooses the rows; the totals are the team's. A role filter
    that matches nobody is nobody, never everyone (plan review 1)."""
    admin = await _targets(client, shop)
    data = await _get(client, admin, team_of=shop.ids["district_manager"])
    assert {r["user"]["id"] for r in data["rows"]} == {shop.ids["field_officer"], shop.ids["district_manager"]}
    assert data["totals"]["orders"]["target"] == 10
    assert (data["group_by"], data["truncated"], data["filters"]["team_of"]) == ("person", False, shop.ids["district_manager"])
    data = await _get(client, admin, team_of=shop.ids["state_manager"], roles="field_officer")
    assert [r["user"]["id"] for r in data["rows"]] == [shop.ids["field_officer"]]
    data = await _get(client, admin, team_of=shop.ids["field_officer"], roles="district_manager")
    assert data["rows"] == [] and data["totals"]["orders"]["target"] == 0


async def test_rows_by_team_add_up_as_promised(client: httpx.AsyncClient, shop: Shop) -> None:
    """Rules 3 to 5: the subject's own row, a row per direct report's team; the totals
    equal the same filter by person; each team row equals opening it by person."""
    admin = await _targets(client, shop)
    assert (await tt._put(client, admin, shop.ids["field_officer"], order_value="300000")).status_code == 200
    fo = await endpoints._as(client, shop, "field_officer")
    order = await endpoints._submit(client, fo, (await endpoints._create(client, fo, endpoints._direct(shop)))["id"])
    await endpoints._approve_all(client, shop, order)
    sm = shop.ids["state_manager"]
    data = await _get(client, admin, team_of=sm, group_by="team")
    assert data["group_by"] == "team" and data["subject"]["id"] == sm
    kinds = [(r["kind"], r["lead"] and r["lead"]["id"]) for r in data["rows"]]
    assert kinds[0] == ("self", sm) and ("team", shop.ids["district_manager"]) in kinds
    by_person = await _get(client, admin, team_of=sm)
    assert data["totals"]["people"] == len(by_person["rows"])
    dm_row = next(r for r in data["rows"] if r["lead"] and r["lead"]["id"] == shop.ids["district_manager"])
    opened = await _get(client, admin, team_of=shop.ids["district_manager"])
    assert dm_row["metrics"] == opened["totals"] and dm_row["people"] == len(opened["rows"])
    assert dm_row["metrics"]["orders"]["achieved"] == 1 and dm_row["metrics"]["order_value"]["pct"] not in (None, "0.0")
    assert dm_row["lead"]["role"]["code"] == "district_manager"

    only_fo = await _get(client, admin, team_of=sm, roles="field_officer", group_by="team")
    assert [(r["kind"], r["lead"]["id"], r["people"]) for r in only_fo["rows"]] == [
        ("team", shop.ids["district_manager"], 1)], "the officer under their manager, not in others; no self row"
    assert only_fo["rows"][0]["metrics"]["orders"]["target"] == 4


async def test_what_each_caller_gets_by_team(client: httpx.AsyncClient, shop: Shop) -> None:
    """EC-10: a field officer gets their own row; a district manager their own row
    and the officer as a team of one; admin carries no targets, so no own row (GAP-664)."""
    await _targets(client, shop)
    fo = await endpoints._as(client, shop, "field_officer")
    data = await _get(client, fo, group_by="team")
    assert [(r["kind"], r["people"]) for r in data["rows"]] == [("self", 1)]
    dm = await endpoints._as(client, shop, "district_manager")
    data = await _get(client, dm, group_by="team")
    rows = {(r["kind"], r["lead"] and r["lead"]["id"]): r for r in data["rows"]}
    assert set(rows) == {("self", shop.ids["district_manager"]), ("team", shop.ids["field_officer"])}
    assert rows[("team", shop.ids["field_officer"])]["people"] == 1 and data["totals"]["people"] == 2
    admin = await endpoints._as(client, shop, "admin_sales")
    data = await _get(client, admin, group_by="team")
    assert "self" not in [r["kind"] for r in data["rows"]]


async def test_the_team_filter_never_widens_and_refuses_what_it_cannot_mean(
        client: httpx.AsyncClient, shop: Shop) -> None:
    """Rule 1 and EC-11: roles never reach above the caller; another line is 404;
    user_id goes alone; a bad group_by is 422."""
    await _targets(client, shop)
    dm = await endpoints._as(client, shop, "district_manager")
    assert (await _get(client, dm, roles="state_manager"))["rows"] == []
    r = await client.get(URL, headers=dm, params={"month": tt._month(), "team_of": shop.ids["state_manager"]})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_in_your_line", r.text
    for extra in ({"team_of": shop.ids["field_officer"]}, {"roles": "field_officer"}, {"group_by": "team"}):
        r = await client.get(URL, headers=dm, params={"month": tt._month(), "user_id": shop.ids["field_officer"], **extra})
        assert r.status_code == 422 and "user_id" in r.json()["error"]["fields"], (extra, r.text)
    r = await client.get(URL, headers=dm, params={"month": tt._month(), "group_by": "office"})
    assert r.status_code == 422
    one = await _get(client, dm, user_id=shop.ids["field_officer"].upper())
    assert [x["user"]["id"] for x in one["rows"]] == [shop.ids["field_officer"]], "user_id in capitals"


async def test_a_partner_cannot_ask_by_team() -> None:
    """EC-4: refused before any read, even with no other filter."""
    caller = Caller(user_id=str(uuid.uuid4()), org_unit_id=None, partner_id=str(uuid.uuid4()),
                    scopes={"targets": "own"}, user_type="partner_user")
    with pytest.raises(ValidationFailed):
        await targets_service.achievement(None, caller, tt._month(), None, group_by="team")  # type: ignore[arg-type]


async def test_roles_keep_someone_the_chart_puts_elsewhere(client: httpx.AsyncClient, shop: Shop,
                                                           sessions: Callable[[], AsyncSession]) -> None:
    """Code review 2, rule 1: the officer's named manager is the State Manager, so the
    district manager's chart line misses them, yet the targets scope shows them. By
    person and with roles they are listed; by team they are in others."""
    await _targets(client, shop)
    s = sessions()
    await s.execute(text("UPDATE app_user SET reports_to_user_id = CAST(:m AS uuid) WHERE id = CAST(:p AS uuid)"),
                    {"m": shop.ids["state_manager"], "p": shop.ids["field_officer"]})
    await s.commit()
    try:
        dm = await endpoints._as(client, shop, "district_manager")
        fo = shop.ids["field_officer"]
        assert fo in [r["user"]["id"] for r in (await _get(client, dm))["rows"]]
        assert [r["user"]["id"] for r in (await _get(client, dm, roles="field_officer"))["rows"]] == [fo]
        by_team = await _get(client, dm, group_by="team")
        others = [r for r in by_team["rows"] if r["kind"] == "others"]
        assert others and others[0]["people"] == 1 and by_team["totals"]["people"] == 2
    finally:
        await s.execute(text("UPDATE app_user SET reports_to_user_id = NULL WHERE id = CAST(:p AS uuid)"),
                        {"p": shop.ids["field_officer"]})
        await s.commit()
        await s.close()

