"""The rows of the printed UP Quotation Summary and Quotation A (FS-115).

The Gujarat sheets are `ggrc_print.py`; this one shares its row shapes and helpers and
nothing of its rules. UP has one crop, one GST row on drip and mini sprinkler, and the
sump inside the cost the subsidy is worked out on.

A stored figure prints as stored. A GST row is worked out from the exact base, rebuilt
from the design as the sheet holds it: an A+B of 100.095 is stored as 100.10, and its GST
from the stored figure is a paisa too much.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from api.domain.subsidy.ggrc_print import (
    AreaRow,
    CropColumn,
    ItemRow,
    MoneyRow,
    PrintError,
    QuotationA,
    Rates,
    SummaryRow,
    _crop_label,
    _d,
    _merged,
    _rate,
    _text,
    _whole,
    ha,
    pct,
)
from api.domain.subsidy.money import ZERO, round2

CENT = Decimal("0.01")


@dataclass(frozen=True)
class UpSheet:
    system: str
    crop: CropColumn
    sharing_area: Decimal
    pipe_size_mm: int | None
    summary: tuple[SummaryRow, ...]
    category: str
    unit_cost: Decimal
    subsidy: Decimal
    farmer_share: Decimal
    total: Decimal
    note: str
    quotation_a: QuotationA


@dataclass(frozen=True)
class _Bases:
    """A+B, C and E before rounding, or the stored figure where they do not match."""
    head: Decimal
    a_plus_b: Decimal
    installation: Decimal
    checked: Decimal        # what the inspection rate is taken on
    inspection: Decimal


def build(request: Mapping[str, Any], calculation: Mapping[str, Any], *, category_code: str,
          rates: Rates) -> UpSheet:
    """Raises `PrintError` when a figure is missing, or when the subsidy and the share do
    not make the total: a record calculated under another scheme's rules."""
    try:
        return _build(request, calculation, category_code, rates)
    except (KeyError, TypeError, AttributeError) as exc:
        raise PrintError(f"{type(exc).__name__}: {exc}") from exc


def _build(request: Mapping[str, Any], calculation: Mapping[str, Any], category_code: str,
           rates: Rates) -> UpSheet:
    done, asked = list(calculation.get("crops") or []), list(request.get("crops") or [])
    if len(done) != 1 or len(asked) != 1:
        raise PrintError("a UP sheet has exactly one crop")
    crop, system = done[0], str(calculation["system_type"])
    total = _whole(calculation["total"]["blocks"], "the total")
    area = _d(crop["area"])
    if area <= 0:
        raise PrintError("the crop has no area")

    row = next((c for c in crop.get("categories") or [] if c.get("code") == category_code), None)
    if row is None or row.get("subsidy") is None or row.get("farmer_share") is None:
        raise PrintError(f"no figures for the category {category_code}")
    subsidy, share, whole = _d(row["subsidy"]), _d(row["farmer_share"]), _d(total["total_incl_gst"])
    if subsidy + share != whole:
        raise PrintError("the subsidy and the farmer's share do not make the total")
    held = crop["jantri"]["regular_for_cap"]
    if held in (None, ""):
        raise PrintError("no unit cost")
    unit_cost = round2(_d(held))

    group = _d(request.get("group_total_area")) or area
    sprinkler = system == "sprinkler"
    size = calculation["sprinkler"]["pipe_size_mm"] if sprinkler else None
    if sprinkler:
        summary = _sprinkler_summary(total, area, rates)
        quotation_a = _sprinkler_a(calculation, total, rates)
    else:
        bases = _bases(request, total, area, group, rates)
        summary = _summary(total, bases, rates)
        charged = next(i for i, r in enumerate(summary) if r.letter == "C")
        quotation_a = _quotation_a(request, total, bases.head, area, group, summary[charged + 1])
    return UpSheet(
        system=system,
        crop=CropColumn(_crop_label(crop, 0, many=False), area, _text(asked[0].get("crop_spacing")),
                        "" if sprinkler else _text(crop.get("lateral_spacing_designed"))),
        sharing_area=group, pipe_size_mm=size, summary=summary,
        category=_category(row), unit_cost=unit_cost, subsidy=subsidy, farmer_share=share,
        total=whole, note=_no_unit_cost(size, area) if unit_cost == 0 else "",
        quotation_a=quotation_a)


def _category(row: Mapping[str, Any]) -> str:
    """The stored name, with the percent used when the name does not hold it."""
    name, used = _text(row.get("name")), _d(row.get("pct"))
    if used in [Decimal(n) for n in re.findall(r"\d+(?:\.\d+)?", name)]:
        return name
    return f"{name}, {used.normalize():f}%"


def _no_unit_cost(size: int | None, area: Decimal) -> str:
    # GAP-699: whether such a sheet should print at all is the client's to say
    at = f"{area.normalize():f} Ha"
    if size is None:
        return f"The unit cost for {at} and this spacing works out to 0, so the subsidy is 0."
    return f"The scheme's table has no unit cost for {size} mm at {at}, so the subsidy is 0."


# ── drip and mini sprinkler ──────────────────────────────────────────────────

def _bases(request: Mapping[str, Any], total: Mapping[str, Any], area: Decimal, group: Decimal,
           rates: Rates) -> _Bases:
    def amount(lines: Any) -> Decimal:
        return sum((_d(ln.get("rate")) * _d(ln.get("qty")) for ln in lines or []), ZERO)

    def exact(value: Decimal, key: str) -> Decimal:
        return value if round2(value) == _d(total[key]) else _d(total[key])

    head = amount(request.get("head_lines"))
    a_plus_b = exact(head * area / group + amount(request["crops"][0].get("lines")), "a_plus_b")
    sump = (_rate(request, "sump") or ZERO) * area
    checked = a_plus_b + sump
    inspection = checked * (rates.inspection or ZERO)
    return _Bases(head, a_plus_b,
                  exact((_rate(request, "installation") or ZERO) * area, "installation"), checked,
                  exact(max(inspection, rates.inspection_floor or ZERO), "inspection"))


def _charged(half: Decimal | None, total: Mapping[str, Any],
             *rows: tuple[Decimal, str]) -> Decimal | None:
    """The rate, when it gives the stored GST of every row that uses it. A rate revised
    since the calculation, or one not held, is None: its rows print the stored GST and no
    percent (plan review S-1, code review F-4)."""
    if half is None or any(abs(round2(base * 2 * half) - _stored_gst(total, key)) > CENT
                           for base, key in rows):
        return None
    return half


def _stored_gst(total: Mapping[str, Any], key: str) -> Decimal:
    return _d(total[f"cgst_{key}"]) + _d(total[f"sgst_{key}"])


def _checked(rates: Rates, base: Decimal, total: Mapping[str, Any]) -> str:
    """The rule prints only when it gives the stored charge (code review F-1). The sump is
    in its base (the client's F62), so the label names it when there is one (F-2)."""
    rate, floor = rates.inspection or ZERO, rates.inspection_floor or ZERO
    if abs(round2(max(base * rate, floor)) - _d(total["inspection"])) > CENT:
        return "MIS Inspection Charge"
    least = f" or Rs. {floor:.0f}, whichever is higher" if floor else ""
    return f"MIS Inspection Charge{pct(rate)} of ({'A+B+G' if _d(total['sump']) else 'A+B'}){least}"


def _summary(total: Mapping[str, Any], bases: _Bases, rates: Rates) -> tuple[SummaryRow, ...]:
    def row(letter: str, label: str, value: Decimal, strong: bool = False) -> SummaryRow:
        return SummaryRow(letter, label, ZERO, (), value, strong)

    def held(key: str) -> Decimal:
        return _d(total[key])

    def gst(base: Decimal, half: Decimal | None, key: str) -> SummaryRow:
        if half is None:
            return row("", "GST", _stored_gst(total, key))
        return row("", f"GST{pct(2 * half)}", round2(base * 2 * half))

    material = _charged(rates.material_half, total, (bases.a_plus_b, "ab"),
                        (bases.installation, "c"))
    service = _charged(rates.service_half, total, (held("insurance"), "d"), (bases.inspection, "e"))
    with_gst = (held("a_plus_b") + _stored_gst(total, "ab") if material is None
                else round2(bases.a_plus_b * (1 + 2 * material)))
    insured = rates.insurance
    if insured is not None:
        worked = round2(held("total_abc_gst") * insured)
        insured = insured if abs(worked - held("insurance")) <= CENT else None
    return (
        row("A+B", "Total Amount of (A+B)", held("a_plus_b"), True),
        gst(bases.a_plus_b, material, "ab"),
        row("", "Total with GST", with_gst, True),
        row("C", "Installation Charges", held("installation")),
        gst(bases.installation, material, "c"),
        row("", "Total of (A+B+C+GST)", held("total_abc_gst"), True),
        row("D", f"Insurance{pct(insured)} of (A+B+C+GST) for 1 year for MIS and farmer",
            held("insurance")), gst(held("insurance"), service, "d"),
        row("E", _checked(rates, bases.checked, total), held("inspection")),
        gst(bases.inspection, service, "e"),
        row("F", "Farmer Education and Training, no GST", held("education")),
        row("G", "Sump" if held("sump") else "No Sump", held("sump")),
        row("", "Cost of MIS (A+B+C+D+E+F+G)", held("cost_excl_gst"), True),
        row("", "Total GST", held("total_gst")),
        row("", "Total Cost of MIS including GST", held("total_incl_gst"), True))


def _money(label: str, value: Decimal, strong: bool = False) -> MoneyRow:
    return MoneyRow(label, None, value, strong)


def _quotation_a(request: Mapping[str, Any], total: Mapping[str, Any], head: Decimal,
                 area: Decimal, group: Decimal, installation_gst: SummaryRow) -> QuotationA:
    def per_ha(label: str, key: str) -> AreaRow | None:
        amount = _d(total[key])
        return AreaRow(label, _rate(request, key) or ZERO, (amount,), amount) if amount else None

    full, share = round2(head), _d(total["head_unit"])
    alone = full == share
    installation = per_ha("Installation Charges (C)", "installation")
    # FS-118 rule 12: the summary's own GST row, so the two pages agree
    sums = () if installation is None else (
        _money(installation_gst.label, installation_gst.total),
        _money("Installation with GST", installation.total + installation_gst.total, True))
    return QuotationA(
        has_head=True, head=_items(request.get("head_lines")),
        head_sums=(_money(f"Sub-total Head Unit{' (A)' if alone else ', full'}", full, True),),
        head_share=None if alone else _money(
            f"Share of the head unit by area, {ha(area)} of {ha(group)} Ha (A)", share, True),
        field=_items(request["crops"][0].get("lines")),
        field_sums=(_money("Sub-total Field Unit (B)", _d(total["field_unit"]), True),),
        a_plus_b=_money("Head Unit + Field Unit (A+B) without GST", _d(total["a_plus_b"]), True),
        education=(_money("Farmer Education and Training, no GST (F)", _d(total["education"]))
                   if _d(total["education"]) else None),
        installation=installation, installation_sums=sums,
        sump=per_ha("Sump (G)", "sump"))


def _items(lines: Any) -> tuple[ItemRow, ...]:
    return tuple(_merged([list(lines or [])]))


# ── sprinkler ────────────────────────────────────────────────────────────────

def _sprinkler_summary(total: Mapping[str, Any], area: Decimal,
                       rates: Rates) -> tuple[SummaryRow, ...]:
    def row(letter: str, label: str, key: str, strong: bool = False) -> SummaryRow:
        value = _d(total[key])
        return SummaryRow(letter, label, round2(value / area), (), value, strong)

    a_plus_b = _d(total["a_plus_b"])
    material = pct(_charged(rates.material_half, total, (a_plus_b, "ab")))
    service = pct(_charged(rates.service_half, total, (_d(total["inspection"]), "e")))
    return (
        row("A", "Head Unit Cost", "head_unit"), row("B", "Field Unit Cost", "field_unit"),
        row("A+B", "Total Amount (A+B)", "a_plus_b", True),
        row("", f"CGST{material}", "cgst_ab"), row("", f"SGST{material}", "sgst_ab"),
        row("C", _checked(rates, a_plus_b, total), "inspection"),
        row("", f"CGST{service}", "cgst_e"), row("", f"SGST{service}", "sgst_e"),
        row("D", "Cost of MIS (A+B+C)", "cost_excl_gst", True),
        row("", "Total CGST", "total_cgst"), row("", "Total SGST", "total_sgst"),
        row("E", "Total GST", "total_gst"),
        row("", "Total Amount of MIS including GST (D+E)", "total_incl_gst", True))


def _sprinkler_a(calculation: Mapping[str, Any], total: Mapping[str, Any],
                 rates: Rates) -> QuotationA:
    items = []
    for ln in calculation["sprinkler"]["lines"]:
        qty, amount = _d(ln["qty"]), _d(ln["amount"])
        if qty:
            items.append(ItemRow(_text(ln["description"]), _text(ln["uom"]), _d(ln["rate"]),
                                 ((qty, amount),), qty, amount))
    if not items:
        raise PrintError("the sprinkler has no items")
    half = pct(_charged(rates.material_half, total, (_d(total["a_plus_b"]), "ab")))
    return QuotationA(
        has_head=False, head=(), head_sums=(), head_share=None, field=tuple(items),
        field_sums=(_money("Sub-total", _d(total["field_unit"]), True),
                    _money(f"CGST{half} on the sub-total", _d(total["cgst_ab"])),
                    _money(f"SGST{half} on the sub-total", _d(total["sgst_ab"])),
                    _money("Total", _d(total["total_abc_gst"]), True)),
        a_plus_b=_money("Total (A+B)", _d(total["a_plus_b"]), True), education=None,
        installation=None, installation_sums=(), sump=None)
