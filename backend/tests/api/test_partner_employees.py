"""FS-109 Part B (BE-040): the employees who look after a partner, over the API.

Built on the order tests' shop: the district manager holds partners CE in its
office's area; the field officer views partners only. The dealer's own login signs
in by WhatsApp code, so its refusal runs through the service under its claim.
"""

from __future__ import annotations

import io
import uuid
from collections.abc import Callable

import httpx
import pytest
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.errors import ValidationFailed
from api.schemas.masters import PartnerPatch
from api.services import masters as service
from tests.api import test_order_endpoints as endpoints
from tests.api import test_order_partners as order_partners
from tests.api.conftest import V1, _key

shop = endpoints.shop
Shop = endpoints.Shop

pytestmark = pytest.mark.db

Sessions = Callable[[], AsyncSession]


async def _patch(client: httpx.AsyncClient, h: dict[str, str], partner: str,
                 body: dict[str, object]) -> httpx.Response:
    return await client.patch(f"{V1}/partners/{partner}", json=body, headers={**h, **_key()})


async def _events(sessions: Sessions, partner: str) -> list[dict]:
    s = sessions()
    try:
        rows = (await s.execute(text(
            "SELECT payload FROM activity_event WHERE entity_type = 'channel_partner' "
            "AND entity_id = CAST(:p AS uuid) AND kind = 'partner.employees_changed' "
            "ORDER BY occurred_at, id"), {"p": partner})).scalars().all()
    finally:
        await s.close()
    return [dict(r) for r in rows]


async def test_the_list_is_set_replaced_and_cleared_with_its_history(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    dm = await endpoints._as(client, shop, "admin_sales")   # FS-110 (60.5): only admin names them
    fo, acc = shop.ids["field_officer"], shop.ids["account_manager"]
    r = await _patch(client, dm, shop.partner, {"employee_ids": [fo, acc, fo]})
    assert r.status_code == 200, r.text
    got = r.json()["data"]["employees"]
    assert {e["id"] for e in got} == {fo, acc} and all(e["is_active"] for e in got)
    assert [e["full_name"] for e in got] == sorted(e["full_name"] for e in got)

    r = await _patch(client, dm, shop.partner, {"employee_ids": [fo]})
    assert [e["id"] for e in r.json()["data"]["employees"]] == [fo]
    r = await _patch(client, dm, shop.partner, {"employee_ids": [fo]})   # the same set
    assert r.status_code == 200, r.text
    r = await _patch(client, dm, shop.partner, {"employee_ids": []})
    assert r.json()["data"]["employees"] == []

    events = await _events(sessions, shop.partner)
    assert [(sorted(e["added"]), sorted(e["removed"])) for e in events] == [
        (sorted([fo, acc]), []), ([], [acc]), ([], [fo])]
    s = sessions()
    try:
        kept = (await s.execute(text(
            "SELECT count(*) FROM partner_employee WHERE partner_id = CAST(:p AS uuid)"),
            {"p": shop.partner})).scalar_one()
    finally:
        await s.close()
    assert kept == 2, "removed links end; they are never deleted"


async def test_the_refusals(client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    dm = await endpoints._as(client, shop, "admin_sales")   # FS-110 (60.5): only admin names them
    r = await _patch(client, dm, shop.partner, {"employee_ids": [shop.ids["dealer"]]})
    assert r.status_code == 422 and "employee_ids" in r.json()["error"]["fields"], r.text
    r = await _patch(client, dm, shop.partner,
                     {"employee_ids": [str(uuid.uuid4()) for _ in range(11)]})
    assert r.status_code == 422 and "at most 10" in r.json()["error"]["fields"]["employee_ids"]
    fo = await endpoints._as(client, shop, "field_officer")
    r = await _patch(client, fo, shop.partner, {"employee_ids": []})
    assert r.status_code == 403, r.text

    # a partner's own login: set by staff only
    s, dealer = await order_partners._as_dealer(sessions, shop)
    dealer.scopes["partners"] = "partner_subtree"
    try:
        with pytest.raises(ValidationFailed) as refused:
            await service.patch_partner(s, dealer, shop.partner,
                                        PartnerPatch(employee_ids=[shop.ids["field_officer"]]))
    finally:
        await s.rollback()
        await s.close()
    assert refused.value.fields == {"employee_ids": "set by staff only"}


async def test_a_leaver_on_the_list_does_not_block_the_save(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """B3, EC-4."""
    dm = await endpoints._as(client, shop, "admin_sales")   # FS-110 (60.5): only admin names them
    fo, qc = shop.ids["field_officer"], shop.ids["qc_manager"]
    assert (await _patch(client, dm, shop.partner, {"employee_ids": [fo]})).status_code == 200
    s = sessions()
    try:
        await s.execute(text("UPDATE app_user SET is_active = false "
                             "WHERE id = ANY(CAST(:u AS uuid[]))"), {"u": [fo, qc]})
        await s.commit()
    finally:
        await s.close()
    r = await _patch(client, dm, shop.partner,
                     {"employee_ids": [fo, shop.ids["account_manager"]]})
    assert r.status_code == 200, r.text
    states = {e["id"]: e["is_active"] for e in r.json()["data"]["employees"]}
    assert states == {fo: False, shop.ids["account_manager"]: True}
    r = await _patch(client, dm, shop.partner, {"employee_ids": [fo, qc]})
    assert r.status_code == 422 and qc in r.json()["error"]["fields"]["employee_ids"], r.text


async def test_my_dealers_and_the_filters(client: httpx.AsyncClient, shop: Shop) -> None:
    dm = await endpoints._as(client, shop, "admin_sales")   # FS-110 (60.5): only admin names them
    fo_id = shop.ids["field_officer"]
    assert (await _patch(client, dm, shop.partner, {"employee_ids": [fo_id]})).status_code == 200
    fo = await endpoints._as(client, shop, "field_officer")

    seen = (await client.get(f"{V1}/partners/{shop.partner}", headers=fo)).json()["data"]
    assert [e["id"] for e in seen["employees"]] == [fo_id]
    listed = (await client.get(f"{V1}/partners", params={"employee_id": fo_id},
                               headers=dm)).json()["data"]
    assert [p["id"] for p in listed] == [shop.partner]
    other = (await client.get(f"{V1}/partners", params={"employee_id": shop.ids["md_ceo"]},
                              headers=dm)).json()["data"]
    assert other == []

    mine = (await client.get(f"{V1}/lookups/partners", params={"mine": "true"},
                             headers=fo)).json()["data"]
    assert [p["id"] for p in mine] == [shop.partner]
    mine_order = (await client.get(f"{V1}/lookups/partners",
                                   params={"mine": "true", "for": "order"},
                                   headers=fo)).json()["data"]
    assert [p["id"] for p in mine_order] == [shop.partner]
    not_mine = (await client.get(f"{V1}/lookups/partners", params={"mine": "true"},
                                 headers=dm)).json()["data"]
    assert shop.partner not in [p["id"] for p in not_mine]

    r = await client.get(f"{V1}/partners/export", params={"employee_id": fo_id}, headers=dm)
    assert r.status_code == 200, r.text
    sheet = load_workbook(io.BytesIO(r.content)).active
    assert sheet is not None
    rows = list(sheet.iter_rows(values_only=True))
    at = next(i for i, row in enumerate(rows) if "Employees" in row)
    col = list(rows[at]).index("Employees")
    assert rows[at + 1][col] == "Field Officer"


async def test_only_admin_changes_the_list_and_a_named_employee_edits_contact_only(
        client: httpx.AsyncClient, shop: Shop) -> None:
    """FS-110 (60.5, EC-13, EC-14): a district manager may save the list unchanged but
    not change it; the named field officer edits the contact fields and nothing else."""
    admin = await endpoints._as(client, shop, "admin_sales")
    fo_id = shop.ids["field_officer"]
    assert (await _patch(client, admin, shop.partner, {"employee_ids": [fo_id]})).status_code == 200
    dm = await endpoints._as(client, shop, "district_manager")
    r = await _patch(client, dm, shop.partner, {"employee_ids": [fo_id], "address": "Market Yard"})
    assert r.status_code == 200, r.text
    r = await _patch(client, dm, shop.partner,
                     {"employee_ids": [fo_id, shop.ids["district_manager"]]})
    assert r.status_code == 403 and r.json()["error"]["code"] == "employees_admin_only", r.text

    fo = await endpoints._as(client, shop, "field_officer")
    r = await _patch(client, fo, shop.partner, {"mobile": "9812345670", "address": "Gondal Road",
                                                "employee_ids": [fo_id]})
    assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert body["address"] == "Gondal Road" and body["you_look_after"] is True
    r = await _patch(client, fo, shop.partner, {"credit_limit": "500000"})
    assert r.status_code == 403, r.text
