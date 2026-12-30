# ruff: noqa: E501, F811  (request bodies and assertions; the fixture is imported)

"""FS-097 over the API: the admin's Website tab, the public front page, the
signed-in read and the media addresses. The definers and RLS are in
tests/db/test_migration_098.py."""

from __future__ import annotations

import asyncio
import datetime as dt
import io
import json
import random
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.errors import ConflictError
from api.schemas.website import WebsiteItemCreate
from api.services import website as service
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key
from tests.api.test_portal import portal_on  # noqa: F401  (the fixture)

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]


class _Store:
    name = "fake"

    def __init__(self) -> None:
        self.files: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.files[key] = (data, content_type)

    def presign_get(self, key: str, *, filename: str, disposition: str = "inline",
                    ttl: dt.timedelta = dt.timedelta(minutes=10)) -> tuple[str, dt.datetime]:
        return (f"https://files.test/{key}?d={disposition}&n={filename}&ttl={int(ttl.total_seconds())}",
                dt.datetime.now(tz=dt.UTC) + ttl)


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> _Store:
    s = _Store()
    monkeypatch.setattr("api.routers.website.get_storage", lambda *a, **k: s)
    monkeypatch.setattr("api.routers.public.get_storage", lambda *a, **k: s)
    return s


@pytest_asyncio.fixture
async def site(shop: Shop, sessions: Sessions) -> AsyncIterator[list[str]]:
    """Ids of what a test made; removed before the shop's users go (they are named
    as creators). The settings row is put back as it was."""
    made: list[str] = []
    s = sessions()
    before = (await s.execute(text("SELECT to_jsonb(w) FROM website_setting w"))).scalar_one()
    await s.close()
    try:
        yield made
    finally:
        s = sessions()
        people = list(shop.ids.values())
        for stmt in (
                "DELETE FROM activity_event WHERE entity_type IN ('website_item', 'website_setting', 'website_media') "
                "AND actor_id = ANY(CAST(:p AS uuid[]))",
                "DELETE FROM website_item_media WHERE item_id IN (SELECT id FROM website_item WHERE created_by = ANY(CAST(:p AS uuid[])))",
                "UPDATE website_item SET group_id = NULL, kind = 'vision' WHERE created_by = ANY(CAST(:p AS uuid[])) AND kind = 'team_member'",
                "DELETE FROM website_item WHERE created_by = ANY(CAST(:p AS uuid[]))",
                "UPDATE website_setting SET hero_image_id = CAST(CAST(:b AS jsonb) ->> 'hero_image_id' AS uuid), "
                "share_image_id = CAST(CAST(:b AS jsonb) ->> 'share_image_id' AS uuid), contact = CAST(:b AS jsonb) -> 'contact', "
                "seo = CAST(:b AS jsonb) -> 'seo', welcome_message = CAST(:b AS jsonb) ->> 'welcome_message', "
                "hero_headline = CAST(:b AS jsonb) ->> 'hero_headline', updated_by = NULL",
                "DELETE FROM website_media WHERE created_by = ANY(CAST(:p AS uuid[]))"):
            await s.execute(text(stmt), {"p": people, "b": json.dumps(before)})
        await s.commit()
        await s.close()


def _png(size: tuple[int, int] = (120, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, tuple(random.randrange(256) for _ in range(3))).save(buf, "PNG")
    return buf.getvalue()


async def _upload(client: httpx.AsyncClient, h: dict[str, str], data: bytes, purpose: str = "image",
                  name: str = "photo.png") -> httpx.Response:
    return await client.post(f"{V1}/website/media", headers={**h, **_key()},
                             files={"file": (name, data, "application/octet-stream")}, data={"purpose": purpose})


async def _add(client: httpx.AsyncClient, h: dict[str, str], **body: Any) -> dict[str, Any]:
    r = await client.post(f"{V1}/website/items", headers={**h, **_key()}, json=body)
    assert r.status_code == 201, r.text
    return dict(r.json()["data"])


# ── the admin's flow ─────────────────────────────────────────────────────────

async def _events(sessions: Sessions, shop: Shop) -> set[tuple[str, str]]:
    s = sessions()
    rows = (await s.execute(text(
        "SELECT kind, entity_id::text FROM activity_event WHERE kind LIKE 'website.%' "
        "AND actor_id = CAST(:a AS uuid)"), {"a": shop.ids["admin_sales"]})).all()
    await s.close()
    return {(str(r[0]), str(r[1])) for r in rows}


async def test_an_admin_adds_a_product_with_photos_hides_reorders_and_deletes_it(
        client: httpx.AsyncClient, shop: Shop, store: _Store, site: list[str], sessions: Sessions) -> None:
    ha = await endpoints._as(client, shop, "admin_sales")
    data = _png((1200, 1600))
    r = await _upload(client, ha, data)
    assert r.status_code == 201, r.text
    pic = r.json()["data"]
    assert (pic["kind"], pic["width"], pic["height"], pic["content_type"]) == ("image", 1200, 1600, "image/png")
    assert pic["url"].endswith(f"/api/v1/public/media/{pic['id']}")
    again = await _upload(client, ha, data, name="other.png")
    assert again.status_code == 200 and again.json()["data"]["id"] == pic["id"], "the same bytes"

    first = await _add(client, ha, kind="product", title="  Inline drip lateral ", subtitle="Drip irrigation",
                       media_ids=[pic["id"]], on_front_page=True,
                       lists={"sizes": ["12 mm", "16 mm"], "features": ["UV-stabilised"]},
                       group_id=None, url="https://ignored.in")
    assert (first["title"], first["url"], first["subtitle"]) == ("Inline drip lateral", None, "Drip irrigation")
    assert first["media"][0]["id"] == pic["id"] and first["lists"]["sizes"] == ["12 mm", "16 mm"]
    second = await _add(client, ha, kind="product", title="Sprinkler set")
    assert second["position"] == first["position"] + 1

    public = (await client.get(f"{V1}/public/site")).json()["data"]
    mine = [p for p in public["products"] if p["id"] == first["id"]]
    assert mine and mine[0]["image"]["url"] == pic["url"]
    assert second["id"] not in [p["id"] for p in public["products"]], "not marked for the front page"

    r = await client.patch(f"{V1}/website/items/{first['id']}", headers={**ha, **_key()},
                           json={"title": "Inline lateral", "subtitle": None})
    kept = r.json()["data"]
    assert r.status_code == 200 and kept["subtitle"] is None, "null clears"
    assert (kept["on_front_page"], [m["id"] for m in kept["media"]], kept["lists"]["sizes"], kept["visible"]) == (
        True, [pic["id"]], ["12 mm", "16 mm"], True), "absent keeps"
    r = await client.patch(f"{V1}/website/items/{first['id']}", headers={**ha, **_key()}, json={"visible": False})
    assert r.status_code == 200 and r.json()["data"]["visible"] is False
    public = (await client.get(f"{V1}/public/site")).json()["data"]
    assert first["id"] not in [p["id"] for p in public["products"]]

    content = (await client.get(f"{V1}/website/content", headers=ha)).json()["data"]
    products = [i["id"] for i in content["items"] if i["kind"] == "product"]
    assert first["id"] in products, "hidden items stay in the admin tab"
    new_order = [second["id"], *[i for i in products if i != second["id"]]]
    r = await client.put(f"{V1}/website/items/order", headers={**ha, **_key()}, json={"kind": "product", "ids": new_order})
    assert r.status_code == 200, r.text
    assert [i["id"] for i in r.json()["data"]] == new_order
    assert [i["position"] for i in r.json()["data"]] == list(range(len(new_order)))

    r = await client.put(f"{V1}/website/items/order", headers={**ha, **_key()},
                         json={"kind": "product", "ids": [*new_order, new_order[0]]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "order_out_of_date", "a repeated id"

    r = await client.delete(f"{V1}/website/items/{second['id']}", headers={**ha, **_key()})
    assert r.status_code == 204
    r = await client.delete(f"{V1}/website/items/{second['id']}", headers={**ha, **_key()})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    r = await client.patch(f"{V1}/website/items/{second['id']}", headers={**ha, **_key()}, json={"title": "x"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    events = await _events(sessions, shop)
    assert {("website.media_uploaded", pic["id"]), ("website.item_created", first["id"]),
            ("website.item_created", second["id"]), ("website.item_updated", first["id"]),
            ("website.items_reordered", new_order[0]), ("website.item_deleted", second["id"])} <= events
    after = (await client.get(f"{V1}/website/content", headers=ha)).json()["data"]
    positions = [i["position"] for i in after["items"] if i["kind"] == "product"]
    assert positions == list(range(len(positions))), "the rest close up"


async def test_the_sections_rules_and_the_refusals(
        client: httpx.AsyncClient, shop: Shop, store: _Store, site: list[str]) -> None:
    ha = await endpoints._as(client, shop, "admin_sales")
    dm = await endpoints._as(client, shop, "district_manager")
    r = await client.post(f"{V1}/website/items", headers={**dm, **_key()}, json={"kind": "vision", "title": "x", "body": "y"})
    assert r.status_code == 403, "staff without the module"
    assert (await client.get(f"{V1}/website/content", headers=dm)).status_code == 403

    r = await client.post(f"{V1}/website/items", headers={**ha, **_key()}, json={"kind": "download", "title": "Brochure", "subtitle": "flyers"})
    assert r.status_code == 422, r.text
    assert set(r.json()["error"]["fields"]) == {"subtitle", "media_ids"}
    r = await client.post(f"{V1}/website/items", headers={**ha, **_key()},
                          json={"kind": "gallery", "title": "Kisan Mela", "media_ids": ["00000000-0000-4000-8000-000000000000"]})
    assert r.status_code == 422 and "media_ids" in r.json()["error"]["fields"]

    group = await _add(client, ha, kind="team_group", title="Board of Directors")
    await _add(client, ha, kind="team_member", title="R. Patel", group_id=group["id"], visible=False)
    r = await client.delete(f"{V1}/website/items/{group['id']}", headers={**ha, **_key()})
    assert r.status_code == 409 and r.json()["error"]["code"] == "group_has_members"
    r = await client.post(f"{V1}/website/items", headers={**ha, **_key()}, json={"kind": "team_member", "title": "No group"})
    assert r.status_code == 422 and "group_id" in r.json()["error"]["fields"]

    r = await client.put(f"{V1}/website/items/order", headers={**ha, **_key()}, json={"kind": "team_group", "ids": []})
    assert r.status_code == 409 and r.json()["error"]["code"] == "order_out_of_date"

    pdf = b"%PDF-1.7\n" + bytes(random.randrange(256) for _ in range(64))
    r = await _upload(client, ha, pdf, purpose="image", name="brochure.pdf")
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_type"
    r = await _upload(client, ha, pdf, purpose="file", name="Brochure 2026.pdf")
    assert r.status_code == 201 and r.json()["data"]["kind"] == "file" and r.json()["data"]["width"] is None
    r = await _upload(client, ha, b"\x89PNG\r\n\x1a\n" + b"\x00" * (8 * 1024 * 1024))
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large", "a picture's 8 MB"


async def test_the_settings_are_replaced_whole_and_take_pictures_only(
        client: httpx.AsyncClient, shop: Shop, store: _Store, site: list[str], sessions: Sessions) -> None:
    ha = await endpoints._as(client, shop, "admin_sales")
    pdf = (await _upload(client, ha, b"%PDF-1.4\n" + bytes(random.randrange(256) for _ in range(64)), purpose="file")).json()["data"]
    pic = (await _upload(client, ha, _png((1200, 630)))).json()["data"]
    r = await client.patch(f"{V1}/website/settings", headers={**ha, **_key()}, json={"hero_image_id": pdf["id"]})
    assert r.status_code == 422 and "hero_image_id" in r.json()["error"]["fields"]
    r = await client.patch(f"{V1}/website/settings", headers={**ha, **_key()},
                           json={"seo": {"title": "Polysil", "share_image_id": pdf["id"]}})
    assert r.status_code == 422 and "seo.share_image_id" in r.json()["error"]["fields"]
    r = await client.patch(f"{V1}/website/settings", headers={**ha, **_key()},
                           json={"contact": {"toll_free": " 1800 123 ", "email": "", "map_url": "", "phone": ""}})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["contact"] == {"toll_free": "1800 123", "phone": None, "whatsapp": None,
                                           "email": None, "address": None, "map_url": None}, "blanks are null"
    contact = {"toll_free": "+91 9033210996", "email": "info@polysilirrigation.com", "map_url": "https://maps.app.goo.gl/x"}
    seo = {"title": "Polysil", "keywords": ["drip", "Drip", "sprinkler"], "share_image_id": pic["id"]}
    r = await client.patch(f"{V1}/website/settings", headers={**ha, **_key()},
                           json={"hero_headline": "Every drop counts", "hero_image_id": pic["id"], "contact": contact, "seo": seo})
    assert r.status_code == 200, r.text
    got = r.json()["data"]
    assert got["contact"]["address"] is None, "replaced whole"
    assert got["seo"]["keywords"] == ["drip", "sprinkler"] and got["seo"]["share_image"]["id"] == pic["id"]
    assert got["hero_image"]["url"] == pic["url"]
    public = (await client.get(f"{V1}/public/site")).json()["data"]
    assert public["hero_headline"] == "Every drop counts"
    r = await client.patch(f"{V1}/website/settings", headers={**ha, **_key()}, json={"contact": {**contact, "map_url": "javascript:x"}})
    assert r.status_code == 422
    assert "website.settings_updated" in {k for k, _ in await _events(sessions, shop)}


# ── the reads ────────────────────────────────────────────────────────────────

async def test_a_media_address_redirects_without_sign_in(
        client: httpx.AsyncClient, shop: Shop, store: _Store, site: list[str]) -> None:
    ha = await endpoints._as(client, shop, "admin_sales")
    pic = (await _upload(client, ha, _png())).json()["data"]
    pdf = (await _upload(client, ha, b"%PDF-1.5\n" + bytes(random.randrange(256) for _ in range(64)),
                         purpose="file", name="Crop guide (ગુજરાતી).pdf")).json()["data"]
    r = await client.get(f"{V1}/public/media/{pic['id']}")
    assert r.status_code == 302 and r.headers["cache-control"] == "public, max-age=3000"
    assert "d=inline" in r.headers["location"] and "ttl=3600" in r.headers["location"]
    assert (await client.head(f"{V1}/public/media/{pic['id']}")).status_code == 302
    r = await client.get(f"{V1}/public/media/{pdf['id']}")
    assert "d=attachment" in r.headers["location"] and "n=Crop-guide" in r.headers["location"]
    braced = "{" + pic["id"].upper() + "}"
    assert (await client.get(f"{V1}/public/media/{braced}")).status_code == 302, "one spelling for the database"
    for bad in ("not-a-uuid", "00000000-0000-4000-8000-000000000000", "urn:uuid:00000000-0000-4000-8000-000000000000"):
        r = await client.get(f"{V1}/public/media/{bad}")
        assert r.status_code == 404 and r.headers["cache-control"] == "no-store"


async def test_the_signed_in_site_for_staff_without_the_module_and_a_farmer(
        client: httpx.AsyncClient, shop: Shop, store: _Store, site: list[str], sessions: Sessions,
        portal_on: None) -> None:
    from tests.api.test_customers import _mobile
    from tests.api.test_website_sign_in import _web_sign_in, _wipe
    ha = await endpoints._as(client, shop, "admin_sales")
    shown = await _add(client, ha, kind="core_value", title="Integrity", body="We keep our word.")
    hidden = await _add(client, ha, kind="core_value", title="Draft value", body="Not yet.", visible=False)
    product = await _add(client, ha, kind="product", title="Inline drip lateral")
    gone = await _add(client, ha, kind="product", title="Old filter", visible=False)
    dm = await endpoints._as(client, shop, "district_manager")
    r = await client.get(f"{V1}/portal/site", headers=dm)
    assert r.status_code == 200, r.text
    ids = [i["id"] for i in r.json()["data"]["items"]]
    assert shown["id"] in ids and hidden["id"] not in ids
    m = _mobile()
    try:
        h = await _web_sign_in(client, sessions, m)
        r = await client.get(f"{V1}/portal/site", headers=h)
        assert r.status_code == 200 and r.json()["data"]["contact"]["toll_free"]
        await client.post(f"{V1}/portal/profile", headers={**h, **_key()}, json={
            "name": "Bhavesh Rana", "territory_id": shop.district, "crops": []})
        r = await client.post(f"{V1}/portal/enquiries", headers={**h, **_key()},
                              json={"product_ids": [product["id"], gone["id"]], "note": "For 2 acres"})
        assert r.status_code == 201, r.text
        s = sessions()
        note = (await s.execute(text(
            "SELECT e.payload ->> 'note' FROM activity_event e JOIN lead l ON l.id = e.lead_id "
            "WHERE l.inquiry_no::text = :n AND e.kind = 'lead.note_added'"),
                                {"n": r.json()["data"]["inquiry_no"]})).scalar_one()
        await s.close()
        assert note.startswith("Products: Inline drip lateral\n"), note
        assert "Old filter" not in note, "a hidden product drops out (GAP-624)"
    finally:
        await _wipe(sessions, [m])


# ── locks, with two sessions (code review F-2) ───────────────────────────────

def _admin(shop: Shop) -> Caller:
    return Caller(user_id=shop.ids["admin_sales"], org_unit_id=None, partner_id=None, user_type="staff")


async def test_two_adds_to_one_kind_take_turns(shop: Shop, site: list[str], sessions: Sessions) -> None:
    """The kind's lock: without it both read the same count and share a position."""
    me = _admin(shop)
    a, b = sessions(), sessions()
    try:
        await service._lock(a, "csr")
        task = asyncio.create_task(service.create_item(b, me, WebsiteItemCreate(kind="csr", title="Tree planting")))
        await asyncio.sleep(1.5)
        assert not task.done(), "the second add waits"
        await a.execute(text(
            "INSERT INTO website_item (kind, position, title, created_by) VALUES ('csr', "
            "(SELECT count(*) FROM website_item WHERE kind = 'csr' AND deleted_at IS NULL), 'Eye camp', "
            "CAST(:me AS uuid))"), {"me": me.user_id})
        await a.commit()
        await asyncio.wait_for(task, 60)
        await b.commit()
        c = sessions()
        positions = list((await c.execute(text(
            "SELECT position FROM website_item WHERE kind = 'csr' AND deleted_at IS NULL ORDER BY position"))).scalars())
        await c.close()
        assert positions == list(range(len(positions))), positions
    finally:
        await a.close()
        await b.close()


async def test_a_group_is_not_deleted_while_a_member_is_saved_into_it(
        shop: Shop, site: list[str], sessions: Sessions) -> None:
    """The group's lock: without it the delete counts no members and a member lands
    in a deleted group."""
    me = _admin(shop)
    s = sessions()
    group = (await service.create_item(s, me, WebsiteItemCreate(kind="team_group", title="Sales"))).id
    await s.commit()
    await s.close()
    a, b = sessions(), sessions()
    try:
        assert await service._group_ok(a, group) is True
        task = asyncio.create_task(service.delete_item(b, me, group))
        await asyncio.sleep(1.5)
        assert not task.done(), "the delete waits for the member's write"
        await a.execute(text(
            "INSERT INTO website_item (kind, position, title, group_id, created_by) VALUES ('team_member', 0, "
            "'K. Shah', CAST(:g AS uuid), CAST(:me AS uuid))"), {"g": group, "me": me.user_id})
        await a.commit()
        with pytest.raises(ConflictError) as refused:
            await asyncio.wait_for(task, 60)
        assert refused.value.code == "group_has_members"
        await b.rollback()
    finally:
        await a.close()
        await b.close()


async def test_a_role_with_create_but_not_edit_adds_a_team_member(
        client: httpx.AsyncClient, shop: Shop, site: list[str], sessions: Sessions) -> None:
    """Code review F-4: the group check needs no UPDATE policy."""
    ha = await endpoints._as(client, shop, "admin_sales")
    group = await _add(client, ha, kind="team_group", title="Promoters")
    s = sessions()
    role = (await s.execute(text("SELECT role_id FROM app_user WHERE id = CAST(:u AS uuid)"),
                            {"u": shop.ids["district_manager"]})).scalar_one()
    await s.execute(text(
        "INSERT INTO role_permission (role_id, module, action, scope) SELECT CAST(:r AS uuid), 'website', "
        "a::permission_action, 'global' FROM unnest(ARRAY['view', 'create']) a ON CONFLICT DO NOTHING"), {"r": str(role)})
    await s.commit()
    await s.close()
    try:
        dm = await endpoints._as(client, shop, "district_manager")
        r = await client.post(f"{V1}/website/items", headers={**dm, **_key()},
                              json={"kind": "team_member", "title": "A. Desai", "group_id": group["id"]})
        assert r.status_code == 201, r.text
    finally:
        s = sessions()
        await s.execute(text("DELETE FROM role_permission WHERE role_id = CAST(:r AS uuid) AND module = 'website'"),
                        {"r": str(role)})
        await s.commit()
        await s.close()

