"""FS-108: BOQ templates for the subsidy calculator, through the API and under RLS."""

# ruff: noqa: E501  (inline SQL and bodies)

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import enter_role
from api.schemas.subsidy import CalculateRequest
from tests.api import test_order_endpoints as endpoints
from tests.api import test_subsidised_quotations as sq
from tests.api import test_subsidy_applications as apps_t
from tests.api.conftest import V1, _login

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
office = apps_t.office
URL = f"{V1}/subsidy/boq-templates"
DAY = "2020-06-01"           # the shop's lists are in force for 2020


@dataclass
class Kit:
    head: str        # a head-unit item, NOS., rate 18,500
    fittings: str    # per hectare, unit HA, rate 1,521.24 (the workbook's row 59)
    lateral: str     # a field item in MTR with no rate anywhere
    ineligible: str  # a field item the scheme does not fund
    pipe: str        # the shop's own field product, NOS., rate 100


async def _unit(s: AsyncSession, code: str) -> str:
    return str((await s.execute(text("SELECT id FROM uom WHERE code = :c"), {"c": code})).scalar_one())


@pytest_asyncio.fixture
async def kit(shop: Shop, sessions: Callable[[], AsyncSession]) -> AsyncIterator[Kit]:
    tag = uuid.uuid4().hex[:8]
    s = sessions()
    made: dict[str, str] = {}
    for key, category, unit, eligible in (("head", "head", "NOS.", True), ("fittings", "field", "HA", True),
                                          ("lateral", "field", "MTR", True), ("ineligible", "field", "NOS.", False)):
        made[key] = str((await s.execute(text(
            "INSERT INTO product (description, product_category_id, quotation_category, uom_id, is_subsidy_eligible) "
            "SELECT CAST(:d AS citext), (SELECT id FROM product_category ORDER BY sort_order LIMIT 1), "
            "CAST(:c AS quotation_category), CAST(:u AS uuid), :e RETURNING id"),
            {"d": f"BOQ {key.upper()} {tag}", "c": category, "u": await _unit(s, unit), "e": eligible})).scalar_one())
    farmer_list = str((await s.execute(text(
        "SELECT id FROM price_list WHERE state_territory_id = CAST(:s AS uuid) AND channel_tier = 'farmer' "
        "AND name LIKE 'order list %'"),
        {"s": shop.state})).scalar_one())
    for key, rate in (("head", "18500"), ("fittings", "1521.24")):
        await s.execute(text("INSERT INTO price_list_item (price_list_id, product_id, rate) "
                             "VALUES (CAST(:l AS uuid), CAST(:p AS uuid), :r)"),
                        {"l": farmer_list, "p": made[key], "r": Decimal(rate)})
    await s.commit()
    try:
        yield Kit(made["head"], made["fittings"], made["lateral"], made["ineligible"], shop.product)
    finally:
        c = sessions()
        people = list(shop.ids.values())
        ours = list(made.values())
        for stmt in (
            "DELETE FROM activity_event WHERE entity_type = 'boq_template' AND entity_id IN (SELECT id FROM boq_template WHERE created_by = ANY(CAST(:people AS uuid[])))",
            "DELETE FROM boq_template WHERE created_by = ANY(CAST(:people AS uuid[]))",
            "DELETE FROM price_list_item WHERE product_id = ANY(CAST(:ours AS uuid[]))",
            "DELETE FROM product WHERE id = ANY(CAST(:ours AS uuid[]))",
        ):
            await c.execute(text(stmt), {"people": people, "ours": ours})
        await c.commit()


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _body(kit: Kit, name: str | None = None, **over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name or f"Drip {uuid.uuid4().hex[:6]}", "system_type": "drip", "state_territory_id": None,
        "notes": "for cotton",
        "rows": [{"block": "head", "product_id": kit.head, "qty_kind": "fixed", "qty": "1"},
                 {"block": "field", "product_id": kit.fittings, "qty_kind": "per_ha", "qty": "1"},
                 {"block": "field", "product_id": kit.lateral, "qty_kind": "typed", "qty": None},
                 {"block": "field", "product_id": kit.pipe, "qty_kind": "per_ha", "qty": "1"}]}
    return body | over


async def _create(client: httpx.AsyncClient, h: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    r = await client.post(URL, json=body, headers=h | _idem())
    assert r.status_code == 201, r.text
    return dict(r.json()["data"])


async def _fill(client: httpx.AsyncClient, h: dict[str, str], tid: str, shop: Shop, **over: Any) -> httpx.Response:
    body = {"crops": [{"area": "1.61"}, {"area": "1.22"}], "place_of_supply_territory_id": shop.district,
            "as_of": DAY} | over
    return await client.post(f"{URL}/{tid}/fill", json=body, headers=h)


async def test_head_office_makes_a_template_and_a_co_ordinator_fills_it(
        client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Rules 2, 5, 6, 7, 8: fixed, per Ha on HA and on NOS., typed; rates from the
    list in force; the lines pass the calculator's own request model."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit, state_territory_id=shop.state))
    assert (t["version"], t["is_active"], t["state"]["id"]) == (1, True, shop.state)
    assert [r["qty"] for r in t["rows"]] == ["1", "1.000", None, "1.000"]
    assert [r["problem"] for r in t["rows"]] == [None] * 4

    fo = await endpoints._as(client, shop, "field_officer")
    listed = (await client.get(URL, headers=fo, params={"system_type": "drip", "state_territory_id": shop.district})).json()["data"]
    mine = next(x for x in listed if x["id"] == t["id"])
    assert mine["rows"] == {"head": 1, "field": 3}

    r = await _fill(client, fo, t["id"], shop)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert [(ln["qty"], ln["rate"]) for ln in d["head_lines"]] == [("1", "18500.0000")]
    first, second = d["crops"]
    assert first["area"] == "1.610"
    assert [(ln["uom"], ln["qty"], ln["rate"]) for ln in first["lines"]] == [
        ("HA", "1.610", "1521.2400"), ("MTR", None, None), (first["lines"][2]["uom"], "2", "100.0000")]
    # the workbook's J59: 1,521.24 x 1.61
    assert Decimal(first["lines"][0]["rate"]) * Decimal(first["lines"][0]["qty"]) == Decimal("2449.1964")
    assert [ln["qty"] for ln in second["lines"]] == ["1.220", None, "2"]
    codes = [(w["code"], w.get("path")) for w in d["warnings"]]
    assert ("no_rate", "crops[0].lines[1].rate") in codes and ("no_rate", "crops[1].lines[1].rate") in codes
    assert ("rate_from_general_list", "head_lines[0].rate") in codes   # the shop's list has no sale type
    assert [pl["sales_type"] for pl in d["price_lists"]] == [None]

    # stripped to five keys and the blanks typed, the lines are a valid calculator request
    def strip(ln: dict[str, Any]) -> dict[str, Any]:
        return {"description": ln["description"], "uom": ln["uom"], "rate": ln["rate"] or "12.5",
                "qty": ln["qty"] or "150", "product_id": ln["product_id"]}
    CalculateRequest.model_validate({
        "system_type": "drip", "head_lines": [strip(x) for x in d["head_lines"]],
        "crops": [{"area": c["area"], "lateral_spacing": "1.2", "lines": [strip(x) for x in c["lines"]]} for c in d["crops"]]})


async def test_the_group_area_sizes_per_ha_head_rows(client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Rule 5 / EC-2."""
    admin = await endpoints._as(client, shop, "admin_sales")
    r = await client.post(URL, json=_body(kit, rows=[{"block": "head", "product_id": kit.head, "qty_kind": "per_ha", "qty": "1"}]),
                          headers=admin | _idem())
    assert r.status_code == 201, r.text
    tid = r.json()["data"]["id"]
    got = (await _fill(client, admin, tid, shop, group_total_area="4")).json()["data"]
    assert got["head_lines"][0]["qty"] == "4"
    got = (await _fill(client, admin, tid, shop)).json()["data"]
    assert got["head_lines"][0]["qty"] == "3"          # 2.83 Ha, NOS. rounds up
    r = await _fill(client, admin, tid, shop, group_total_area="2")
    assert r.status_code == 422 and "group_total_area" in r.json()["error"]["fields"]


async def test_row_checks_on_save(client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Rule 4, EC-10, EC-14, EC-17."""
    admin = await endpoints._as(client, shop, "admin_sales")

    async def refused(body: dict[str, Any]) -> dict[str, str]:
        r = await client.post(URL, json=body, headers=admin | _idem())
        assert r.status_code == 422, r.text
        return dict(r.json()["error"]["fields"])

    f = await refused(_body(kit, rows=[{"block": "field", "product_id": kit.ineligible, "qty_kind": "fixed", "qty": "1"}]))
    assert "rows[0].product_id" in f
    f = await refused(_body(kit, rows=[{"block": "field", "product_id": kit.head, "qty_kind": "fixed", "qty": "1"}]))
    assert "rows[0].block" in f
    f = await refused(_body(kit, rows=[{"block": "head", "product_id": kit.head, "qty_kind": "fixed", "qty": "1.5"}]))
    assert "rows[0].qty" in f
    f = await refused(_body(kit, rows=[{"block": "head", "product_id": kit.head, "qty_kind": "typed", "qty": "1"}]))
    assert "rows[0].qty" in f
    f = await refused(_body(kit, state_territory_id=shop.district))
    assert "state_territory_id" in f
    f = await refused(_body(kit, rows=[]))
    assert any(k.startswith("rows") for k in f)
    f = await refused(_body(kit, system_type="sprinkler"))
    assert any(k.startswith("system_type") for k in f)


async def test_versions_names_and_retiring(client: httpx.AsyncClient, shop: Shop, kit: Kit,
                                           sessions: Callable[[], AsyncSession]) -> None:
    """States table, rule 11, rule 15, EC-5, EC-12."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit))
    r = await client.post(URL, json=_body(kit, name=t["name"].upper()), headers=admin | _idem())
    assert (r.status_code, r.json()["error"]["code"]) == (409, "name_taken")

    put = _body(kit, name=t["name"], version=1, notes="v2")
    r = await client.put(f"{URL}/{t['id']}", json=put, headers=admin | _idem())
    assert r.status_code == 200 and r.json()["data"]["version"] == 2
    r = await client.put(f"{URL}/{t['id']}", json=put, headers=admin | _idem())
    assert (r.status_code, r.json()["error"]["code"]) == (409, "stale_version")
    r = await client.put(f"{URL}/{t['id']}", json=put | {"version": 2, "system_type": "mini_sprinkler"}, headers=admin | _idem())
    assert r.status_code == 422 and "system_type" in r.json()["error"]["fields"]

    for _ in range(2):
        r = await client.post(f"{URL}/{t['id']}/retire", headers=admin | _idem())
        assert r.status_code == 200 and r.json()["data"]["is_active"] is False
    assert r.json()["data"]["version"] == 3
    r = await client.put(f"{URL}/{t['id']}", json=put | {"version": 3}, headers=admin | _idem())
    assert (r.status_code, r.json()["error"]["code"]) == (409, "template_retired")
    r = await _fill(client, admin, t["id"], shop)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "template_retired")

    fo = await endpoints._as(client, shop, "field_officer")
    assert (await client.get(f"{URL}/{t['id']}", headers=fo)).status_code == 404
    assert t["id"] not in [x["id"] for x in (await client.get(URL, headers=fo)).json()["data"]]
    assert (await client.get(URL, headers=fo, params={"include_retired": "true"})).status_code == 403
    assert t["id"] in [x["id"] for x in (await client.get(URL, headers=admin, params={"include_retired": "true"})).json()["data"]]

    # a product deactivated while retired: restore still works, fill skips the row (EC-5, EC-8)
    s = sessions()
    await s.execute(text("UPDATE product SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": kit.lateral})
    await s.commit()
    r = await client.post(f"{URL}/{t['id']}/restore", headers=admin | _idem())
    assert r.status_code == 200 and r.json()["data"]["version"] == 4
    assert [x["problem"] for x in r.json()["data"]["rows"]] == [None, None, "inactive", None]
    d = (await _fill(client, fo, t["id"], shop)).json()["data"]
    skipped = [w for w in d["warnings"] if w["code"] == "row_skipped"]
    assert len(skipped) == 1 and skipped[0]["reason"] == "inactive"
    assert all(len(c["lines"]) == 2 for c in d["crops"])

    s = sessions()
    events = [str(k) for k in (await s.execute(text(
        "SELECT kind FROM activity_event WHERE entity_type = 'boq_template' AND entity_id = CAST(:i AS uuid) "
        "ORDER BY occurred_at, id"), {"i": t["id"]})).scalars()]
    assert events == ["boq_template.created", "boq_template.updated", "boq_template.retired", "boq_template.restored"]


async def test_fill_limits_and_its_two_modes(client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Rule 12 / EC-9, EC-11; quotation_id is exclusive with the place fields."""
    admin = await endpoints._as(client, shop, "admin_sales")
    rows = [{"block": "head", "product_id": kit.head, "qty_kind": "fixed", "qty": "1"}] + [
        {"block": "field", "product_id": kit.pipe, "qty_kind": "fixed", "qty": "1"}] * 100
    t = await _create(client, admin, _body(kit, rows=rows))
    assert (await _fill(client, admin, t["id"], shop, crops=[{"area": "1"}])).status_code == 200
    r = await _fill(client, admin, t["id"], shop)
    assert r.status_code == 422 and "at most 1" in r.json()["error"]["fields"]["crops"]

    t = await _create(client, admin, _body(kit))
    r = await _fill(client, admin, t["id"], shop, crops=[])
    assert r.status_code == 422
    r = await _fill(client, admin, t["id"], shop, as_of="2999-01-01")
    assert r.status_code == 422 and "as_of" in r.json()["error"]["fields"]
    r = await client.post(f"{URL}/{t['id']}/fill", json={"crops": [{"area": "1"}]}, headers=admin)
    assert r.status_code == 422 and "place_of_supply_territory_id" in r.json()["error"]["fields"]
    r = await _fill(client, admin, t["id"], shop, quotation_id=str(uuid.uuid4()))
    assert r.status_code == 422 and set(r.json()["error"]["fields"]) == {"place_of_supply_territory_id", "as_of"}
    r = await client.post(f"{URL}/{t['id']}/fill", json={"crops": [{"area": "1"}], "quotation_id": str(uuid.uuid4())}, headers=admin)
    assert r.status_code == 422 and "quotation_id" in r.json()["error"]["fields"]
    r = await _fill(client, admin, t["id"], shop, crops=[{"area": "1E+1"}])
    assert r.status_code == 200 and r.json()["data"]["crops"][0]["area"] == "10.000"


async def test_permissions(client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Rule 1: co-ordinators read and fill; only masters.edit writes."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit))
    fo = await endpoints._as(client, shop, "field_officer")
    assert (await client.get(f"{URL}/{t['id']}", headers=fo)).status_code == 200
    assert (await client.post(URL, json=_body(kit), headers=fo | _idem())).status_code == 403
    assert (await client.post(f"{URL}/{t['id']}/retire", headers=fo | _idem())).status_code == 403
    assert (await client.post(URL, json=_body(kit), headers=admin)).status_code == 400   # no Idempotency-Key


async def test_rls_keeps_writes_to_head_office_and_rows_from_partners(
        shop: Shop, kit: Kit, client: httpx.AsyncClient, sessions: Callable[[], AsyncSession]) -> None:
    """Section 5: the policies, not only the routes. A co-ordinator cannot write
    either table; a partner reads nothing."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit))

    async def as_user(user_id: str) -> AsyncSession:
        s = sessions()
        await s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user_id})
        await enter_role(s, "app_role")
        return s

    s = await as_user(shop.ids["field_officer"])
    assert (await s.execute(text("SELECT count(*) FROM boq_template WHERE id = CAST(:i AS uuid)"), {"i": t["id"]})).scalar_one() == 1
    with pytest.raises(DBAPIError):
        await s.execute(text("INSERT INTO boq_template (name, system_type) VALUES ('rls probe', 'drip')"))
    await s.rollback()
    s = await as_user(shop.ids["field_officer"])
    gone = await s.execute(text("DELETE FROM boq_template_row WHERE template_id = CAST(:i AS uuid)"), {"i": t["id"]})
    assert gone.rowcount == 0
    await s.rollback()

    s = await as_user(shop.ids["dealer"])
    assert (await s.execute(text("SELECT count(*) FROM boq_template"))).scalar_one() == 0
    assert (await s.execute(text("SELECT count(*) FROM boq_template_row"))).scalar_one() == 0
    await s.rollback()


# ── code review: RLS negatives, the editor without subsidy.view ─────────────

async def test_rls_each_half_of_the_read_policy_holds_on_its_own(
        shop: Shop, kit: Kit, client: httpx.AsyncClient, sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-1: staff with neither permission read nothing (proves the
    permission half); a dealer given subsidy.view still reads nothing (proves the
    staff half); a co-ordinator's UPDATE touches no row (proves the edit check)."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit))

    async def as_user(user_id: str, s: AsyncSession | None = None) -> AsyncSession:
        s = s or sessions()
        await s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user_id})
        await enter_role(s, "app_role")
        return s

    count = "SELECT (SELECT count(*) FROM boq_template), (SELECT count(*) FROM boq_template_row)"
    s = await as_user(shop.ids["dispatch_manager"])
    assert tuple((await s.execute(text(count))).one()) == (0, 0)
    await s.rollback()

    s = sessions()
    await s.execute(text(
        "INSERT INTO role_permission (role_id, module, action, scope) "
        "SELECT r.id, 'subsidy', 'view', 'global' FROM role r WHERE r.code = 'dealer' "
        "ON CONFLICT DO NOTHING"))
    await as_user(shop.ids["dealer"], s)
    assert tuple((await s.execute(text(count))).one()) == (0, 0)
    await s.rollback()

    s = await as_user(shop.ids["field_officer"])
    done = await s.execute(text("UPDATE boq_template SET notes = 'x' WHERE id = CAST(:i AS uuid)"), {"i": t["id"]})
    assert done.rowcount == 0
    await s.rollback()


async def test_an_editor_without_subsidy_view_keeps_templates_but_cannot_fill(
        client: httpx.AsyncClient, admin: Any, shop: Shop, kit: Kit,
        sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-3 / plan review R-3: masters.edit alone reads and writes, and
    only subsidy.view fills. The API admin role holds masters.edit, not subsidy.view."""
    h = await _login(client, admin.user.email, admin.user.password)
    t = await _create(client, h, _body(kit))
    try:
        assert (await client.get(URL, headers=h)).status_code == 200
        assert (await client.get(f"{URL}/{t['id']}", headers=h)).status_code == 200
        r = await client.put(f"{URL}/{t['id']}", json=_body(kit, name=t["name"], version=1), headers=h | _idem())
        assert r.status_code == 200, r.text
        assert (await _fill(client, h, t["id"], shop)).status_code == 403
    finally:
        c = sessions()
        await c.execute(text("DELETE FROM activity_event WHERE entity_type = 'boq_template' AND entity_id = CAST(:i AS uuid)"), {"i": t["id"]})
        await c.execute(text("DELETE FROM boq_template WHERE id = CAST(:i AS uuid)"), {"i": t["id"]})
        await c.commit()


async def test_errors_the_spec_promises(client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Code review question 6: 404, a rename onto a taken name, a repeat restore, the
    422 code and its fields."""
    admin = await endpoints._as(client, shop, "admin_sales")
    one = await _create(client, admin, _body(kit))
    two = await _create(client, admin, _body(kit))
    r = await client.get(f"{URL}/{uuid.uuid4()}", headers=admin)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "not_found")
    r = await client.put(f"{URL}/{two['id']}", json=_body(kit, name=one["name"], version=1), headers=admin | _idem())
    assert (r.status_code, r.json()["error"]["code"]) == (409, "name_taken")
    r = await client.post(f"{URL}/{one['id']}/restore", headers=admin | _idem())
    assert r.status_code == 200 and r.json()["data"]["version"] == 1
    r = await client.post(URL, json=_body(kit, name="x"), headers=admin | _idem())
    assert (r.status_code, r.json()["error"]["code"]) == (422, "validation_error") and "name" in r.json()["error"]["fields"]
    r = await client.put(f"{URL}/{one['id']}", json=_body(kit, name=one["name"]), headers=admin | _idem())
    assert r.status_code == 422 and "version" in r.json()["error"]["fields"]


# ── code review: scheme and price warnings, limits ───────────────────────────

async def _codes(r: httpx.Response) -> list[tuple[str, str | None]]:
    assert r.status_code == 200, r.text
    return [(w["code"], w.get("path")) for w in r.json()["data"]["warnings"]]


async def _scheme_state(s: AsyncSession, pipeline: str, head_unit: bool) -> tuple[str, str, str]:
    """A new state and district, and a scheme there whose drip runs on this pipeline:
    GGRC's drip row with the pipeline and head unit changed. CI loads GGRC only, with
    no state, so the CG and AP schemes cannot be assumed. Returns (scheme, state,
    district); the caller deletes all three."""
    tag = uuid.uuid4().hex[:6]
    state = str((await s.execute(text(
        "INSERT INTO territory (level, name, code) VALUES ('state', :n, :c) RETURNING id"),
        {"n": f"boq_state_{tag}", "c": "Y" + tag[:3].upper()})).scalar_one())
    district = str((await s.execute(text(
        "INSERT INTO territory (level, name, parent_id) VALUES ('district', :n, CAST(:p AS uuid)) RETURNING id"),
        {"n": f"boq_district_{tag}", "p": state})).scalar_one())
    scheme = str((await s.execute(text(
        "INSERT INTO subsidy_scheme (code, name, state_territory_id) VALUES (:c, :n, CAST(:s AS uuid)) RETURNING id"),
        {"c": f"T{tag}".upper(), "n": f"BOQ test scheme {tag}", "s": state})).scalar_one())
    await s.execute(text(
        "INSERT INTO subsidy_system (scheme_id, system_type, pipeline_variant, jantri_variant, quantity_source, "
        "has_head_unit, supports_group, crop_count_max, rounded_blocks, rounded_lines, spacing_rule, "
        "seven_year_spacing_floor, formula_version) "
        "SELECT CAST(:sc AS uuid), y.system_type, CAST(:p AS subsidy_pipeline_variant), y.jantri_variant, "
        "y.quantity_source, :h, y.supports_group, y.crop_count_max, y.rounded_blocks, y.rounded_lines, "
        "y.spacing_rule, y.seven_year_spacing_floor, y.formula_version "
        "FROM subsidy_system y JOIN subsidy_scheme g ON g.id = y.scheme_id WHERE g.code = 'GGRC' AND y.system_type = 'drip'"),
        {"sc": scheme, "p": pipeline, "h": head_unit})
    return scheme, state, district


async def test_scheme_warnings_follow_the_place(client: httpx.AsyncClient, shop: Shop, kit: Kit,
                                                sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-2: no_scheme (and R-1: an unknown scheme is a warning, not a
    422), template_other_state, no_price_list, the CG and AP notes."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit, state_territory_id=shop.state))
    r = await _fill(client, admin, t["id"], shop, scheme="NOPE")
    assert ("no_scheme", None) in await _codes(r) and r.json()["data"]["scheme"] is None

    s = sessions()
    cg = await _scheme_state(s, "gst_inclusive", False)
    ap = await _scheme_state(s, "portal_manual", True)
    await s.commit()
    try:
        # schemes name states now, so the shop's state, with none, gets none (no legacy fallback)
        assert ("no_scheme", None) in await _codes(await _fill(client, admin, t["id"], shop))
        r = await _fill(client, admin, t["id"], shop, place_of_supply_territory_id=cg[2], as_of=None)
        codes = await _codes(r)
        for code in ("rates_exclude_gst", "head_unit_not_taken", "template_other_state", "no_price_list"):
            assert (code, None) in codes, code
        assert not any(c == "no_rate" for c, _ in codes), "no_price_list stands for them"
        r = await _fill(client, admin, t["id"], shop, place_of_supply_territory_id=ap[2], as_of=None)
        codes = await _codes(r)
        assert ("portal_rates_expected", None) in codes and ("head_unit_not_taken", None) not in codes
    finally:
        c = sessions()
        schemes, places = [cg[0], ap[0]], [cg[2], ap[2], cg[1], ap[1]]
        await c.execute(text("DELETE FROM subsidy_system WHERE scheme_id = ANY(CAST(:s AS uuid[]))"), {"s": schemes})
        await c.execute(text("DELETE FROM subsidy_scheme WHERE id = ANY(CAST(:s AS uuid[]))"), {"s": schemes})
        for place in places:
            await c.execute(text("DELETE FROM territory WHERE id = CAST(:d AS uuid)"), {"d": place})
        await c.commit()


async def test_a_subsidy_list_wins_and_its_flags_are_said(client: httpx.AsyncClient, shop: Shop, kit: Kit,
                                                          sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-2: a provisional subsidy list beside the general one: its rates
    win, each says provisional, the fill says mixed lists; a chosen list switched
    off is refused as a new choice. Also qty_rounded and the quantity bound."""
    s = sessions()
    sub = str((await s.execute(text(
        "INSERT INTO price_list (name, state_territory_id, channel_tier, status, published_at, effective_from, "
        "effective_to, sales_type, is_provisional) VALUES (:n, CAST(:s AS uuid), 'farmer', 'published', now(), "
        "DATE '2020-01-01', DATE '2021-01-01', 'subsidised', true) RETURNING id"),
        {"n": f"BOQ subsidy list {uuid.uuid4().hex[:6]}", "s": shop.state})).scalar_one())
    for pid, rate in ((kit.head, "19000"), (kit.fittings, "1600")):
        await s.execute(text("INSERT INTO price_list_item (price_list_id, product_id, rate) VALUES (CAST(:l AS uuid), CAST(:p AS uuid), :r)"),
                        {"l": sub, "p": pid, "r": Decimal(rate)})
    await s.commit()
    try:
        admin = await endpoints._as(client, shop, "admin_sales")
        t = await _create(client, admin, _body(kit))
        r = await _fill(client, admin, t["id"], shop)
        codes = await _codes(r)
        d = r.json()["data"]
        assert d["head_lines"][0]["rate"] == "19000.0000" and d["crops"][0]["lines"][0]["rate"] == "1600.0000"
        assert ("provisional_rate", "head_lines[0].rate") in codes and ("provisional_rate", "crops[0].lines[0].rate") in codes
        assert ("rate_from_general_list", "crops[0].lines[2].rate") in codes, "the pipe is on the general list only"
        assert ("rate_from_general_list", "head_lines[0].rate") not in codes
        assert ("mixed_price_lists", None) in codes
        assert sorted(pl["sales_type"] or "" for pl in d["price_lists"]) == ["", "subsidised"]

        r = await _fill(client, admin, t["id"], shop, chosen_price_list_id=sub)
        assert r.status_code == 200 and all(ln["rate"] is None for ln in r.json()["data"]["crops"][0]["lines"][1:])
        c = sessions()
        await c.execute(text("UPDATE price_list SET is_active = false WHERE id = CAST(:l AS uuid)"), {"l": sub})
        await c.commit()
        r = await _fill(client, admin, t["id"], shop, chosen_price_list_id=sub)
        assert r.status_code == 422 and "chosen_price_list_id" in r.json()["error"]["fields"]

        # a fixed 2.5 MTR, then the unit becomes NOS.: the fill rounds up and says so (EC-10)
        t2 = await _create(client, admin, _body(kit, rows=[{"block": "field", "product_id": kit.lateral, "qty_kind": "fixed", "qty": "2.5"}]))
        c = sessions()
        await c.execute(text("UPDATE product SET uom_id = (SELECT id FROM uom WHERE code = 'NOS.') WHERE id = CAST(:p AS uuid)"), {"p": kit.lateral})
        await c.commit()
        r = await _fill(client, admin, t2["id"], shop)
        assert r.json()["data"]["crops"][0]["lines"][0]["qty"] == "3"
        assert ("qty_rounded", "crops[0].lines[0].qty") in await _codes(r)

        # a per-Ha factor near the bound times an area passes it: the crop's area is named
        t3 = await _create(client, admin, _body(kit, rows=[{"block": "field", "product_id": kit.fittings, "qty_kind": "per_ha", "qty": "90000000"}]))
        r = await _fill(client, admin, t3["id"], shop, crops=[{"area": "0.5"}, {"area": "2"}])
        assert r.status_code == 422 and set(r.json()["error"]["fields"]) == {"crops[1].area"}
    finally:
        c = sessions()
        await c.execute(text("DELETE FROM price_list_item WHERE price_list_id = CAST(:l AS uuid)"), {"l": sub})
        await c.execute(text("DELETE FROM price_list WHERE id = CAST(:l AS uuid)"), {"l": sub})
        await c.commit()


async def test_the_crop_limit_counts_only_the_rows_a_fill_returns(
        client: httpx.AsyncClient, shop: Shop, kit: Kit, sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-7: rule 12 counts lines returned, so skipped rows free room."""
    admin = await endpoints._as(client, shop, "admin_sales")
    rows = ([{"block": "head", "product_id": kit.head, "qty_kind": "fixed", "qty": "1"}]
            + [{"block": "field", "product_id": kit.pipe, "qty_kind": "fixed", "qty": "1"}] * 60
            + [{"block": "field", "product_id": kit.lateral, "qty_kind": "typed", "qty": None}] * 60)
    t = await _create(client, admin, _body(kit, rows=rows))
    three = [{"area": "1"}, {"area": "1"}, {"area": "1"}]
    r = await _fill(client, admin, t["id"], shop, crops=three)
    assert r.status_code == 422 and "at most 1" in r.json()["error"]["fields"]["crops"]
    s = sessions()
    await s.execute(text("UPDATE product SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": kit.lateral})
    await s.commit()
    r = await _fill(client, admin, t["id"], shop, crops=three)
    assert r.status_code == 200, r.text
    assert len(r.json()["data"]["head_lines"]) + sum(len(c["lines"]) for c in r.json()["data"]["crops"]) == 181


async def test_an_uppercase_product_id_is_the_same_product(client: httpx.AsyncClient, shop: Shop, kit: Kit) -> None:
    """Code review F-8."""
    admin = await endpoints._as(client, shop, "admin_sales")
    t = await _create(client, admin, _body(kit, rows=[{"block": "head", "product_id": kit.head.upper(), "qty_kind": "fixed", "qty": "1"}]))
    assert t["rows"][0]["product"]["id"] == kit.head


# ── code review: quotation mode, and the real calculator ─────────────────────

async def test_fill_from_a_subsidised_quotation(client: httpx.AsyncClient, office: Any, kit: Kit,
                                                sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-2 / rule 8: the quotation's place, date, scheme and stored
    chosen list (kept though switched off, FS-098 rule 2c); a commercial quotation
    and a lead on another system are refused."""
    shop_ = office.shop
    admin = await endpoints._as(client, shop_, "admin_sales")
    t = await _create(client, admin, _body(kit))
    fo = await endpoints._as(client, shop_, "field_officer")
    q = await sq._quotation(client, office, fo)
    r = await client.post(f"{URL}/{t['id']}/fill", json={"crops": [{"area": "1.61"}], "quotation_id": q["id"]}, headers=fo)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["scheme"]["code"] == "GGRC", "the lead's scheme"
    assert d["head_lines"][0]["rate"] == "18500.0000", "the quotation's price date, 2020"

    s = sessions()
    farmer_list = str((await s.execute(text(
        "SELECT id FROM price_list WHERE state_territory_id = CAST(:s AS uuid) AND channel_tier = 'farmer' "
        "AND name LIKE 'order list %'"),
        {"s": shop_.state})).scalar_one())
    await s.execute(text("UPDATE quotation SET chosen_price_list_id = CAST(:l AS uuid) WHERE id = CAST(:q AS uuid)"),
                    {"l": farmer_list, "q": q["id"]})
    await s.execute(text("UPDATE price_list SET is_active = false WHERE id = CAST(:l AS uuid)"), {"l": farmer_list})
    await s.commit()
    try:
        r = await client.post(f"{URL}/{t['id']}/fill", json={"crops": [{"area": "1.61"}], "quotation_id": q["id"]}, headers=fo)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["head_lines"][0]["rate"] == "18500.0000", "a stored choice survives the switch-off"
    finally:
        c = sessions()
        await c.execute(text("UPDATE price_list SET is_active = true WHERE id = CAST(:l AS uuid)"), {"l": farmer_list})
        await c.execute(text("UPDATE quotation SET chosen_price_list_id = NULL WHERE id = CAST(:q AS uuid)"), {"q": q["id"]})
        await c.commit()

    r = await client.patch(f"{V1}/quotations/{q['id']}", headers=fo | _idem(), json={"sales_type": "commercial"})
    assert r.status_code == 200, r.text
    r = await client.post(f"{URL}/{t['id']}/fill", json={"crops": [{"area": "1"}], "quotation_id": q["id"]}, headers=fo)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "validation_error")
    assert "quotation_id" in r.json()["error"]["fields"]

    c = sessions()
    lead_id = q["lead"]["id"]
    await c.execute(text("UPDATE quotation SET sales_type = 'subsidised' WHERE id = CAST(:q AS uuid)"), {"q": q["id"]})
    await c.execute(text("UPDATE lead SET mis_system_id = (SELECT id FROM mis_system WHERE code = 'sprinkler') WHERE id = CAST(:l AS uuid)"), {"l": lead_id})
    await c.commit()
    r = await client.post(f"{URL}/{t['id']}/fill", json={"crops": [{"area": "1"}], "quotation_id": q["id"]}, headers=fo)
    assert r.status_code == 422 and "system_type" in r.json()["error"]["fields"]


async def test_the_filled_lines_pass_the_real_calculator(client: httpx.AsyncClient, office: Any, kit: Kit,
                                                         sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-4: not only the request model; /subsidy/calculate's own product
    and line checks run on the fill's lines, blanks typed. The endpoint loads the
    scheme's tables before those checks, so it needs the masters loaded: CI has
    none and skips, as tests/api/test_subsidy_endpoints.py does."""
    s = sessions()
    loaded = (await s.execute(text(
        "SELECT 1 FROM unit_cost_matrix m JOIN subsidy_scheme g ON g.id = m.scheme_id "
        "WHERE g.code = 'GGRC' AND m.system_type = 'drip' AND m.variant = 'regular' "
        "AND m.effective_from <= CURRENT_DATE AND (m.effective_to IS NULL OR CURRENT_DATE < m.effective_to) "
        "LIMIT 1"))).first()
    await s.close()
    if loaded is None:
        pytest.skip("the subsidy masters are not loaded (they come from the client's workbooks)")
    shop_ = office.shop
    admin = await endpoints._as(client, shop_, "admin_sales")
    t = await _create(client, admin, _body(kit))
    d = (await _fill(client, admin, t["id"], shop_, as_of=None)).json()["data"]

    def strip(ln: dict[str, Any]) -> dict[str, Any]:
        return {"description": ln["description"], "uom": ln["uom"], "rate": ln["rate"] or "12.5",
                "qty": ln["qty"] or "150", "product_id": ln["product_id"]}
    body = {"scheme": d["scheme"]["code"], "system_type": "drip", "head_lines": [strip(x) for x in d["head_lines"]],
            "crops": [{"area": c["area"], "lateral_spacing": "1.2", "lines": [strip(x) for x in c["lines"]]} for c in d["crops"]]}
    r = await client.post(f"{V1}/subsidy/calculate", json=body, headers=admin)
    assert r.status_code == 200, r.text
