"""Request and response shapes for /quotations and /public/q (FS-005 4).

The frontend builds against these. Field descriptions become the field notes in
the generated API doc (CLAUDE.md 2.3). Money is a decimal string at two places,
rates and percentages at three, never a float (rule 4). Every mutation on an
existing quotation accepts `expected_status`.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from api.schemas.approvals import Approval
from api.schemas.leads import (
    UUID_RE,
    OrgUnitRef,
    PageMeta,
    PartnerRef,
    Stage,
    TerritoryRef,
    UserRef,
)
from api.schemas.products import (
    FITTINGS_IN,
    GST_SLAB_DOC,
    INSTALLATION_IN,
    MAX_LINES,
    FreightIn,
    FreightOut,
    TaxTreatment,
    _places,
    _slab_places,
)
from api.schemas.subsidy import CalculateRequest

SalesType = Literal["commercial", "industrial", "export", "subsidised", "marketing", "sample"]
Status = Literal["draft", "sent", "viewed", "accepted", "rejected", "negotiation", "expired"]
Decision = Literal["accepted", "rejected", "negotiation"]
PdfState = Literal["pending", "ready", "failed"]
Channel = Literal["whatsapp", "none"]
Buyer = Literal["farmer", "partner"]

_GSTIN_RE = r"^[0-9]{2}[A-Za-z]{5}[0-9]{4}[A-Za-z][0-9A-Za-z]{3}$"


# ── requests ─────────────────────────────────────────────────────────────────

class Party(BaseModel):
    """Who the quotation is addressed to. Copied from the lead at creation and
    editable while draft; printed as it stands at send (rule 3)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=200)]
    mobile: Annotated[str, Field(
        description="Any Indian form; stored as +91XXXXXXXXXX. The WhatsApp link goes here.")]
    address: Annotated[str | None, Field(default=None, max_length=500)]
    gstin: Annotated[str | None, Field(
        default=None, pattern=_GSTIN_RE,
        description="A company buyer's GSTIN, upper-cased on save and printed if given.")]


class QuotationLineIn(BaseModel):
    """One line as the builder posts it. `price_list_item_id` and `gst_rate_id`
    are what the preview returned; if either differs from what re-resolves, the
    save is refused with 409 rate_changed and the screen re-previews."""

    product_id: Annotated[str, Field(pattern=UUID_RE)]
    qty: Annotated[Decimal, Field(
        gt=0, description="At most as many decimals as the unit admits, and a multiple of "
                          "`pack_multiple` when the product sets one.")]
    discount_pct: Annotated[Decimal, Field(
        default=Decimal("0"), ge=0, le=100,
        description="The first discount tier, per cent off the gross.")]
    discount2_pct: Annotated[Decimal, Field(
        default=Decimal("0"), ge=0, le=100,
        description="The second tier, per cent off the balance after the first.")]
    discount3_pct: Annotated[Decimal, Field(
        default=Decimal("0"), ge=0, le=100,
        description="The third tier, per cent off the balance after the second.")]
    price_list_item_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="From the preview. Refused with rate_changed if it no longer resolves.")]
    gst_rate_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="From the preview. Refused with rate_changed if it no longer resolves.")]
    gst_slab: Annotated[Decimal | None, Field(default=None, ge=0, le=100,
                                              description=GST_SLAB_DOC)]

    @field_validator("qty")
    @classmethod
    def _qty_places(cls, v: Decimal) -> Decimal:
        return _places(v, 3, "qty")

    @field_validator("discount_pct", "discount2_pct", "discount3_pct")
    @classmethod
    def _discount_places(cls, v: Decimal, info: ValidationInfo) -> Decimal:
        return _places(v, 3, str(info.field_name))

    @field_validator("gst_slab")
    @classmethod
    def _gst_places(cls, v: Decimal | None) -> Decimal | None:
        return _slab_places(v)

    @property
    def discounts(self) -> tuple[Decimal, Decimal, Decimal]:
        return (self.discount_pct, self.discount2_pct, self.discount3_pct)


_INSTALLATION_IN = INSTALLATION_IN + "Only with at least one line."
_FITTINGS_IN = FITTINGS_IN + "Only with at least one line."
_FREIGHT_IN = ("FS-069: one freight or transport charge, before tax. Commercial and "
               "industrial only, and only with at least one line.")


_CHOSEN_IN = ("FS-098: price every line from this list alone; pick it from "
              "GET /pricing/price-list-choices. Staff only (403 price_list_staff_only). A "
              "list that does not apply is 422 price_list_not_applicable on this field; a "
              "product it lacks is 422 product_not_priced on the line.")


class QuotationCreate(BaseModel):
    """A draft on a lead, or (FS-109) for a dealer or distributor buying stock.

    On a lead, everything but `lead_id` and `lines` defaults from the lead: the party,
    the place of supply, the partner and the sales type. Without `lead_id`,
    `partner_id` names the buyer, and the party, the place of supply and the
    territory default from that partner's record."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    lead_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="The farmer's lead. Omit for a dealer buying stock (FS-109): then "
                    "partner_id is required, and the quotation has no lead.")]
    sales_type: Annotated[SalesType | None, Field(
        default=None,
        description="Defaults to the lead's inquiry type; without a lead, commercial, and only "
                    "commercial or industrial (else 422 sales_type_needs_lead). commercial, "
                    "industrial and export "
                    "are priced today; the others are refused with sales_type_unsupported "
                    "naming the question that blocks them. An export is taxed by the "
                    "export_tax_treatment setting and needs export_country.")]
    partner_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="On a lead: OMIT the field for the lead's assigned partner, send null for "
                    "a direct sale at the farmer tier. Without a lead: the buyer, required, a "
                    "partner you can read (else 422 partner_not_readable); fixed afterwards. "
                    "Decides the price tier and who sees the row.")]
    place_of_supply_territory_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="Where the goods are delivered. Defaults to the lead's territory, or "
                    "without a lead to the partner's.")]
    seller_gstin_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="Which of our registrations supplies. Defaults to the one in force.")]
    price_effective_date: Annotated[dt.date | None, Field(
        default=None,
        description="Price against the masters in force on this date. Today in India by "
                    "default; a future date is allowed and warns.")]
    export_country: Annotated[str | None, Field(
        default=None, min_length=2, max_length=60,
        description="The buyer's country. Required on an export, refused on any other type.")]
    chosen_price_list_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description=_CHOSEN_IN + " Omit or null for the automatic resolution.")]
    subsidy_application_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="FS-112: the lead's subsidy application, on a subsidised quotation. Its "
                    "design and category are calculated on this quotation's price date and "
                    "price list, and saved as its subsidy.")]
    party: Party | None = Field(default=None, description="Defaults from the lead, or "
                                                          "without a lead from the partner.")
    terms: Annotated[str | None, Field(default=None, max_length=2000,
                                        description="Free text printed at the foot.")]
    lines: Annotated[list[QuotationLineIn], Field(
        default_factory=list, max_length=MAX_LINES,
        description="One to 200. None is 422 no_lines (FS-073).")]
    freight: FreightIn | None = Field(default=None, description=_FREIGHT_IN)
    installation: FreightIn | None = Field(default=None, description=_INSTALLATION_IN)
    fittings: FreightIn | None = Field(default=None, description=_FITTINGS_IN)

    @property
    def partner_given(self) -> bool:
        """Explicit null means a direct sale; an omitted field means the lead's partner."""
        return "partner_id" in self.model_fields_set


class QuotationPatch(BaseModel):
    """Change a draft's header. Every change re-prices the lines."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    sales_type: SalesType | None = None
    partner_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
                                             description="Send null for a direct sale.")]
    place_of_supply_territory_id: Annotated[str | None, Field(default=None, pattern=UUID_RE)]
    seller_gstin_id: Annotated[str | None, Field(default=None, pattern=UUID_RE)]
    price_effective_date: dt.date | None = None
    export_country: Annotated[str | None, Field(
        default=None, min_length=2, max_length=60,
        description="The buyer's country. Omit to keep. Required on an export.")]
    chosen_price_list_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description=_CHOSEN_IN + " Omit to keep; null for the automatic resolution. A change "
                    "of place of supply, date, partner, type or seller that takes the draft "
                    "out of the list's scope is refused naming that field too.")]
    party: Party | None = None
    terms: Annotated[str | None, Field(default=None, max_length=2000)]
    freight: FreightIn | None = Field(
        default=None, description=_FREIGHT_IN + " Omit to keep; null to remove. A change to "
                                                "a type other than commercial or industrial "
                                                "clears the freight and every GST choice "
                                                "(warning gst_choice_cleared); sending freight "
                                                "with such a change is 422 freight_not_allowed.")
    installation: FreightIn | None = Field(
        default=None, description=_INSTALLATION_IN + " Omit to keep; null to remove.")
    fittings: FreightIn | None = Field(
        default=None, description=_FITTINGS_IN + " Omit to keep; null to remove.")
    expected_status: Annotated[Status | None, Field(
        default=None, description="Act only if the quotation is still in this status; "
                                  "otherwise 409 status_changed.")]

    @property
    def partner_given(self) -> bool:
        return "partner_id" in self.model_fields_set


class LinesReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: Annotated[list[QuotationLineIn], Field(
        max_length=MAX_LINES,
        description="The whole basket, in order. Empty is 422 no_lines (FS-073).")]
    freight: FreightIn | None = Field(
        default=None, description=_FREIGHT_IN + " Omit to keep; null to remove.")
    installation: FreightIn | None = Field(
        default=None, description=_INSTALLATION_IN + " Omit to keep; null to remove.")
    fittings: FreightIn | None = Field(
        default=None, description=_FITTINGS_IN + " Omit to keep; null to remove.")
    expected_status: Status | None = None


class SendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: Annotated[Channel, Field(
        default="whatsapp",
        description="whatsapp: the link goes to the party's mobile once the PDF is ready. "
                    "none: no message; share the link yourself.")]
    expected_status: Status | None = None


class TransitionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    to: Annotated[Decision, Field(description="What the customer said.")]
    remark: Annotated[str | None, Field(default=None, max_length=1000)]
    expected_status: Status | None = None


class ReviseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_effective_date: Annotated[dt.date | None, Field(
        default=None, description="Defaults to today: a revision is a new offer at today's "
                                  "rates.")]
    chosen_price_list_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description=_CHOSEN_IN + " Omit to keep the revised version's choice, checked again at "
                    "the new date (the refusal names a list that covers it); null for the "
                    "automatic resolution.")]
    expected_status: Status | None = None


class DeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_status: Status | None = None


# ── responses ────────────────────────────────────────────────────────────────

class LeadRef(BaseModel):
    id: str
    inquiry_no: str
    stage: Stage


class SellerRef(BaseModel):
    """The registration supplying. The master while draft; the row's own snapshot
    once sent, so a later correction of the master changes nothing here."""

    id: str
    gstin: str
    legal_name: str
    address: str | None = None
    state: str = Field(description="The state code, e.g. GJ.")


class PlaceOfSupply(BaseModel):
    territory: TerritoryRef
    state: str = Field(description="The state code the tax is worked out against.")


class PriceListRef(BaseModel):
    id: str
    name: str


class QuotationLine(BaseModel):
    """Every figure the document prints, in print order. The three discount
    tiers are the client's own columns; `discount` is their sum and `taxable`
    the balance after the third."""

    line_no: int
    product_id: str
    description: str
    hsn_code: str
    uom: str
    qty: str
    rate: str
    gross: str
    discount_pct: str = Field(description="The first tier's percentage.")
    discount1_amt: str
    after_discount1: str
    discount2_pct: str
    discount2_amt: str
    after_discount2: str
    discount3_pct: str
    discount3_amt: str
    discount: str = Field(description="The three amounts summed. Not gross x discount_pct.")
    taxable: str
    gst_slab: str = Field(description="The line's slab: the one picked, else the HSN's.")
    hsn_slab: str = Field(description="The product's HSN slab when the line was priced.")
    gst_slab_chosen: bool = Field(description="The slab was picked. Re-send `gst_slab` for "
                                              "this line when saving the basket.")
    cgst_rate: str
    sgst_rate: str
    igst_rate: str
    cgst: str
    sgst: str
    igst: str
    total: str
    price_list_id: str
    price_list_item_id: str
    gst_rate_id: str
    provisional_fields: list[str]


class Totals(BaseModel):
    """`gross` and `discount` are the goods only; `taxable`, the taxes and `total`
    include freight (FS-069) and the FS-088 charges, so
    `taxable = gross - discount + freight + installation + fittings`."""

    gross: str
    discount: str
    freight: str = Field(default="0.00", description="FS-069: the freight before tax; 0.00 "
                                                     "without freight.")
    installation: str = Field(default="0.00", description="FS-088: installation charges "
                                                          "before tax; 0.00 without.")
    fittings: str = Field(default="0.00", description="FS-088: fittings material charges "
                                                      "before tax; 0.00 without.")
    taxable: str
    cgst: str
    sgst: str
    igst: str
    total: str


class VersionRef(BaseModel):
    id: str
    version: int


SendGate = Literal["none_needed", "required", "pending", "approved", "void", "returned"]


class DiscountInfo(BaseModel):
    """FS-013: the discount against the owner's limit. The builder follows
    `send_gate` alone: "Send" for none_needed and approved, "Request approval" for
    required, void and returned, and a wait for pending. `approval.status` can read
    approved while the gate is void: the figures changed after it."""

    effective_pct: str = Field(description="What the customer saves off the list price "
                                           "across the three tiers, in percent, two places.")
    owner_limit_pct: str | None = Field(description="The most the owner may give without "
                                                    "approval. Null: no limit.")
    approval_required: bool = Field(description="The discount is above the owner's limit. "
                                                "Exact, not the rounded figures.")
    send_gate: SendGate = Field(
        description="What send will do. none_needed or approved: it sends. required, void "
                    "(approved, then the figures changed) or returned: request approval. "
                    "pending: wait for the approver.")


class ApprovalRequestIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    remark: Annotated[str | None, Field(
        default=None, max_length=1000,
        description="Why the discount is needed. Shown to the approver on the timeline.")]


class SubsidyCategory(BaseModel):
    code: str
    name: str
    pct: str = Field(description="Whole-number percent, as text: 70.")


class QuotationSubsidy(BaseModel):
    """FS-057: the calculator's answer for one category, stored with the quotation."""

    scheme: str = Field(description="The lead's scheme the calculation ran on: GGRC, CG, RJ, UP.")
    system_type: str
    category: SubsidyCategory
    total_cost: str = Field(description="The calculation's total incl GST, with any flat charge.")
    flat_charge: str = Field(description="CG's inspection charge outside the cap; 0.00 elsewhere.")
    subsidy: str
    farmer_share: str = Field(description="What the farmer pays.")
    as_of: str = Field(description="The masters' date.")
    unit_cost_as_of: str | None = Field(
        default=None, description="FS-119: the day the unit cost tables used started, a `date` "
                                  "of GET /subsidy/unit-cost-dates. Select it when the subsidy "
                                  "is edited, or the newest table replaces it. Null for AP drip.")
    formula_version: str
    gst_paid_by_state: str = Field(
        default="0.00",
        description="AP: the state's half of the GST. subsidy + farmer_share + this = "
                    "total_cost (FS-063).")


class QuotationSubsidyIn(BaseModel):
    """FS-057: calculate and store the subsidy for one category."""

    model_config = ConfigDict(extra="forbid")

    # as long as an application's: its code is stored here too (FS-112)
    category_code: Annotated[str, Field(min_length=1, max_length=60,
                                        description="One of the calculation's categories; it "
                                                    "must apply on every crop.")]
    calculation: CalculateRequest = Field(
        description="The subsidy calculator's request (POST /subsidy/calculate). Leave "
                    "`scheme` out: the lead's scheme is used.")


class Quotation(BaseModel):
    """The document. Every key is always present; null means not set."""

    doc_type: Literal["quotation"] = Field(
        default="quotation", description="Always quotation. Tells a quotation from an "
                                         "order where either can come back.")

    id: str
    quote_no: str | None = Field(description="Null while draft; allocated at send.")
    version: int
    status: Status
    sales_type: SalesType
    source: Literal["internal", "external"]
    lead: LeadRef | None = Field(description="Null when the lead is deleted or outside your "
                                             "lead scope, and on a dealer's own purchase "
                                             "(buyer partner), which has none.")
    buyer: Buyer = Field(description="FS-109: farmer for a lead's quotation, partner for a "
                                     "dealer or distributor buying stock (no lead).")
    party: Party
    partner: PartnerRef | None
    owner: UserRef | None = Field(description="The lead's owner; null while unassigned.")
    owner_org_unit: OrgUnitRef
    territory: TerritoryRef
    seller_gstin: SellerRef
    place_of_supply: PlaceOfSupply
    intra_state: bool
    tax_treatment: TaxTreatment = Field(description=(
        "domestic, export_lut (every line at 0 % IGST under the LUT in lut_arn) or "
        "export_igst. Fixed when the quotation is created; a revision keeps it."))
    export_country: str | None
    lut_arn: str | None = Field(description="The LUT an export_lut quotation is zero-rated "
                                            "under, as of its price date.")
    price_effective_date: str
    price_list: PriceListRef | None = Field(description="Null when the lines drew from more "
                                                        "than one list.")
    price_list_ids: list[str]
    chosen_price_list: PriceListRef | None = Field(
        default=None, description="FS-098: the list the user chose; every line prices from "
                                  "it. Null for the automatic resolution, or when the reader "
                                  "cannot see the list.")
    lines: list[QuotationLine]
    freight: FreightOut | None = Field(default=None, description="FS-069: the freight, or null.")
    installation: FreightOut | None = Field(default=None, description="FS-088: installation "
                                                                      "charges, or null.")
    fittings: FreightOut | None = Field(default=None, description="FS-088: fittings material "
                                                                  "charges, or null.")
    gst_changed_lines: int = Field(default=0, description="FS-069: lines whose GST slab was "
                                                          "picked. Show it to an approver.")
    totals: Totals
    is_provisional: bool = Field(description="Any line carries a stand-in rate or slab. The "
                                             "PDF carries a banner; show the same.")
    warnings: list[str] = Field(description="Each is `code: sentence`.")
    subsidy: QuotationSubsidy | None = Field(
        default=None, description="FS-057: a subsidised quotation's calculation; null otherwise "
                                  "or until it is calculated.")
    terms: str | None
    valid_until: str | None
    sent_at: str | None
    viewed_at: str | None
    open_count: int
    accepted_at: str | None
    rejected_at: str | None
    decided_by: UserRef | None
    decision_remark: str | None
    supersedes: VersionRef | None
    superseded_by: VersionRef | None
    share_url: str | None = Field(description="Present on every read once sent.")
    pdf_state: PdfState | None = Field(description="pending | ready | failed once sent.")
    pdf_error: str | None
    discount: DiscountInfo | None = Field(
        default=None, description="FS-013. Present on a draft; null once sent.")
    approval: Approval | None = Field(
        default=None, description="The latest discount approval, or null if none was asked. "
                                  "A dealer sees no approver names and no remarks.")
    created_at: str
    created_by: UserRef | None
    updated_at: str


class QuotationSummary(BaseModel):
    """The header, for lists and the versions strip."""

    id: str
    quote_no: str | None
    version: int
    status: Status
    sales_type: SalesType
    lead: LeadRef | None
    buyer: Buyer = Field(description="farmer or partner, as on the quotation (FS-109).")
    party_name: str
    party_mobile: str
    partner: PartnerRef | None
    owner: UserRef | None
    totals: Totals
    is_provisional: bool
    valid_until: str | None
    sent_at: str | None
    viewed_at: str | None
    pdf_state: PdfState | None
    superseded_by: VersionRef | None
    created_at: str
    awaiting_approval: bool = Field(
        default=False, description="A discount request on this draft is waiting for a "
        "manager. Show \"Awaiting approval\" in lists.")


class QuotationPage(BaseModel):
    data: list[QuotationSummary]
    meta: PageMeta


class PdfLink(BaseModel):
    url: str = Field(description="Open it in a new tab. Valid for ten minutes.")
    expires_at: str
    filename: str


class PublicSeller(BaseModel):
    legal_name: str
    gstin: str


class PublicSubsidy(BaseModel):
    """FS-057 rule 7: what the farmer's link shows of a subsidised quotation."""

    scheme: str
    category: str
    total_cost: str
    subsidy: str
    farmer_share: str = Field(description="What the farmer pays.")


class PublicQuotation(BaseModel):
    """What the farmer's link shows before the PDF: no name, no mobile, no
    address, no lines. The PDF has all of it, one request further."""

    quote_no: str
    version: int
    status: Status
    sales_type: SalesType
    seller: PublicSeller
    sent_at: str | None
    valid_until: str | None
    expired: bool
    superseded: bool
    totals: Totals
    line_count: int
    pdf_ready: bool
    pdf_url: str
    subsidy: PublicSubsidy | None = Field(
        default=None, description="FS-057: a subsidised quotation's subsidy and the farmer's "
                                  "share; null otherwise.")
