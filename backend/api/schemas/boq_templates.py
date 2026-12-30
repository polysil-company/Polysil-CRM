"""BOQ templates for the subsidy calculator (FS-108).

Quantities, areas and rates cross the wire as decimal **strings**. The field
descriptions become the notes in `docs/api/boq-templates.md` (CLAUDE.md 2.3).
"""

# ruff: noqa: E501  (SQL and field descriptions)

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from api.schemas.leads import UUID_RE
from api.schemas.subsidy import MAX_CROPS, _places

TemplateSystem = Literal["drip", "mini_sprinkler"]
BlockName = Literal["head", "field"]
QtyKind = Literal["fixed", "per_ha", "typed"]
RowProblem = Literal["inactive", "ineligible", "wrong_block"]

MAX_ROWS = 200


# ── requests ─────────────────────────────────────────────────────────────────

class TemplateRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block: BlockName = Field(description="`head`: the head unit, filled once. `field`: the field "
                                         "unit, filled in every crop block.")
    product_id: str = Field(pattern=UUID_RE,
                            description="An active, subsidy-eligible product. The head block takes "
                                        "`quotation_category` head or both; the field block field or both.")
    qty_kind: QtyKind = Field(description="`fixed`: the same quantity every time. `per_ha`: this many "
                                          "per hectare. `typed`: left blank for the co-ordinator.")
    qty: Decimal | None = Field(default=None,
                                description="Null exactly when `typed`. Above 0, at most three decimals. "
                                            "A fixed quantity must fit the product's unit (whole for NOS.).")

    @field_validator("product_id")
    @classmethod
    def _lower(cls, v: str) -> str:
        # the products are looked up by id::text, which Postgres prints lower case
        return v.lower()

    @field_validator("qty")
    @classmethod
    def _qty(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        if v <= 0:
            raise ValueError("qty must be above 0")
        return _places(v, 3, "qty")


class TemplateIn(BaseModel):
    """A whole template. `PUT` replaces every field and every row."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=2, max_length=120,
                      description="Unique across active and retired templates.")
    system_type: TemplateSystem = Field(description="Drip or mini sprinkler. Sprinkler derives its own "
                                                    "lines. Cannot change after creation.")
    state_territory_id: str | None = Field(default=None, pattern=UUID_RE,
                                           description="A state, or null for every state.")
    notes: str = Field(default="", max_length=1000)
    rows: list[TemplateRowIn] = Field(min_length=1, max_length=MAX_ROWS,
                                      description="In order; lines come back in this order. A product "
                                                  "may appear twice.")


class TemplatePut(TemplateIn):
    version: int = Field(ge=1, description="The version you read. Another is 409 `stale_version`.")


class FillCrop(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area: Decimal = Field(gt=0, description="Hectares, at most three decimals: the calculator's crop block.")

    @field_validator("area")
    @classmethod
    def _area(cls, v: Decimal) -> Decimal:
        return _places(v, 3, "area")


class FillRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    crops: list[FillCrop] = Field(min_length=1, max_length=MAX_CROPS,
                                  description="The calculator's crop blocks, in the same order.")
    group_total_area: Decimal | None = Field(
        default=None, gt=0,
        description="Every member's area sharing the water source, as the calculator takes it. "
                    "Per-Ha head rows use it; at least the sum of the crops.")
    quotation_id: str | None = Field(
        default=None, pattern=UUID_RE,
        description="A subsidised quotation: its place of supply, price date, tier and chosen list "
                    "are used. Not with the four fields below.")
    place_of_supply_territory_id: str | None = Field(
        default=None, pattern=UUID_RE,
        description="The farmer's district or state: picks the state and its price lists. Required "
                    "without `quotation_id`.")
    scheme: str | None = Field(default=None, min_length=1, max_length=30,
                               description="The calculator's scheme code, for the scheme warnings. "
                                           "Else the state's.")
    as_of: dt.date | None = Field(default=None,
                                  description="The price date. Today in India by default; not in the future.")
    chosen_price_list_id: str | None = Field(default=None, pattern=UUID_RE,
                                             description="A list to price from, under FS-098's rules.")

    @field_validator("group_total_area")
    @classmethod
    def _group(cls, v: Decimal | None) -> Decimal | None:
        return None if v is None else _places(v, 3, "group_total_area")


# ── responses ────────────────────────────────────────────────────────────────

class Ref(BaseModel):
    id: str
    name: str


class PersonRef(BaseModel):
    id: str
    full_name: str | None = Field(description="Null when the caller cannot read staff names.")


class TemplateProduct(BaseModel):
    id: str
    description: str
    uom: str
    decimals: int = Field(description="The unit's decimals: 0 for NOS., 3 for HA and MTR.")
    quotation_category: str
    is_active: bool
    is_subsidy_eligible: bool


class TemplateRowOut(BaseModel):
    id: str
    position: int
    block: BlockName
    product: TemplateProduct
    qty_kind: QtyKind
    qty: str | None
    problem: RowProblem | None = Field(description="Why fill would leave this row out: no longer sold, "
                                                   "not subsidy-eligible, or now in the other block.")


class RowCounts(BaseModel):
    head: int
    field: int


class TemplateSummary(BaseModel):
    id: str
    name: str
    system_type: TemplateSystem
    state: Ref | None = Field(description="Null: every state.")
    notes: str
    is_active: bool
    version: int
    rows: RowCounts
    updated_at: dt.datetime
    updated_by: PersonRef | None


class TemplateOut(BaseModel):
    id: str
    name: str
    system_type: TemplateSystem
    state: Ref | None
    notes: str
    is_active: bool
    version: int
    rows: list[TemplateRowOut]
    updated_at: dt.datetime
    updated_by: PersonRef | None


class FillLine(BaseModel):
    """A calculator line. Send only `description`, `uom`, `rate`, `qty` and
    `product_id` to the calculator, and only once no null is left."""

    row_id: str
    product_id: str
    description: str
    uom: str
    rate: str | None = Field(description="Null: no rate on any list in force. Type it; never default to 0.")
    qty: str | None = Field(description="Null: a typed row. Type it; never default to 0.")
    qty_kind: QtyKind
    price_list_id: str | None


class FillCropOut(BaseModel):
    area: str
    lines: list[FillLine]


class FillWarning(BaseModel):
    code: str
    message: str
    path: str | None = None
    row_id: str | None = None
    reason: RowProblem | None = None


class FillTemplate(BaseModel):
    id: str
    name: str
    version: int


class FillScheme(BaseModel):
    code: str
    system_type: TemplateSystem


class FillPriceList(BaseModel):
    id: str
    name: str
    sales_type: str | None
    is_provisional: bool


class FillOut(BaseModel):
    template: FillTemplate
    scheme: FillScheme | None = Field(description="Null when no scheme covers the state.")
    head_lines: list[FillLine]
    crops: list[FillCropOut]
    price_lists: list[FillPriceList]
    warnings: list[FillWarning]
