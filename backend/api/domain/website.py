"""The website's content (FS-097): what each section takes, and the size of an
uploaded picture. No database.

The section rules mirror the frontend's `features/website/lib/site-sections.ts`
and its mock backend, which build the admin form and check it from the same
table. Change both together.
"""

from __future__ import annotations

import io
import re
import warnings
from dataclasses import dataclass, replace
from typing import Final, Literal

from PIL import Image, UnidentifiedImageError

KINDS: Final[tuple[str, ...]] = ("vision", "mission", "core_value", "milestone", "brand_story",
                                 "certification", "team_group", "team_member", "service",
                                 "product", "gallery", "download", "csr", "social")

DOWNLOAD_CATEGORIES: Final = ("company_profile", "brochure", "pamphlet", "marketing_material",
                              "crop_detail", "product_brochure", "company_activity",
                              "csr_activity", "certification", "other")
SOCIAL_PLATFORMS: Final = ("facebook", "instagram", "youtube", "linkedin", "whatsapp",
                           "website", "other")
LIST_KEYS: Final = ("sizes", "features", "benefits", "advantages")
LIST_MAX_ENTRIES: Final = 40
LIST_ENTRY_MAX: Final = {"sizes": 80, "features": 200, "benefits": 200, "advantages": 200}

IMAGE_MAX_BYTES: Final = 8 * 1024 * 1024
FILE_MAX_BYTES: Final = 20 * 1024 * 1024
IMAGE_TYPES: Final = ("image/jpeg", "image/png", "image/webp")
FILE_TYPES: Final = ("application/pdf", *IMAGE_TYPES)
# the website's image optimiser decodes every picture in full on the same VM
MAX_PIXELS: Final = 40_000_000


@dataclass(frozen=True)
class Text:
    required: bool
    max_length: int


@dataclass(frozen=True)
class Pictures:
    purpose: Literal["image", "file"]
    min: int
    max: int


@dataclass(frozen=True)
class Section:
    title: Text
    subtitle: Text | tuple[str, ...] | None = None    # a tuple: a choice from the list
    body: Text | None = None
    url: Text | None = None
    group: bool = False
    lists: bool = False
    front_page: bool = False
    media: Pictures | None = None


_STATEMENT: Final = Text(True, 1200)
_DETAIL: Final = Text(False, 4000)

SECTIONS: Final[dict[str, Section]] = {
    "vision": Section(Text(True, 80), body=_STATEMENT, media=Pictures("image", 0, 1)),
    "mission": Section(Text(True, 80), body=_STATEMENT, media=Pictures("image", 0, 1)),
    "core_value": Section(Text(True, 60), body=_STATEMENT, media=Pictures("image", 0, 1)),
    "milestone": Section(Text(True, 120), subtitle=Text(True, 12), body=_DETAIL,
                         media=Pictures("image", 0, 6)),
    "brand_story": Section(Text(True, 120), body=Text(True, 4000), media=Pictures("image", 0, 6)),
    "certification": Section(Text(True, 120), body=_DETAIL, media=Pictures("image", 1, 1)),
    "team_group": Section(Text(True, 60), body=Text(False, 600)),
    "team_member": Section(Text(True, 80), subtitle=Text(False, 80), body=_DETAIL, group=True,
                           media=Pictures("image", 0, 4)),
    "product": Section(Text(True, 120), subtitle=Text(False, 60), body=Text(False, 2000),
                       lists=True, front_page=True, media=Pictures("image", 0, 8)),
    "service": Section(Text(True, 120), body=_DETAIL, media=Pictures("image", 0, 6)),
    "gallery": Section(Text(True, 120), subtitle=Text(False, 80), body=_DETAIL,
                       media=Pictures("image", 1, 24)),
    "csr": Section(Text(True, 120), body=_DETAIL, media=Pictures("image", 0, 12)),
    "download": Section(Text(True, 120), subtitle=DOWNLOAD_CATEGORIES, body=Text(False, 400),
                        media=Pictures("file", 1, 1)),
    "social": Section(Text(True, 60), subtitle=SOCIAL_PLATFORMS, url=Text(True, 500),
                      media=Pictures("image", 0, 1)),
}

LINK: Final = re.compile(r"^https?://\S+$")


def clean(value: str | None) -> str | None:
    """Trimmed; blank is None (rule 8)."""
    text = (value or "").strip()
    return text or None


def clean_lists(lists: dict[str, list[str]] | None) -> dict[str, list[str]]:
    """Every key present, entries trimmed. A blank entry stays, to be refused."""
    given = lists or {}
    return {k: [e.strip() for e in given.get(k, [])] for k in LIST_KEYS}


@dataclass(frozen=True)
class ItemInput:
    """An item's fields after `clean`. `group_ok`: whether `group_id` names a live
    team group (None: no group sent). `media`: (id, kind) in order, kind None for
    an id that does not exist."""
    title: str | None
    subtitle: str | None
    body: str | None
    url: str | None
    group_id: str | None
    group_ok: bool | None
    lists: dict[str, list[str]]
    on_front_page: bool
    media: tuple[tuple[str, str | None], ...]


def for_kind(kind: str, item: ItemInput) -> ItemInput:
    """Fields the kind does not use, cleared (rule 6), as the mock does."""
    section = SECTIONS[kind]
    return replace(
        item,
        subtitle=item.subtitle if section.subtitle is not None else None,
        body=item.body if section.body is not None else None,
        url=item.url if section.url is not None else None,
        group_id=item.group_id if section.group else None,
        group_ok=item.group_ok if section.group else None,
        lists=item.lists if section.lists else {k: [] for k in LIST_KEYS},
        on_front_page=item.on_front_page and section.front_page,
    )


def _text(fields: dict[str, str], key: str, rule: Text | None, value: str | None) -> None:
    if rule is None:
        return
    if rule.required and value is None:
        fields[key] = "Required."
    elif value is not None and len(value) > rule.max_length:
        fields[key] = f"At most {rule.max_length} characters."


def item_problems(kind: str, item: ItemInput) -> dict[str, str]:
    """The section's rules (rules 1 to 7) for an item already through `for_kind`.
    Empty: the item is acceptable."""
    section = SECTIONS[kind]
    fields: dict[str, str] = {}
    _text(fields, "title", section.title, item.title)
    if isinstance(section.subtitle, tuple):
        if item.subtitle not in section.subtitle:
            fields["subtitle"] = "Choose one from the list."
    else:
        _text(fields, "subtitle", section.subtitle, item.subtitle)
    _text(fields, "body", section.body, item.body)
    _text(fields, "url", section.url, item.url)
    if section.url is not None and item.url is not None and not LINK.match(item.url):
        fields["url"] = "A link starting with https://"
    if section.group and not item.group_ok:
        fields["group_id"] = "Choose a team group."
    if section.lists:
        problem = _list_problem(item.lists)
        if problem:
            fields["lists"] = problem
    media = _media_problem(section.media, item.media)
    if media:
        fields["media_ids"] = media
    return fields


def _list_problem(lists: dict[str, list[str]]) -> str | None:
    for key in LIST_KEYS:
        entries = lists.get(key, [])
        if len(entries) > LIST_MAX_ENTRIES:
            return f"At most {LIST_MAX_ENTRIES} in {key}."
        if any(not e for e in entries):
            return f"A blank entry in {key}."
        if any(len(e) > LIST_ENTRY_MAX[key] for e in entries):
            return f"Each entry in {key} at most {LIST_ENTRY_MAX[key]} characters."
    return None


def _media_problem(rule: Pictures | None, media: tuple[tuple[str, str | None], ...]) -> str | None:
    if any(kind is None for _, kind in media):
        return "A picture was not found. Upload it again."
    if len({mid for mid, _ in media}) != len(media):
        return "Each picture once."
    if rule is None:
        return "This section takes no pictures." if media else None
    if len(media) < rule.min:
        return f"Add at least {rule.min}."
    if len(media) > rule.max:
        return f"At most {rule.max}."
    if rule.purpose == "image" and any(kind != "image" for _, kind in media):
        return "Pictures only."
    return None


# ── the size of a picture ────────────────────────────────────────────────────

# MPO: a JPEG carrying more pictures (Samsung portrait and motion shots, Android
# Ultra HDR); Pillow names the format MPO, the bytes are a JPEG (code review F-1)
_FORMATS: Final = {"JPEG": "image/jpeg", "MPO": "image/jpeg", "PNG": "image/png",
                   "WEBP": "image/webp"}
_ORIENTATION: Final = 0x0112


@dataclass(frozen=True)
class Picture:
    content_type: str
    width: int
    height: int


def picture(data: bytes) -> Picture | None:
    """A JPEG, PNG or WebP as it is shown: its width and height read from the
    header without decoding, turned for an EXIF orientation of 5 to 8. None: not
    one of those, a header Pillow cannot read, or over MAX_PIXELS."""
    try:
        with warnings.catch_warnings():
            # Pillow warns before its own bomb limit; ours is lower and checked below
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as im:
                kind = _FORMATS.get(im.format or "")
                width, height = im.size
                turned = kind == "image/jpeg" and im.getexif().get(_ORIENTATION) in (5, 6, 7, 8)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError):
        return None
    if kind is None or width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        return None
    return Picture(kind, height, width) if turned else Picture(kind, width, height)
