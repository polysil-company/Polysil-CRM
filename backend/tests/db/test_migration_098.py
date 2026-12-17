"""Migration 098 (FS-097): the website's content. Every test runs in the `db`
fixture's transaction and is rolled back. The admin flow over the API is in
tests/api/test_website.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import enter_role
from tests.db import test_migration_013 as m13
from tests.db.conftest import Fixtures, make_partner_user

pytestmark = [pytest.mark.db, pytest.mark.rls]


async def _media(db: AsyncSession, kind: str = "image") -> str:
    sha = uuid.uuid4().hex * 2
    return str((await db.execute(text(
        "INSERT INTO website_media (kind, content_type, name, size_bytes, width, height, storage_key, sha256) "
        "VALUES (:k, :ct, 'photo.jpg', 100, :w, :h, :key, :s) RETURNING id"),
        {"k": kind, "ct": "image/jpeg" if kind == "image" else "application/pdf",
         "w": 1200 if kind == "image" else None, "h": 1600 if kind == "image" else None,
         "key": f"website/{sha}.jpg", "s": sha})).scalar_one())


async def _item(db: AsyncSession, kind: str, *, title: str = "An item", visible: bool = True,
                position: int | None = None, front: bool = False, group: str | None = None,
                subtitle: str | None = None, url: str | None = None, media: list[str] | None = None) -> str:
    item = str((await db.execute(text(
        "INSERT INTO website_item (kind, visible, position, title, subtitle, url, on_front_page, group_id) "
        "VALUES (:k, :v, coalesce(:p, (SELECT count(*) FROM website_item WHERE kind = :k AND deleted_at IS NULL)), "
        ":t, :s, :u, :f, CAST(:g AS uuid)) RETURNING id"),
        {"k": kind, "v": visible, "p": position, "t": title, "s": subtitle, "u": url, "f": front,
         "g": group})).scalar_one())
    for n, m in enumerate(media or []):
        await db.execute(text("INSERT INTO website_item_media (item_id, media_id, position) "
                              "VALUES (CAST(:i AS uuid), CAST(:m AS uuid), :n)"), {"i": item, "m": m, "n": n})
    return item


async def _sqlstate(db: AsyncSession, sql: str, params: dict[str, Any]) -> str:
    try:
        async with db.begin_nested():
            await db.execute(text(sql), params)
    except DBAPIError as exc:
        return str(getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None))
    raise AssertionError(f"accepted: {sql[:60]}")


async def _count(db: AsyncSession, who: str, table: str) -> int:
    await m13._as(db, who)
    n = int((await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one())
    await m13._as_owner(db)
    return n


def _j(raw: Any) -> dict[str, Any]:
    return raw if isinstance(raw, dict) else json.loads(raw)


# ── grants ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("fn", "anon", "app"), [
    ("website_public_site()", True, True),
    ("website_member_site()", False, True),
    ("website_media_target(uuid)", True, False),
    ("website_product_titles(uuid[])", False, True),
    ("website_media_json(uuid)", False, False),
    ("website_item_json(uuid)", False, False),
])
async def test_each_function_is_granted_to_its_roles_only(db: AsyncSession, fn: str, anon: bool, app: bool) -> None:
    got = (await db.execute(text(
        "SELECT has_function_privilege('app_anon', :f, 'EXECUTE'), "
        "has_function_privilege('app_role', :f, 'EXECUTE'), "
        "has_function_privilege('public', :f, 'EXECUTE'), "
        "(SELECT prosecdef FROM pg_proc WHERE oid = CAST(:f AS regprocedure))"), {"f": fn})).one()
    assert tuple(got) == (anon, app, False, True)


@pytest.mark.parametrize("table", ["website_media", "website_item", "website_item_media", "website_setting"])
async def test_the_tables_are_closed_to_the_anonymous_role(db: AsyncSession, table: str) -> None:
    assert not (await db.execute(text("SELECT has_table_privilege('app_anon', :t, 'SELECT')"),
                                 {"t": table})).scalar_one()


async def test_the_settings_row_is_one_and_seeded(db: AsyncSession) -> None:
    row = (await db.execute(text("SELECT count(*), max(contact ->> 'toll_free') FROM website_setting"))).one()
    assert tuple(row) == (1, "+91 9033210996")
    state = await _sqlstate(db, "INSERT INTO website_setting (id, welcome_message, hero_headline, contact, seo) "
                                "VALUES (gen_random_uuid(), 'x', 'y', '{}', '{}')", {})
    assert state == "23505"


# ── RLS ──────────────────────────────────────────────────────────────────────

async def test_admin_reads_and_writes_and_nobody_else_does(db: AsyncSession, ids: Fixtures) -> None:
    w = await m13._world(db)
    item = await _item(db, "vision")
    assert await _count(db, w.admin, "website_item") >= 1
    assert await _count(db, w.dm, "website_item") == 0, "staff without the module"
    dealer = await make_partner_user(db, ids, mobile="9198" + f"{uuid.uuid4().int % 10**8:08d}")
    assert await _count(db, dealer, "website_item") == 0, "a dealer"
    assert await _count(db, dealer, "website_setting") == 0
    await m13._as(db, w.dm)
    assert await _sqlstate(db, "INSERT INTO website_item (kind, position, title) VALUES ('vision', 99, 'x')", {}) == "42501"
    await m13._as_owner(db)
    await m13._as(db, w.admin)
    await db.execute(text("UPDATE website_item SET title = 'Changed' WHERE id = CAST(:i AS uuid)"), {"i": item})
    await m13._as_owner(db)
    assert (await db.execute(text("SELECT title FROM website_item WHERE id = CAST(:i AS uuid)"), {"i": item})).scalar_one() == "Changed"


async def test_a_farmer_reads_no_website_table(db: AsyncSession) -> None:
    await db.execute(text("UPDATE app_setting SET value = to_jsonb('on'::text) WHERE key = 'consumer_portal'"))
    await _item(db, "vision")
    customer = (await db.execute(text("SELECT website_consumer_create(:m)"),
                                 {"m": "9198" + f"{uuid.uuid4().int % 10**8:08d}"})).scalar_one()
    user = str((await db.execute(text("SELECT id FROM app_user WHERE customer_id = :c"), {"c": customer})).scalar_one())
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user})
    await enter_role(db, "app_role")
    for table in ("website_item", "website_media", "website_setting", "website_item_media"):
        assert (await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one() == 0, table
    await m13._as_owner(db)


async def _role_with(db: AsyncSession, w: m13.World, actions: tuple[str, ...]) -> str:
    code = "web_" + uuid.uuid4().hex[:8]
    role = str((await db.execute(text("INSERT INTO role (code, name, level) VALUES (:c, :n, 1) RETURNING id"),
                                 {"c": code, "n": code})).scalar_one())
    for a in actions:
        await db.execute(text("INSERT INTO role_permission (role_id, module, action, scope) "
                              "VALUES (CAST(:r AS uuid), 'website', CAST(:a AS permission_action), 'global')"),
                         {"r": role, "a": a})
    return str((await db.execute(text(
        "INSERT INTO app_user (user_type, email, password_hash, full_name, role_id, org_unit_id) "
        "VALUES ('staff', :e, 'x', 'Web', CAST(:r AS uuid), CAST(:o AS uuid)) RETURNING id"),
        {"e": f"{code}@m098.in", "r": role, "o": w.office})).scalar_one())


@pytest.mark.parametrize("actions", [("view", "edit"), ("view", "delete")])
async def test_edit_or_delete_alone_may_update_an_item(db: AsyncSession, actions: tuple[str, ...]) -> None:
    """The soft delete is an UPDATE (plan review 3)."""
    w = await m13._world(db)
    item = await _item(db, "vision")
    who = await _role_with(db, w, actions)
    await m13._as(db, who)
    await db.execute(text("UPDATE website_item SET deleted_at = now() WHERE id = CAST(:i AS uuid)"), {"i": item})
    await m13._as_owner(db)
    assert (await db.execute(text("SELECT deleted_at IS NOT NULL FROM website_item WHERE id = CAST(:i AS uuid)"),
                             {"i": item})).scalar_one()


async def test_view_alone_may_not_update(db: AsyncSession) -> None:
    w = await m13._world(db)
    item = await _item(db, "vision")
    who = await _role_with(db, w, ("view",))
    await m13._as(db, who)
    result = await db.execute(text("UPDATE website_item SET title = 'x' WHERE id = CAST(:i AS uuid)"), {"i": item})
    await m13._as_owner(db)
    assert result.rowcount == 0  # type: ignore[attr-defined]


async def test_an_item_event_is_read_by_the_module_only(db: AsyncSession) -> None:
    w = await m13._world(db)
    item = await _item(db, "vision")
    await db.execute(text("INSERT INTO activity_event (entity_type, entity_id, kind, payload) "
                          "VALUES ('website_item', CAST(:i AS uuid), 'website.item_created', '{}')"), {"i": item})
    sql = "SELECT count(*) FROM activity_event WHERE entity_id = CAST(:i AS uuid)"
    await m13._as(db, w.admin)
    assert (await db.execute(text(sql), {"i": item})).scalar_one() == 1
    await m13._as_owner(db)
    await m13._as(db, w.dm)
    assert (await db.execute(text(sql), {"i": item})).scalar_one() == 0
    await m13._as_owner(db)


# ── the definers ─────────────────────────────────────────────────────────────

async def test_the_front_page_shows_front_products_and_socials_only(db: AsyncSession) -> None:
    pic = await _media(db)
    shown = await _item(db, "product", title="Inline lateral", front=True, media=[pic])
    await _item(db, "product", title="Not on the front", front=False)
    hidden = await _item(db, "product", title="Hidden", front=True, visible=False)
    await _item(db, "social", title="Polysil on YouTube", subtitle="youtube", url="https://youtube.com/@p")
    await _item(db, "vision", title="Our vision")
    await enter_role(db, "app_anon")
    site = _j((await db.execute(text("SELECT website_public_site()"))).scalar_one())
    await m13._as_owner(db)
    assert [p["title"] for p in site["products"]] == ["Inline lateral"]
    assert site["products"][0]["image"]["id"] == pic
    assert "url" not in site["products"][0]["image"], "the API adds the address"
    assert [s["platform"] for s in site["socials"]] == ["youtube"]
    assert site["contact"]["toll_free"] == "+91 9033210996"
    assert "items" not in site and "welcome_message" not in site, "nothing behind sign-in"
    # now() is fixed within the test's transaction: put everything an hour back first
    for table in ("website_item", "website_setting"):
        await db.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER trg_{table}_updated_at"))
        await db.execute(text(f"UPDATE {table} SET updated_at = now() - interval '1 hour'"))
        await db.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER trg_{table}_updated_at"))
    before = _j((await db.execute(text("SELECT website_public_site()"))).scalar_one())["updated_at"]
    await db.execute(text("UPDATE website_item SET visible = false WHERE id = CAST(:i AS uuid)"), {"i": shown})
    after = _j((await db.execute(text("SELECT website_public_site()"))).scalar_one())
    assert after["updated_at"] > before, "taking a product off the page is a change (edge 13)"
    assert hidden not in [p["id"] for p in after["products"]]


async def test_the_front_page_has_defaults_without_its_row(db: AsyncSession) -> None:
    await db.execute(text("DELETE FROM website_setting"))
    site = _j((await db.execute(text("SELECT website_public_site()"))).scalar_one())
    assert site["hero_headline"] == "Water every root. Waste no drop."


async def test_the_member_site_shows_visible_items_and_hides_a_hidden_groups_members(db: AsyncSession) -> None:
    w = await m13._world(db)
    group = await _item(db, "team_group", title="Board")
    hidden_group = await _item(db, "team_group", title="Old board", visible=False)
    shown = await _item(db, "team_member", title="R. Patel", group=group)
    await _item(db, "team_member", title="Gone", group=hidden_group)
    await _item(db, "vision", title="Hidden vision", visible=False)
    await m13._as(db, w.dm)   # staff without the module read it too
    site = _j((await db.execute(text("SELECT website_member_site()"))).scalar_one())
    await m13._as_owner(db)
    titles = [i["title"] for i in site["items"]]
    assert "R. Patel" in titles and "Board" in titles
    assert "Gone" not in titles and "Old board" not in titles and "Hidden vision" not in titles
    kinds = [i["kind"] for i in site["items"] if i["id"] in (group, shown)]
    assert kinds == ["team_group", "team_member"], "by kind order"


async def test_a_farmer_reads_the_member_site_only_while_the_portal_is_on(db: AsyncSession) -> None:
    await db.execute(text("UPDATE app_setting SET value = to_jsonb('on'::text) WHERE key = 'consumer_portal'"))
    customer = (await db.execute(text("SELECT website_consumer_create(:m)"),
                                 {"m": "9198" + f"{uuid.uuid4().int % 10**8:08d}"})).scalar_one()
    user = str((await db.execute(text("SELECT id FROM app_user WHERE customer_id = :c"), {"c": customer})).scalar_one())
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user})
    await enter_role(db, "app_role")
    assert "items" in _j((await db.execute(text("SELECT website_member_site()"))).scalar_one())
    await m13._as_owner(db)
    await db.execute(text("UPDATE app_setting SET value = to_jsonb('off'::text) WHERE key = 'consumer_portal'"))
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user})
    await enter_role(db, "app_role")
    assert await _sqlstate(db, "SELECT website_member_site()", {}) == "42501"
    await m13._as_owner(db)


async def test_anonymous_callers_get_no_member_site(db: AsyncSession) -> None:
    await enter_role(db, "app_anon")
    assert await _sqlstate(db, "SELECT website_member_site()", {}) == "42501"
    await m13._as_owner(db)


async def test_every_upload_has_a_target(db: AsyncSession) -> None:
    unused = await _media(db, "file")
    await enter_role(db, "app_anon")
    row = (await db.execute(text("SELECT * FROM website_media_target(CAST(:i AS uuid))"), {"i": unused})).one()
    none = (await db.execute(text("SELECT * FROM website_media_target(gen_random_uuid())"))).first()
    await m13._as_owner(db)
    assert row.content_type == "application/pdf" and none is None


async def test_product_titles_drop_hidden_deleted_and_other_kinds(db: AsyncSession) -> None:
    a = await _item(db, "product", title="Drip lateral")
    b = await _item(db, "product", title="Hidden pipe", visible=False)
    c = await _item(db, "product", title="Deleted filter")
    await db.execute(text("UPDATE website_item SET deleted_at = now() WHERE id = CAST(:i AS uuid)"), {"i": c})
    d = await _item(db, "vision", title="Not a product")
    titles = list((await db.execute(text("SELECT website_product_titles(CAST(:ids AS uuid[]))"),
                                    {"ids": [a, b, c, d]})).scalars())
    assert titles == ["Drip lateral"]


async def test_the_checks_hold_the_shape(db: AsyncSession) -> None:
    assert await _sqlstate(db, "INSERT INTO website_item (kind, position, title) VALUES ('team_member', 0, 'x')", {}) == "23514"
    assert await _sqlstate(db, "INSERT INTO website_item (kind, position, title, on_front_page) VALUES ('vision', 0, 'x', true)", {}) == "23514"
    assert await _sqlstate(db, "INSERT INTO website_item (kind, position, title, url) VALUES ('social', 0, 'x', 'javascript:x')", {}) == "23514"
    assert await _sqlstate(db, "INSERT INTO website_media (kind, content_type, name, size_bytes, storage_key, sha256) "
                               "VALUES ('image', 'image/png', 'a', 1, 'k', 'x')", {}) == "23514", "an image has a size"


async def test_a_deleted_front_page_product_leaves_the_front_page(db: AsyncSession) -> None:
    gone = await _item(db, "product", title="Old filter", front=True)
    await db.execute(text("UPDATE website_item SET deleted_at = now() WHERE id = CAST(:i AS uuid)"), {"i": gone})
    site = _j((await db.execute(text("SELECT website_public_site()"))).scalar_one())
    assert gone not in [p["id"] for p in site["products"]]
