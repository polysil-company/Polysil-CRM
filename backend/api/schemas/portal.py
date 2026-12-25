# ruff: noqa: E501  (field declarations)

"""The consumer portal (FS-044): a farmer's own record. Money is a decimal string."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.leads import UUID_RE, CropCodes, Hectares


class PortalMe(BaseModel):
    name: str
    mobile: str
    email: str | None
    village: str | None
    territory_name: str | None
    territory_id: str | None = None
    consent_given_at: str | None
    consent_channel: str | None
    profile_complete: bool = Field(default=True, description="false until the farmer gives a name (FS-096): show \"Tell us about you\" and send POST /portal/profile. The name is \"\" until then.")


class PortalConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_given: bool = Field(description="true records consent now (channel portal); false withdraws it.")


class PortalEnquiry(BaseModel):
    inquiry_no: str
    status: str = Field(description="in_progress, won or closed.")
    system: str = Field(description="The irrigation system asked about.")
    created_at: str


class PortalQuotation(BaseModel):
    quote_no: str | None
    status: str = Field(description="sent, accepted or closed.")
    total: str | None = Field(description="Null on a dealer's quotation.")
    sent_at: str | None
    valid_until: str | None
    link: str | None = Field(description="The page the farmer was sent; null on a dealer's quotation.")


class PortalDispatch(BaseModel):
    dc_no: str | None
    dispatched_at: str


class PortalOrder(BaseModel):
    order_no: str
    status: str = Field(description="in_progress, being_revised, dispatched, closed or cancelled.")
    total: str | None = Field(description="Null on a dealer's order.")
    submitted_at: str | None
    dispatches: list[PortalDispatch]


class PortalComplaint(BaseModel):
    complaint_no: str
    status: str = Field(description="in_progress or closed.")
    raised_at: str | None


class PortalRating(BaseModel):
    target: Literal["installation", "service"]
    order_no: str | None = Field(description="Installation: the order rated.")
    complaint_no: str | None = Field(description="Service: the complaint rated.")
    score: int = Field(description="1 to 5 stars.")
    comment: str | None = Field(description="His own words; null when an officer recorded the rating for him.")
    entered_via: Literal["portal", "staff"] = Field(description="portal: he rated it here; staff: an officer recorded it for him.")
    created_at: str = Field(description="IST, +05:30.")


class PortalRatingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["installation", "service"] = Field(description="installation: a dispatched order; service: a closed complaint.")
    order_no: str | None = Field(default=None, max_length=40, description="Installation: the order's number, as the orders list gives it.")
    complaint_no: str | None = Field(default=None, max_length=40, description="Service: the complaint's number.")
    score: int = Field(ge=1, le=5, description="1 to 5 stars.")
    comment: str | None = Field(default=None, max_length=1000, description="Optional.")


# ── FS-096: the website's forms ──────────────────────────────────────────────

WebsiteInquiryType = Literal["commercial", "subsidised", "industrial"]


class PortalCode(BaseModel):
    code: str
    name: str


class PortalState(BaseModel):
    id: str
    name: str


class PortalLookups(BaseModel):
    states: list[PortalState] = Field(description="The states; their districts and talukas from GET /public/territories?parent_id=.")
    mis_systems: list[PortalCode]
    inquiry_types: list[str] = Field(description="commercial, subsidised, industrial.")
    crops: list[PortalCode]


class PortalProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=120, description="The farmer's name. 120 at most: it is the complaint contact too.")]
    territory_id: Annotated[str, Field(pattern=UUID_RE, description="A district or taluka.")]
    village: Annotated[str | None, Field(default=None, max_length=200)]
    crops: CropCodes = Field(default_factory=list)
    note: Annotated[str | None, Field(default=None, max_length=1000)]
    inquiry_type: WebsiteInquiryType | None = Field(default=None, description="Blank means commercial (GAP-617).")
    mis_system: Annotated[str | None, Field(default=None, max_length=40, description="A code from mis_systems. Blank means other (GAP-617).")]


class PortalComplaintCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_no: Annotated[str | None, Field(default=None, max_length=60, description="One of GET /portal/orders without a dealer, or null.")]
    description: Annotated[str, Field(min_length=1, max_length=2000)]


class PortalComplaintRaised(BaseModel):
    complaint_no: str
    status: Literal["in_progress"]
    raised_at: str


class PortalEnquiryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_ids: list[Annotated[str, Field(pattern=UUID_RE)]] = Field(default_factory=list, max_length=20, description="Website products: `product` items from GET /portal/site. A hidden or deleted one is left out.")
    land_hectares: Hectares | None = None
    note: Annotated[str | None, Field(default=None, max_length=1000)]
    inquiry_type: WebsiteInquiryType | None = None
    mis_system: Annotated[str | None, Field(default=None, max_length=40)]


class PortalEnquiryMade(BaseModel):
    inquiry_no: str
    status: str = Field(description="The lead's stage: new.")
    created_at: str
    created: bool = Field(description="false: a request was already made today, and this is that one.")


class PortalFeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    score: Annotated[int, Field(ge=1, le=5)]
    message: Annotated[str, Field(min_length=1, max_length=1000)]


class PortalFeedbackGiven(BaseModel):
    id: str
    created_at: str

