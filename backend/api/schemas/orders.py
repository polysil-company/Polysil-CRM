"""Request and response shapes for /orders, /approvals and /dispatches (FS-011 4).

The frontend builds against these; field descriptions become the field notes in
the generated API doc. Money is a decimal string at two places, quantities at
three, never a float (rule 4).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from api.schemas.approvals import Approval as Approval  # re-exported
from api.schemas.approvals import ApprovalStatus as ApprovalStatus  # re-exported
from api.schemas.approvals import ApprovalStep as ApprovalStep  # re-exported
from api.schemas.approvals import Decision
from api.schemas.complaints import Complaint
from api.schemas.leads import UUID_RE, OrgUnitRef, PageMeta, PartnerRef, TerritoryRef, UserRef
from api.schemas.payments import OrderPayments
from api.schemas.products import (
    FITTINGS_IN,
    INSTALLATION_IN,
    MAX_LINES,
    FreightIn,
    FreightOut,
    TaxTreatment,
    _places,
)
from api.schemas.quotations import PriceListRef, Quotation, QuotationLineIn, Totals
from api.schemas.schemes import OrderBenefit
from api.schemas.stock import LineStock, WarehouseRef

OrderType = Literal["commercial", "industrial", "export", "sample", "marketing_material",
                    "subsidised", "replacement"]
OrderStatus = Literal["draft", "submitted", "approved", "partially_dispatched", "dispatched",
                      "closed_short", "cancelled"]
PaymentTerms = Literal["full_payment", "credit"]

_GSTIN_RE = r"^[0-9]{2}[A-Za-z]{5}[0-9]{4}[A-Za-z][0-9A-Za-z]{3}$"
_EXPECTED = "The status the screen showed; a different one is 409 status_changed."


# ── requests ─────────────────────────────────────────────────────────────────

class OrderParty(BaseModel):
    """The buyer on the order: the farmer for an order on one lead, the dealer for a
    consolidated order across several (FS-011 rule 2)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=200)]
    mobile: Annotated[str | None, Field(default=None, description="Any Indian form.")]
    address: Annotated[str | None, Field(default=None, max_length=500)]
    gstin: Annotated[str | None, Field(default=None, pattern=_GSTIN_RE)]


_Rupees = Annotated[Decimal, Field(
    ge=0, max_digits=14,
    description="Rupees, at most two decimal places, as a string.")]


class SubsidyBlockIn(BaseModel):
    """FS-054: the subsidy on a subsidised order, typed in by hand."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    lead_ids: Annotated[list[Annotated[str, Field(pattern=UUID_RE)]], Field(
        min_length=1, max_length=50,
        description="The leads the order covers, 1 to 50, each one you can see and qualified "
                    "or later. Repeats are dropped. The first is the order's lead: it routes "
                    "the order and cannot change later (422 first_lead_fixed).")]
    material_amount: _Rupees | None = Field(
        default=None, description="Leave out to use the order total, read at the time: a "
                                  "lines edit moves it.")
    subsidy_amount: _Rupees = Field(description="At most the material amount.")
    farmer_payable: _Rupees | None = Field(
        default=None, description="Leave out for material less subsidy. A different value is "
                                  "kept, with a warning. At most the material amount.")

    @field_validator("material_amount", "subsidy_amount", "farmer_payable")
    @classmethod
    def _paise(cls, v: Decimal | None) -> Decimal | None:
        return None if v is None else _places(v, 2, "an amount")


class OrderCreate(BaseModel):
    """A draft, from accepted quotations or from lines typed in; not both."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    order_type: OrderType = Field(
        default="commercial",
        description="commercial, industrial, export, sample or subsidised. export, sample "
                    "and subsidised are staff only (403 type_staff_only); a sample or a "
                    "subsidised order is typed in, never from quotations. marketing_material "
                    "and replacement are refused with 422 order_type_unsupported, naming what "
                    "each waits on.")
    quotation_ids: Annotated[list[Annotated[str, Field(pattern=UUID_RE)]], Field(
        default_factory=list, max_length=20,
        description="Accepted quotations that agree on partner, place of supply, seller, "
                    "price date, office and territory. Their lines are imported.")]
    lead_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="A direct order's lead, qualified or later. Leave out when ordering from "
                    "quotations: the lead comes from them.")]
    partner_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="OMIT for your own partner (a dealer) or none (staff). Null is a direct "
                    "sale, refused from a dealer.")]
    party: OrderParty | None = Field(
        default=None, description="Required for a direct order; from the quotations otherwise.")
    delivery_address: Annotated[str | None, Field(default=None, max_length=500)]
    place_of_supply_territory_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="Where the goods go. Required for a direct order.")]
    seller_gstin_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="The selling registration. Omit for the default one.")]
    price_effective_date: Annotated[dt.date | None, Field(
        default=None, description="A direct order's price date, today in India by default.")]
    payment_terms: PaymentTerms = Field(
        default="full_payment", description="Recorded, not enforced. There is no credit check.")
    warehouse_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="\"Order to\" (FS-023): staff only. Null means the default "
                    "warehouse.")]
    export_country: Annotated[str | None, Field(
        default=None, min_length=2, max_length=60,
        description="The buyer's country. Required on an export, refused on any other type.")]
    remarks: Annotated[str | None, Field(default=None, max_length=2000)]
    chosen_price_list_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="FS-098: price every line from this list alone; pick it from "
                    "GET /pricing/price-list-choices. Staff only (403 "
                    "price_list_staff_only). From quotations the order takes theirs: omit "
                    "it or send the same id (anything else is 422 quotations_disagree). A "
                    "list that does not apply is 422 price_list_not_applicable.")]
    lines: Annotated[list[QuotationLineIn], Field(
        default_factory=list, max_length=MAX_LINES,
        description="A direct order's lines, as on a quotation.")]
    subsidy: SubsidyBlockIn | None = Field(
        default=None, description="Required on a subsidised order (FS-054), refused on any "
                                  "other. Its lead_ids replace lead_id, which is refused here.")
    freight: FreightIn | None = Field(
        default=None, description="FS-069: one freight charge before tax, commercial and "
                                  "industrial only. From quotations, omit it to take their "
                                  "freight summed; send it to replace that.")
    installation: FreightIn | None = Field(
        default=None, description=INSTALLATION_IN + "From quotations, omit it to take "
                                  "theirs summed; send it to replace that.")
    fittings: FreightIn | None = Field(
        default=None, description=FITTINGS_IN + "From quotations, omit it to take "
                                  "theirs summed; send it to replace that.")

    @property
    def partner_given(self) -> bool:
        return "partner_id" in self.model_fields_set


class OrderPatch(BaseModel):
    """Change a draft's header; every change re-prices. On an order from quotations
    the fields they fix stay fixed (422 quotations_disagree)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    order_type: OrderType | None = Field(default=None, description=(
        "Fixed once the order is amended or made from quotations (422 order_type_fixed). "
        "A change re-reads the export and sample settings and re-prices the lines."))
    partner_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="Omit to keep. Null makes it a direct sale, which a dealer cannot do.")]
    export_country: Annotated[str | None, Field(
        default=None, min_length=2, max_length=60,
        description="The buyer's country. Omit to keep. Required on an export.")]

    party: OrderParty | None = None
    delivery_address: Annotated[str | None, Field(default=None, max_length=500)]
    place_of_supply_territory_id: Annotated[str | None, Field(default=None, pattern=UUID_RE)]
    seller_gstin_id: Annotated[str | None, Field(default=None, pattern=UUID_RE)]
    price_effective_date: dt.date | None = None
    payment_terms: PaymentTerms | None = None
    warehouse_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="\"Order to\" (FS-023): staff only. Null means the default "
                    "warehouse.")]
    remarks: Annotated[str | None, Field(default=None, max_length=2000)]
    chosen_price_list_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="FS-098: omit to keep; null for the automatic resolution; an id to "
                    "choose (staff only). Fixed on an order from quotations. A change of "
                    "place of supply, date, partner, type or seller that takes the order out "
                    "of the list's scope is refused naming that field too.")]
    freight: FreightIn | None = Field(
        default=None, description="FS-069: omit to keep, null to remove. A change to a type "
                                  "other than commercial or industrial clears the freight and "
                                  "every GST choice (warning gst_choice_cleared); sending "
                                  "freight with such a change is 422 freight_not_allowed.")
    installation: FreightIn | None = Field(
        default=None, description=INSTALLATION_IN + "Omit to keep; null to remove.")
    fittings: FreightIn | None = Field(
        default=None, description=FITTINGS_IN + "Omit to keep; null to remove.")
    expected_status: OrderStatus | None = Field(default=None, description=_EXPECTED)

    @property
    def partner_given(self) -> bool:
        return "partner_id" in self.model_fields_set


class OrderLinesReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: Annotated[list[QuotationLineIn], Field(
        max_length=MAX_LINES, description="Every line; the draft's lines are replaced. "
                                          "Re-send gst_slab on every line whose "
                                          "gst_slab_chosen is true.")]
    freight: FreightIn | None = Field(default=None,
                                      description="FS-069: omit to keep, null to remove.")
    installation: FreightIn | None = Field(default=None,
                                           description="FS-088: omit to keep, null to remove.")
    fittings: FreightIn | None = Field(default=None,
                                       description="FS-088: omit to keep, null to remove.")
    expected_status: OrderStatus | None = Field(default=None, description=_EXPECTED)


class SubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_status: OrderStatus | None = Field(default=None, description=_EXPECTED)


class RemarkRequest(BaseModel):
    """Cancel, void and close short: the reason is required and kept."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    remark: Annotated[str, Field(min_length=1, max_length=2000,
                                 description="Why. Kept on the order and its timeline.")]
    expected_status: OrderStatus | None = Field(default=None, description=_EXPECTED)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    decision: Decision = Field(
        description="reject returns the order to draft with the remark as the reason.")
    remark: Annotated[str | None, Field(
        default=None, max_length=2000,
        description="Required to reject, and on every Accounts decision.")]


class DispatchLineIn(BaseModel):
    order_line_id: Annotated[str, Field(pattern=UUID_RE)]
    qty: Annotated[Decimal, Field(
        gt=0, description="At most the line's open quantity, in the line's unit "
                          "precision (uom_decimals).")]

    @field_validator("qty")
    @classmethod
    def _qty_places(cls, v: Decimal) -> Decimal:
        return _places(v, 3, "qty")


class DispatchCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    dc_no: Annotated[str | None, Field(default=None, max_length=200)]
    dc_date: dt.date | None = None
    invoice_no: Annotated[str | None, Field(
        default=None, max_length=200,
        description="The number your accounts system issued; this system does not issue "
                    "invoices.")]
    invoice_date: dt.date | None = None
    dispatched_at: dt.datetime = Field(description="When the goods left; not in the future.")
    transporter: Annotated[str | None, Field(default=None, max_length=200)]
    vehicle_no: Annotated[str | None, Field(default=None, max_length=200)]
    warehouse_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE,
        description="Where the goods left (FS-023). Defaults to the order's warehouse, "
                    "then the default.")]
    lines: Annotated[list[DispatchLineIn], Field(
        max_length=MAX_LINES, description="At least one; each order line at most once.")]


class ThresholdPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_type: Literal["sales_order", "quotation", "complaint", "industrial_order"] = Field(
        default="sales_order",
        description="`industrial_order` (FS-089): the ladder an industrial order climbs.")
    role: Literal["field_officer", "district_manager", "state_manager", "regional_manager",
                  "admin_sales", "md_ceo"] = Field(
        description="A sales order's rows are for the District, State and Regional Managers "
                    "and the MD (`md_ceo`, FS-094); only the MD may have no limit, and the MD "
                    "sees only orders above the Regional Manager's. A refund's (`complaint`, "
                    "rupees) are for the three managers. A quotation's are for any of the "
                    "five: the field officer's is the officer's own limit. An industrial "
                    "order's are for the State Manager, the Regional Manager and the MD "
                    "(`md_ceo`); only the MD may have no limit.")
    territory_id: Annotated[str | None, Field(
        default=None, pattern=UUID_RE, description="Null for the company-wide row.")]
    max_amount: Annotated[Decimal | None, Field(
        default=None, ge=0, description="Null for no ceiling. An order's is rupees "
                                        "including GST, above 0; a quotation's is a discount "
                                        "in percent, 0 to 100 (0: no discount without "
                                        "approval).")]


# ── responses ────────────────────────────────────────────────────────────────

class OrderLeadRef(BaseModel):
    id: str
    inquiry_no: str


class SubsidyLeadRef(BaseModel):
    id: str
    inquiry_no: str | None = Field(description="Null for a lead you cannot see.")


class SubsidyBlock(BaseModel):
    """FS-054: the amounts resolved; the flags say which were left to default."""

    material_amount: str = Field(description="The material amount, or the order total when "
                                             "`material_is_total`.")
    subsidy_amount: str
    farmer_payable: str = Field(description="The farmer's share, or material less subsidy when "
                                            "`farmer_payable_is_derived`. Not the order's "
                                            "`payable`, which is the total less scheme benefits.")
    material_is_total: bool
    farmer_payable_is_derived: bool
    leads: list[SubsidyLeadRef] = Field(description="In order; the first is the order's lead.")


class QuotationRef(BaseModel):
    id: str
    quote_no: str | None
    version: int


class OrderSeller(BaseModel):
    gstin: str
    legal_name: str
    address: str | None
    state_code: str


class OrderLine(BaseModel):
    """Every figure the order prints, and where its delivery stands."""

    id: str
    line_no: int
    product_id: str
    description: str
    hsn_code: str
    uom: str
    uom_decimals: int = Field(description="How many decimals the unit takes; 0 for pieces.")
    stock: LineStock | None = Field(
        default=None, description="Availability at the order's warehouse while the line is "
                                  "open (FS-023). A warning, never a block. Null without "
                                  "stock.view or once shipped.")
    qty: str
    rate: str
    gross: str
    discount_pct: str
    discount1_amt: str
    after_discount1: str
    discount2_pct: str
    discount2_amt: str
    after_discount2: str
    discount3_pct: str
    discount3_amt: str
    discount: str
    taxable: str
    gst_slab: str = Field(description="The line's slab: the one picked, else the HSN's.")
    hsn_slab: str = Field(description="The product's HSN slab when the line was priced.")
    gst_slab_chosen: bool = Field(description="The slab was picked (FS-069).")
    cgst_rate: str
    sgst_rate: str
    igst_rate: str
    cgst: str
    sgst: str
    igst: str
    total: str
    provisional_fields: list[str] = Field(
        description="Figures from stand-in master data, such as rate or gst_slab.")
    qty_dispatched: str = Field(description="Sent on dispatches that are not voided.")
    qty_short: str = Field(description="Closed short: will never ship.")
    qty_open: str = Field(description="Still to ship: qty less dispatched less short.")


class LastRejection(BaseModel):
    remark: str = Field(description="For a dealer, a fixed text in place of the reason.")
    role: str
    at: str


class DispatchLineOut(BaseModel):
    order_line_id: str
    line_no: int
    qty: str


class DispatchOrderRef(BaseModel):
    id: str
    order_no: str | None
    party_name: str


class PointsHolder(BaseModel):
    holder: Literal["partner", "staff"] = Field(
        description="partner: the order's dealer or distributor; staff: the order's staff owner.")
    name: str
    points: int = Field(description="Whole points, above 0.")


class OrderPoints(BaseModel):
    """FS-104: reward points for a commercial or industrial order past draft."""
    kind: Literal["expected", "earned"] = Field(
        description="expected: what today's rules would give, before the order is fully "
                    "dispatched or closed short. earned: the points credited for it.")
    holders: list[PointsHolder] = Field(
        description="Only holders you may see points for. May be empty.")
    as_of: str | None = Field(
        description="expected: today in India. earned: the India date of the last dispatch not "
                    "voided; null when nothing was sent or you cannot see dispatches.")


class Dispatch(BaseModel):
    id: str
    order: DispatchOrderRef = Field(description="The order this dispatch shipped against.")
    dispatch_no: str = Field(description="The order number with a sequence, per order.")
    dc_no: str | None
    dc_date: str | None
    invoice_no: str | None
    invoice_date: str | None
    dispatched_at: str
    transporter: str | None
    vehicle_no: str | None
    dispatched_by: UserRef | None
    voided_at: str | None = Field(description="Set when voided; its quantities are open again.")
    void_remark: str | None
    warehouse: WarehouseRef | None = Field(
        default=None, description="Where the goods left (FS-023).")
    lines: list[DispatchLineOut]
    warnings: list[str] = Field(
        default_factory=list,
        description="invoice_before_dc, duplicate_invoice_no. Recorded anyway.")


class OrderComplaintRef(BaseModel):
    id: str
    complaint_no: str | None


_CREDIT_FLAG = ("Over the dealer's credit limit at submit (FS-027): true or false when "
                "checked, null when unchecked. Null for field officers and dealers, who "
                "may not read credit standing.")


class Order(BaseModel):
    doc_type: Literal["sales_order"] = Field(
        default="sales_order", description="Always sales_order. Tells an order from a "
                                           "quotation where either can come back.")
    """The order. Every key is always present; null means not set or not visible."""

    id: str
    order_no: str | None = Field(description="Null until the first submit.")
    complaint: OrderComplaintRef | None = Field(
        default=None, description="A replacement order's complaint (FS-015b).")
    status: OrderStatus
    order_type: OrderType
    party: OrderParty = Field(description="The farmer on one lead; the dealer on a "
                                          "consolidated order.")
    partner: PartnerRef | None = Field(description="Null for a direct sale.")
    lead: OrderLeadRef | None = Field(description="Null for a consolidated order across "
                                                  "several leads.")
    quotations: list[QuotationRef] = Field(description="The quotations it was made from.")
    owner: UserRef | None
    owner_org_unit: OrgUnitRef
    territory: TerritoryRef
    delivery_address: str | None
    payment_terms: PaymentTerms
    seller: OrderSeller | None = Field(description="The selling registration at the tax date.")
    place_of_supply: TerritoryRef
    intra_state: bool
    tax_treatment: TaxTreatment = Field(description=(
        "domestic, export_lut (every line at 0 % IGST under the LUT in lut_arn) or "
        "export_igst. Fixed when the order is created."))
    export_country: str | None
    lut_arn: str | None = Field(description="The LUT an export_lut order is zero-rated under. "
                                            "Taken at submit; null on a draft.")
    sample_pricing: Literal["free", "charged"] | None = Field(description=(
        "On a sample only. free: every line 100 % off, total 0, and the approval runs on "
        "the gross."))
    price_effective_date: str
    chosen_price_list: PriceListRef | None = Field(
        default=None, description="FS-098: the list the user chose; every line prices from "
                                  "it. Null for the automatic resolution, or when the reader "
                                  "cannot see the list.")
    tax_date: str | None = Field(description="The date GST was taken at: today on a draft, "
                                             "the submit date after.")
    is_provisional: bool = Field(description="A line uses stand-in prices or tax data.")
    lines: list[OrderLine]
    freight: FreightOut | None = Field(default=None, description="FS-069: the freight, or null.")
    installation: FreightOut | None = Field(default=None, description="FS-088: installation "
                                                                      "charges, or null.")
    fittings: FreightOut | None = Field(default=None, description="FS-088: fittings material "
                                                                  "charges, or null.")
    gst_changed_lines: int = Field(default=0, description="FS-069: lines whose GST slab was "
                                                          "picked. Show it to an approver.")
    totals: Totals
    approval: Approval | None = Field(description="The latest request. Null on a draft "
                                                  "never submitted.")
    last_rejection: LastRejection | None = Field(
        description="Set while a rejected order is back in draft.")
    dispatches: list[Dispatch]
    warnings: list[str] = Field(description="repriced, discontinued_products, "
                                            "provisional_pricing. Shown, never blocking.")
    remarks: str | None
    pdf_state: Literal["none", "pending", "ready", "failed"] = Field(
        description="The approved order's PDF: none before approval, pending while the "
                    "worker renders it, ready to download, or failed.")
    pdf_error: str | None = Field(default=None, description="Why the PDF failed. Staff only.")
    pdf_internal_state: Literal["none", "pending", "ready", "failed"] | None = Field(
        default=None,
        description="Staff only, null for a dealer (FS-091): the internal copy with the "
                    "approval trail. ready shows \"Download internal copy\" "
                    "(`GET /orders/{id}/pdf?copy=internal`); pending shows \"Preparing "
                    "internal copy\"; failed hides the button.")
    confirmation: Literal["queued", "no_mobile", "disabled"] | None = Field(
        default=None, description="Whether the buyer was sent the WhatsApp confirmation on "
                                  "approval: queued, no_mobile (tell the officer to call), "
                                  "or disabled. Null before approval.")
    benefits: list[OrderBenefit] = Field(
        default_factory=list,
        description="Scheme benefits on the order (FS-031): applied at submit, reversed if "
                    "it returns to draft or is cancelled. They reduce `payable`, never the "
                    "invoice.")
    payable: str | None = Field(
        default=None, description="What the buyer owes: the total minus the applied "
                                  "benefits. Payments count against this.")
    subsidy: SubsidyBlock | None = Field(
        default=None, description="A subsidised order's subsidy (FS-054); null on every other "
                                  "type.")
    warehouse: WarehouseRef | None = Field(
        default=None, description="\"Order to\" (FS-023); null means the default. "
                                  "Always null for a dealer.")
    payments: OrderPayments | None = Field(
        default=None, description="Payable, received, balance, instalments and receipts (FS-022). "
                                  "Null for a caller who may not see payments.")
    points: OrderPoints | None = Field(
        default=None, description="FS-104: reward points, expected then earned. Null for a draft, "
                                  "a cancelled order, a type other than commercial or industrial, "
                                  "or a caller without rewards.view. Expected is an estimate: the "
                                  "rules on the day of dispatch and the quantity sent decide.")
    submitted_at: str | None
    approved_at: str | None
    fully_dispatched_at: str | None = Field(
        default=None, description="When the last line shipped (dispatched, or closed short after "
                                  "a dispatch); null otherwise (FS-026).")
    over_credit_limit: bool | None = Field(default=None, description=_CREDIT_FLAG)
    amend_count: int = Field(
        default=0, description="How many times this order was amended after approval (FS-036).")
    amended_from_total: str | None = Field(
        default=None, description="The approved total the last amend started from.")
    amend_reason: str | None = Field(
        default=None, description="Why it was last amended. Staff only.")
    cancelled_at: str | None
    cancel_remark: str | None
    closed_at: str | None
    close_remark: str | None
    created_at: str


class OrderSummary(BaseModel):
    id: str
    order_no: str | None
    status: OrderStatus
    order_type: OrderType
    party_name: str
    partner: PartnerRef | None
    owner: UserRef | None
    totals: Totals
    is_provisional: bool
    dispatched_pct: int = Field(description="Share of the ordered quantity sent, 0 to 100.")
    approval_waiting_on: str | None = Field(description="The role of the next undecided step.")
    amend_count: int = 0
    over_credit_limit: bool | None = Field(default=None, description=_CREDIT_FLAG)
    submitted_at: str | None
    created_at: str


class OrderStats(BaseModel):
    """Counts over the same scope and filters as the order list."""

    total: int = Field(description="Orders matching the filters.")
    by_status: dict[str, int] = Field(description="Every status, 0 when empty.")
    waiting_on: dict[str, int] = Field(
        description="Submitted orders by the role whose approval step is next, e.g. "
                    "{\"district_manager\": 3, \"account_manager\": 1}.")


class OrderPage(BaseModel):
    data: list[OrderSummary]
    meta: PageMeta


class QueueDocument(BaseModel):
    id: str
    number: str | None
    party_name: str
    total: str
    is_provisional: bool
    raised_by: UserRef | None
    raised_at: str = Field(description="The submit time, or when a quotation's approval "
                                       "was asked.")
    discount_pct: str | None = Field(
        default=None, description="A quotation row: the effective discount asked for, in "
                                  "percent. Null on an order.")
    payment_status: str | None = Field(
        default=None, description="An order row: not_applicable, unpaid, part_paid, paid or "
                                  "overpaid (FS-022), for the Accounts step. Null otherwise.")
    over_credit_limit: bool | None = Field(
        default=None, description="An order row: over the dealer's credit limit at submit "
                                  "(FS-027); null when unchecked or not an order.")
    request_remark: str | None = Field(
        default=None, description="Why the approval was asked, as the person asking wrote "
                                  "it. Show it beside the figures. Null when none was given.")
    gst_changed_lines: int = Field(
        default=0, description="FS-069: lines whose GST slab was picked rather than taken "
                               "from the HSN. Show \"GST changed on n lines\" when above 0.")
    chosen_price_list: PriceListRef | None = Field(
        default=None, description="FS-098: the price list the user chose for the document, "
                                  "so the approver sees it. A cheaper list carries no "
                                  "discount and asks no approval of its own (GAP-627). Null "
                                  "when automatic, on a refund, or when unreadable.")


class QueueRow(BaseModel):
    step_id: str
    seq: int
    role: str
    stalled: bool = Field(description="Nobody of the step's own role covers the order.")
    doc_type: str = Field(description="sales_order, or quotation for a discount approval "
                                      "(FS-013); the decision returns that document.")
    document: QueueDocument
    waiting_since: str = Field(description="When the step before it was decided, or the "
                                           "submit time for the first.")
    waiting_on_person: UserRef | None = Field(
        default=None,
        description="FS-099: who this step waits on when the named chain picks a person; it "
                    "may be you, whatever your role. Null when the role decides. `role` stays "
                    "the step's role code.")


class QueuePage(BaseModel):
    data: list[QueueRow]
    meta: PageMeta


class Threshold(BaseModel):
    doc_type: str
    role: str
    territory: TerritoryRef | None = Field(description="Null for the company-wide row.")
    max_amount: str | None = Field(description="Null for no ceiling. See unit.")
    unit: Literal["inr", "pct"] = Field(
        description="inr: an order's limit including GST. pct: a quotation's discount limit.")


class DispatchPage(BaseModel):
    data: list[Dispatch]
    meta: PageMeta


class DecisionResult(BaseModel):
    """The decided document: an order, or for a discount approval (FS-013) the
    quotation, or for a refund (FS-015b) the complaint. `data.doc_type` says which."""

    data: Annotated[Order | Quotation | Complaint, Field(discriminator="doc_type")]
