"""FS-100: a picture for each marketing material item (BE-047)."""

# ruff: noqa: E501  (test data kept on one line)

from __future__ import annotations

import datetime as dt
import io
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.errors import NotFoundError
from api.services import marketing as service
from api.storage import UnconfiguredStorage
from tests.api import test_marketing as mk
from tests.api import test_order_endpoints as endpoints
from tests.api import test_order_partners as partners
from tests.api.conftest import V1, _key

shop = mk.shop
made = mk.made
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]

pytestmark = pytest.mark.db


class _Store:
    name = "fake"

    def __init__(self, fail: bool = False) -> None:
        self.files: dict[str, tuple[bytes, str]] = {}
        self.puts = 0
        self.fail = fail

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.puts += 1
        if self.fail:
            raise ConnectionError("down")
        self.files[key] = (data, content_type)

    def presign_get(self, key: str, *, filename: str, disposition: str = "inline",
                    ttl: dt.timedelta = dt.timedelta(minutes=10)) -> tuple[str, dt.datetime]:
        return (f"https://files.test/{key}?n={filename}&ttl={int(ttl.total_seconds())}",
                dt.datetime.now(tz=dt.UTC) + ttl)


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> _Store:
    s = _Store()
    monkeypatch.setattr("api.routers.marketing.get_storage", lambda *a, **k: s)
    monkeypatch.setattr("api.services.marketing.get_storage", lambda *a, **k: s)
    return s


def _png(w: int = 1200, h: int = 800, colour: tuple[int, int, int] = (200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), colour).save(out, format="PNG")
    return out.getvalue()


def _jpeg(w: int = 2000, h: int = 1500) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), (10, 200, 10)).save(out, format="JPEG")
    return out.getvalue()


async def _put(client: httpx.AsyncClient, h: dict[str, str], mid: str, data: bytes,
               key: dict[str, str] | None = None, name: str = "cap.png") -> httpx.Response:
    return await client.put(f"{V1}/marketing-materials/{mid}/image", headers={**h, **(key or _key())},
                            files={"file": (name, data, "application/octet-stream")})


async def _row(sessions: Sessions, mid: str) -> Any:
    c = sessions()
    try:
        return (await c.execute(text("SELECT image_key, image_sha256, image_updated_at, updated_by::text AS by "
                                     "FROM marketing_material WHERE id = CAST(:i AS uuid)"), {"i": mid})).one()
    finally:
        await c.close()


async def test_marketing_uploads_replaces_and_removes_a_picture(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store, sessions: Sessions) -> None:
    item = await mk._item(client, shop, made)
    assert (item["image_url"], item["image_thumb_url"], item["image_expires_at"]) == (None, None, None)
    h = await endpoints._as(client, shop, "admin_sales")
    r = await _put(client, h, item["id"], _png())
    assert r.status_code == 200, r.text
    got = r.json()["data"]
    assert got["image_url"].startswith("https://files.test/marketing/") and got["image_url"].endswith(f"n={item['code']}.png&ttl=3600")
    assert f"n={item['code']}-400.webp" in got["image_thumb_url"], "EC-9: the code names the download"
    expires = dt.datetime.fromisoformat(got["image_expires_at"])
    assert dt.timedelta(minutes=59) < expires - dt.datetime.now(tz=dt.UTC) <= dt.timedelta(hours=1)
    thumb_key = next(k for k in store.files if k.endswith("-400.webp"))
    thumb = Image.open(io.BytesIO(store.files[thumb_key][0]))
    assert thumb.format == "WEBP" and thumb.size == (400, 267) and store.files[thumb_key][1] == "image/webp"
    row = await _row(sessions, item["id"])
    assert row.by == shop.ids["admin_sales"], "plan review 6: updated_by names the uploader"

    fo = await endpoints._as(client, shop, "field_officer")
    listed = {i["id"]: i for i in (await client.get(f"{V1}/marketing-materials", headers=fo)).json()["data"]}
    assert listed[item["id"]]["image_thumb_url"] is not None, "whoever reads the catalogue gets the links"

    same = await _put(client, h, item["id"], _png())
    assert same.status_code == 200 and store.puts == 2, "the same file again stores nothing"
    assert (await _row(sessions, item["id"])).image_updated_at == row.image_updated_at

    other = await _put(client, h, item["id"], _jpeg(), name="cap.jpg")
    assert other.status_code == 200 and other.json()["data"]["image_url"].split("?")[0].endswith(".jpg")
    assert store.puts == 4

    gone = await client.delete(f"{V1}/marketing-materials/{item['id']}/image", headers={**h, **_key()})
    assert gone.status_code == 204 and gone.content == b""
    after = (await client.get(f"{V1}/marketing-materials", headers=h)).json()["data"]
    assert next(i for i in after if i["id"] == item["id"])["image_url"] is None
    again = await client.delete(f"{V1}/marketing-materials/{item['id']}/image", headers={**h, **_key()})
    assert again.status_code == 204, "204 with no picture too"


@pytest.mark.parametrize(("data", "why"), [
    (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 200, "HEIC"),
    (b"just some text, renamed to .png", "text"),
    (_jpeg()[:3000], "cut-off JPEG, EC-4"),
    (b"", "empty"),
])
async def test_a_file_that_is_not_a_readable_picture_is_refused_and_nothing_is_stored(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store, data: bytes, why: str) -> None:
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    r = await _put(client, h, item["id"], data)
    assert r.status_code == 422 and r.json()["error"]["code"] == "attachment_type", (why, r.text)
    assert store.puts == 0, why


async def test_a_broken_files_refusal_replays_as_stored(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store) -> None:
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    k = _key()
    first = await _put(client, h, item["id"], b"not a picture", key=k)
    second = await _put(client, h, item["id"], b"not a picture", key=k)
    assert first.status_code == second.status_code == 422 and second.json() == first.json()


async def test_over_ten_mb_is_refused_with_the_upload_code(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store) -> None:
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    r = await _put(client, h, item["id"], b"\x89PNG" + b"\x00" * (10 * 1024 * 1024))
    assert r.status_code == 413 and r.json()["error"]["code"] == "attachment_too_large", r.text
    assert store.puts == 0


async def test_without_edit_403_and_an_unknown_item_404_with_nothing_stored(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store) -> None:
    item = await mk._item(client, shop, made)
    fo = await endpoints._as(client, shop, "field_officer")
    assert (await _put(client, fo, item["id"], _png())).status_code == 403
    h = await endpoints._as(client, shop, "admin_sales")
    nobody = str(uuid.uuid4())
    assert (await _put(client, h, nobody, _png())).status_code == 404
    assert (await client.delete(f"{V1}/marketing-materials/{nobody}/image", headers={**h, **_key()})).status_code == 404
    assert store.puts == 0


async def test_a_partner_user_is_refused_before_any_work(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store, sessions: Sessions) -> None:
    """Plan review 2: the UPDATE policy would refuse them anyway, after the decode
    and both puts. The partner reads the picture like anyone else."""
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    assert (await _put(client, h, item["id"], _png())).status_code == 200
    puts = store.puts
    s, dealer = await partners._as_dealer(sessions, shop)
    try:
        with pytest.raises(NotFoundError):
            await service.set_image(s, dealer, item["id"], _png(colour=(1, 2, 3)), store)  # type: ignore[arg-type]
        with pytest.raises(NotFoundError):
            await service.clear_image(s, dealer, item["id"])
        assert store.puts == puts
        seen = next(m for m in await service.list_materials(s, None) if m.id == item["id"])
        assert seen.image_thumb_url is not None
        done = (await s.execute(text("UPDATE marketing_material SET image_key = NULL, image_thumb_key = NULL, "
                                     "image_content_type = NULL, image_sha256 = NULL, image_updated_at = NULL "
                                     "WHERE id = CAST(:i AS uuid) RETURNING id"), {"i": item["id"]})).all()
        assert done == [], "the UPDATE policy is the backstop: 0 rows"
    finally:
        await s.rollback()
        await s.close()


async def test_storage_down_is_503_with_the_row_unchanged_and_the_key_free_to_retry(
        client: httpx.AsyncClient, shop: Shop, made: list[str], sessions: Sessions,
        monkeypatch: pytest.MonkeyPatch) -> None:
    down = _Store(fail=True)
    monkeypatch.setattr("api.routers.marketing.get_storage", lambda *a, **k: down)
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    k = _key()
    r = await _put(client, h, item["id"], _png(), key=k)
    assert r.status_code == 503 and r.json()["error"]["code"] == "storage_unavailable", r.text
    assert (await _row(sessions, item["id"])).image_key is None
    tried = down.puts
    again = await _put(client, h, item["id"], _png(), key=k)
    assert again.status_code == 503 and down.puts > tried, "a 5xx is not stored: the retry runs"


async def test_the_same_key_with_another_file_is_409(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store, sessions: Sessions) -> None:
    """EC-2: the digest is the file's hash, so a second pick under one key is not a silent replay."""
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    k = _key()
    first = _png()
    assert (await _put(client, h, item["id"], first, key=k)).status_code == 200
    r = await _put(client, h, item["id"], _png(colour=(0, 0, 255)), key=k)
    assert r.status_code == 409, r.text
    import hashlib
    assert (await _row(sessions, item["id"])).image_sha256 == hashlib.sha256(first).hexdigest()


async def test_a_replay_answers_the_item_as_it_is_now(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store) -> None:
    """EC-3 and rule 8: a replayed upload after a delete shows no picture; a replayed
    PATCH after an upload shows the picture; a replayed create answers the item."""
    created_key = _key()
    h = await endpoints._as(client, shop, "admin_sales")
    body = {"code": f"T-{uuid.uuid4().hex[:8]}", "name": "Replay cap", "price": "10"}
    created = await client.post(f"{V1}/marketing-materials", headers={**h, **created_key}, json=body)
    assert created.status_code == 201
    mid = created.json()["data"]["id"]
    made.append(mid)
    k = _key()
    assert (await _put(client, h, mid, _png(), key=k)).status_code == 200
    assert (await client.delete(f"{V1}/marketing-materials/{mid}/image", headers={**h, **_key()})).status_code == 204
    replay = await _put(client, h, mid, _png(), key=k)
    assert replay.status_code == 200 and replay.json()["data"]["image_url"] is None

    pk = _key()
    patched = await client.patch(f"{V1}/marketing-materials/{mid}", headers={**h, **pk}, json={"name": "Replay cap 2"})
    assert patched.status_code == 200 and patched.json()["data"]["image_url"] is None
    assert (await _put(client, h, mid, _jpeg(), name="c.jpg")).status_code == 200
    again = await client.patch(f"{V1}/marketing-materials/{mid}", headers={**h, **pk}, json={"name": "Replay cap 2"})
    assert again.status_code == 200 and again.json()["data"]["image_url"] is not None

    replayed = await client.post(f"{V1}/marketing-materials", headers={**h, **created_key}, json=body)
    assert replayed.status_code == 201 and replayed.json()["data"]["image_thumb_url"] is not None


async def test_the_catalogue_still_answers_when_the_store_cannot_sign(
        client: httpx.AsyncClient, shop: Shop, made: list[str], store: _Store,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """EC-1: a picture in the row and no store (a restored copy, missing R2 settings)."""
    item = await mk._item(client, shop, made)
    h = await endpoints._as(client, shop, "admin_sales")
    assert (await _put(client, h, item["id"], _png())).status_code == 200
    monkeypatch.setattr("api.services.marketing.get_storage", lambda *a, **k: UnconfiguredStorage())
    r = await client.get(f"{V1}/marketing-materials", headers=h)
    assert r.status_code == 200
    row = next(i for i in r.json()["data"] if i["id"] == item["id"])
    assert (row["image_url"], row["image_thumb_url"], row["image_expires_at"], row["image_updated_at"]) == (None, None, None, None)
    p = await client.patch(f"{V1}/marketing-materials/{item['id']}", headers={**h, **_key()}, json={"name": "Renamed"})
    assert p.status_code == 200, p.text

    class _Broken(_Store):
        def presign_get(self, *a: Any, **k: Any) -> tuple[str, dt.datetime]:
            raise ValueError("botocore says no")
    monkeypatch.setattr("api.services.marketing.get_storage", lambda *a, **k: _Broken())
    assert (await client.get(f"{V1}/marketing-materials", headers=h)).status_code == 200
