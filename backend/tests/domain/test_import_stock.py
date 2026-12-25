"""FS-093: a stock import's rows, their change by mode, and what they refuse.

Pure: a hand-built catalogue of a pipe in metres (0 decimals), a pump in numbers,
and a switched-off filter.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from api.domain.imports.fields import FIELDS, mapping_problems, suggest
from api.domain.imports.reader import SheetRow
from api.domain.imports.rows import ProductLookups, ProductRef, RowResult
from api.domain.imports.stock import (
    STOCK_MAX,
    counts,
    fingerprint,
    finish_stock,
    header_warning,
    parse_stock,
    preview_order,
    split_unit,
)
from api.domain.imports.template import FILE_NAMES, SHEET_TITLES

PIPE = ProductRef(id="p-pipe", description="DRIPLINE 16 MM", item_code="DL16", is_active=True,
                  uom_code="MTR", uom_decimals=0, pack_multiple=Decimal(500))
PUMP = ProductRef(id="p-pump", description="PUMP 1 HP", item_code="PMP1", is_active=True,
                  uom_code="NOS.", uom_decimals=0, pack_multiple=None)
FILTER = ProductRef(id="p-filter", description="SCREEN FILTER", item_code="SF1", is_active=False,
                    uom_code="NOS.", uom_decimals=0, pack_multiple=None)
LK = ProductLookups.build([PIPE, PUMP, FILTER])
UNITS = {"mtr": "MTR", "metre": "MTR", "nos": "NOS.", "numbers": "NOS.", "roll": "ROLL"}
ACTIVE = {p.id: p.is_active for p in (PIPE, PUMP, FILTER)}
MAP = {"item_code": 0, "qty": 1}
MAP_UOM = {"item_code": 0, "qty": 1, "uom": 2}


def _rows(*cells: tuple[str, ...]) -> list[SheetRow]:
    return [SheetRow(row=i + 2, cells=c) for i, c in enumerate(cells)]


def _one(mode: str, *cells: str, mapping: dict[str, int] = MAP) -> RowResult:
    return parse_stock(_rows(cells), mapping, LK, UNITS, mode)[0]   # type: ignore[arg-type]


# ── parsing ──────────────────────────────────────────────────────────────────

def test_a_row_finds_its_product_and_reads_the_quantity() -> None:
    r = _one("count", "DL16", "1,250")
    assert r.ok
    assert r.values == {"product_id": "p-pipe", "product": "DRIPLINE 16 MM",
                        "item_code": "DL16", "uom": "MTR", "qty": "1250"}


def test_add_needs_more_than_zero_and_count_takes_zero() -> None:
    assert _one("add", "DL16", "0").errors == {"qty": "must be more than 0"}
    assert _one("count", "DL16", "0").ok
    assert _one("count", "DL16", "-5").errors == {"qty": "must be at least 0"}


def test_a_blank_quantity_is_an_error_not_zero() -> None:
    # GAP-609: a blank closing stock in Tally may mean 0; we do not guess
    assert _one("count", "DL16", "").errors == {"qty": "required"}


def test_the_units_decimals_apply_and_no_pack_multiple() -> None:
    assert _one("count", "DL16", "12.5").errors == {"qty": "MTR takes 0 decimal places"}
    # 499 is not a multiple of the pipe's 500: stock is not sold in packs
    assert _one("add", "DL16", "499").ok


def test_the_cap_is_far_above_an_order_lines() -> None:
    assert _one("count", "DL16", "1250000").ok             # 1.25 million metres
    assert _one("count", "DL16", format(STOCK_MAX, "f")).ok
    assert _one("count", "DL16", "100000000").errors == {"qty": "must be at most 99999999"}


def test_a_unit_after_the_number_must_be_the_products() -> None:
    assert split_unit("1,250.000 Mtr") == ("1,250.000", "Mtr")
    assert split_unit("1250") == ("1250", "")
    assert _one("count", "DL16", "1,250 Mtr").values["qty"] == "1250"
    assert _one("count", "PMP1", "12 Nos").ok
    assert _one("count", "DL16", "3 ROLL").errors == {
        "qty": "the sheet's unit is 'ROLL'; this product is counted in MTR"}
    assert _one("count", "DL16", "3 bags").errors == {"qty": "'bags' is not a unit"}


def test_a_unit_column_must_be_the_products() -> None:
    assert _one("count", "DL16", "1250", "metre", mapping=MAP_UOM).ok
    assert _one("count", "DL16", "3", "ROLL", mapping=MAP_UOM).errors == {
        "uom": "the sheet's unit is 'ROLL'; this product is counted in MTR"}


def test_a_product_twice_is_an_error_on_both_rows() -> None:
    out = parse_stock(_rows(("DL16", "400"), ("PMP1", "2"), ("DL16", "600")), MAP, LK, UNITS,
                      "count")
    assert out[0].errors == {"item_code": "also on row 4; add the rows up into one"}
    assert out[1].ok
    assert out[2].errors == {"item_code": "also on row 2; add the rows up into one"}


def test_an_unknown_product_is_an_error() -> None:
    assert _one("add", "NOPE", "5").errors == {"item_code": "no product with item code 'NOPE'"}


# ── the change, by mode ──────────────────────────────────────────────────────

def _finished(mode: str, *rows: tuple[str, str], now: dict[str, Decimal] | None = None,
              base: dict[str, Decimal] | None = None,
              adjusted: dict[str, str] | None = None) -> list[RowResult]:
    out = parse_stock(_rows(*rows), MAP, LK, UNITS, mode)   # type: ignore[arg-type]
    finish_stock(out, mode=mode, now=now or {}, active=ACTIVE, base=base,  # type: ignore[arg-type]
                 adjusted=adjusted)
    return out


def test_add_changes_by_the_quantity() -> None:
    [r] = _finished("add", ("DL16", "300"), now={"p-pipe": Decimal(900)})
    assert (r.values["on_hand"], r.values["change"], r.values["after"]) == ("900", "300", "1200")


def test_count_changes_by_the_difference_and_a_match_is_unchanged() -> None:
    out = _finished("count", ("DL16", "1250"), ("PMP1", "4"),
                    now={"p-pipe": Decimal(900), "p-pump": Decimal(4)})
    assert (out[0].values["change"], out[0].values["after"]) == ("350", "1250")
    assert out[1].values["change"] == "0"
    assert counts(out, "count") == {"changes": 1, "unchanged": 1, "decreases": 0, "below_zero": 0}


def test_a_count_date_keeps_the_dispatches_after_it() -> None:
    # 10,000 at the count date; 2,000 dispatched since, so 8,000 now
    [r] = _finished("count", ("DL16", "10000"), now={"p-pipe": Decimal(8000)},
                    base={"p-pipe": Decimal(10000)}, adjusted={})
    assert (r.values["change"], r.values["after"]) == ("0", "8000")
    # the statement said 9,500 at that date: 500 less, whatever left since
    [r] = _finished("count", ("DL16", "9500"), now={"p-pipe": Decimal(8000)},
                    base={"p-pipe": Decimal(10000)}, adjusted={})
    assert (r.values["change"], r.values["after"]) == ("-500", "7500")


def test_an_adjustment_after_the_count_date_refuses_the_row() -> None:
    [r] = _finished("count", ("DL16", "10000"), now={"p-pipe": Decimal(8000)},
                    base={"p-pipe": Decimal(10000)}, adjusted={"p-pipe": "2026-12-02"})
    assert r.errors == {"qty": "adjusted on 2026-12-02, after the count date. Count again, or "
                               "import without a count date."}


def test_a_switched_off_product_takes_no_stock_in_but_can_be_counted_down() -> None:
    [r] = _finished("add", ("SF1", "5"))
    assert r.errors == {"qty": "switched off: stock cannot come in. Switch it on first."}
    [r] = _finished("count", ("SF1", "3"), now={"p-filter": Decimal(10)})
    assert r.ok and r.values["change"] == "-7"
    # GAP-610: below zero, a count of 0 is stock coming in
    [r] = _finished("count", ("SF1", "0"), now={"p-filter": Decimal(-4)})
    assert r.errors == {"qty": "switched off, and the count is above its stock (-4). Switch it "
                               "on, or record the count after."}


def test_add_counts_products_below_zero() -> None:
    out = _finished("add", ("DL16", "100"), ("PMP1", "1"), now={"p-pipe": Decimal(-50)})
    assert counts(out, "add")["below_zero"] == 1
    assert out[0].values["after"] == "50"


def test_decreases_come_first_then_the_change_for_its_stock() -> None:
    out = _finished("count", ("DL16", "11000"), ("PMP1", "6"), ("SF1", "1"),
                    now={"p-pipe": Decimal(10000), "p-pump": Decimal(2), "p-filter": Decimal(3)})
    ordered = sorted(out, key=preview_order)
    # the filter goes down; the pump triples; the pipe gains a tenth
    assert [r.values["product_id"] for r in ordered] == ["p-filter", "p-pump", "p-pipe"]


def test_the_fingerprint_follows_product_unit_and_quantity() -> None:
    a = _finished("count", ("DL16", "100"))
    b = _finished("count", ("DL16", "100"))
    c = _finished("count", ("DL16", "101"))
    assert fingerprint(a) == fingerprint(b) != fingerprint(c)
    b[0].values["uom"] = "ROLL"
    assert fingerprint(a) != fingerprint(b)


@pytest.mark.parametrize(("mode", "header", "warned"), [
    ("add", "Closing Stock", True), ("add", "Qty", False), ("add", "Received Qty", False),
    ("count", "Inward Qty", True), ("count", "Closing Stock", False), ("count", "GRN Qty", True),
    # code review F-4: a delivery's own header with "stock" in it
    ("add", "Stock Inward", False), ("add", "Received Stock", False), ("add", "Stock", True),
    ("count", "Stock Inward", True), ("count", "Closing Balance after Receipt", False)])
def test_a_column_named_for_the_other_mode_is_warned(mode: str, header: str, warned: bool) -> None:
    assert (header_warning(mode, header) is not None) is warned   # type: ignore[arg-type]


# ── fields and template ──────────────────────────────────────────────────────

def test_the_stock_fields_and_template() -> None:
    assert [f.key for f in FIELDS["stock"]] == ["item_code", "description", "qty", "uom"]
    assert FILE_NAMES["stock"] == "stock-import-template.xlsx"
    assert SHEET_TITLES["stock"] == "Stock"
    assert mapping_problems("stock", {"qty": 0}, 2) == {"mapping.item_code":
                                                        "match item_code or description"}


def test_a_quantity_column_is_never_remembered_for_stock() -> None:
    headers = ["Item", "Godown A", "Godown B"]
    remembered = {"description": "Item", "qty": "Godown B"}
    assert suggest("stock", headers, remembered) == {"description": 0}
    # a statement's own name still matches
    assert suggest("stock", ["Item Code", "Closing Stock"], remembered)["qty"] == 1
