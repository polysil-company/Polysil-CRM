"""The website's content (FS-097, migration 098).

Staff writes run under the caller's RLS (module `website`). The public front page,
the signed-in read and the media redirect go through definers. A media object
carries no URL in the database: `_url` adds the fixed address from
`public_web_url`, so a move of the site's domain moves every picture.

Advisory lock namespace 13, keyed by kind: create (the position), delete (the
closing up) and reorder take it, so positions stay dense (rule 9).
"""

# ruff: noqa: E501  (SQL and field descriptions)

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import timedelta
from typing import Any

import structlog
from fastapi import status
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.config import get_settings
from api.domain import complaints as files
from api.domain import website as domain
from api.errors import (
    ApiError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailed,
)
from api.schemas import website as sch
from api.services.complaints import _download_name, _safe_filename
from api.storage import Storage

log = structlog.get_logger()

MEDIA_TTL = timedelta(hours=1)
_LOCK_NS = 13


class FileTooLargeError(ApiError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "file_too_large"


class UnsupportedTypeError(ApiError):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = "unsupported_type"


def media_url(media_id: str) -> str:
    return f"{get_settings().public_web_url}/api/v1/public/media/{media_id}"


def _url(media: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if media is None else {**media, "url": media_url(str(media["id"]))}


def _iso(v: Any) -> str:
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


async def _event(db: AsyncSession, caller: Caller, entity_type: str, entity_id: str, kind: str,
                 payload: dict[str, Any]) -> None:
    # CLAUDE.md 4.1 rule 7, in the same transaction; read through the row's own
    # visibility (activity.py ENTITY_BY_ID)
    await db.execute(text(
        "INSERT INTO activity_event (entity_type, entity_id, kind, actor_id, payload) "
        "VALUES (:t, CAST(:i AS uuid), :k, CAST(:me AS uuid), "
        "CAST(:p AS jsonb) || jsonb_build_object('actor_name', "
        "coalesce((SELECT full_name FROM app_user WHERE id = CAST(:me AS uuid)), '')))"),
        {"t": entity_type, "i": entity_id, "k": kind, "me": caller.user_id,
         "p": json.dumps(payload, default=str)})


def _staff(caller: Caller) -> None:
    if caller.user_type != "staff":
        raise ForbiddenError("Only staff edit the website.")


# ── media (SITE-011) ─────────────────────────────────────────────────────────

_MEDIA_COLS = ("id::text AS id, kind, content_type, name, size_bytes, width, height, alt")


async def _media_row(db: AsyncSession, where: str, params: dict[str, Any]) -> dict[str, Any] | None:
    row = (await db.execute(text(f"SELECT {_MEDIA_COLS} FROM website_media WHERE {where}"),
                            params)).mappings().first()
    return _url(dict(row)) if row else None


async def upload(db: AsyncSession, caller: Caller, *, purpose: str, filename: str | None,
                 data: bytes, storage: Storage) -> tuple[sch.WebsiteMedia, bool]:
    """The purpose's size first, then the content (plan review 7). The same bytes
    again answer the earlier media."""
    _staff(caller)
    limit = domain.IMAGE_MAX_BYTES if purpose == "image" else domain.FILE_MAX_BYTES
    if len(data) > limit:
        raise FileTooLargeError(f"Too large: up to {limit // (1024 * 1024)} MB.")
    sniffed = files.sniff(data[:16])
    allowed = (domain.IMAGE_TYPES if purpose == "image" else domain.FILE_TYPES)
    if sniffed is None or sniffed.content_type not in allowed:
        raise UnsupportedTypeError("JPEG, PNG or WebP" + ("" if purpose == "image" else ", or a PDF") + ".")
    width = height = None
    if sniffed.content_type != "application/pdf":
        pic = domain.picture(data)
        if pic is None or pic.content_type != sniffed.content_type:
            raise UnsupportedTypeError("A picture we cannot read, or over 40 megapixels.")
        width, height = pic.width, pic.height
    sha = hashlib.sha256(data).hexdigest()
    earlier = await _media_row(db, "sha256 = :s", {"s": sha})
    if earlier is not None:
        return sch.WebsiteMedia(**earlier), False
    key = f"website/{sha[:2]}/{sha}.{sniffed.extension}"
    try:
        await asyncio.to_thread(storage.put, key, data, sniffed.content_type)
    except Exception as exc:  # the unconfigured adapter's RuntimeError and every network error
        log.warning("website.storage_unavailable", error=type(exc).__name__)
        raise ServiceUnavailableError("Files cannot be stored right now; try again later.",
                                      code="storage_unavailable") from exc
    name = _safe_filename(filename, sniffed.extension)[:200]
    new_id = (await db.execute(text(
        "INSERT INTO website_media (kind, content_type, name, size_bytes, width, height, storage_key, "
        "sha256, created_by) VALUES (:k, :ct, :n, :sz, :w, :h, :key, :s, CAST(:me AS uuid)) "
        "ON CONFLICT (sha256) DO NOTHING RETURNING id::text"),
        {"k": "file" if width is None else "image", "ct": sniffed.content_type, "n": name,
         "sz": len(data), "w": width, "h": height, "key": key, "s": sha,
         "me": caller.user_id})).scalar_one_or_none()
    if new_id is None:  # the same bytes landed meanwhile (edge case 3)
        row = await _media_row(db, "sha256 = :s", {"s": sha})
        assert row is not None
        return sch.WebsiteMedia(**row), False
    await _event(db, caller, "website_media", new_id, "website.media_uploaded",
                 {"name": name, "content_type": sniffed.content_type, "size_bytes": len(data)})
    row = await _media_row(db, "id = CAST(:i AS uuid)", {"i": new_id})
    assert row is not None
    return sch.WebsiteMedia(**row), True


# ── reading items ────────────────────────────────────────────────────────────

_ITEM_COLS = ("i.id::text AS id, i.kind, i.visible, i.position, i.title, i.subtitle, i.body, "
              "i.group_id::text AS group_id, i.url, i.lists, i.on_front_page, i.updated_at")
_KIND_ORDER = "array_position(CAST(:kinds AS text[]), i.kind)"


async def _items(db: AsyncSession, where: str, params: dict[str, Any]) -> list[sch.WebsiteItem]:
    rows = (await db.execute(text(
        f"SELECT {_ITEM_COLS} FROM website_item i WHERE i.deleted_at IS NULL AND {where} "
        f"ORDER BY {_KIND_ORDER}, i.position"), {**params, "kinds": list(domain.KINDS)})).mappings().all()
    if not rows:
        return []
    media = (await db.execute(text(
        f"SELECT im.item_id::text AS item_id, {', '.join('m.' + c.strip() for c in _MEDIA_COLS.split(','))} "
        "FROM website_item_media im JOIN website_media m ON m.id = im.media_id "
        "WHERE im.item_id = ANY(CAST(:ids AS uuid[])) ORDER BY im.item_id, im.position"),
        {"ids": [r["id"] for r in rows]})).mappings().all()
    by_item: dict[str, list[dict[str, Any]]] = {}
    for m in media:
        d = dict(m)
        by_item.setdefault(d.pop("item_id"), []).append(_url(d) or {})
    return [sch.WebsiteItem(**{**dict(r), "media": by_item.get(r["id"], []),
                               "updated_at": _iso(r["updated_at"])}) for r in rows]


async def _item(db: AsyncSession, item_id: str) -> sch.WebsiteItem:
    found = await _items(db, "i.id = CAST(:i AS uuid)", {"i": item_id})
    if not found:
        raise NotFoundError("That item was deleted. Reload the list.", code="not_found")
    return found[0]


# ── writing items (SITE-009, SITE-010) ───────────────────────────────────────

async def _lock(db: AsyncSession, kind: str) -> None:
    await db.execute(text("SELECT pg_advisory_xact_lock(:ns, hashtext(:k))"), {"ns": _LOCK_NS, "k": kind})


async def _lock_group(db: AsyncSession, group_id: str) -> None:
    """A team group's own lock: its delete and every write naming it take it, so a
    member is never saved into a group being deleted (plan review 2). Advisory, not
    FOR SHARE: a row lock needs the UPDATE policy, which a create-only role lacks
    (code review F-4)."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:ns, hashtext('group:' || :g))"),
                     {"ns": _LOCK_NS, "g": group_id})


async def _group_ok(db: AsyncSession, group_id: str | None) -> bool | None:
    """A live team group, checked under its lock."""
    if group_id is None:
        return None
    await _lock_group(db, group_id)
    return (await db.execute(text(
        "SELECT 1 FROM website_item WHERE id = CAST(:g AS uuid) AND kind = 'team_group' "
        "AND deleted_at IS NULL"), {"g": group_id})).first() is not None


async def _media_kinds(db: AsyncSession, ids: list[str]) -> tuple[tuple[str, str | None], ...]:
    if not ids:
        return ()
    rows = (await db.execute(text(
        "SELECT id::text, kind FROM website_media WHERE id = ANY(CAST(:ids AS uuid[]))"),
        {"ids": ids})).all()
    found: dict[str, str] = {str(r[0]): str(r[1]) for r in rows}
    return tuple((i, found.get(i)) for i in ids)


async def _checked(db: AsyncSession, kind: str, *, title: str | None, subtitle: str | None,
                   body: str | None, url: str | None, group_id: str | None,
                   lists: dict[str, list[str]], on_front_page: bool,
                   media_ids: list[str]) -> domain.ItemInput:
    section = domain.SECTIONS[kind]
    item = domain.for_kind(kind, domain.ItemInput(
        title=domain.clean(title), subtitle=domain.clean(subtitle), body=domain.clean(body),
        url=domain.clean(url), group_id=group_id,
        group_ok=await _group_ok(db, group_id) if section.group else None,
        lists=domain.clean_lists(lists), on_front_page=on_front_page,
        media=await _media_kinds(db, media_ids)))
    problems = domain.item_problems(kind, item)
    if problems:
        raise ValidationFailed(fields=problems)
    return item


async def _set_media(db: AsyncSession, item_id: str, media: tuple[tuple[str, str | None], ...]) -> None:
    await db.execute(text("DELETE FROM website_item_media WHERE item_id = CAST(:i AS uuid)"), {"i": item_id})
    if media:
        await db.execute(text(
            "INSERT INTO website_item_media (item_id, media_id, position) "
            "SELECT CAST(:i AS uuid), m.id, m.n - 1 FROM unnest(CAST(:ids AS uuid[])) WITH ORDINALITY AS m(id, n)"),
            {"i": item_id, "ids": [mid for mid, _ in media]})


async def create_item(db: AsyncSession, caller: Caller, body: sch.WebsiteItemCreate) -> sch.WebsiteItem:
    _staff(caller)
    await _lock(db, body.kind)
    item = await _checked(db, body.kind, title=body.title, subtitle=body.subtitle, body=body.body,
                          url=body.url, group_id=body.group_id, lists=body.lists.model_dump(),
                          on_front_page=body.on_front_page, media_ids=body.media_ids)
    new_id = str((await db.execute(text(
        "INSERT INTO website_item (kind, visible, position, title, subtitle, body, group_id, url, lists, "
        "on_front_page, created_by, updated_by) VALUES (:k, :v, "
        "(SELECT count(*) FROM website_item WHERE kind = :k AND deleted_at IS NULL), "
        ":t, :s, :b, CAST(:g AS uuid), :u, CAST(:l AS jsonb), :f, CAST(:me AS uuid), CAST(:me AS uuid)) "
        "RETURNING id::text"),
        {"k": body.kind, "v": body.visible, "t": item.title, "s": item.subtitle, "b": item.body,
         "g": item.group_id, "u": item.url, "l": json.dumps(item.lists), "f": item.on_front_page,
         "me": caller.user_id})).scalar_one())
    await _set_media(db, new_id, item.media)
    await _event(db, caller, "website_item", new_id, "website.item_created",
                 {"kind": body.kind, "title": item.title})
    return await _item(db, new_id)


async def patch_item(db: AsyncSession, caller: Caller, item_id: str,
                     body: sch.WebsiteItemPatch) -> sch.WebsiteItem:
    _staff(caller)
    row = (await db.execute(text(
        "SELECT kind, visible, title, subtitle, body, group_id::text AS group_id, url, lists, "
        "on_front_page FROM website_item WHERE id = CAST(:i AS uuid) AND deleted_at IS NULL FOR UPDATE"),
        {"i": item_id})).mappings().first()
    if row is None:
        raise NotFoundError("That item was deleted. Reload the list.", code="not_found")
    sent = body.model_fields_set
    current_media = [str(m) for m in (await db.execute(text(
        "SELECT media_id FROM website_item_media WHERE item_id = CAST(:i AS uuid) ORDER BY position"),
        {"i": item_id})).scalars()]

    def pick(name: str) -> Any:
        return getattr(body, name) if name in sent else row[name]

    lists = body.lists.model_dump() if "lists" in sent and body.lists is not None else row["lists"]
    media_ids = body.media_ids if "media_ids" in sent and body.media_ids is not None else current_media
    item = await _checked(db, row["kind"], title=pick("title"), subtitle=pick("subtitle"),
                          body=pick("body"), url=pick("url"), group_id=pick("group_id"), lists=lists,
                          on_front_page=bool(pick("on_front_page")), media_ids=media_ids)
    visible = row["visible"] if body.visible is None else body.visible
    await db.execute(text(
        "UPDATE website_item SET visible = :v, title = :t, subtitle = :s, body = :b, "
        "group_id = CAST(:g AS uuid), url = :u, lists = CAST(:l AS jsonb), on_front_page = :f, "
        "updated_by = CAST(:me AS uuid) WHERE id = CAST(:i AS uuid)"),
        {"v": visible, "t": item.title, "s": item.subtitle, "b": item.body, "g": item.group_id,
         "u": item.url, "l": json.dumps(item.lists), "f": item.on_front_page, "me": caller.user_id,
         "i": item_id})
    if media_ids != current_media:
        await _set_media(db, item_id, item.media)
    await _event(db, caller, "website_item", item_id, "website.item_updated",
                 {"kind": row["kind"], "title": item.title, "changed": sorted(sent),
                  "visible": visible})
    return await _item(db, item_id)


async def delete_item(db: AsyncSession, caller: Caller, item_id: str) -> None:
    _staff(caller)
    kind = (await db.execute(text(
        "SELECT kind FROM website_item WHERE id = CAST(:i AS uuid) AND deleted_at IS NULL"),
        {"i": item_id})).scalar_one_or_none()
    if kind is None:
        raise NotFoundError("That item was already deleted.", code="not_found")
    await _lock(db, kind)
    if kind == "team_group":
        await _lock_group(db, item_id)
    row = (await db.execute(text(
        "SELECT position, title FROM website_item WHERE id = CAST(:i AS uuid) AND deleted_at IS NULL "
        "FOR UPDATE"), {"i": item_id})).mappings().first()
    if row is None:
        raise NotFoundError("That item was already deleted.", code="not_found")
    if kind == "team_group" and (await db.execute(text(
            "SELECT 1 FROM website_item WHERE group_id = CAST(:i AS uuid) AND deleted_at IS NULL LIMIT 1"),
            {"i": item_id})).first():
        raise ConflictError("Move or delete the people in this group first.", code="group_has_members")
    await db.execute(text(
        "UPDATE website_item SET deleted_at = now(), updated_by = CAST(:me AS uuid) "
        "WHERE id = CAST(:i AS uuid)"), {"i": item_id, "me": caller.user_id})
    await db.execute(text(
        "UPDATE website_item SET position = position - 1 WHERE kind = :k AND deleted_at IS NULL "
        "AND position > :p"), {"k": kind, "p": row["position"]})
    await _event(db, caller, "website_item", item_id, "website.item_deleted",
                 {"kind": kind, "title": row["title"]})


async def reorder(db: AsyncSession, caller: Caller, body: sch.WebsiteItemOrder) -> list[sch.WebsiteItem]:
    _staff(caller)
    await _lock(db, body.kind)
    live = [str(i) for i in (await db.execute(text(
        "SELECT id FROM website_item WHERE kind = :k AND deleted_at IS NULL"), {"k": body.kind})).scalars()]
    if len(body.ids) != len(set(body.ids)) or set(body.ids) != set(live):
        raise ConflictError("Someone added or removed an item meanwhile. Reload and try again.",
                            code="order_out_of_date")
    if body.ids:
        await db.execute(text(
            "UPDATE website_item w SET position = o.n - 1, updated_by = CAST(:me AS uuid) "
            "FROM unnest(CAST(:ids AS uuid[])) WITH ORDINALITY AS o(id, n) WHERE w.id = o.id"),
            {"ids": body.ids, "me": caller.user_id})
        await _event(db, caller, "website_item", body.ids[0], "website.items_reordered",
                     {"kind": body.kind, "ids": body.ids})
    return await _items(db, "i.kind = :k", {"k": body.kind})


# ── settings (SITE-012) ──────────────────────────────────────────────────────

_SETTING_COLS = ("welcome_message, hero_headline, hero_subline, hero_image_id::text AS hero_image_id, "
                 "intro, contact, seo, share_image_id::text AS share_image_id, updated_at")


async def _settings(db: AsyncSession) -> sch.WebsiteSettings:
    row = (await db.execute(text(f"SELECT {_SETTING_COLS} FROM website_setting"))).mappings().first()
    if row is None:
        raise NotFoundError("The website's settings are missing.", code="not_found")
    hero = await _media_row(db, "id = CAST(:i AS uuid)", {"i": row["hero_image_id"]}) if row["hero_image_id"] else None
    share = await _media_row(db, "id = CAST(:i AS uuid)", {"i": row["share_image_id"]}) if row["share_image_id"] else None
    return sch.WebsiteSettings(
        welcome_message=row["welcome_message"], hero_headline=row["hero_headline"],
        hero_subline=row["hero_subline"], hero_image=sch.WebsiteMedia(**hero) if hero else None,
        intro=row["intro"],
        contact=sch.WebsiteContact(**row["contact"]),
        seo=sch.WebsiteSeo(**{**row["seo"], "share_image": sch.WebsiteMedia(**share) if share else None}),
        updated_at=_iso(row["updated_at"]))


async def _image_ok(db: AsyncSession, media_id: str | None) -> bool:
    if media_id is None:
        return True
    return (await db.execute(text(
        "SELECT 1 FROM website_media WHERE id = CAST(:i AS uuid) AND kind = 'image'"),
        {"i": media_id})).first() is not None


async def patch_settings(db: AsyncSession, caller: Caller, body: sch.WebsiteSettingsPatch) -> sch.WebsiteSettings:
    _staff(caller)
    sent = body.model_fields_set
    fields: dict[str, str] = {}
    if "hero_image_id" in sent and not await _image_ok(db, body.hero_image_id):
        fields["hero_image_id"] = "Choose a picture."
    if body.seo is not None and not await _image_ok(db, body.seo.share_image_id):
        fields["seo.share_image_id"] = "Choose a picture."
    for name in ("welcome_message", "hero_headline"):
        if name in sent and not domain.clean(getattr(body, name)):
            fields[name] = "Required."
    if fields:
        raise ValidationFailed(fields=fields)
    sets: list[str] = []
    params: dict[str, Any] = {"me": caller.user_id}
    for name in ("welcome_message", "hero_headline", "hero_subline", "intro"):
        if name in sent:
            sets.append(f"{name} = :{name}")
            params[name] = (getattr(body, name) or "").strip()
    if "hero_image_id" in sent:
        sets.append("hero_image_id = CAST(:hero AS uuid)")
        params["hero"] = body.hero_image_id
    if body.contact is not None:
        sets.append("contact = CAST(:contact AS jsonb)")
        params["contact"] = body.contact.model_dump_json()
    if body.seo is not None:
        seo = body.seo.model_dump()
        sets.append("share_image_id = CAST(:share AS uuid)")
        params["share"] = seo.pop("share_image_id")
        sets.append("seo = CAST(:seo AS jsonb)")
        params["seo"] = json.dumps(seo)
    if sets:
        # one statement: two admins saving at once lose nothing (edge case 18)
        setting_id = (await db.execute(text(
            f"UPDATE website_setting SET {', '.join(sets)}, updated_by = CAST(:me AS uuid) "
            "RETURNING id::text"), params)).scalar_one_or_none()
        if setting_id is None:
            raise NotFoundError("The website's settings are missing.", code="not_found")
        await _event(db, caller, "website_setting", setting_id, "website.settings_updated",
                     {"changed": sorted(sent)})
    return await _settings(db)


async def content(db: AsyncSession, caller: Caller) -> sch.WebsiteContent:
    _staff(caller)
    return sch.WebsiteContent(settings=await _settings(db), items=await _items(db, "true", {}))


# ── the reads without RLS (SITE-001, SITE-004) ───────────────────────────────

def _site_media(raw: dict[str, Any]) -> dict[str, Any]:
    """Every media object in a definer's answer gets its address."""
    out = dict(raw)
    for key in ("hero_image",):
        if key in out:
            out[key] = _url(out[key])
    if "seo" in out:
        out["seo"] = {**out["seo"], "share_image": _url(out["seo"].get("share_image"))}
    if "products" in out:
        out["products"] = [{**p, "image": _url(p.get("image"))} for p in out["products"]]
    if "items" in out:
        out["items"] = [{**i, "media": [_url(m) for m in i["media"]]} for i in out["items"]]
    return out


def _json(raw: Any) -> dict[str, Any]:
    return dict(raw) if isinstance(raw, dict) else dict(json.loads(raw))


async def public_site(db: AsyncSession) -> sch.PublicSite:
    raw: Any = (await db.execute(text("SELECT website_public_site()"))).scalar_one()
    data = _site_media(_json(raw))
    data["updated_at"] = _iso(data["updated_at"])
    return sch.PublicSite(**data)


async def member_site(db: AsyncSession) -> sch.MemberSite:
    try:
        async with db.begin_nested():
            raw: Any = (await db.execute(text("SELECT website_member_site()"))).scalar_one()
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "42501":
            raise ForbiddenError("The portal is switched off.", code="portal_off") from exc
        raise
    return sch.MemberSite(**_site_media(_json(raw)))


async def media_link(db: AsyncSession, media_id: str, storage: Storage) -> str | None:
    """The signed link behind a media address, or None for an unknown id."""
    row = (await db.execute(text("SELECT * FROM website_media_target(CAST(:i AS uuid))"),
                            {"i": media_id})).first()
    if row is None:
        return None
    key, content_type, name = row
    disposition = "inline" if content_type.startswith("image/") else "attachment"
    url, _ = storage.presign_get(key, filename=_download_name(name, content_type),
                                 disposition=disposition, ttl=MEDIA_TTL)
    return url


async def product_titles(db: AsyncSession, ids: list[str]) -> list[str]:
    """FS-096 requests: the titles of visible website products among `ids`; the
    rest drop out (GAP-624)."""
    if not ids:
        return []
    return [str(t) for t in (await db.execute(text(
        "SELECT website_product_titles(CAST(:ids AS uuid[]))"), {"ids": ids})).scalars()]
