"""The rows of the printed GGRC Quotation Summary and Quotation A (FS-114).

Built from a stored calculation and the design it was made from, both as the JSON
the record holds. A stored figure prints as stored. Five figures are worked out here
(rule 2), and nothing else: a line's amount, the full head unit's sub-total, the GST
on the head and on the field sub-totals, the installation with its GST, and the cost
per hectare. Each stays exact until it is rounded once.

Read by key with defaults, never validated again: older designs lack later keys (E-23).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from api.domain.subsidy.money import ZERO, round2
from api.domain.subsidy.pipeline import RESIDUAL_KEYS

HUNDRED = Decimal(100)
SYSTEM_NAMES = {"drip": "Drip", "mini_sprinkler": "Mini Sprinkler", "sprinkler": "Sprinkler"}


class PrintError(Exception):
    """The stored calculation lacks a figure the sheet cannot do without."""


@dataclass(frozen=True)
class Rates:
    """The scheme's percentages on the calculation's date, as fractions. None: not
    readable, and the label prints without it (rule 5)."""
    material_half: Decimal | None = None
    service_half: Decimal | None = None
    insurance: Decimal | None = None
    inspection: Decimal | None = None
    inspection_floor: Decimal | None = None
    gst: Decimal | None = None      # RJ: the whole GST rate on the items


@dataclass(frozen=True)
class CropColumn:
    label: str
    area: Decimal
    crop_spacing: str
    lateral_spacing: str


@dataclass(frozen=True)
class SummaryRow:
    letter: str
    label: str
    per_ha: Decimal
    crops: tuple[Decimal, ...]
    total: Decimal
    strong: bool = False


@dataclass(frozen=True)
class ShareRow:
    label: str
    category: str
    subsidy: Decimal
    farmer_share: Decimal
    sump: Decimal
    rounding: Decimal
    total: Decimal


@dataclass(frozen=True)
class ItemRow:
    """`cells` holds (quantity, amount) per crop, None where the crop has none. A head
    unit item belongs to the whole unit, so it has no cells."""
    description: str
    uom: str
    rate: Decimal
    cells: tuple[tuple[Decimal, Decimal] | None, ...]
    qty: Decimal
    amount: Decimal


@dataclass(frozen=True)
class MoneyRow:
    label: str
    crops: tuple[Decimal, ...] | None
    total: Decimal
    strong: bool = False


@dataclass(frozen=True)
class AreaRow:
    """A charge per hectare: installation, sump."""
    label: str
    rate: Decimal
    amounts: tuple[Decimal, ...]
    total: Decimal


@dataclass(frozen=True)
class QuotationA:
    has_head: bool
    head: tuple[ItemRow, ...]
    head_sums: tuple[MoneyRow, ...]
    head_share: MoneyRow | None
    field: tuple[ItemRow, ...]
    field_sums: tuple[MoneyRow, ...]
    a_plus_b: MoneyRow
    education: MoneyRow | None
    installation: AreaRow | None
    installation_sums: tuple[MoneyRow, ...]
    sump: AreaRow | None


@dataclass(frozen=True)
class Sheet:
    system: str
    crops: tuple[CropColumn, ...]
    total_area: Decimal
    summary: tuple[SummaryRow, ...]
    shares: tuple[ShareRow, ...]
    share_total: ShareRow
    show_sump: bool
    show_rounding: bool
    quotation_a: QuotationA


def _d(value: Any) -> Decimal:
    if value in (None, ""):
        return ZERO
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise PrintError(f"not a number: {value!r}") from exc


def pct(rate: Decimal | None) -> str:
    """` @ 2.5%`, or nothing when the rate is not readable."""
    return "" if rate is None else f" @ {(rate * HUNDRED).normalize():f}%"


def ha(area: Decimal) -> str:
    """An area as the sheets show it: `2`, `0.405`."""
    return f"{area.normalize():f}"


def _text(value: Any) -> str:
    """One line: two of the workbook's own item names carry a line break."""
    return " ".join(str(value or "").split())


def _crop_label(crop: Mapping[str, Any], at: int, many: bool) -> str:
    name = " + ".join(x for x in (_text(crop.get("crop")), _text(crop.get("inter_crop"))) if x)
    return name or (f"Crop {at + 1}" if many else "")


def build(request: Mapping[str, Any], calculation: Mapping[str, Any], *, category_code: str,
          rates: Rates) -> Sheet:
    """Raises `PrintError` when a figure the sheet prints is missing. A signed sheet never
    shows 0.00 for a figure nobody has (code review F-4)."""
    try:
        return _build(request, calculation, category_code, rates)
    except (KeyError, TypeError, AttributeError) as exc:
        # a null or a missing entry in an old or hand-edited record
        raise PrintError(f"{type(exc).__name__}: {exc}") from exc


def _whole(blocks: Mapping[str, Any], where: str) -> Mapping[str, Any]:
    missing = [k for k in RESIDUAL_KEYS if blocks.get(k) in (None, "")]
    if missing:
        raise PrintError(f"{where} has no {', '.join(missing)}")
    return blocks


def _build(request: Mapping[str, Any], calculation: Mapping[str, Any], category_code: str,
           rates: Rates) -> Sheet:
    system = str(calculation.get("system_type") or request.get("system_type") or "")
    done = list(calculation.get("crops") or [])
    asked = list(request.get("crops") or [])
    total = _whole(calculation["total"]["blocks"], "the total")
    blocks = [_whole(c["blocks"], f"crop {i + 1}") for i, c in enumerate(done)]
    areas = [_d(c["area"]) for c in done]
    if not done or len(asked) != len(done) or sum(areas, ZERO) <= 0:
        raise PrintError("the calculation and its design do not match")

    many = len(done) > 1
    crops = tuple(CropColumn(_crop_label(c, i, many), areas[i], _text(asked[i].get("crop_spacing")),
                             _text(c.get("lateral_spacing_designed")))
                  for i, c in enumerate(done))
    area = sum(areas, ZERO)
    shares = tuple(_share(c, crops[i].label, category_code) for i, c in enumerate(done))
    share_total = _share_total(shares, _d(total["total_incl_gst"]))
    rows = [*shares, share_total]
    return Sheet(
        system=system, crops=crops, total_area=area,
        summary=_summary(system, request, blocks, total, area, rates),
        shares=shares, share_total=share_total,
        show_sump=any(r.sump for r in rows), show_rounding=any(r.rounding for r in rows),
        quotation_a=_quotation_a(system, request, calculation, blocks, total, rates))


# ── the subsidy and the farmer's share ───────────────────────────────────────

def _share(crop: Mapping[str, Any], label: str, category_code: str) -> ShareRow:
    row = next((c for c in crop.get("categories") or [] if c.get("code") == category_code), None)
    if row is None or row.get("subsidy") is None or row.get("farmer_share") is None:
        raise PrintError(f"no figures for the category {category_code}")
    # categories.py `_row`: a regular share leaves the sump out, a seven-year one holds it
    sump = ZERO if row.get("variant") == "seven_year" else _d(crop["blocks"].get("sump"))
    subsidy, share = _d(row["subsidy"]), _d(row["farmer_share"])
    total = _d(crop["blocks"]["total_incl_gst"])
    return ShareRow(label, _text(row.get("name")), subsidy, share, sump,
                    total - subsidy - share - sump, total)


def _share_total(rows: Sequence[ShareRow], total: Decimal) -> ShareRow:
    subsidy = sum((r.subsidy for r in rows), ZERO)
    share = sum((r.farmer_share for r in rows), ZERO)
    sump = sum((r.sump for r in rows), ZERO)
    return ShareRow("Total", "", subsidy, share, sump, total - subsidy - share - sump, total)


# ── the summary ──────────────────────────────────────────────────────────────

def _floored(total: Mapping[str, Any], rates: Rates) -> bool:
    floor = rates.inspection_floor
    return floor is not None and floor > 0 and _d(total.get("inspection")) == floor


def _summary(system: str, request: Mapping[str, Any], blocks: Sequence[Mapping[str, Any]],
             total: Mapping[str, Any], area: Decimal, rates: Rates) -> tuple[SummaryRow, ...]:
    def row(letter: str, label: str, key: str, *, per_ha: Decimal | None = None,
            strong: bool = False) -> SummaryRow:
        whole = _d(total.get(key))
        return SummaryRow(letter, label, round2(whole / area) if per_ha is None else per_ha,
                          tuple(_d(b.get(key)) for b in blocks), whole, strong)

    def gst(key: str, rate: Decimal | None) -> list[SummaryRow]:
        return [row("", f"CGST{pct(rate)}", f"cgst_{key}"),
                row("", f"SGST{pct(rate)}", f"sgst_{key}")]

    material, service = rates.material_half, rates.service_half
    checked = f"MIS Inspection Charge{pct(rates.inspection)}"
    least = f", minimum Rs. {rates.inspection_floor:.0f}" if _floored(total, rates) else ""
    tail = [row("", "Total CGST", "total_cgst"), row("", "Total SGST", "total_sgst"),
            row("", "Total GST", "total_gst")]

    if system == "sprinkler":
        return (row("A", "Field Unit Cost (A)", "field_unit", strong=True), *gst("ab", material),
                row("", "Total Amount of Field Unit", "total_abc_gst", strong=True),
                # the workbook's Q24 is the charge itself, not divided
                row("B", f"{checked} on A{least} (B)", "inspection",
                    per_ha=_d(total.get("inspection"))),
                *gst("e", service),
                row("", "Cost of SIS (A+B)", "cost_excl_gst", strong=True), *tail,
                row("", "Total Cost of SIS including GST", "total_incl_gst", strong=True))

    install, sump = _rate(request, "installation"), _rate(request, "sump")
    education = _d(total.get("education"))
    return (
        row("A", "Head Unit Cost", "head_unit"), row("B", "Field Unit Cost", "field_unit"),
        row("A+B", "Total Amount of (A+B)", "a_plus_b", strong=True), *gst("ab", material),
        row("C", "Installation Charges", "installation", per_ha=install), *gst("c", material),
        row("", "Total of (A+B+C+GST)", "total_abc_gst", strong=True),
        row("D", f"Insurance{pct(rates.insurance)} of (A+B+C+GST) for 1 year for MIS and farmer",
            "insurance"), *gst("d", service),
        row("E", f"{checked} of (A+B){least}", "inspection"), *gst("e", service),
        # Drip 'Quo Summary'!H34 = K34, the amount itself; Mini H34 divides it
        row("F", "Farmer Education and Training, no GST", "education",
            per_ha=education if system == "drip" else None),
        row("G", "Sump" if _d(total.get("sump")) else "No Sump", "sump", per_ha=sump),
        row("", "Cost of MIS (A+B+C+D+E+F+G)", "cost_excl_gst", strong=True), *tail,
        row("", "Total Cost of MIS including GST", "total_incl_gst", strong=True))


def _rate(request: Mapping[str, Any], what: str) -> Decimal | None:
    """The rate per hectare as asked. The stored amount is rounded, so dividing it by
    the area can give another rate (plan review S-2). None: not held, so divide."""
    value = (request.get("installation_rate_per_ha") if what == "installation"
             else (request.get("sump") or {}).get("rate_per_ha", "0"))
    return None if value is None else _d(value)


# ── Quotation A ──────────────────────────────────────────────────────────────

def _merged(per_crop: Sequence[Sequence[Mapping[str, Any]]]) -> list[ItemRow]:
    """One row per item, unit and rate, in the order first met. Repeats add up; a
    different rate is another row, never an average. No quantity, no row."""
    held: dict[tuple[str, str, Decimal], tuple[str, str, list[Decimal]]] = {}
    for at, lines in enumerate(per_crop):
        for line in lines:
            qty = _d(line.get("qty"))
            if not qty:
                continue
            name, uom = _text(line.get("description")), _text(line.get("uom"))
            rate = _d(line.get("rate"))
            key = (str(line.get("product_id") or name).lower(), uom.lower(), rate)
            if key not in held:
                held[key] = (name, uom, [ZERO] * len(per_crop))
            held[key][2][at] += qty
    out = []
    for (_, _, rate), (name, uom, qtys) in held.items():
        whole = sum(qtys, ZERO)
        out.append(ItemRow(name, uom, rate,
                           tuple((q, round2(q * rate)) if q else None for q in qtys),
                           whole, round2(whole * rate)))
    return out


def _taxed(label: str, subs: Sequence[Decimal] | None, sub: Decimal, exact: Decimal, rates: Rates,
           total: Mapping[str, Any]) -> tuple[MoneyRow, ...]:
    """A sub-total with its GST. The total is the sum of the three printed figures."""
    rate = rates.material_half
    if rate is None:                                       # rule 2a
        base = _d(total.get("a_plus_b"))
        rate_used = _d(total.get("cgst_ab")) / base if base else ZERO
    else:
        rate_used = rate
    each = None if subs is None else tuple(round2(s * rate_used) for s in subs)
    whole = round2(exact * rate_used)
    return (MoneyRow(f"CGST{pct(rate)}", each, whole), MoneyRow(f"SGST{pct(rate)}", each, whole),
            MoneyRow(label, None if subs is None or each is None
                     else tuple(s + 2 * g for s, g in zip(subs, each, strict=True)),
                     sub + 2 * whole, strong=True))


def _quotation_a(system: str, request: Mapping[str, Any], calculation: Mapping[str, Any],
                 blocks: Sequence[Mapping[str, Any]], total: Mapping[str, Any],
                 rates: Rates) -> QuotationA:
    def stored(label: str, key: str, *, strong: bool = False) -> MoneyRow:
        return MoneyRow(label, tuple(_d(b.get(key)) for b in blocks), _d(total.get(key)), strong)

    if system == "sprinkler":
        lines = calculation["sprinkler"]["lines"]
        if not lines:
            raise PrintError("the sprinkler has no items")
        items = []
        for ln in lines:
            qty, amount = _d(ln.get("qty")), _d(ln.get("amount"))
            if qty:
                items.append(ItemRow(_text(ln.get("description")), _text(ln.get("uom")),
                                     _d(ln.get("rate")), ((qty, amount),), qty, amount))
        half = pct(rates.material_half)
        return QuotationA(
            has_head=False, head=(), head_sums=(), head_share=None, field=tuple(items),
            field_sums=(stored("Sub-total (A)", "field_unit", strong=True),
                        stored(f"CGST{half}", "cgst_ab"), stored(f"SGST{half}", "sgst_ab"),
                        stored("Total field unit cost with GST", "total_abc_gst", strong=True)),
            a_plus_b=stored("Total (A)", "a_plus_b", strong=True), education=None,
            installation=None, installation_sums=(), sump=None)

    head_lines = list(request.get("head_lines") or [])
    exact = sum((_d(ln.get("rate")) * _d(ln.get("qty")) for ln in head_lines), ZERO)
    head = tuple(ItemRow(i.description, i.uom, i.rate, (), i.qty, i.amount)
                 for i in _merged([head_lines]))
    head_sub = round2(exact)
    # FS-118 rule 13: only a unit shared with other farmers names the areas
    own = sum((_d(c.get("area")) for c in calculation["crops"]), ZERO)
    group = _d(request.get("group_total_area"))
    shared = f" ({ha(own)} of {ha(group)} Ha)" if group > own else ""
    field_subs = tuple(_d(b.get("field_unit")) for b in blocks)
    field_sub = _d(total.get("field_unit"))

    installation = sump = None
    installation_sums: tuple[MoneyRow, ...] = ()
    amount = _d(total.get("installation"))
    if amount:
        installation = AreaRow("Installation Charges (C)",
                               _rate(request, "installation") or ZERO,
                               tuple(_d(b.get("installation")) for b in blocks), amount)
        half = pct(rates.material_half)
        installation_sums = (
            stored(f"CGST{half}", "cgst_c"), stored(f"SGST{half}", "sgst_c"),
            MoneyRow("Installation with GST",
                     tuple(_d(b.get("installation")) + _d(b.get("cgst_c")) + _d(b.get("sgst_c"))
                           for b in blocks),
                     amount + _d(total.get("cgst_c")) + _d(total.get("sgst_c")), strong=True))
    if _d(total.get("sump")):
        sump = AreaRow("Sump (G)", _rate(request, "sump") or ZERO,
                       tuple(_d(b.get("sump")) for b in blocks), _d(total.get("sump")))
    return QuotationA(
        has_head=True, head=head,
        head_sums=(MoneyRow("Sub-total, full head unit", None, head_sub, strong=True),
                   *_taxed("Total head unit cost with GST", None, head_sub, exact, rates, total)),
        head_share=stored(f"Share by area{shared}, without GST (A)", "head_unit", strong=True),
        field=tuple(_merged([list(c.get("lines") or []) for c in request.get("crops") or []])),
        field_sums=(MoneyRow("Sub-total (B)", field_subs, field_sub, strong=True),
                    *_taxed("Total field unit cost with GST", field_subs, field_sub, field_sub,
                            rates, total)),
        a_plus_b=stored("Sub-total (A+B)", "a_plus_b", strong=True),
        education=(stored("Farmer Education and Training, no GST (F)", "education")
                   if _d(total.get("education")) else None),
        installation=installation, installation_sums=installation_sums, sump=sump)
