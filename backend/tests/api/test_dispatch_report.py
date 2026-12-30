"""FS-110 Part E (Client-Questions 60.21, 60.22): the dispatch report, for material
planning. Live dispatch lines by dispatch date in IST, in the caller's order scope."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.clock import today_ist
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key

shop = endpoints.shop
Shop = endpoints.Shop

pytestmark = pytest.mark.db


async def partner_headers(sessions: Callable[[], AsyncSession], user_id: str) -> dict[str, str]:
    """A dealer login without the OTP round trip: a real session row and a token
    that names it, as tests/db/test_claim_leak_through_deps.py mints one."""
    from api.config import get_settings
    from api.domain.auth import AccessClaims, encode_access_token

    s = sessions()
    row = (await s.execute(text(
        "SELECT session_id, token_version FROM auth_create_session(CAST(:u AS uuid), :h, "
        "CAST(:f AS uuid), interval '1 day', 'test', '10.0.0.1', 'otp', "
        "(SELECT token_version FROM app_user WHERE id = CAST(:u AS uuid)))"),
        {"u": user_id, "h": uuid.uuid4().hex, "f": str(uuid.uuid4())})).one()
    await s.commit()
    await s.close()
    settings = get_settings()
    token = encode_access_token(
        AccessClaims(sub=user_id, sid=str(row.session_id), token_version=int(row.token_version)),
        settings.jwt_secret.get_secret_value(), settings.access_token_ttl,
        algorithm=settings.jwt_algorithm)
    return {"Authorization": f"Bearer {token}"}


async def _dispatched(client: httpx.AsyncClient, shop: Shop, qty: str) -> dict:
    """A direct order of 10 at 100 less 10 % (taxable 900.00), approved, with `qty` sent."""
    fo = await endpoints._as(client, shop, "field_officer")
    draft = await endpoints._create(client, fo, endpoints._direct(shop))
    order = await endpoints._submit(client, fo, draft["id"])
    order = await endpoints._approve_all(client, shop, order)
    hd = await endpoints._as(client, shop, "dispatch_manager")
    sent_at = dt.datetime.now(dt.UTC).isoformat()
    r = await client.post(f"{V1}/orders/{order['id']}/dispatches", headers={**hd, **_key()},
                          json={"dc_no": "DC-R", "dispatched_at": sent_at,
                                "lines": [{"order_line_id": order["lines"][0]["id"],
                                           "qty": qty}]})
    assert r.status_code == 201, r.text
    return r.json()["data"]


async def test_the_report_counts_what_left_by_line_and_by_group(
        client: httpx.AsyncClient, shop: Shop) -> None:
    sent = await _dispatched(client, shop, "4")
    dm = await endpoints._as(client, shop, "admin_sales")    # reports, dispatch and orders
    hd = await endpoints._as(client, shop, "dispatch_manager")
    day = today_ist().isoformat()
    params = {"from": day, "to": day, "territory_id": shop.district}

    r = await client.get(f"{V1}/reports/dispatches", headers=dm, params=params)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    mine = [x for x in data["rows"] if x["dispatch_no"] == sent["dispatch_no"]]
    assert len(mine) == 1
    # 900.00 taxable for 10, four sent: 360.00 (EC-25)
    assert (mine[0]["qty"], mine[0]["value"], mine[0]["dealer"]) == ("4", "360.00", None)

    r = await client.get(f"{V1}/reports/dispatches", headers=dm,
                         params={**params, "group_by": "product"})
    assert r.status_code == 200, r.text
    rows = r.json()["data"]["rows"]
    pipe = next(x for x in rows if x["key"]["id"] == shop.product)
    assert pipe["value"] == "360.00" and pipe["dispatches"] == 1 and pipe["qty"] == "4"

    r = await client.get(f"{V1}/reports/dispatches", headers=dm,
                         params={**params, "group_by": "dealer"})
    none = next(x for x in r.json()["data"]["rows"] if x["key"]["id"] is None)
    assert none["key"]["label"] == "No dealer" and none["qty_units"]

    for group in ("category", "district", "office", "state", "month", "order_type"):
        r = await client.get(f"{V1}/reports/dispatches", headers=dm,
                             params={**params, "group_by": group})
        assert r.status_code == 200, (group, r.text)
        assert sum(x["dispatches"] for x in r.json()["data"]["rows"]) >= 1, group

    r = await client.get(f"{V1}/reports/dispatches", headers=dm,
                         params={**params, "format": "xlsx"})
    assert r.status_code == 200 and r.content[:2] == b"PK"

    # a voided dispatch leaves the report
    r = await client.post(f"{V1}/dispatches/{sent['id']}/void", headers={**hd, **_key()},
                          json={"remark": "wrong vehicle"})
    assert r.status_code == 200, r.text
    rows = (await client.get(f"{V1}/reports/dispatches", headers=dm,
                             params=params)).json()["data"]["rows"]
    assert all(x["dispatch_no"] != sent["dispatch_no"] for x in rows)


async def test_the_report_is_for_staff_and_refuses_a_bad_group(
        client: httpx.AsyncClient, shop: Shop, sessions: Callable[[], AsyncSession]) -> None:
    dm = await endpoints._as(client, shop, "admin_sales")
    r = await client.get(f"{V1}/reports/dispatches", headers=dm, params={"group_by": "colour"})
    assert r.status_code == 422, r.text
    dealer = await partner_headers(sessions, shop.ids["dealer"])
    r = await client.get(f"{V1}/reports/dispatches", headers=dealer)
    assert r.status_code == 403, r.text


async def test_a_cut_list_still_totals_every_line(
        client: httpx.AsyncClient, shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    """Code review F-6: past the line cap the rows stop, the totals do not."""
    from api.services import reports

    await _dispatched(client, shop, "3")
    await _dispatched(client, shop, "2")
    admin = await endpoints._as(client, shop, "admin_sales")
    day = today_ist().isoformat()
    params = {"from": day, "to": day, "territory_id": shop.district}
    url = f"{V1}/reports/dispatches"
    whole = (await client.get(url, headers=admin, params=params)).json()["data"]
    monkeypatch.setattr(reports, "DISPATCH_LINE_CAP", 1)
    cut = (await client.get(url, headers=admin, params=params)).json()["data"]
    assert cut["truncated"] is True and cut["row_count"] == 1
    assert cut["totals"] == whole["totals"]
    assert cut["totals"]["value"] == "450.00", "270.00 + 180.00"
