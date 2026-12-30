# ruff: noqa: E501  (assertions)

"""FS-097: the website's section rules and the picture reader."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from api.domain import website as w


def _item(kind: str = "vision", **over: object) -> w.ItemInput:
    base: dict[str, object] = {"title": "Our vision", "subtitle": None, "body": "Water every root.",
                               "url": None, "group_id": None, "group_ok": None,
                               "lists": w.clean_lists(None), "on_front_page": False, "media": ()}
    base.update(over)
    return w.for_kind(kind, w.ItemInput(**base))  # type: ignore[arg-type]


def _problems(kind: str, **over: object) -> dict[str, str]:
    return w.item_problems(kind, _item(kind, **over))


def _media(*kinds: str | None) -> tuple[tuple[str, str | None], ...]:
    return tuple((f"m{i}", k) for i, k in enumerate(kinds))


# ── the sections ─────────────────────────────────────────────────────────────

def test_every_kind_has_a_section() -> None:
    assert set(w.SECTIONS) == set(w.KINDS)


def test_a_plain_vision_passes_and_its_title_is_required() -> None:
    assert _problems("vision") == {}
    assert _problems("vision", title=None) == {"title": "Required."}
    assert _problems("vision", title="x" * 81) == {"title": "At most 80 characters."}
    assert _problems("vision", title="x" * 80) == {}


def test_a_statement_is_required_where_the_sheet_asks() -> None:
    assert _problems("core_value", title="Integrity", body=None) == {"body": "Required."}
    assert _problems("service", title="Design", body=None) == {}


def test_fields_a_kind_does_not_use_are_cleared_not_refused() -> None:
    item = _item("vision", subtitle="2004", url="https://x.in", group_id="g", group_ok=True,
                 lists=w.clean_lists({"sizes": ["12 mm"]}), on_front_page=True)
    assert (item.subtitle, item.url, item.group_id, item.group_ok, item.on_front_page) == (None, None, None, None, False)
    assert item.lists == {"sizes": [], "features": [], "benefits": [], "advantages": []}
    assert w.item_problems("vision", item) == {}
    assert _item("social", title="x", subtitle="youtube", url="https://y.in", body="b").body is None


def test_a_team_group_takes_no_pictures() -> None:
    assert _problems("team_group", title="Board", media=_media("image")) == {
        "media_ids": "This section takes no pictures."}


@pytest.mark.parametrize("category", w.DOWNLOAD_CATEGORIES)
def test_a_download_takes_a_category_and_one_file_of_either_kind(category: str) -> None:
    assert _problems("download", title="Brochure", body=None, subtitle=category, media=_media("file")) == {}
    assert _problems("download", title="Brochure", body=None, subtitle=category, media=_media("image")) == {}


def test_a_download_refuses_a_free_category_and_a_missing_file() -> None:
    assert _problems("download", title="Brochure", body=None, subtitle="flyers") == {
        "subtitle": "Choose one from the list.", "media_ids": "Add at least 1."}


def test_a_social_link_needs_a_platform_and_an_http_link() -> None:
    base = {"title": "Polysil on YouTube", "body": None, "subtitle": "youtube"}
    assert _problems("social", **base, url="https://youtube.com/@polysil") == {}
    assert _problems("social", **base, url="javascript:alert(1)") == {"url": "A link starting with https://"}
    assert _problems("social", **base, url=None) == {"url": "Required."}
    assert _problems("social", **{**base, "subtitle": "tiktok"}, url="https://x.in") == {
        "subtitle": "Choose one from the list."}


def test_a_team_member_needs_a_live_group() -> None:
    member = {"title": "R. Patel", "body": None, "group_id": "g"}
    assert _problems("team_member", **member, group_ok=True) == {}
    assert _problems("team_member", **member, group_ok=False) == {"group_id": "Choose a team group."}
    assert _problems("team_member", title="R. Patel", body=None) == {"group_id": "Choose a team group."}


def test_product_lists_as_the_mock() -> None:
    product = {"title": "Inline lateral", "body": None}
    ok = w.clean_lists({"sizes": [" 12 mm", "16 mm "], "features": ["x" * 200]})
    assert ok["sizes"] == ["12 mm", "16 mm"]
    assert _problems("product", **product, lists=ok, on_front_page=True) == {}
    assert _problems("product", **product, lists=w.clean_lists({"sizes": ["x" * 81]})) == {
        "lists": "Each entry in sizes at most 80 characters."}
    assert _problems("product", **product, lists=w.clean_lists({"benefits": [" "]})) == {
        "lists": "A blank entry in benefits."}
    assert _problems("product", **product, lists=w.clean_lists({"features": ["f"] * 41})) == {
        "lists": "At most 40 in features."}
    assert _problems("product", **product, lists=w.clean_lists({"features": ["f"] * 40})) == {}


def test_picture_counts_kinds_and_repeats() -> None:
    gallery = {"title": "Kisan Mela", "body": None}
    assert _problems("gallery", **gallery) == {"media_ids": "Add at least 1."}
    assert _problems("gallery", **gallery, media=_media(*["image"] * 25)) == {"media_ids": "At most 24."}
    assert _problems("gallery", **gallery, media=_media("image", "file")) == {"media_ids": "Pictures only."}
    assert _problems("gallery", **gallery, media=_media("image", None)) == {
        "media_ids": "A picture was not found. Upload it again."}
    assert _problems("gallery", **gallery, media=(("a", "image"), ("a", "image"))) == {
        "media_ids": "Each picture once."}
    assert _problems("certification", title="ISO 9001", body=None, media=_media("image")) == {}


def test_clean_trims_and_blanks_are_none() -> None:
    assert w.clean("  Our vision ") == "Our vision"
    assert w.clean("   ") is None
    assert w.clean(None) is None


# ── pictures ─────────────────────────────────────────────────────────────────

def _file(fmt: str, size: tuple[int, int], orientation: int | None = None) -> bytes:
    buf = io.BytesIO()
    im = Image.new("RGB", size, (30, 120, 60))
    if orientation is None:
        im.save(buf, fmt)
    else:
        exif = Image.Exif()
        exif[0x0112] = orientation
        im.save(buf, fmt, exif=exif.tobytes())
    return buf.getvalue()


@pytest.mark.parametrize(("fmt", "ctype"), [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")])
@pytest.mark.parametrize("size", [(1, 1), (120, 160), (160, 120)])
def test_each_format_is_read(fmt: str, ctype: str, size: tuple[int, int]) -> None:
    assert w.picture(_file(fmt, size)) == w.Picture(ctype, *size)


@pytest.mark.parametrize(("orientation", "turned"), [(1, False), (3, False), (5, True), (6, True), (7, True), (8, True)])
def test_a_phone_photo_is_measured_as_it_is_shown(orientation: int, turned: bool) -> None:
    got = w.picture(_file("JPEG", (400, 300), orientation))
    assert got is not None
    assert (got.width, got.height) == ((300, 400) if turned else (400, 300))


def test_a_picture_over_forty_megapixels_is_refused_without_decoding() -> None:
    # an 8000 x 6000 PNG header: 48 megapixels; Pillow reads only the header
    big = _file("PNG", (8000, 6000))
    assert w.picture(big) is None
    assert w.picture(_file("PNG", (6000, 6000))) == w.Picture("image/png", 6000, 6000)


@pytest.mark.parametrize("data", [
    b"", b"%PDF-1.7\n%...", b"GIF89a\x01\x00\x01\x00\x00\x00\x00", b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff\xe0\x00\x10JFIF", b"RIFF\x00\x00\x00\x00WEBPVP8 ",
    b"<svg xmlns='http://www.w3.org/2000/svg'/>",
])
def test_what_is_not_a_readable_picture_is_refused(data: bytes) -> None:
    assert w.picture(data) is None


def test_a_gif_is_refused_though_pillow_reads_it() -> None:
    assert w.picture(_file("GIF", (10, 10))) is None


def test_a_multi_picture_jpeg_from_an_android_phone_is_a_jpeg() -> None:
    """Code review F-1: Pillow names it MPO; the bytes are a JPEG."""
    buf = io.BytesIO()
    first, second = Image.new("RGB", (400, 300), (10, 20, 30)), Image.new("RGB", (200, 150))
    exif = Image.Exif()
    exif[0x0112] = 6
    first.save(buf, "MPO", save_all=True, append_images=[second], exif=exif.tobytes())
    data = buf.getvalue()
    with Image.open(io.BytesIO(data)) as im:
        assert im.format == "MPO"
    assert w.picture(data) == w.Picture("image/jpeg", 300, 400)
