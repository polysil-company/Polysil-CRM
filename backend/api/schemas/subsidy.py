"""The subsidy calculation contract (FS-008 section 4).

Money and areas cross the wire as decimal **strings**, never floats: a float
`0.1` is not a tenth and a quotation that disagrees with the client's workbook by
a paisa is a support call. Areas carry three decimals, money two, Jantri figures
four.

**The field descriptions below become the notes in `docs/api/subsidy.md`**
(CLAUDE.md 2.3), which is what the frontend track builds against.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from api.schemas.leads import UUID_RE

SystemType = Literal["drip", "mini_sprinkler", "sprinkler"]
Nozzle = Literal["plastic", "brass"]

MAX_LINES = 200
MAX_CROPS = 10


# A bound on every decimal field, checked before anything quantizes it. A rate of
# 1E26 is finite and passes `gt=0`, and quantizing it exceeds the default decimal
# context: `InvalidOperation` escapes as a 500 where the contract promises a
# field-level 422 (cross-vendor review, September). The figure was the pricing
# engine's line ceiling until FS-090 raised that one. This stays at farmer scale on
# purpose: no drip or sprinkler figure comes near it.
MAX_MAGNITUDE = Decimal("99999999.99")


def _places(value: Decimal, places: int, what: str) -> Decimal:
    if not value.is_finite() or value.copy_abs() > MAX_MAGNITUDE:
        raise ValueError(f"{what} may not exceed {MAX_MAGNITUDE:f}")
    if value != value.quantize(Decimal(1).scaleb(-places)):
        raise ValueError(f"{what} carries at most {places} decimals")
    return value


class Line(BaseModel):
    """One row of the bill of quantities, as the designer typed it.

    GAP-080: keyed on the description and carrying its own rate, because there is
    no product master with item codes yet. When module F lands, this becomes a
    `product_id` and the rate comes from the price list in force.
    """

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    description: str = Field(min_length=1, max_length=300,
                             description="The item, as it prints on the quotation.")
    uom: str = Field(min_length=1, max_length=20, description="Unit of measure, for the document.")
    rate: Decimal = Field(ge=0, description="Rate per unit in rupees, at most four decimals.")
    qty: Decimal = Field(ge=0, description="Quantity, at most three decimals.")
    product_id: str | None = Field(
        default=None, pattern=UUID_RE,
        description="The catalogue row this line is, when the designer picked it from the "
                    "product list. Optional, and additive: the rate and description still "
                    "come from this request, because a subsidy quotation is costed at the "
                    "scheme's figures rather than at ours. What it buys is the two checks "
                    "the catalogue makes possible - a head-unit item cannot appear in a crop "
                    "block, and an item marked not subsidy-eligible cannot appear at all.")
    section: Literal["carrier", "distribution", "other"] | None = Field(
        default=None, exclude_if=lambda v: v is None,
        description="RJ drip and mini sprinkler: the part of the printed quotation this field "
                    "item belongs to. `carrier`: B, water carrier system. `distribution`: C, "
                    "water distribution system. `other`: D, fittings and accessories. The "
                    "calculation does not read it. Send it on every field item, or the sheet "
                    "prints them as one group.")

    @field_validator("rate")
    @classmethod
    def _rate_paise(cls, v: Decimal) -> Decimal:
        return _places(v, 4, "rate")   # FS-056: state price lists carry per-metre paise

    @field_validator("qty")
    @classmethod
    def _qty_places(cls, v: Decimal) -> Decimal:
        return _places(v, 3, "qty")


class CropRequest(BaseModel):
    """One crop block: its area, its spacings and its field-unit lines. Head-unit
    lines belong to the quotation, not here (rule 12)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    crop: str | None = Field(default=None, max_length=120,
                             description="From GET /subsidy/crops. Null means no crop chosen, "
                                         "which the workbook writes as 'Select Crop here' and "
                                         "which gives a standard spacing of zero.")
    inter_crop: str | None = Field(default=None, max_length=120,
                                   description="The second crop of the same block. When present "
                                               "it, not the main crop, sets the standard spacing.")
    area: Decimal = Field(gt=0, description="Hectares, at most three decimals.")
    crop_spacing: str = Field(default="", max_length=60,
                              description="Free text such as '1.37 x 0.50'. Echoed on the "
                                          "document; the calculation does not read it.")
    lateral_spacing: Decimal = Field(gt=0, description="The designed lateral spacing in metres.")
    lines: list[Line] = Field(default_factory=list, max_length=MAX_LINES,
                              description="Field-unit lines only. Empty for Sprinkler, which "
                                          "derives its own.")

    @field_validator("area")
    @classmethod
    def _area_places(cls, v: Decimal) -> Decimal:
        return _places(v, 3, "area")


class ExistingPipe(BaseModel):
    """One size of PVC pipe the farmer already has (FS-117)."""

    model_config = ConfigDict(extra="forbid")

    size_mm: int = Field(ge=16, le=500, description="Pipe size in mm, for the printed page. It "
                                                    "changes no figure; a size may repeat.")
    qty: Decimal = Field(ge=0, description="Metres, at most two decimals.")
    rate: Decimal = Field(ge=0, description="Rupees per metre, at most two decimals.")

    @field_validator("qty", "rate")
    @classmethod
    def _two_places(cls, v: Decimal, info: ValidationInfo) -> Decimal:
        return _places(v, 2, info.field_name or "value")


class Sump(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rate_per_ha: Decimal = Field(default=Decimal("0"), ge=0,
                                 description="Zero or absent means no sump.")

    @field_validator("rate_per_ha")
    @classmethod
    def _rate_places(cls, v: Decimal) -> Decimal:
        return _places(v, 4, "rate_per_ha")


class CalculateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    scheme: str = Field(default="GGRC", max_length=30, description="Subsidy scheme code.")
    system_type: SystemType = Field(description="Which of the three calculation models to run.")
    as_of: dt.date | None = Field(default=None,
                                  description="The masters in force on this date. Today in India "
                                              "by default; a future date is refused.")
    unit_cost_as_of: dt.date | None = Field(
        default=None, description="FS-119: use the government's unit cost tables in force on this "
                                  "date, one from GET /subsidy/unit-cost-dates. Rates, categories "
                                  "and everything else stay on `as_of`. Left out: the tables "
                                  "in force on `as_of`.")
    crops: list[CropRequest] = Field(min_length=1, max_length=MAX_CROPS)
    head_lines: list[Line] = Field(default_factory=list, max_length=MAX_LINES,
                                   description="The head unit, sent once for the whole quotation "
                                               "and shared across crops by area.")
    sump: Sump | None = Field(default=None)
    group_total_area: Decimal | None = Field(default=None, gt=0,
                                             description="Every member's area sharing the water "
                                                         "source. At least the sum of the crop "
                                                         "areas. Absent means a single farmer.")
    installation_rate_per_ha: Decimal = Field(default=Decimal("0"), ge=0,
                                              description="The installation line's rate; its "
                                                          "quantity is the area.")
    nozzle: Nozzle | None = Field(default=None,
                                  description="Sprinkler only. GGRC sets the pipe size by the area "
                                              "band; a state that asks for `pipe_size_mm` uses it. "
                                              "Optional where the scheme lists one nozzle.")
    # FS-056: the inputs other states' sheets take; GET /subsidy/config lists which
    pipe_size_mm: Literal[63, 75, 90, 110] | None = Field(
        default=None, description="Sprinkler set size, where the scheme asks for it (CG, RJ, UP).")
    spacing_label: str | None = Field(
        default=None, max_length=60,
        description="One of the scheme's spacing labels (`spacing_labels` in the config): CG and "
                    "RJ drip, RJ mini sprinkler.")
    hydrocyclone_m3: Decimal | None = Field(
        default=None, ge=0, le=100, description="RJ: hydrocyclone size in m³, 0 for none.")
    gravel_filter_m3: Decimal | None = Field(
        default=None, ge=0, le=100, description="RJ: gravel filter size in m³, 0 for none.")
    head_unit_existing: bool | None = Field(default=None,
                                            description="RJ: the farmer already has a head unit.")
    pvc_existing: bool | None = Field(default=None,
                                      description="RJ: the farmer already has the PVC main line. "
                                                  "Send `existing_pvc` with it.")
    existing_pvc: list[ExistingPipe] | None = Field(
        default=None, max_length=20, exclude_if=lambda v: not v,
        description="RJ drip and mini sprinkler: the PVC the farmer already has, sent when "
                    "`pvc_existing` is true. Metres x rate of every row comes off the unit cost. "
                    "With the switch on, always send it, empty too: an empty table is refused, "
                    "while a missing one takes the scheme's standard figure off, with the warning "
                    "`existing_pvc_standard`.")
    # FS-063
    guided_cost: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2,
        description="AP drip: the guided cost from the AP MIP portal's bill of quantities. "
                    "Required there, refused for every other system.")
    fittings_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2,
        description="AP drip: the portal's 'Fittings and accessories' amount, as printed; 0 for "
                    "none. Required there, refused for every other system.")

    @field_validator("installation_rate_per_ha")
    @classmethod
    def _installation_places(cls, v: Decimal) -> Decimal:
        return _places(v, 4, "installation_rate_per_ha")

    @field_validator("group_total_area")
    @classmethod
    def _group_places(cls, v: Decimal | None) -> Decimal | None:
        return None if v is None else _places(v, 3, "group_total_area")


# ── the response ─────────────────────────────────────────────────────────────

class Blocks(BaseModel):
    """One column of the quotation summary. Every key is always present; a block a
    system does not have is "0.00" rather than absent. Each value is rounded for
    display, so a column may not add up where the system rounds nothing above it."""

    head_unit: str
    field_unit: str
    a_plus_b: str
    cgst_ab: str
    sgst_ab: str
    installation: str
    cgst_c: str
    sgst_c: str
    total_abc_gst: str
    insurance: str
    cgst_d: str
    sgst_d: str
    inspection: str
    cgst_e: str
    sgst_e: str
    education: str
    sump: str
    fittings: str = Field(default="0.00",
                          description="CG drip: the fittings add-on on the subtotal (FS-056).")
    flat_inspection: str = Field(default="0.00",
                                 description="CG: the inspection charge outside the cap, added "
                                             "to the farmer's share (FS-056).")
    cost_excl_gst: str
    total_cgst: str
    total_sgst: str
    total_gst: str
    total_incl_gst: str
    gst_paid_by_state: str = Field(
        default="0.00",
        description="AP: the half of the GST the state pays. The farmer's share leaves it out, "
                    "so subsidy + farmer share + this = the total incl GST (FS-063).")


class JantriOut(BaseModel):
    regular: str = Field(description="The scheme's unit cost for this area, four decimals. "
                                     "For AP drip, the portal's guided cost (FS-063).")
    regular_with_sump: str = Field(description="Plus the sump rate times the area (rule 9).")
    regular_for_cap: str = Field(
        description="What the subsidy is actually capped on: the figure above, pro-rated for a "
                    "Mini Sprinkler block below 0.2 Ha. Equal to `regular_with_sump` everywhere "
                    "else. This is the unit cost the scheme's own sheet prints.")
    seven_year: str | None = Field(description="Null when the area is outside the window.")
    add_ons: str = Field(default="0.00", description="RJ: the filter add-ons on the unit cost.")
    deductions: str = Field(default="0.00",
                            description="RJ: the existing head unit and PVC deductions.")


class CategoryOut(BaseModel):
    code: str
    name: str
    pct: str = Field(description="The category's percentage, as the scheme prints it.")
    variant: Literal["regular", "seven_year"]
    applicable: bool
    reason: str | None = Field(description="Why a row does not apply. Null when it does.")
    subsidy: str
    farmer_share: str
    subsidy_pct: str = Field(description="Subsidy over cost, as a percentage with two decimals.")
    gsdma_farmer_share: str | None = Field(
        description="Mini Sprinkler up to 2 Ha only; null elsewhere.")


class CropOut(BaseModel):
    crop: str | None
    inter_crop: str | None
    area: str
    lateral_spacing_designed: str
    lateral_spacing_standard: str
    lateral_spacing_for_subsidy: str
    blocks: Blocks
    jantri: JantriOut
    categories: list[CategoryOut]
    warnings: list[str]


class SprinklerLineOut(BaseModel):
    component: str
    description: str
    uom: str
    qty: str
    rate: str
    amount: str


class SprinklerOut(BaseModel):
    pipe_size_mm: int = Field(description="75 up to 2.0 Ha, 90 from 2.01 (rule 19).")
    nozzle: Nozzle
    lines: list[SprinklerLineOut]
    dbt_farmer_payable: str = Field(
        description="The field unit with its GST. The workbook computes it; what it is for is "
                    "still the client's question (GAP-077).")


class MastersOut(BaseModel):
    as_of: str
    unit_cost_as_of: str | None = Field(
        default=None, description="FS-119: the day the unit cost tables used started, a `date` of "
                                  "GET /subsidy/unit-cost-dates. Null for AP drip, which has no "
                                  "table, and on a calculation stored before FS-119.")
    formula_version: str
    regular_matrix_id: str | None = Field(
        description="The unit cost table used; null for AP drip, which has none (FS-063).")
    seven_year_matrix_id: str | None = Field(
        description="The 7-year table used; the regular table's id for a state with none; null "
                    "for AP drip (FS-063).")
    quantity_matrix_id: str | None


class TotalOut(BaseModel):
    blocks: Blocks


class CalculateResponse(BaseModel):
    system_type: SystemType
    scheme: str
    masters: MastersOut
    crops: list[CropOut]
    total: TotalOut
    sprinkler: SprinklerOut | None
    warnings: list[str]


# ── the lookups ──────────────────────────────────────────────────────────────

class CropItem(BaseModel):
    crop: str
    standard_spacing: str


class CategoryItem(BaseModel):
    code: str
    name: str
    pct: str
    variant: Literal["regular", "seven_year"]
    gsdma_pct: str | None


class UnitCostTable(BaseModel):
    variant: Literal["regular", "seven_year"]
    source: str | None = Field(description="The name typed when the table was entered.")


class UnitCostDate(BaseModel):
    date: str = Field(description="Send it as `unit_cost_as_of`.")
    current: bool = Field(description="True on the newest: the tables in force today.")
    tables: list[UnitCostTable] = Field(
        description="The tables that start on this date. One not listed is the earlier table, "
                    "still in force.")


class SystemConfig(BaseModel):
    system_type: SystemType
    has_head_unit: bool
    supports_group: bool
    crop_count_max: int
    spacing_rule: str
    seven_year_spacing_floor: str | None
    quantity_source: str
    formula_version: str
    sprinkler_areas: list[str] | None = Field(
        description="The tabulated areas a Sprinkler quotation may use. Null for the other two "
                    "systems, which accept any area.")
    pipeline: str = Field(default="full_abcdefg", description="The calculation model (FS-056).")
    cap_mode: str = Field(default="ggrc", description="ggrc, incl_gst or unit_cost_only (FS-056).")
    inputs: list[str] = Field(default_factory=list,
                              description="The optional request fields this system needs.")
    spacing_labels: list[str] = Field(default_factory=list,
                                      description="The spacing labels a label-table system takes.")


class ConfigOut(BaseModel):
    scheme: str
    as_of: str
    systems: list[SystemConfig]
    parameters: dict[str, str]


Area = Annotated[Decimal, Field(gt=0)]
