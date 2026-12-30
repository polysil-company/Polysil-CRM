"""FS-116: the rows of Rajasthan's printed quotation and the page, on made-up designs.
`test_rj_print_golden.py` compares them with the client's own workbooks; it stays out of
the shared repository, as the samples do."""

# ruff: noqa: E501  (designs and cells inline)

from __future__ import annotations

import json
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from api.domain.subsidy.ggrc_print import PrintError, Rates
from api.domain.subsidy.rj_print import RjSheet, _grouped, build
from api.domain.subsidy.types import ComponentRate
from api.schemas.subsidy import CalculateRequest
from api.services import ggrc_print as service
from api.services.subsidy import _lines, _shape, engine_input
from tests.domain import state_masters as sm
from tests.domain import test_up_print as up_t
from tests.domain.test_ggrc_print import AS_OF, HEAD, _expected, _tables

D = Decimal
RATES = Rates(gst=D("0.05"))
# invented: the filters' and the PVC's figures are the company's
EXTRAS = (ComponentRate("hydrocyclone", "Hydrocyclone", "No.", D("4000"), 20, None),
          ComponentRate("gravel_filter", "Gravel", "No.", D("9000"), 10, None),
          ComponentRate("pvc_deduction", "PVC", "m", D("22000"), 63, None))


def _line(name: str, rate: str, qty: str, section: str | None = None) -> dict[str, Any]:
    given = {"description": name, "uom": "M", "rate": rate, "qty": qty}
    return given | ({"section": section} if section else {})


FIELD = [_line("Pipe", "10", "10000", "carrier"), _line("Lateral", "8.3333", "25", "distribution"),
         _line("Elbow", "54", "2", "other"), _line("Tee", "81", "0", "other")]


def _design(system: str = "drip", lines: list[dict[str, Any]] | None = None, area: str = "0.5",
            label: str = "1.5x0.30", **more: Any) -> CalculateRequest:
    given: dict[str, Any] = {
        "scheme": "RJ", "system_type": system, "head_lines": HEAD, "spacing_label": label,
        "crops": [{"crop": "Cotton", "area": area, "lateral_spacing": "1.2", "crop_spacing": "1.2 x 0.3",
                   "lines": FIELD if lines is None else lines}], **more}
    return CalculateRequest.model_validate(given)


def _stored(req: CalculateRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    """The two JSON columns, as the service stores them for this request."""
    key = f"RJ/{req.system_type}"
    result = sm.run(key, engine_input(req), m=replace(sm.masters(key), component_rates=EXTRAS))
    ids: Any = SimpleNamespace(formula_version="test", unit_cost_from=None, regular_matrix_id=None,
                               seven_year_matrix_id=None, quantity_matrix_id=None)
    return json.loads(req.model_dump_json()), json.loads(_shape(req, result, ids, AS_OF).model_dump_json())


def _sheet(req: CalculateRequest, category: str = "others", rates: Rates = RATES,
           held: Decimal | None = None) -> RjSheet:
    return build(*_stored(req), category_code=category, rates=rates, held_subsidy=held)


def _page(request: dict[str, Any], calculation: dict[str, Any], **more: Any) -> str:
    given: dict[str, Any] = {
        "header": service.Header(number="N-1", name="Ramesh", village="V", taluka="T", district="Ds",
                                 state="Rajasthan", dealer="Dl"),
        "rates": RATES, "as_of": AS_OF, "part": "all", "category_code": "others", "scheme": "RJ", **more}
    return service.page(request=request, calculation=calculation, **given)


# ── the page, cell by cell ───────────────────────────────────────────────────

ITEMS = """
Code | Particular of Item | Unit | Qty. | Unit Cost (Rs.) | Amount (Rs.)
A | Head control unit
| Filter | Nos. | 1 | 4,000.10 | 4,000.10
| Valve | Nos. | 2 | 250.25 | 500.50
| Sub Total (A) | 4,500.60
B | Water carrier system
| Pipe | M | 10000 | 10.00 | 1,00,000.00
| Sub Total (B) | 1,00,000.00
C | Water distribution system
| Lateral | M | 25 | 8.3333 | 208.33
| Sub Total (C) | 208.33
D | Other: fittings and accessories
| Elbow | M | 2 | 54.00 | 108.00
| Sub Total (D) | 108.00
| Gross Amount (A+B+C+D) | 1,04,816.93
| GST @ 5% | 5,241
| Grand Total (Round off) | 1,10,058
"""


def test_every_cell_of_a_worked_drip() -> None:
    """Worked by hand. Gross 1,04,816.9325, GST 5,240.8466, total 1,10,057.7791. The unit cost at
    0.5 Ha is 50,116 + 10 x 990.25 = 60,018.50, and 70 % of it 42,012.95."""
    header, items, top, shares = _tables(_page(*_stored(_design())))
    assert header == [
        ["Quo. No", "N-1", "Date", "03-09-2026"], ["Dealer Name", "Dl", "System", "Drip"],
        ["Name of Farmer", "Ramesh", "Sub-System", ""], ["Village", "V", "Crop", "Cotton"],
        ["Panchayat Samiti", "", "Area (Ha.)", "0.5"], ["Tehsil", "T", "Crop spacing (m)", "1.2 x 0.3"],
        ["District", "Ds", "Row to Row Spacing (m)", "1.20"], ["State", "Rajasthan", "UC Spacing", "1.5x0.30"],
        ["Farmer Category", "Others farmer (70%)", "Hydrocyclone Filter (m3)", "0"],
        ["Head Unit Existing", "No", "Gravel Filter (m3)", "0"], ["PVC Existing", "No", "Brand", "POLYSIL"]]
    assert items == _expected(ITEMS)
    assert top == [["Quo. No", "N-1", "Date", "03-09-2026"],
                   ["Name of Farmer", "Ramesh", "Farmer Category", "Others farmer (70%)"]]
    assert shares == [["Subsidy (Rs.)", "42,013"], ["Farmer Share, Amt (Rs.)", "68,045"]]


def test_each_part_alone() -> None:
    stored = _stored(_design())
    quotation, share = _page(*stored, part="quotation-a"), _page(*stored, part="summary")
    assert "Grand Total" in quotation and "Subsidy (Rs.)" not in quotation
    assert "Grand Total" not in share and "Subsidy (Rs.)" in share and "Ramesh" in share


# ── the sections ─────────────────────────────────────────────────────────────

def _bands(sheet: RjSheet) -> list[tuple[str, list[str], Decimal]]:
    return [(s.letters, [i.description for i in s.items], s.total) for s in sheet.sections[1:]]


def test_a_design_without_every_section_prints_one_group() -> None:
    bare = [{k: v for k, v in ln.items() if k != "section"} for ln in FIELD]
    one_missing = [FIELD[0], bare[1], *FIELD[2:]]
    for lines in (bare, one_missing):
        assert _bands(_sheet(_design(lines=lines))) == [("B+C+D", ["Pipe", "Lateral", "Elbow"], D("100316.33"))]
    # an item with no quantity is not printed, so its missing section does not matter
    assert len(_bands(_sheet(_design(lines=[*FIELD[:3], bare[3]])))) == 3


def test_one_item_in_two_sections_prints_twice_and_an_empty_section_prints() -> None:
    lines = [_line("Valve", "100", "600", "carrier"), _line("Valve", "100", "400", "distribution"),
             _line("Valve", "100", "5", "distribution")]
    assert _bands(_sheet(_design(lines=lines))) == [
        ("B", ["Valve"], D("60000.00")), ("C", ["Valve"], D("40500.00")), ("D", [], D("0.00"))]
    assert "No items" in _page(*_stored(_design(lines=lines)))


def test_sections_that_do_not_make_the_stored_field_unit_print_as_one() -> None:
    request, calculation = _stored(_design())
    calculation["total"]["blocks"]["field_unit"] = "100316.34"
    sheet = build(request, calculation, category_code="others", rates=RATES)
    assert [(s.letters, s.total) for s in sheet.sections[1:]] == [("B+C+D", D("100316.34"))]


def test_a_line_without_a_section_is_stored_without_the_key() -> None:
    """Every other state's records keep their shape (EC-10)."""
    request = _stored(_design(lines=[FIELD[0], _line("Tee", "5", "5")]))[0]
    assert [ln.get("section", "absent") for ln in request["crops"][0]["lines"]] == ["carrier", "absent"]
    assert "section" not in request["head_lines"][0]
    assert CalculateRequest.model_validate(request).model_dump_json() == json.dumps(request, separators=(",", ":"))


def test_the_section_never_reaches_the_calculation() -> None:
    tagged = _design().crops[0].lines
    bare = [ln.model_copy(update={"section": None}) for ln in tagged]
    assert _lines(tagged) == _lines(bare) and not hasattr(_lines(tagged)[0], "section")


# ── whole rupees, rounded once ───────────────────────────────────────────────

def _money(sheet: RjSheet) -> tuple[Decimal, ...]:
    return sheet.gst, sheet.total, sheet.subsidy, sheet.farmer_share


def test_gst_is_rounded_once() -> None:
    """5 % of 74,329.9781 is 3,716.4989: stored 3,716.50, and 3,717 if rounded again."""
    lines = [_line("Pipe", "0.9781", "1", "carrier"), _line("Tape", "74329", "1", "carrier")]
    request, calculation = _stored(_design(lines=lines, head_lines=[]))
    assert calculation["total"]["blocks"]["total_gst"] == "3716.50"
    sheet = build(request, calculation, category_code="others", rates=RATES)
    assert (sheet.gst, sheet.total) == (D("3716"), D("78046"))
    # from the exact gross: 5 % of 9.9951 is 0.4998; of the stored 10.00 it is 0.50
    tiny = _sheet(_design(lines=[_line("Pipe", "9.9951", "1", "carrier")], head_lines=[]))
    assert (tiny.gross, tiny.gst) == (D("10.00"), D("0"))


@pytest.mark.parametrize(("label", "area", "want"), [
    ("1.8x0.30", "0.75", "53493"),       # 53,492.50, from a unit cost that repeats
    ("5x5", "0.6", "21588"),             # 21,587.50
    ("2x2", "0.678", "45496")])          # 45,496.495: stored .50, not rounded twice
def test_the_subsidy_is_rounded_once_from_the_exact_figure(label: str, area: str, want: str) -> None:
    sheet = _sheet(_design(label=label, area=area), "sc")
    assert sheet.subsidy == D(want) and sheet.farmer_share == sheet.total - D(want)


def test_the_three_figures_add_up_on_paper() -> None:
    request, calculation = _stored(_design())
    crop, blocks = calculation["crops"][0], calculation["total"]["blocks"]
    row = next(c for c in crop["categories"] if c["code"] == "others")
    # not the design's own lines: the gross falls back to the stored one
    blocks.update(a_plus_b="52483.21", total_gst="2624.16", total_incl_gst="55107.37")
    row.update(subsidy="1301.79", farmer_share="53805.58")
    sheet = build(request, calculation, category_code="others", rates=RATES)
    assert _money(sheet) == (D("2624"), D("55107"), D("1302"), D("53805"))
    assert (sheet.gross, sheet.gst_label) == (D("52483.21"), "GST @ 5%")


def test_a_rate_revised_since_prints_the_stored_figures_and_no_percent() -> None:
    old = _sheet(_design())
    for rates in (Rates(gst=D("0.12")), Rates()):
        new = _sheet(_design(), rates=rates)
        assert _money(new) == _money(old) and new.gst_label == "GST"


# ── what the reader is told ──────────────────────────────────────────────────

def test_a_subsidy_above_the_cost_prints_as_the_sheet_and_says_what_the_quotation_holds() -> None:
    small = _design(lines=[_line("Pipe", "10", "100", "carrier")])       # 5,500.60, with GST 5,775.63
    sheet = _sheet(small)
    assert _money(sheet) == (D("275"), D("5776"), D("42013"), D("0")) and sheet.lines == ()
    assert _sheet(small, held=D("42012.95")).lines == ()
    assert _sheet(small, held=D("5775.63")).lines == (
        "The quotation holds the subsidy to the cost: Rs. 5,776.",)
    assert "holds the subsidy to the cost: Rs. 5,776." in _page(*_stored(small), held_subsidy=D("5775.63"))


def test_the_held_total_is_the_one_on_page_one() -> None:
    # 5,714.7590 x 1.05 = 6,000.49695: held 6,000.50, and page 1 prints 6,000
    sheet = _sheet(_design(lines=[_line("Pipe", "5714.7590", "1", "carrier")], head_lines=[]), held=D("6000.50"))
    assert sheet.total == D("6000") and sheet.lines[-1].endswith("Rs. 6,000.")


ABOVE = "The scheme's table has no unit cost for 6 Ha."
TAKEN = "The deductions for existing equipment take all of the unit cost, so the subsidy is 0."
STANDARD = "The existing PVC is at the scheme's standard figure."


def test_the_lines_under_the_block() -> None:
    both = {"head_unit_existing": True, "pvc_existing": True}
    assert _sheet(_design(**both)).lines == ("Deduction for existing equipment: Rs. 30,000.", STANDARD)
    above = _sheet(_design(area="6"))
    assert above.lines == (ABOVE,) and above.subsidy == 0
    # the filters alone still give a subsidy, as the client's K27 does (GAP-702)
    filters = _sheet(_design(area="6", hydrocyclone_m3="20", gravel_filter_m3="10", head_unit_existing=True))
    assert filters.lines == (ABOVE, "Deduction for existing equipment: Rs. 8,000.")
    assert filters.subsidy == D("3500")                                 # 70 % of 13,000 less 8,000
    taken = _sheet(_design(label="12x12", area="1", **both))            # 24,586 less 30,000
    assert taken.lines == (TAKEN, "Deduction for existing equipment: Rs. 30,000.", STANDARD)
    assert taken.subsidy == 0
    # a record from before FS-117 with no PVC rate loaded: nothing was deducted
    request, calculation = _stored(_design(pvc_existing=True))
    calculation["crops"][0]["jantri"]["deductions"] = "0.00"
    none = build(request, calculation, category_code="others", rates=RATES)
    assert none.lines == ("Deduction for existing equipment: Rs. 0.",)


PIPES = [{"size_mm": 63, "qty": "45", "rate": "85.50"}, {"size_mm": 90, "qty": "120.0", "rate": "1.6E+2"},
         {"size_mm": 75, "qty": "0", "rate": "0"}]
LISTED = "Existing PVC: 63 mm, 45 m at Rs. 85.50; 90 mm, 120 m at Rs. 160.00."


def test_the_farmers_own_pipes_print_with_what_came_off() -> None:
    req = _design(pvc_existing=True, existing_pvc=PIPES)
    assert _sheet(req).lines == ("Deduction for existing equipment: Rs. 23,047.50.", LISTED)
    both = _design(pvc_existing=True, head_unit_existing=True, existing_pvc=PIPES)
    assert _sheet(both).lines == ("Deduction for existing equipment: Rs. 31,047.50 "
                                  "(head unit 8,000.00, PVC 23,047.50).", LISTED)
    assert LISTED in _page(*_stored(both))
    # the subsidy is the percent of what is left, not of the standard figure's rest
    _, calculation = _stored(req)
    left = D(calculation["crops"][0]["jantri"]["regular"]) - D("23047.50")
    assert _sheet(req).subsidy == (left * D("0.7")).quantize(D(1), ROUND_HALF_UP)


def test_the_deduction_is_rounded_once() -> None:
    # 0.50 x 200.99 = 100.495: Rs. 100.50, in the record, the unit cost and on the page
    req = _design(pvc_existing=True, existing_pvc=[{"size_mm": 63, "qty": "0.50", "rate": "200.99"}])
    jantri = _stored(req)[1]["crops"][0]["jantri"]
    assert jantri["deductions"] == "100.50"
    assert D(jantri["regular"]) - D(jantri["regular_for_cap"]) == D("100.50")
    assert _sheet(req).lines[0] == "Deduction for existing equipment: Rs. 100.50."
    # two of them make 200.99, not twice 100.50; and the head unit's part stays whole
    row = {"size_mm": 63, "qty": "0.50", "rate": "200.99"}
    for rows, off, pvc in (([row], "8,100.50", "100.50"), ([row, row], "8,200.99", "200.99")):
        both = _design(pvc_existing=True, head_unit_existing=True, existing_pvc=rows)
        assert _sheet(both).lines[0] == (f"Deduction for existing equipment: Rs. {off} "
                                         f"(head unit 8,000.00, PVC {pvc}).")


def test_filters_and_flags_never_sent_print_as_none() -> None:
    request, calculation = _stored(_design(hydrocyclone_m3="20.0", gravel_filter_m3="10", pvc_existing=True))
    header = _tables(_page(request, calculation))[0]
    assert [header[8][3], header[9][3], header[9][1], header[10][1]] == ["20", "10", "No", "Yes"]
    request.update(hydrocyclone_m3=None, pvc_existing=None)
    for key in ("gravel_filter_m3", "head_unit_existing"):
        del request[key]
    header = _tables(_page(request, calculation))[0]
    assert [header[8][3], header[9][3], header[9][1], header[10][1]] == ["0", "0", "No", "No"]


# ── refused ──────────────────────────────────────────────────────────────────

def test_a_record_that_does_not_add_up_is_refused() -> None:
    request, calculation = _stored(_design())
    text = json.dumps(calculation)
    broken = json.loads(text)
    next(c for c in broken["crops"][0]["categories"] if c["code"] == "others")["farmer_share"] = "1.00"
    two = json.loads(text)
    two["crops"] *= 2
    bare = json.loads(text)
    del bare["crops"][0]["jantri"]["regular"]
    no_block = json.loads(text)
    del no_block["total"]["blocks"]["head_unit"]
    # another state's rules: 50,000 of sump in the total and in the share (F-1)
    sump = json.loads(text)
    sump["total"]["blocks"].update(sump="50000.00", total_incl_gst="160057.78")
    next(c for c in sump["crops"][0]["categories"] if c["code"] == "others")["farmer_share"] = "118044.83"
    whole = json.loads(text)
    for asked, record, code, why in (
            (request, broken, "others", "share"), (request, two, "others", "one crop"),
            (request, bare, "others", "regular"), (request, whole, "none", "category"),
            (request, no_block, "others", "no head_unit"), (request, sump, "others", "gross and the GST"),
            ({**request, "crops": request["crops"] * 2}, whole, "others", "one crop")):
        with pytest.raises(PrintError, match=why):
            build(asked, record, category_code=code, rates=RATES)


@pytest.mark.parametrize(("value", "want"), [
    ("0", "0"), ("999", "999"), ("1000", "1,000"), ("100000", "1,00,000"), ("12345678", "1,23,45,678")])
def test_rupees_in_indian_grouping(value: str, want: str) -> None:
    assert _grouped(D(value)) == want == service.whole(D(value))


# ── the sprinkler is UP's sheet ──────────────────────────────────────────────

def test_the_sprinkler_prints_on_ups_page() -> None:
    """RJ's own table and categories, invented rates. The unit cost is halfway between the
    table's 0.4 and 0.6 Ha. 1,265 + 200 inspection + 99.25 GST."""
    request, calculation = up_t._stored(up_t._sprinkler("0.5", 75).model_copy(update={"scheme": "RJ"}))
    page = _page(request, calculation, rates=up_t.RATES)
    top, summary, shares, *_ = _tables(page)
    assert "<title>RJ quotation" in page and "<h1>Quotation A</h1>" in page
    assert top[1] == ["Application / Registration No.", "", "Type of App.", "", "Set size", "75 mm"]
    assert summary[-1][-1] == "1,564.25"
    assert shares[1:] == [["Farmer Type", "Others farmer (70%)"], ["Unit Cost (Rs.)", "14,607.17"],
                          ["Subsidy (Rs.)", "1,094.98"], ["Farmer Share (Rs.)", "469.27"]]
