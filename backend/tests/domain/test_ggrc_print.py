"""FS-114: the rows of the printed GGRC sheets and the page, on made-up designs.
`test_ggrc_print_golden.py` compares them with the client's own workbooks; it stays out
of the shared repository, as the samples do."""

# ruff: noqa: E501  (designs and cells inline)

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from html.parser import HTMLParser
from types import SimpleNamespace
from typing import Any

import pytest

from api.domain.subsidy.ggrc_print import ItemRow, PrintError, Rates, Sheet, SummaryRow, build
from api.domain.subsidy.pipeline import seven_block
from api.domain.subsidy.sprinkler import field_inspection
from api.domain.subsidy.types import CropInput, Line, QuotationInput
from api.schemas.subsidy import CalculateRequest
from api.services import ggrc_print as service
from api.services.subsidy import _shape
from tests.domain.subsidy_masters import masters, policy

D = Decimal
CENT = D("0.01")
AS_OF = dt.date(2026, 9, 3)
RATES = {
    "drip": Rates(D("0.025"), D("0.09"), D("0.0028"), D("0.004"), D("0")),
    "mini_sprinkler": Rates(D("0.025"), D("0.09"), D("0.0028"), D("0.004"), D("200")),
    "sprinkler": Rates(D("0.025"), D("0.09"), D("0.0028"), D("0.004"), D("200")),
}


def _stored(req: CalculateRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    """The two JSON columns, as the service would store them for this request."""
    def lines(rows: list[Any]) -> tuple[Line, ...]:
        return tuple(Line(r.description, r.uom, r.rate, r.qty) for r in rows)
    q = QuotationInput(
        req.system_type,
        tuple(CropInput(c.crop, c.inter_crop, c.area, c.crop_spacing, c.lateral_spacing,
                        lines(c.lines)) for c in req.crops),
        head_lines=lines(req.head_lines),
        sump_rate_per_ha=req.sump.rate_per_ha if req.sump else D(0),
        group_total_area=req.group_total_area,
        installation_rate_per_ha=req.installation_rate_per_ha, nozzle=req.nozzle)
    run = field_inspection if req.system_type == "sprinkler" else seven_block
    result = run(q, masters(req.system_type), policy(req.system_type))
    ids: Any = SimpleNamespace(formula_version="test", unit_cost_from=None, regular_matrix_id=None,
                               seven_year_matrix_id=None, quantity_matrix_id=None)
    return (req.model_dump(mode="json"),
            _shape(req, result, ids, AS_OF).model_dump(mode="json"))


def _sheet(req: CalculateRequest, category: str = "small_farmer",
           rates: Rates | None = None) -> Sheet:
    request, calculation = _stored(req)
    return build(request, calculation, category_code=category,
                 rates=rates or RATES[req.system_type])


def _rows(sheet: Sheet) -> dict[str, SummaryRow]:
    return {r.label: r for r in sheet.summary}


# ── made-up designs ──────────────────────────────────────────────────────────

def _crop(crop: str | None, area: str, *lines: tuple[str, str, str], **more: Any) -> dict[str, Any]:
    return {"crop": crop, "area": area, "lateral_spacing": "1.5", "crop_spacing": "1.5 x 0.5",
            "lines": [{"description": d, "uom": "Mtr.", "rate": r, "qty": q} for d, r, q in lines],
            **more}


def _design(*crops: dict[str, Any], system: str = "drip", **more: Any) -> CalculateRequest:
    return CalculateRequest.model_validate(
        {"system_type": system, "crops": list(crops), "installation_rate_per_ha": "1895.11", **more})


def _sprinkler(area: str) -> CalculateRequest:
    return CalculateRequest.model_validate({
        "system_type": "sprinkler", "nozzle": "plastic", "installation_rate_per_ha": "1895.11",
        "crops": [{"crop": "Groundnut", "area": area, "lateral_spacing": "12"}]})


HEAD = [{"description": "Filter", "uom": "Nos.", "rate": "4000.10", "qty": "1"},
        {"description": "Valve", "uom": "Nos.", "rate": "250.25", "qty": "2"},
        {"description": "Gauge", "uom": "Nos.", "rate": "99", "qty": "0"}]


def _names(rows: tuple[ItemRow, ...]) -> list[tuple[str, Decimal]]:
    return [(r.description, r.rate) for r in rows]


def test_a_shared_head_unit_prints_whole_and_then_its_share() -> None:
    a = _sheet(_design(_crop("Mango", "1", ("Pipe", "10", "100")), head_lines=HEAD,
                       group_total_area="4")).quotation_a
    assert _names(a.head) == [("Filter", D("4000.10")), ("Valve", D("250.25"))]   # no quantity, no row
    assert sum(r.amount for r in a.head) == a.head_sums[0].total == D("4500.60")
    assert a.head_share is not None and a.head_share.total == D("1125.15")
    assert a.head_share.label == "Share by area (1 of 4 Ha), without GST (A)"


def test_only_a_unit_shared_with_other_farmers_names_the_areas() -> None:
    """FS-118 rule 13: a farmer's own two crops split the unit and share it with nobody."""
    crops = (_crop("Mango", "1", ("Pipe", "10", "100")), _crop("Chillies", "0.405", ("Pipe", "10", "40")))
    for group, label in ((None, "Share by area, without GST (A)"),
                         ("1.405", "Share by area, without GST (A)"),
                         ("10.000", "Share by area (1.405 of 10 Ha), without GST (A)")):
        a = _sheet(_design(*crops, head_lines=HEAD, group_total_area=group)).quotation_a
        assert a.head_share is not None and a.head_share.label == label


def test_one_item_in_two_crops_is_one_row_only_at_one_rate() -> None:
    a = _sheet(_design(
        _crop("Mango", "1", ("Pipe", "10", "100"), ("Pipe", "10", "5"), ("Tee", "7", "3"), ("Tape", "0", "4")),
        _crop("Chillies", "0.5", ("Pipe", "10", "40"), ("Tee", "8", "2")))).quotation_a
    pipe, tee7, tape, tee8 = a.field
    assert pipe.cells == ((D("105"), D("1050.00")), (D("40"), D("400.00")))
    assert (pipe.qty, pipe.amount) == (D("145"), D("1450.00"))
    assert (tee7.rate, tee7.cells[1]) == (D("7"), None) and (tee8.rate, tee8.cells[0]) == (D("8"), None)
    assert tape.rate == tape.amount == 0                # a zero rate prints


def test_a_different_product_with_the_same_name_keeps_its_row() -> None:
    one, two = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
    crop = _crop("Mango", "1", ("Pipe", "10", "1"), ("Pipe", "10", "2"))
    crop["lines"][0]["product_id"], crop["lines"][1]["product_id"] = one, two
    assert len(_sheet(_design(crop)).quotation_a.field) == 2


def test_printed_lines_stay_within_half_a_paisa_each_of_the_sub_total() -> None:
    lines = [(f"Item {i}", "3.335", "1") for i in range(40)]
    a = _sheet(_design(_crop("Mango", "1", *lines))).quotation_a
    drift = abs(sum(r.amount for r in a.field) - a.field_sums[0].total)
    assert 0 < drift <= 40 * D("0.005")


def test_the_gst_without_the_schemes_rate_comes_from_the_stored_gst() -> None:
    req = _design(_crop("Mango", "1.3", ("Pipe", "13.37", "777")), head_lines=HEAD)
    known, unknown = _sheet(req).quotation_a, _sheet(req, rates=Rates()).quotation_a
    assert known.head_sums[1].label == "CGST @ 2.5%" and unknown.head_sums[1].label == "CGST"
    for a, b in zip((*known.head_sums, *known.field_sums), (*unknown.head_sums, *unknown.field_sums),
                    strict=True):
        assert abs(a.total - b.total) <= 3 * CENT
    assert "@" not in " ".join(r.label for r in _sheet(req, rates=Rates()).summary)


def test_the_rates_per_hectare_are_the_designs_not_a_division() -> None:
    sheet = _sheet(_design(_crop("Mango", "0.3", ("Pipe", "10", "100")), sump={"rate_per_ha": "333.33"}))
    rows = _rows(sheet)
    assert rows["Installation Charges"].per_ha == D("1895.11")          # 568.53 / 0.3 = 1895.10
    assert rows["Sump"].per_ha == D("333.33")
    assert rows["Farmer Education and Training, no GST"].per_ha == D("1000.00")     # drip: undivided
    mini = _rows(_sheet(_design(_crop("Potato", "0.5", ("Pipe", "10", "100"), lateral_spacing="10"),
                                system="mini_sprinkler")))
    assert mini["Farmer Education and Training, no GST"].per_ha == D("2000.00")
    assert mini["No Sump"].total == 0


@pytest.mark.parametrize("system", ["drip", "mini_sprinkler"])
@pytest.mark.parametrize("category", ["small_farmer", "darkzone_sc_st", "seven_year_small"])
def test_the_share_table_adds_up(system: str, category: str) -> None:
    for i in range(12):
        area = f"{D('0.31') + i * D('0.137'):.3f}"
        crop = _crop("Mango", area, ("Pipe", "13.37", str(700 + 31 * i)), lateral_spacing="9")
        crops = [crop] if system != "drip" else [crop, _crop("Chillies", "0.77", ("Tape", "3.335", "991"))]
        sheet = _sheet(_design(*crops, system=system, head_lines=HEAD, sump={"rate_per_ha": "1234.56"}),
                       category)
        for r in (*sheet.shares, sheet.share_total):
            assert r.subsidy + r.farmer_share + r.sump + r.rounding == r.total
            assert (r.sump == 0) == (category == "seven_year_small")
        assert all(abs(r.rounding) <= (0 if system == "drip" else CENT) for r in sheet.shares)
        assert abs(sheet.share_total.rounding) <= 10 * CENT


def test_a_negative_farmer_share_prints_with_its_sign() -> None:
    request, calculation = _stored(_design(_crop("Mango", "1", ("Pipe", "10", "100"))))
    row = next(c for c in calculation["crops"][0]["categories"] if c["code"] == "small_farmer")
    row["farmer_share"] = "-120.50"
    sheet = build(request, calculation, category_code="small_farmer", rates=RATES["drip"])
    assert sheet.share_total.farmer_share == D("-120.50")
    assert "-120.50" in _page(request, calculation)


def test_a_sprinkler_prints_no_installation_even_when_one_was_sent() -> None:
    sheet = _sheet(_sprinkler("1"))
    assert sheet.quotation_a.installation is None and not sheet.quotation_a.has_head
    assert not [r for r in sheet.summary if "Installation" in r.label]


@pytest.mark.parametrize("spoil", [
    lambda c: c.pop("total"), lambda c: c.update(crops=[]), lambda c: c["crops"][0].update(categories=[]),
    lambda c: c["total"]["blocks"].pop("total_incl_gst"), lambda c: c["total"].update(blocks=None),
    lambda c: c["crops"][0].update(blocks=None), lambda c: c["crops"][0]["blocks"].pop("field_unit"),
    lambda c: c["crops"][0]["blocks"].update(head_unit=None), lambda c: c.update(crops=[None]),
    lambda c: c["crops"][0]["categories"][0].pop("subsidy"),
    lambda c: c["crops"][0]["categories"][0].update(farmer_share=None),
])
def test_a_calculation_missing_a_figure_is_refused(spoil: Any) -> None:
    """Never a 500, and never 0.00 for a figure nobody has (code review F-4, F-5)."""
    request, calculation = _stored(_design(_crop("Mango", "1", ("Pipe", "10", "100"))))
    assert calculation["crops"][0]["categories"][0]["code"] == "small_farmer"
    spoil(calculation)
    with pytest.raises(PrintError):
        build(request, calculation, category_code="small_farmer", rates=RATES["drip"])


@pytest.mark.parametrize("sprinkler", [None, {"lines": []}])
def test_a_sprinkler_without_its_items_is_refused(sprinkler: Any) -> None:
    request, calculation = _stored(_sprinkler("1"))
    calculation["sprinkler"] = sprinkler
    with pytest.raises(PrintError):
        build(request, calculation, category_code="small_farmer", rates=RATES["sprinkler"])


def test_the_inspection_floor_and_its_rate_per_hectare() -> None:
    """The workbook's sprinkler is exactly 1 Ha, which hides a division."""
    sheet = _sheet(_sprinkler("0.6"))
    inspection = sheet.summary[4]
    assert (inspection.total, inspection.per_ha) == (D("200.00"), D("200.00"))
    assert inspection.label == "MIS Inspection Charge @ 0.4% on A, minimum Rs. 200 (B)"
    assert sheet.summary[5].per_ha == D("30.00")                       # 18.00 / 0.6
    for qty, floored in (("100", True), ("10000", False)):
        rows = _sheet(_design(_crop("Potato", "0.5", ("Pipe", "10", qty), lateral_spacing="10"),
                              system="mini_sprinkler")).summary
        label = next(r.label for r in rows if r.label.startswith("MIS Inspection"))
        assert ("minimum" in label) == floored, label


def test_the_head_units_gst_is_on_its_exact_sum() -> None:
    """20.1995 prints as 20.20. Its GST is 0.5049875, so 0.50; from 20.20 it would be 0.51."""
    head = [{"description": "Filter", "uom": "Nos.", "rate": "20.1995", "qty": "1"}]
    a = _sheet(_design(_crop("Mango", "1", ("Pipe", "10", "100")), head_lines=head)).quotation_a
    sub, cgst = a.head_sums[0].total, a.head_sums[1].total
    assert sub == D("20.20") and cgst == D("0.50")


@pytest.mark.parametrize(("value", "want"), [
    ("1895.11", "1,895.11"), ("1895.125", "1,895.125"), ("0.125", "0.125"), ("8.7300", "8.73"),
    ("123456.5", "1,23,456.50"), ("0", "0.00"), ("-2.5", "-2.50")])
def test_a_rate_prints_every_decimal_it_holds(value: str, want: str) -> None:
    assert service.rate(D(value)) == want


# ── the page, cell by cell ───────────────────────────────────────────────────

class _Tables(HTMLParser):
    """Every table as rows of cell texts."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.tables.append([])
        elif tag == "tr":
            self.tables[-1].append([])
        elif tag in ("td", "th"):
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None:
            self.tables[-1][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _tables(html: str) -> list[list[list[str]]]:
    parser = _Tables()
    parser.feed(html)
    return parser.tables


def _worked() -> CalculateRequest:
    """Two crops of 1 and 0.5 Ha, a head unit shared over 3 Ha, a sump. Every figure
    below was worked out by hand from the workbook's formulas, not read off the code."""
    return _design(
        _crop("Mango", "1", ("Pipe", "10", "100")),
        _crop("Chillies", "0.5", ("Pipe", "10", "40"), ("Tee", "8", "25")),
        head_lines=HEAD, group_total_area="3", installation_rate_per_ha="2000",
        sump={"rate_per_ha": "300"})


SUMMARY = """
| Content | Cost / Ha (Rs.) | Mango | Chillies | Total Amount (Rs.)
A | Head Unit Cost | 1,500.20 | 1,500.20 | 750.10 | 2,250.30
B | Field Unit Cost | 1,066.67 | 1,000.00 | 600.00 | 1,600.00
A+B | Total Amount of (A+B) | 2,566.87 | 2,500.20 | 1,350.10 | 3,850.30
| CGST @ 2.5% | 64.17 | 62.51 | 33.75 | 96.26
| SGST @ 2.5% | 64.17 | 62.51 | 33.75 | 96.26
C | Installation Charges | 2,000.00 | 2,000.00 | 1,000.00 | 3,000.00
| CGST @ 2.5% | 50.00 | 50.00 | 25.00 | 75.00
| SGST @ 2.5% | 50.00 | 50.00 | 25.00 | 75.00
| Total of (A+B+C+GST) | 4,795.21 | 4,725.22 | 2,467.60 | 7,192.82
D | Insurance @ 0.28% of (A+B+C+GST) for 1 year for MIS and farmer | 13.43 | 13.23 | 6.91 | 20.14
| CGST @ 9% | 1.21 | 1.19 | 0.62 | 1.81
| SGST @ 9% | 1.21 | 1.19 | 0.62 | 1.81
E | MIS Inspection Charge @ 0.4% of (A+B) | 11.47 | 11.20 | 6.00 | 17.20
| CGST @ 9% | 1.03 | 1.01 | 0.54 | 1.55
| SGST @ 9% | 1.03 | 1.01 | 0.54 | 1.55
F | Farmer Education and Training, no GST | 1,000.00 | 666.67 | 333.33 | 1,000.00
G | Sump | 300.00 | 300.00 | 150.00 | 450.00
| Cost of MIS (A+B+C+D+E+F+G) | 5,558.43 | 5,491.30 | 2,846.34 | 8,337.64
| Total CGST | 116.41 | 114.71 | 59.91 | 174.62
| Total SGST | 116.41 | 114.71 | 59.91 | 174.62
| Total GST | 232.83 | 229.42 | 119.82 | 349.24
| Total Cost of MIS including GST | 5,791.25 | 5,720.72 | 2,966.16 | 8,686.88
"""
SHARES = """
Subsidy and farmer share (Rs.) | Category | Total cost with GST | GGRC subsidy | GGRC farmer share | Sump, paid by the farmer separately
Mango | Small Farmer 70 % | 5,720.72 | 3,843.91 | 1,576.81 | 300.00
Chillies | Small Farmer 70 % | 2,966.16 | 1,992.44 | 823.72 | 150.00
Total | | 8,686.88 | 5,836.35 | 2,400.53 | 450.00
"""
QUOTATION_A = """
Sr. | Description of product | Unit | Rate | Qty. Mango | Amount Mango | Qty. Chillies | Amount Chillies | Total qty. | Total amount (Rs.)
Head unit
1 | Filter | Nos. | 4,000.10 | | | | | 1 | 4,000.10
2 | Valve | Nos. | 250.25 | | | | | 2 | 500.50
| Sub-total, full head unit | | | | | | | | 4,500.60
| CGST @ 2.5% | | | | | | | | 112.52
| SGST @ 2.5% | | | | | | | | 112.52
| Total head unit cost with GST | | | | | | | | 4,725.64
| Share by area (1.5 of 3 Ha), without GST (A) | | | | 1,500.20 | | 750.10 | | 2,250.30
Field unit including secondary transportation
3 | Pipe | Mtr. | 10.00 | 100 | 1,000.00 | 40 | 400.00 | 140 | 1,400.00
4 | Tee | Mtr. | 8.00 | | | 25 | 200.00 | 25 | 200.00
| Sub-total (B) | | | | 1,000.00 | | 600.00 | | 1,600.00
| CGST @ 2.5% | | | | 25.00 | | 15.00 | | 40.00
| SGST @ 2.5% | | | | 25.00 | | 15.00 | | 40.00
| Total field unit cost with GST | | | | 1,050.00 | | 630.00 | | 1,680.00
| Sub-total (A+B) | | | | 2,500.20 | | 1,350.10 | | 3,850.30
| Farmer Education and Training, no GST (F) | | | | 666.67 | | 333.33 | | 1,000.00
| Installation Charges (C) | Ha | 2,000.00 | 1 | 2,000.00 | 0.5 | 1,000.00 | 1.5 | 3,000.00
| CGST @ 2.5% | | | | 50.00 | | 25.00 | | 75.00
| SGST @ 2.5% | | | | 50.00 | | 25.00 | | 75.00
| Installation with GST | | | | 2,100.00 | | 1,050.00 | | 3,150.00
| Sump (G) | Ha | 300.00 | 1 | 300.00 | 0.5 | 150.00 | 1.5 | 450.00
"""


def _expected(table: str) -> list[list[str]]:
    return [[c.strip() for c in line.split("|")] for line in table.strip("\n").splitlines()]


def test_every_cell_of_a_worked_example() -> None:
    header = service.Header(reg_no="R-1", number="N-1", name="Ramesh", village="V", taluka="T",
                            district="D", survey_no="S-1", category="Small Farmer 70 %")
    top, crops, summary, shares, top_a, crops_a, items = _tables(_page(*_stored(_worked()), header=header))
    assert top == top_a == [
        ["Registration No.", "R-1", "No.", "N-1", "Date", "03-09-2026"],
        ["Type of Application", "", "System", "Drip", "Survey / Block No.", "S-1"],
        ["Name of the Farmer", "Ramesh", "Farmer category", "Small Farmer 70 %"],
        ["Village", "V", "Taluka", "T", "District", "D"],
        ["Other group members' Reg. Nos.", "", "Total area sharing the water source (Ha)", "3"]]
    assert crops == crops_a == [
        ["Crop", "Mango", "Chillies", "Total"], ["Area under MIS (Ha)", "1", "0.5", "1.5"],
        ["Crop spacing (m)", "1.5 x 0.5", "1.5 x 0.5", ""], ["Lateral spacing (m)", "1.50", "1.50", ""]]
    assert summary == _expected(SUMMARY)
    assert shares == _expected(SHARES)
    assert items == _expected(QUOTATION_A)


def test_one_crop_has_one_column_and_a_rounding_shows() -> None:
    request, calculation = _stored(_design(_crop("Mango", "1", ("Pipe", "10", "100"))))
    calculation["crops"][0]["blocks"]["total_incl_gst"] = str(
        D(calculation["crops"][0]["blocks"]["total_incl_gst"]) + CENT)
    _, _, summary, shares, _, _, items = _tables(_page(request, calculation))
    assert summary[0] == ["", "Content", "Cost / Ha (Rs.)", "Total Amount (Rs.)"]
    assert shares[0][-1] == "Rounding" and shares[1][-1] == "0.01" and len(shares) == 2
    assert items[0] == ["Sr.", "Description of product", "Unit", "Rate", "Qty.", "Amount (Rs.)"]
    assert ["1", "Pipe", "Mtr.", "10.00", "100", "1,000.00"] in items


# ── the page ─────────────────────────────────────────────────────────────────

def _page(request: dict[str, Any], calculation: dict[str, Any], **more: Any) -> str:
    given: dict[str, Any] = {
        "header": service.Header(number="SA/GJ/2026-27/00001", name="Ramesh"), "rates": RATES["drip"],
        "as_of": AS_OF, "part": "all", "category_code": "small_farmer", **more}
    return service.page(request=request, calculation=calculation, **given)


def test_the_parts_the_mark_and_markup_as_text() -> None:
    request, calculation = _stored(_design(
        _crop(None, "1", ("<b>Pipe</b>", "10", "100")), head_lines=[]))
    whole = _page(request, calculation, mark="CANCELLED",
                  header=service.Header(number="X", name="<script>alert(1)</script>"))
    assert "&lt;script&gt;" in whole and "<script>" not in whole and "&lt;b&gt;Pipe" in whole
    assert '<div class="mark">CANCELLED</div>' in whole and "No items" in whole
    assert ">None<" not in whole
    summary, quote = (_page(request, calculation, part=p) for p in ("summary", "quotation-a"))
    assert "Quotation Summary" in summary and "<h1>Quotation A</h1>" not in summary
    assert "<h1>Quotation A</h1>" in quote and "Quotation Summary" not in quote
    assert 'class="mark"' not in quote


def test_a_chosen_unit_cost_date_is_printed() -> None:
    """FS-119: the day the table started, and only when somebody chose it."""
    request, calculation = _stored(_design(_crop(None, "1", ("Pipe", "10", "100")), head_lines=[]))
    held = {**calculation, "masters": {"unit_cost_as_of": "2026-06-13"}}
    says = "Unit cost table in force from 13-06-2026."
    assert says in _page({**request, "unit_cost_as_of": "2026-07-01"}, held)
    assert says not in _page(request, held)
    assert "Unit cost table" not in _page({**request, "unit_cost_as_of": None}, calculation)


def test_a_crop_with_an_inter_crop_and_the_water_source_area() -> None:
    request, calculation = _stored(_design(
        _crop("Mango", "1", ("Pipe", "10", "100"), inter_crop="Chillies"), group_total_area="4"))
    html = _page(request, calculation)
    assert "Mango + Chillies" in html and "<td>4</td>" in html


@pytest.mark.parametrize(("status", "replaced", "by", "until", "want"), [
    ("draft", False, None, None, "DRAFT"), ("rejected", False, None, None, "REJECTED"),
    ("expired", False, None, None, "EXPIRED"), ("sent", False, None, dt.date(2026, 9, 2), "EXPIRED"),
    ("sent", False, None, AS_OF, ""), ("accepted", False, None, dt.date(2026, 1, 1), ""),
    ("sent", True, 2, None, "REPLACED BY v2"), ("expired", True, None, None, "REPLACED"),
])
def test_the_word_across_a_quotation(status: str, replaced: bool, by: int | None,
                                     until: dt.date | None, want: str) -> None:
    assert service.quotation_mark(status, replaced=replaced, replaced_by=by, valid_until=until,
                                  today=AS_OF) == want


def test_file_names() -> None:
    assert service.filename("all", "SA/GJ/2026-27/00001") == "GGRC-Quotation-SA-GJ-2026-27-00001"
    assert service.filename("summary", "QT/1", 2) == "Quotation-Summary-QT-1-v2"
    assert service.filename("quotation-a", None, 1) == "Quotation-A-draft-v1"
