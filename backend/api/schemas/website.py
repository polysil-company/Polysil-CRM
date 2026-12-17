"""The website's content (FS-097, BE-049): request and response shapes. They
follow the frontend's `features/website/api/website.schemas.ts`."""

# ruff: noqa: E501  (SQL and field descriptions)

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator

from api.domain import website as domain
from api.schemas.leads import UUID_RE

Kind = Literal["vision", "mission", "core_value", "milestone", "brand_story", "certification",
               "team_group", "team_member", "service", "product", "gallery", "download", "csr",
               "social"]
def _lower(v: Any) -> Any:
    """Ids are compared as text: an upper-case spelling of a real id matched
    nothing (code review F-9)."""
    return v.lower() if isinstance(v, str) else v


_Id = Annotated[str, BeforeValidator(_lower), Field(pattern=UUID_RE)]
_OptId = _Id | None


def _blanks_to_none(data: Any, keep: tuple[str, ...]) -> Any:
    """Trimmed; a blank optional field is null, as the mock (code review F-5).
    `keep` are required text fields: trimmed, left for their own length check."""
    if not isinstance(data, dict):
        return data
    out = dict(data)
    for k, v in out.items():
        if isinstance(v, str):
            v = v.strip()
            out[k] = v if (v or k in keep) else None
    return out
_HTTP = r"^https?://\S+$"
_EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
_ORIGIN = r"^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$"


class WebsiteMedia(BaseModel):
    id: str
    url: str = Field(description="Its fixed address: a redirect to the file, cacheable, no sign-in. "
                                 "Never changes.")
    kind: Literal["image", "file"] = Field(description="`image` when the content is a picture, else `file` (a PDF).")
    content_type: str
    name: str = Field(description="The file name as uploaded, cleaned. Shown on downloads.")
    size_bytes: int
    width: int | None = Field(description="Pixels as shown (a phone photo's rotation applied); null for a PDF.")
    height: int | None
    alt: str | None = Field(default=None, description="Not editable yet: fall back to the item's title.")


class WebsiteLists(BaseModel):
    sizes: list[str] = Field(default_factory=list, description="Up to 40, each up to 80 characters.")
    features: list[str] = Field(default_factory=list, description="Up to 40, each up to 200 characters.")
    benefits: list[str] = Field(default_factory=list, description="Up to 40, each up to 200 characters.")
    advantages: list[str] = Field(default_factory=list, description="Up to 40, each up to 200 characters.")


class WebsiteItem(BaseModel):
    id: str
    kind: Kind
    visible: bool = Field(description="Hidden items stay in the admin tab and never reach the website.")
    position: int = Field(description="Order within the kind, from 0, no gaps.")
    title: str
    subtitle: str | None = Field(description="A role, year, product family, download category code or "
                                             "social platform code, by kind.")
    body: str | None
    group_id: str | None = Field(description="A team member's team group.")
    url: str | None = Field(description="A social channel's link.")
    media: list[WebsiteMedia] = Field(description="In order. The first is the profile photo or the front "
                                                  "page's picture.")
    lists: WebsiteLists = Field(description="A product's lists; empty for other kinds.")
    on_front_page: bool = Field(description="A product shown on the public front page too.")
    updated_at: str


class _ItemFields(BaseModel):
    title: Annotated[str | None, Field(default=None, max_length=200)]
    subtitle: Annotated[str | None, Field(default=None, max_length=120)]
    body: Annotated[str | None, Field(default=None, max_length=4000)]
    group_id: Annotated[_OptId, Field(default=None,
                                          description="Required for a team member: a live team group.")]
    url: Annotated[str | None, Field(default=None, max_length=500)]
    media_ids: Annotated[list[_Id], Field(default_factory=list, max_length=24,
                                         description="Uploaded media, in order (POST /website/media first).")]
    lists: WebsiteLists = Field(default_factory=WebsiteLists)
    visible: bool = True
    on_front_page: bool = False


class WebsiteItemCreate(_ItemFields):
    """Fields the kind does not use are cleared, not refused."""
    kind: Kind


class WebsiteItemPatch(BaseModel):
    """Any of the item's fields but `kind`. The item is checked as it stands after the change."""
    title: Annotated[str | None, Field(default=None, max_length=200)]
    subtitle: Annotated[str | None, Field(default=None, max_length=120)]
    body: Annotated[str | None, Field(default=None, max_length=4000)]
    group_id: Annotated[_OptId, Field(default=None)]
    url: Annotated[str | None, Field(default=None, max_length=500)]
    media_ids: Annotated[list[_Id] | None, Field(default=None, max_length=24)]
    lists: WebsiteLists | None = None
    visible: bool | None = None
    on_front_page: bool | None = None


class WebsiteItemOrder(BaseModel):
    kind: Kind
    ids: Annotated[list[_Id], Field(max_length=500, description="Every live item of the kind, hidden ones "
                                                                "included, each once, in the new order.")]


class WebsiteContact(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _blanks(cls, data: Any) -> Any:
        return _blanks_to_none(data, keep=("toll_free",))

    toll_free: Annotated[str, Field(min_length=6, max_length=20,
                                    description="\"Call us now\": every product's \"Want to buy?\" calls it.")]
    phone: Annotated[str | None, Field(default=None, max_length=20)]
    whatsapp: Annotated[str | None, Field(default=None, max_length=20)]
    email: Annotated[str | None, Field(default=None, max_length=120, pattern=_EMAIL)]
    address: Annotated[str | None, Field(default=None, max_length=300)]
    map_url: Annotated[str | None, Field(default=None, max_length=500, pattern=_HTTP,
                                         description="A Google Maps link to the works.")]


class _SeoBase(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _blanks(cls, data: Any) -> Any:
        return _blanks_to_none(data, keep=("title", "description"))

    title: Annotated[str, Field(min_length=1, max_length=70)]
    description: Annotated[str, Field(max_length=170)] = ""
    keywords: Annotated[list[Annotated[str, Field(min_length=1, max_length=60)]],
                        Field(default_factory=list, max_length=20,
                              description="Blank refused; repeats dropped.")]
    site_url: Annotated[str | None, Field(default=None, pattern=_ORIGIN,
                                          description="The site's own https:// address, no path.")]
    google_verification: Annotated[str | None, Field(default=None, max_length=100)]

    @field_validator("keywords")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for k in (x.strip() for x in v):
            if not k:
                raise ValueError("a blank keyword")
            if k.lower() not in {o.lower() for o in out}:
                out.append(k)
        return out


class WebsiteSeoIn(_SeoBase):
    share_image_id: Annotated[_OptId, Field(default=None,
                                                description="A picture, 1200 x 630. Null removes it.")]


class WebsiteSeo(_SeoBase):
    share_image: WebsiteMedia | None


class WebsiteSettingsPatch(BaseModel):
    """Any of these. `contact` and `seo` are replaced whole when sent."""
    welcome_message: Annotated[str | None, Field(default=None, min_length=1, max_length=300)]
    hero_headline: Annotated[str | None, Field(default=None, min_length=1, max_length=90)]
    hero_subline: Annotated[str | None, Field(default=None, max_length=220)]
    hero_image_id: Annotated[_OptId, Field(default=None,
                                               description="A picture. Null removes it.")]
    intro: Annotated[str | None, Field(default=None, max_length=600)]
    contact: WebsiteContact | None = None
    seo: WebsiteSeoIn | None = None


class WebsiteSettings(BaseModel):
    welcome_message: str = Field(description="Shown after sign-in, above everything else.")
    hero_headline: str
    hero_subline: str
    hero_image: WebsiteMedia | None
    intro: str = Field(description="A short paragraph on the public front page.")
    contact: WebsiteContact
    seo: WebsiteSeo
    updated_at: str


class WebsiteContent(BaseModel):
    settings: WebsiteSettings
    items: list[WebsiteItem] = Field(description="Every live item, hidden ones included, by kind then position.")


class PublicProduct(BaseModel):
    id: str
    title: str
    subtitle: str | None
    image: WebsiteMedia | None = Field(description="The product's first picture.")


class PublicSocial(BaseModel):
    id: str
    platform: str = Field(description="One of the social platform codes.")
    title: str
    url: str


class PublicSite(BaseModel):
    hero_headline: str
    hero_subline: str
    hero_image: WebsiteMedia | None
    intro: str
    contact: WebsiteContact
    seo: WebsiteSeo
    products: list[PublicProduct] = Field(description="Visible products marked for the front page, in order.")
    socials: list[PublicSocial] = Field(description="Visible social links, in order.")
    updated_at: str = Field(description="The latest change to anything this page shows, or to a product "
                                        "or social link taken off it.")


class MemberSite(BaseModel):
    welcome_message: str
    contact: WebsiteContact
    items: list[WebsiteItem] = Field(description="Visible items by kind then position. A member of a "
                                                 "hidden team group is left out.")


KINDS_CHECK = domain.KINDS  # the domain's list; a test holds the Literal equal to it
