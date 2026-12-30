"""FS-115: the rows of UP's printed sheets and the page, on made-up designs and rates.
`test_up_print_golden.py` compares them with the client's own workbooks; it stays out of
the shared repository, as the samples do."""

# ruff: noqa: E501  (designs and cells inline)

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from api.domain.subsidy.ggrc_print import PrintError, Rates
from api.domain.subsidy.types import (
    ComponentRate,
    CropInput,
    Line,
    Masters,
    QuantityMatrix,
    QuotationInput,
)
from api.domain.subsidy.up_print import UpSheet, build
from api.schemas.subsidy import CalculateRequest
from api.services import ggrc_print as service
from api.services.subsidy import _shape
from tests.domain import state_masters as sm
from tests.domain.test_ggrc_print import AS_OF, HEAD, _crop, _expected, _tables

D = Decimal
RATES = Rates(D("0.025"), D("0.09"), D("0.00169"), D("0.004"), D("200"))


def _parts(state: str = "UP") -> Masters:
    """Invented sprinkler rates and quantities: the real ones are the company's."""
    sizes = [("pipe", "100"), ("coupler", "50"), ("pcn", "40"), ("bend", "30"), ("tee", "35"), ("end_plug", "10"),
             ("riser", "5")]
    rates = [ComponentRate(code, f"{code} {mm}mm", "No.", D(rate), mm, None)
             for code, rate in sizes for mm in (75, 90)]
    rates += [ComponentRate("nozzle", "Nozzle", "No.", D("20"), None, "brass"),
              ComponentRate("transport", "Secondary Transportation", "Ha", D("0"), None, None)]
    areas = (D("0.5"), D("1"), D("2.2"))
    counts = {"pipe": (10, 20, 44), "coupler": (2, 4, 9), "nozzle_brass": (2, 4, 9), "riser": (2, 4, 9),
              "pcn": (1, 1, 1), "bend": (1, 1, 1), "tee": (1, 1, 1), "end_plug": (1, 2, 2)}
    rows = {code: dict(zip(areas, map(D, n), strict=True)) for code, n in counts.items()}
    rows["transport"] = {a: a for a in areas}
    return replace(sm.masters(f"{state}/sprinkler"), quantities=QuantityMatrix(areas, rows),
                   component_rates=tuple(rates))


def _stored(req: CalculateRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    """The two JSON columns, as the service stores them for this request."""
    def lines(rows: list[Any]) -> tuple[Line, ...]:
        return tuple(Line(r.description, r.uom, r.rate, r.qty) for r in rows)
    sprinkler = req.system_type == "sprinkler"
    q = QuotationInput(
        req.system_type,
        tuple(CropInput(c.crop, c.inter_crop, c.area, c.crop_spacing, c.lateral_spacing,
                        lines(c.lines)) for c in req.crops),
        head_lines=lines(req.head_lines),
        sump_rate_per_ha=req.sump.rate_per_ha if req.sump else D(0),
        group_total_area=req.group_total_area,
        installation_rate_per_ha=req.installation_rate_per_ha, nozzle=req.nozzle,
        pipe_size_mm=req.pipe_size_mm)
    result = sm.run(f"{req.scheme}/{req.system_type}", q, m=_parts(req.scheme) if sprinkler else None)
    ids: Any = SimpleNamespace(formula_version="test", unit_cost_from=None, regular_matrix_id=None,
                               seven_year_matrix_id=None, quantity_matrix_id=None)
    return req.model_dump(mode="json"), _shape(req, result, ids, AS_OF).model_dump(mode="json")


def _design(system: str = "drip", **more: Any) -> CalculateRequest:
    given: dict[str, Any] = {
        "scheme": "UP", "system_type": system, "installation_rate_per_ha": "1000",
        "crops": [_crop("Cotton", "1", ("Pipe", "10", "100"))], **more}
    return CalculateRequest.model_validate(given)


def _sprinkler(area: str = "0.5", size: int = 75) -> CalculateRequest:
    return CalculateRequest.model_validate({
        "scheme": "UP", "system_type": "sprinkler", "nozzle": "brass", "pipe_size_mm": size,
        "installation_rate_per_ha": "0",
        "crops": [{"crop": "Wheat", "area": area, "lateral_spacing": "12", "crop_spacing": "12 x 12"}]})


def _sheet(req: CalculateRequest, category: str = "small", rates: Rates = RATES) -> UpSheet:
    return build(*_stored(req), category_code=category, rates=rates)


def _row(sheet: UpSheet, starts: str) -> Any:
    return next(r for r in sheet.summary if r.label.startswith(starts))


def _page(request: dict[str, Any], calculation: dict[str, Any], **more: Any) -> str:
    given: dict[str, Any] = {
        "header": service.Header(reg_no="R-1", number="N-1", name="Ramesh", village="V", taluka="T",
                                 district="Ds", state="Uttar Pradesh", dealer="Dl"),
        "rates": RATES, "as_of": AS_OF, "part": "all", "category_code": "small", "scheme": "UP", **more}
    return service.page(request=request, calculation=calculation, **given)


# ── the page, cell by cell ───────────────────────────────────────────────────

def _worked() -> CalculateRequest:
    """1 Ha of a 3 Ha group, a sump. Worked out by hand from the client's formulas."""
    return _design(head_lines=HEAD, group_total_area="3", sump={"rate_per_ha": "50000"},
                   crops=[_crop("Cotton", "1", ("Pipe", "10", "100"), ("Tee", "8", "25"))])


SUMMARY = """
| Content | Total Amount (Rs.)
A+B | Total Amount of (A+B) | 2,700.20
| GST @ 5% | 135.01
| Total with GST | 2,835.21
C | Installation Charges | 1,000.00
| GST @ 5% | 50.00
| Total of (A+B+C+GST) | 3,885.21
D | Insurance @ 0.169% of (A+B+C+GST) for 1 year for MIS and farmer | 6.57
| GST @ 18% | 1.18
E | MIS Inspection Charge @ 0.4% of (A+B+G) or Rs. 200, whichever is higher | 210.80
| GST @ 18% | 37.94
F | Farmer Education and Training, no GST | 0.00
G | Sump | 50,000.00
| Cost of MIS (A+B+C+D+E+F+G) | 53,917.57
| Total GST | 224.14
| Total Cost of MIS including GST | 54,141.71
"""
QUOTATION_A = """
Sr. | Description of product | Unit | Rate | Qty. | Amount (Rs.)
A. Head unit
1 | Filter | Nos. | 4,000.10 | 1 | 4,000.10
2 | Valve | Nos. | 250.25 | 2 | 500.50
| Sub-total Head Unit, full | | | | 4,500.60
| Share of the head unit by area, 1 of 3 Ha (A) | | | | 1,500.20
B. Field unit including secondary transportation
3 | Pipe | Mtr. | 10.00 | 100 | 1,000.00
4 | Tee | Mtr. | 8.00 | 25 | 200.00
| Sub-total Field Unit (B) | | | | 1,200.00
| Head Unit + Field Unit (A+B) without GST | | | | 2,700.20
| Installation Charges (C) | Ha | 1,000.00 | 1 | 1,000.00
| GST @ 5% | | | | 50.00
| Installation with GST | | | | 1,050.00
| Sump (G) | Ha | 50,000.00 | 1 | 50,000.00
"""


def test_every_cell_of_a_worked_drip() -> None:
    top, summary, shares, top_a, items = _tables(_page(*_stored(_worked())))
    assert top == top_a == [
        ["No.", "N-1", "Date", "03-09-2026", "System", "Drip"],
        ["Dealer Name", "Dl", "Farmer Type", "Small farmer (90%)"],
        ["Name of the Farmer", "Ramesh", "Area (Ha)", "1"],
        ["Village", "V", "Taluka", "T", "Crop", "Cotton"],
        ["District", "Ds", "State", "Uttar Pradesh", "Crop spacing (m)", "1.5 x 0.5"],
        ["Total sharing area (Ha)", "3", "", "", "Lateral spacing (m)", "1.50"]]
    assert summary == _expected(SUMMARY)
    # 90 % of the total with GST, the sump inside it: the unit cost at 1.5 m is far above
    assert shares == [["Subsidy and Farmer Share Calculation"], ["Farmer Type", "Small farmer (90%)"],
                      ["Unit Cost (Rs.)", "1,25,960.65"], ["Subsidy (Rs.)", "48,727.54"],
                      ["Farmer Share (Rs.)", "5,414.17"]]
    assert items == _expected(QUOTATION_A)


SPRINKLER = """
| Content | Cost / Ha (Rs.) | Total Amount (Rs.)
A | Head Unit Cost | 0.00 | 0.00
B | Field Unit Cost | 2,530.00 | 1,265.00
A+B | Total Amount (A+B) | 2,530.00 | 1,265.00
| CGST @ 2.5% | 63.26 | 31.63
| SGST @ 2.5% | 63.26 | 31.63
C | MIS Inspection Charge @ 0.4% of (A+B) or Rs. 200, whichever is higher | 400.00 | 200.00
| CGST @ 9% | 36.00 | 18.00
| SGST @ 9% | 36.00 | 18.00
D | Cost of MIS (A+B+C) | 2,930.00 | 1,465.00
| Total CGST | 99.26 | 49.63
| Total SGST | 99.26 | 49.63
E | Total GST | 198.50 | 99.25
| Total Amount of MIS including GST (D+E) | 3,128.50 | 1,564.25
"""
SPRINKLER_A = """
Sr. | Description of product | Unit | Rate | Qty. | Amount (Rs.)
B. Field unit including secondary transportation
"""


def test_every_cell_of_a_worked_sprinkler() -> None:
    """0.5 Ha: the per hectare column is every row's amount over the area, the
    inspection's too (Q21 = R21/R6)."""
    top, summary, _, _, items = _tables(_page(*_stored(_sprinkler()), category_code="small"))
    assert top[1] == ["Application / Registration No.", "R-1", "Type of App.", "", "Set size", "75 mm"]
    assert "sharing" not in str(top) and "Lateral" not in str(top)
    assert summary == _expected(SPRINKLER)
    assert items[:2] == _expected(SPRINKLER_A)
    assert ["1", "pipe 75mm", "No.", "100.00", "10", "1,000.00"] in items
    assert items[-4:] == _expected("""
| Sub-total | | | | 1,265.00
| CGST @ 2.5% on the sub-total | | | | 31.63
| SGST @ 2.5% on the sub-total | | | | 31.63
| Total | | | | 1,328.25
""")


# ── the subsidy block ────────────────────────────────────────────────────────

@pytest.mark.parametrize("system", ["drip", "mini_sprinkler"])
@pytest.mark.parametrize("category", ["small", "big"])
def test_subsidy_and_share_make_the_total_with_the_sump_inside(system: str, category: str) -> None:
    for i in range(12):
        sheet = _sheet(_design(system, head_lines=HEAD, group_total_area="5", sump={"rate_per_ha": "1234.56"},
                               crops=[_crop("Cotton", f"{D('0.31') + i * D('0.137'):.3f}",
                                            ("Pipe", "13.37", str(700 + 31 * i)))]), category)
        assert sheet.subsidy + sheet.farmer_share == sheet.total == _row(sheet, "Total Cost").total
        assert _row(sheet, "Sump").total > 0 and "separately" not in str(sheet)


def test_a_unit_cost_of_nothing_says_why() -> None:
    sheet = _sheet(_sprinkler("2.2", 75))
    assert sheet.unit_cost == 0 and sheet.subsidy == 0
    note = "The scheme's table has no unit cost for 75 mm at 2.2 Ha, so the subsidy is 0."
    assert sheet.note == note and note.replace("'", "&#39;") in _page(*_stored(_sprinkler("2.2", 75)))
    assert _sheet(_sprinkler("2.2", 90)).note == ""
    request, calculation = _stored(_design())
    calculation["crops"][0]["jantri"]["regular_for_cap"] = "0.0000"
    assert "works out to 0" in build(request, calculation, category_code="small", rates=RATES).note


def test_the_unit_cost_rounds_half_up() -> None:
    request, calculation = _stored(_design())
    calculation["crops"][0]["jantri"]["regular_for_cap"] = "26116.3850"
    assert "26,116.39" in _page(request, calculation)


@pytest.mark.parametrize(("name", "used", "want"), [
    ("Small farmer (90%)", "90.00", "Small farmer (90%)"), ("Big Farmer, 80 %", "80", "Big Farmer, 80 %"),
    ("Small farmer (90%)", "85", "Small farmer (90%), 85%"), ("Marginal", "72.5", "Marginal, 72.5%")])
def test_the_category_shows_the_percent_used(name: str, used: str, want: str) -> None:
    request, calculation = _stored(_design())
    row = next(c for c in calculation["crops"][0]["categories"] if c["code"] == "small")
    row.update(name=name, pct=used)
    assert build(request, calculation, category_code="small", rates=RATES).category == want


# ── the GST rows ─────────────────────────────────────────────────────────────

def test_the_gst_is_on_the_exact_base() -> None:
    """A+B is 100.095, stored 100.10. Its GST is 5.00475, so 5.00; from 100.10 it would be
    5.005, so 5.01. The client's own drip is this case."""
    req = _design(head_lines=[{"description": "F", "uom": "Nos.", "rate": "0.095", "qty": "1"}],
                  crops=[_crop("Cotton", "1", ("Pipe", "10.0", "10"))])
    request, calculation = _stored(req)
    assert calculation["total"]["blocks"]["a_plus_b"] == "100.10"          # 100.095
    assert _row(_sheet(req), "GST @ 5%").total == D("5.00")                # not 5.01
    # the design no longer matches the stored figures: the stored base
    request["head_lines"] = []
    assert _row(build(request, calculation, category_code="small", rates=RATES), "GST @ 5%").total == D("5.01")


def test_the_exact_base_holds_the_groups_share_and_the_sump() -> None:
    """Worked by hand. A head unit of 200 over 3 Ha is 66.6666..., with a field of 0.03 the
    A+B is 66.6966..., stored 66.70: its GST is 3.33, and 3.34 from the stored figure. A sump of
    60,021.13 and a field of 1,000 give an inspection of 244.08452: 43.94, not 43.93."""
    head = [{"description": "F", "uom": "Nos.", "rate": "200", "qty": "1"}]
    shared = _sheet(_design(head_lines=head, group_total_area="3",
                            crops=[_crop("Cotton", "1", ("Pipe", "0.03", "1"))]))
    assert _row(shared, "GST @ 5%").total == D("3.33")
    sump = _sheet(_design(sump={"rate_per_ha": "60021.13"}))
    assert _row(sump, "MIS Inspection").total == D("244.08")
    assert [r.total for r in sump.summary if r.label == "GST @ 18%"][1] == D("43.94")


def test_a_rate_revised_since_prints_the_stored_gst_without_a_percent() -> None:
    req = _design(crops=[_crop("Cotton", "1", ("Pipe", "10", "1000"))])
    for rates in (replace(RATES, material_half=D("0.03")), replace(RATES, material_half=None)):
        sheet = _sheet(req, rates=rates)
        first = sheet.summary[1]
        assert (first.label, first.total) == ("GST", D("500.00"))
        assert _row(sheet, "Total with GST").total == D("10500.00")
    # no installation: its row of 0 does not show the new percent either
    none = _sheet(_design(installation_rate_per_ha="0"), rates=replace(RATES, material_half=D("0.06")))
    assert "12%" not in str(none)
    labels = [r.label for r in _sheet(_sprinkler(), rates=replace(RATES, material_half=D("0.09"))).summary]
    assert labels[3:5] == ["CGST", "SGST"] and "CGST @ 9%" in labels


@pytest.mark.parametrize(("qty", "want"), [("100", "200.00"), ("10000", "400.00")])
def test_the_inspection_is_the_higher_of_the_two(qty: str, want: str) -> None:
    row = _row(_sheet(_design(crops=[_crop("Cotton", "1", ("Pipe", "10", qty))])), "MIS Inspection")
    assert row.total == D(want) and row.label.endswith("or Rs. 200, whichever is higher")


def test_a_revised_inspection_or_insurance_prints_no_rule() -> None:
    """The rule on the label must give the amount beside it (code review F-1)."""
    req = _design(crops=[_crop("Cotton", "1", ("Pipe", "10", "10000"))])
    new = replace(RATES, inspection=D("0.005"), inspection_floor=D("500"), insurance=D("0.003"))
    sheet = _sheet(req, rates=new)
    checked, insured = _row(sheet, "MIS Inspection"), _row(sheet, "Insurance")
    assert (checked.label, checked.total) == ("MIS Inspection Charge", D("400.00"))
    assert insured.label == "Insurance of (A+B+C+GST) for 1 year for MIS and farmer"
    assert insured.total == _row(_sheet(req), "Insurance").total == D("179.22")
    assert _row(_sheet(_sprinkler(), rates=new), "MIS Inspection").label == "MIS Inspection Charge"


def test_a_crop_with_an_inter_crop() -> None:
    for crop, want in (("Cotton", "Cotton + Groundnut"), (None, "Groundnut")):
        req = _design(crops=[_crop(crop, "1", ("Pipe", "10", "100"), inter_crop="Groundnut")])
        assert _sheet(req).crop.label == want


def test_a_farmer_alone_has_one_head_unit_row() -> None:
    a = _sheet(_design("mini_sprinkler", head_lines=HEAD)).quotation_a
    assert a.head_share is None and a.head_sums[0].label == "Sub-total Head Unit (A)"
    shared = _sheet(_design("mini_sprinkler", head_lines=HEAD, group_total_area="3")).quotation_a
    assert shared.head_share is not None and shared.head_share.total == D("1500.20")
    assert shared.head_share.label == "Share of the head unit by area, 1 of 3 Ha (A)"


@pytest.mark.parametrize(("half", "label", "gst"), [("0.025", "GST @ 5%", "35.53"), ("0.03", "GST", "35.52")])
def test_the_installations_gst_is_the_summarys_own_row(half: str, label: str, gst: str) -> None:
    """FS-118 rule 12: at 0.203 Ha the stored halves add to 35.52 and the summary prints
    35.53. A rate revised since prints the stored GST and no percent, on both pages."""
    req = _design(crops=[_crop("Cotton", "0.203", ("Pipe", "10", "100"))], installation_rate_per_ha="3500")
    sheet = _sheet(req, rates=replace(RATES, material_half=D(half)))
    at = next(i for i, r in enumerate(sheet.summary) if r.letter == "C")
    row, whole = sheet.quotation_a.installation_sums
    assert (row.label, row.total) == (sheet.summary[at + 1].label, sheet.summary[at + 1].total) == (label, D(gst))
    assert whole.total == D("710.50") + D(gst)


def test_no_installation_prints_no_gst_row() -> None:
    assert _sheet(_design(installation_rate_per_ha="0")).quotation_a.installation_sums == ()


# ── refused ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("spoil", [
    lambda c: c["crops"].append(c["crops"][0]), lambda c: c.update(crops=[]), lambda c: c.pop("total"),
    lambda c: c["total"]["blocks"].pop("total_gst"), lambda c: c["crops"][0].update(categories=[]),
    lambda c: c["crops"][0]["categories"][0].update(subsidy="1.00"),
    lambda c: c["crops"][0]["categories"][0].update(farmer_share=None),
    lambda c: c["crops"][0].update(jantri=None), lambda c: c["crops"][0]["jantri"].update(regular_for_cap=None),
    lambda c: c["crops"][0].update(area="0"),
])
def test_a_record_that_does_not_add_up_is_refused(spoil: Any) -> None:
    request, calculation = _stored(_design())
    code = calculation["crops"][0]["categories"][0]["code"]
    build(request, calculation, category_code=code, rates=RATES)
    spoil(calculation)
    with pytest.raises(PrintError):
        build(request, calculation, category_code=code, rates=RATES)


@pytest.mark.parametrize("spoil", [
    lambda s: s.update(lines=[]), lambda s: s["lines"][0].pop("amount"), lambda s: s.pop("pipe_size_mm")])
def test_a_sprinkler_missing_its_items_is_refused(spoil: Any) -> None:
    request, calculation = _stored(_sprinkler())
    spoil(calculation["sprinkler"])
    with pytest.raises(PrintError):
        build(request, calculation, category_code="small", rates=RATES)


# ── the page ─────────────────────────────────────────────────────────────────

def test_the_parts_the_mark_and_markup_as_text() -> None:
    request, calculation = _stored(_design(crops=[_crop(None, "1", ("<b>Pipe</b>", "10", "100"))]))
    whole = _page(request, calculation, mark="CANCELLED",
                  header=service.Header(number="<i>N</i>", name="<script>alert(1)</script>"))
    assert "<script>" not in whole and "<i>" not in whole and "&lt;b&gt;Pipe" in whole
    assert '<div class="mark">CANCELLED</div>' in whole and "No items" in whole and ">None<" not in whole
    summary, quote = (_page(request, calculation, part=p) for p in ("summary", "quotation-a"))
    assert "Quotation Summary" in summary and "<h1>Quotation A</h1>" not in summary
    assert "<h1>Quotation A</h1>" in quote and "Quotation Summary" not in quote


def test_file_names() -> None:
    assert service.filename("all", "SA/UP/2026-27/00001", scheme="UP") == "UP-Quotation-SA-UP-2026-27-00001"
    assert service.filename("summary", "QT/1", 2, "UP") == "Quotation-Summary-QT-1-v2"


# ── the calculator ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("system", ["drip", "mini_sprinkler"])
def test_a_crops_name_does_not_stop_a_up_calculation(system: str) -> None:
    """FS-056 rule 16b: UP has no crop table, so the name is taken as written (ISS-264)."""
    _, named = _stored(_design(system))
    _, plain = _stored(_design(system, crops=[_crop(None, "1", ("Pipe", "10", "100"))]))
    assert named["crops"][0]["crop"] == "Cotton"
    assert named["total"] == plain["total"] and named["crops"][0]["categories"] == plain["crops"][0]["categories"]
