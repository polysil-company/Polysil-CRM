"""The rows of Rajasthan's printed drip and mini sprinkler quotation (FS-116).

The client's sheet is one itemised quotation in sections A to D with 5 % GST, and a
second page with the subsidy and the farmer's share. The sprinkler prints through
`up_print.py`: its workbook is UP's sheet.

GST, the grand total, the subsidy and the share print in whole rupees. Each is worked
from the exact figure and rounded once: the stored paise would round a second time and
move a rupee.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from api.domain.subsidy.ggrc_print import (
    ItemRow,
    PrintError,
    Rates,
    _crop_label,
    _d,
    _merged,
    _text,
    _whole,
    pct,
)
from api.domain.subsidy.money import CENT, ZERO, as_pct, round2
from api.domain.subsidy.up_print import _category

SECTIONS = (("carrier", "B", "Water carrier system"),
            ("distribution", "C", "Water distribution system"),
            ("other", "D", "Other: fittings and accessories"))
UNIT_COST_PLACES = Decimal("0.0001")      # what the record holds of the unit cost


@dataclass(frozen=True)
class Section:
    title: str
    letters: str
    items: tuple[ItemRow, ...]
    total: Decimal


@dataclass(frozen=True)
class RjSheet:
    system: str
    crop: str
    area: Decimal
    crop_spacing: str
    row_spacing: str
    unit_cost_spacing: str
    category: str
    head_unit_existing: bool
    pvc_existing: bool
    hydrocyclone_m3: Decimal
    gravel_filter_m3: Decimal
    sections: tuple[Section, ...]
    gross: Decimal
    gst_label: str
    gst: Decimal                 # whole rupees, as the three below
    total: Decimal
    subsidy: Decimal
    farmer_share: Decimal
    lines: tuple[str, ...]       # what the reader must know about the subsidy


def build(request: Mapping[str, Any], calculation: Mapping[str, Any], *, category_code: str,
          rates: Rates, held_subsidy: Decimal | None = None) -> RjSheet:
    """`held_subsidy` is what a quotation holds when the scheme's figure is above its cost.
    Raises `PrintError` when a figure is missing or the stored ones do not agree."""
    try:
        return _build(request, calculation, category_code, rates, held_subsidy)
    except (KeyError, TypeError, AttributeError) as exc:
        raise PrintError(f"{type(exc).__name__}: {exc}") from exc


def rupee(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1), rounding=ROUND_HALF_UP)


def _amount(lines: Any) -> Decimal:
    return sum((_d(ln.get("rate")) * _d(ln.get("qty")) for ln in lines), ZERO)


def _build(request: Mapping[str, Any], calculation: Mapping[str, Any], category_code: str,
           rates: Rates, held_subsidy: Decimal | None) -> RjSheet:
    done, asked = list(calculation.get("crops") or []), list(request.get("crops") or [])
    if len(done) != 1 or len(asked) != 1:
        raise PrintError("an RJ sheet has exactly one crop")
    crop, design = done[0], asked[0]
    stored = _whole(calculation["total"]["blocks"], "the total")
    area = _d(crop["area"])
    row = next((c for c in crop.get("categories") or [] if c.get("code") == category_code), None)
    if row is None or row.get("subsidy") is None or row.get("farmer_share") is None:
        raise PrintError(f"no figures for the category {category_code}")
    subsidy, whole = _d(row["subsidy"]), _d(stored["total_incl_gst"])
    if _d(row["farmer_share"]) != max(whole - subsidy, ZERO):
        raise PrintError("the farmer's share is not the total less the subsidy")
    # the page has no row for an installation, an inspection or a sump: a record that holds
    # one was calculated under another state's rules (code review F-1)
    if abs(_d(stored["a_plus_b"]) + _d(stored["total_gst"]) - whole) > CENT:
        raise PrintError("the gross and the GST do not make the total")

    head, field = list(request.get("head_lines") or []), list(design.get("lines") or [])
    gross = _amount([*head, *field])
    if round2(gross) != _d(stored["a_plus_b"]):
        gross = _d(stored["a_plus_b"])
    gst, label = _d(stored["total_gst"]), "GST"
    total = rupee(whole)
    if rates.gst is not None and abs(round2(gross * rates.gst) - gst) <= CENT:
        gst, label = gross * rates.gst, f"GST{pct(rates.gst)}"
        total = rupee(gross + gst)

    jantri = crop["jantri"]
    # the stored unit cost has four decimals: a repeating one is a hair under the exact half
    exact = (_d(jantri["regular_for_cap"]) * as_pct(_d(row["pct"]))).quantize(
        UNIT_COST_PLACES, rounding=ROUND_HALF_UP)
    paid = rupee(exact if round2(exact) == subsidy else subsidy)
    return RjSheet(
        system=str(calculation["system_type"]), crop=_crop_label(crop, 0, many=False), area=area,
        crop_spacing=_text(design.get("crop_spacing")),
        row_spacing=_text(crop.get("lateral_spacing_designed")),
        unit_cost_spacing=_text(request.get("spacing_label")), category=_category(row),
        head_unit_existing=bool(request.get("head_unit_existing")),
        pvc_existing=bool(request.get("pvc_existing")),
        hydrocyclone_m3=_d(request.get("hydrocyclone_m3")),
        gravel_filter_m3=_d(request.get("gravel_filter_m3")),
        sections=(Section("Head control unit", "A", tuple(_merged([head])),
                          _d(stored["head_unit"])), *_field(field, _d(stored["field_unit"]))),
        gross=_d(stored["a_plus_b"]), gst_label=label, gst=rupee(gst),
        total=total,
        subsidy=paid, farmer_share=max(total - paid, ZERO),
        lines=_lines(request, jantri, area, subsidy, whole, total, held_subsidy))


def _field(lines: list[Mapping[str, Any]], stored: Decimal) -> tuple[Section, ...]:
    """B, C and D when every printed item says which, and they make the stored field unit.
    Otherwise one group: a half-grouped design never prints a false sub-total (EC-11)."""
    used = [ln for ln in lines if _d(ln.get("qty"))]
    known = {code for code, _, _ in SECTIONS}
    if used and all(ln.get("section") in known for ln in used) and round2(_amount(used)) == stored:
        groups = [(letter, title, [ln for ln in used if ln["section"] == code])
                  for code, letter, title in SECTIONS]
        return tuple(Section(title, letter, tuple(_merged([group])), round2(_amount(group)))
                     for letter, title, group in groups)
    return (Section("Water carrier, distribution, fittings and accessories", "B+C+D",
                    tuple(_merged([used])), stored),)


def _lines(request: Mapping[str, Any], jantri: Mapping[str, Any], area: Decimal, subsidy: Decimal,
           whole: Decimal, total: Decimal, held: Decimal | None) -> tuple[str, ...]:
    out = []
    if _d(jantri["regular"]) == 0:
        # GAP-702: the filters alone can still give a subsidy here
        out.append(f"The scheme's table has no unit cost for {area.normalize():f} Ha.")
    elif _d(jantri["regular_for_cap"]) == 0:
        out.append("The deductions for existing equipment take all of the unit cost, "
                   "so the subsidy is 0.")
    if request.get("head_unit_existing") or request.get("pvc_existing"):
        # the signed sheet shows the figure, 0 too. The unit cost can be smaller than it
        # (FS-116 code review F-2)
        out += _existing(request, _d(jantri.get("deductions")))
    if held is not None and held != subsidy:
        # GAP-458
        shown = total if held == whole else rupee(held)
        out.append(f"The quotation holds the subsidy to the cost: Rs. {_grouped(shown)}.")
    return tuple(out)


def _existing(request: Mapping[str, Any], off: Decimal) -> list[str]:
    """What came off, and the pipes it came from (FS-117). `off` is stored to the paisa."""
    said = "Deduction for existing equipment: Rs. "
    pipes = [(p, _d(p["qty"]), _d(p["rate"])) for p in request.get("existing_pvc") or []]
    pipes = [row for row in pipes if row[1] > 0]
    if not request.get("pvc_existing"):
        return [f"{said}{_grouped(rupee(off))}."]
    if not pipes:
        standard = ["The existing PVC is at the scheme's standard figure."] if off > 0 else []
        return [f"{said}{_grouped(rupee(off))}.", *standard]
    pvc = round2(sum((qty * rate for _, qty, rate in pipes), ZERO))
    parts = (f" (head unit {_paise(off - pvc)}, PVC {_paise(pvc)})"
             if request.get("head_unit_existing") else "")
    listed = "; ".join(f"{p['size_mm']} mm, {qty.normalize():f} m at Rs. {_paise(rate)}"
                       for p, qty, rate in pipes)
    return [f"{said}{_paise(off)}{parts}.", f"Existing PVC: {listed}."]


def _paise(value: Decimal) -> str:
    """12,34,567.50"""
    whole, paise = f"{round2(value):.2f}".split(".")
    return f"{_grouped(Decimal(whole))}.{paise}"


def _grouped(rupees: Decimal) -> str:
    """12,34,567"""
    digits = f"{rupees:f}"
    head, tail = digits[:-3], digits[-3:]
    pairs = [head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1]
    return ",".join([*pairs, tail])
