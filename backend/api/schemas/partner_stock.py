"""A dealer's own stock and invoices (FS-092, BE-046): the partner's books, kept
in the app for recording only. No value, no GST: those stay with the ERP."""

# ruff: noqa: E501  (field descriptions are the generated API doc)

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.leads import UUID_RE, PageMeta, UserRef

_Id = Annotated[str, Field(pattern=UUID_RE)]

MovementKind = Literal["receipt", "receipt_void", "sale", "adjustment"]


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class PartnerBrief(BaseModel):
    id: str
    name: str


class ProductBrief(BaseModel):
    id: str
    code: str | None = Field(description="The item code; null for a product without one.")
    name: str


# ── stock ───────────────────────────────────────────────────────────────────

class StockLineIn(_In):
    product_id: _Id
    qty: Annotated[Decimal, Field(max_digits=14, decimal_places=3, description=(
        "In the product's unit, up to its decimals. A `sale` is how many went out, above 0; "
        "it is stored negative. An `adjustment` is signed and not 0."))]


class StockMovementIn(_In):
    kind: Literal["sale", "adjustment"] = Field(description="An opening balance is an adjustment referenced \"Opening\".")
    reference: Annotated[str | None, Field(default=None, max_length=200, description="The partner's own reference, for example its invoice number.")]
    note: Annotated[str | None, Field(default=None, max_length=1000)]
    lines: Annotated[list[StockLineIn], Field(min_length=1, max_length=30, description="Each product once.")]


class StockMovementOut(BaseModel):
    id: str
    product_id: str
    qty: str = Field(description="Signed, as stored: a sale of 250 is \"-250\".")
    on_hand_after: str


class StockMovementsOut(BaseModel):
    movements: list[StockMovementOut]


class PartnerStockRow(BaseModel):
    partner: PartnerBrief
    product: ProductBrief
    on_hand: str = Field(description="The sum of every movement. A void of a dispatch can take it below 0; the partner corrects it with an adjustment.")
    uom: str = Field(description="The product's unit today.")
    last_movement_at: str


class PartnerStockPage(BaseModel):
    data: list[PartnerStockRow]
    meta: PageMeta


class PartnerStockMovement(BaseModel):
    id: str
    partner: PartnerBrief
    product: ProductBrief
    qty: str = Field(description="Signed: receipts are positive, sales and receipt voids negative.")
    uom: str = Field(description="The unit when the movement was written.")
    kind: MovementKind = Field(description="`receipt` and `receipt_void` come from Polysil's dispatches; `sale` and `adjustment` are typed by the partner.")
    reference: str | None
    note: str | None
    dispatch_no: str | None = Field(description="Set for receipts and receipt voids.")
    order: str | None = Field(description="The order number, for receipts and receipt voids.")
    created_by: UserRef | None = Field(description="Null for the system (a dispatch).")
    created_at: str


class PartnerStockMovementPage(BaseModel):
    data: list[PartnerStockMovement]
    meta: PageMeta


# ── invoices ────────────────────────────────────────────────────────────────

class InvoiceIn(_In):
    invoice_no: Annotated[str, Field(min_length=1, max_length=50, description="Unique among this partner's active invoices, ignoring case. Leading and trailing spaces are dropped.")]
    invoice_date: dt.date = Field(description="Not after today (IST).")
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2, description="Rupees, GST included, as a decimal string.")]
    buyer_name: Annotated[str, Field(min_length=1, max_length=200)]
    buyer_mobile: str | None = Field(default=None, description="Any Indian form; stored as +91XXXXXXXXXX.")
    note: Annotated[str | None, Field(default=None, max_length=1000)]


class InvoiceVoidIn(_In):
    reason: Annotated[str, Field(min_length=1, max_length=300)]


class InvoiceFile(BaseModel):
    id: str
    filename: str
    content_type: str


class PartnerInvoice(BaseModel):
    id: str
    partner: PartnerBrief
    invoice_no: str
    invoice_date: dt.date
    amount: str
    buyer_name: str
    buyer_mobile: str | None
    note: str | None
    status: Literal["active", "voided"]
    void_reason: str | None
    file: InvoiceFile | None = Field(description="The first `invoice` document on it, or null. Upload through `POST /documents` with `record_type=partner_invoice`.")
    created_by: UserRef | None
    created_at: str


class PartnerInvoicePage(BaseModel):
    data: list[PartnerInvoice]
    meta: PageMeta
