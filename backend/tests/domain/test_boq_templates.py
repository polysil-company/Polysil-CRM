"""FS-108: a BOQ template's rows turned into calculator lines (pure)."""

# ruff: noqa: E501  (inline figures)

from __future__ import annotations

from decimal import Decimal

import pytest

from api.domain import boq_templates as bt
from api.schemas import subsidy as calc

NOS = {"uom": "NOS.", "decimals": 0}
HA = {"uom": "HA", "decimals": 3}
MTR = {"uom": "MTR", "decimals": 3}


def _product(category: str = "both", *, sold: bool = True, eligible: bool = True,
             unit: dict[str, object] | None = None, name: str = "Item") -> bt.Product:
    u = unit or NOS
    return bt.Product(description=name, uom=str(u["uom"]), decimals=int(str(u["decimals"])),
                      category=category, sold=sold, eligible=eligible)


def _row(i: int, block: str, kind: str, qty: str | None, product: str | None = None) -> bt.Row:
    return bt.Row(f"r{i}", block, product or f"p{i}", kind,  # type: ignore[arg-type]
                  None if qty is None else Decimal(qty))


def test_limits_match_the_calculator() -> None:
    assert bt.LINE_LIMIT == calc.MAX_LINES
    assert bt.CROP_LIMIT == calc.MAX_CROPS
    assert bt.QTY_LIMIT == calc.MAX_MAGNITUDE


# ── quantities ──

def test_per_ha_on_a_hectare_unit_keeps_the_area() -> None:
    # the workbook's "PVC / HDPE Fittings": unit Hac, qty = the crop's area (EC-1)
    qty, rounded = bt.row_qty(_row(1, "field", "per_ha", "1"), Decimal("1.61"), 3)
    assert (qty, rounded) == (Decimal("1.610"), False)


def test_per_ha_on_a_whole_unit_rounds_up() -> None:
    # GAP-667: 1 valve per Ha on 1.3 Ha gives 2
    assert bt.row_qty(_row(1, "field", "per_ha", "1"), Decimal("1.3"), 0) == (Decimal("2"), False)
    assert bt.row_qty(_row(1, "field", "per_ha", "2"), Decimal("1.5"), 0) == (Decimal("3"), False)


def test_per_ha_never_passes_three_decimals() -> None:
    assert bt.row_qty(_row(1, "field", "per_ha", "0.333"), Decimal("1.001"), 3) == (Decimal("0.334"), False)


def test_fixed_is_the_quantity_and_typed_is_blank() -> None:
    assert bt.row_qty(_row(1, "head", "fixed", "2"), Decimal("4"), 0) == (Decimal("2"), False)
    assert bt.row_qty(_row(1, "field", "typed", None), Decimal("4"), 3) == (None, False)


def test_a_fixed_quantity_read_from_the_column_prints_in_its_unit() -> None:
    # numeric(12,3) hands back 1.000; on NOS. the line says "1", on MTR "2.500"
    qty, rounded = bt.row_qty(_row(1, "head", "fixed", "1.000"), Decimal("4"), 0)
    assert (f"{qty:f}", rounded) == ("1", False)
    qty, rounded = bt.row_qty(_row(1, "head", "fixed", "2.5"), Decimal("4"), 3)
    assert (f"{qty:f}", rounded) == ("2.500", False)


def test_a_fixed_quantity_off_its_unit_is_rounded_up_and_said() -> None:
    # EC-10: a unit changed from MTR to NOS. after the template was saved
    assert bt.row_qty(_row(1, "field", "fixed", "2.5"), Decimal("1"), 0) == (Decimal("3"), True)


@pytest.mark.parametrize(("value", "decimals", "ok"), [
    ("1", 0, True), ("1.5", 0, False), ("1.5", 3, True), ("1.0005", 3, False), ("2.000", 0, True)])
def test_fits(value: str, decimals: int, ok: bool) -> None:
    assert bt.fits(Decimal(value), decimals) is ok


# ── blocks and areas ──

def test_head_rows_once_on_the_group_area_field_rows_per_crop() -> None:
    rows = [_row(1, "head", "fixed", "1"), _row(2, "head", "per_ha", "1"),
            _row(3, "field", "per_ha", "1"), _row(4, "field", "fixed", "3")]
    products = {"p1": _product("head"), "p2": _product("head", unit=HA),
                "p3": _product("field", unit=HA), "p4": _product("field")}
    filled = bt.fill_lines(rows, products, [Decimal("1.61"), Decimal("1.22")], Decimal("4.000"))
    assert [ln.qty for ln in filled.head] == [Decimal("1"), Decimal("4.000")]
    assert [[ln.qty for ln in crop] for crop in filled.crops] == [[Decimal("1.610"), Decimal("3")],
                                                                   [Decimal("1.220"), Decimal("3")]]


def test_head_rows_on_the_crops_sum_without_a_group() -> None:
    rows = [_row(1, "head", "per_ha", "1")]
    filled = bt.fill_lines(rows, {"p1": _product("head", unit=HA)}, [Decimal("1.61"), Decimal("1.22")], None)
    assert filled.head[0].qty == Decimal("2.830")


def test_lines_keep_the_template_order() -> None:
    rows = [_row(i, "field", "fixed", "1") for i in range(1, 6)]
    filled = bt.fill_lines(rows, {f"p{i}": _product() for i in range(1, 6)}, [Decimal("1")], None)
    assert [ln.row_id for ln in filled.crops[0]] == ["r1", "r2", "r3", "r4", "r5"]


def test_the_same_product_twice_gives_two_lines() -> None:
    # the workbook lists "UPVC PIPE 90 MM" twice (EC-16)
    rows = [_row(1, "field", "fixed", "18", "pipe"), _row(2, "field", "fixed", "6", "pipe")]
    filled = bt.fill_lines(rows, {"pipe": _product("field", unit=MTR)}, [Decimal("1")], None)
    assert [ln.qty for ln in filled.crops[0]] == [Decimal("18"), Decimal("6")]


# ── skipped rows (rule 9) ──

@pytest.mark.parametrize(("product", "block", "reason"), [
    (None, "field", "inactive"),
    (_product(sold=False), "field", "inactive"),
    (_product(eligible=False), "field", "ineligible"),
    (_product("head"), "field", "wrong_block"),
    (_product("field"), "head", "wrong_block"),
])
def test_rows_that_cannot_be_used_are_skipped_once(product: bt.Product | None, block: str,
                                                   reason: str) -> None:
    rows = [_row(1, block, "fixed", "1"), _row(2, "field", "fixed", "1")]
    products = {"p2": _product("field")} | ({"p1": product} if product is not None else {})
    filled = bt.fill_lines(rows, products, [Decimal("1"), Decimal("2")], None)
    assert filled.skipped == (("r1", reason),)
    assert all(ln.row_id == "r2" for crop in filled.crops for ln in crop)
    assert filled.head == ()


def test_both_goes_in_either_block() -> None:
    assert bt.problem("head", _product("both")) is None
    assert bt.problem("field", _product("both")) is None


# ── the line limit (EC-9) ──

@pytest.mark.parametrize(("heads", "fields", "most"), [
    (20, 100, 1), (20, 90, 2), (0, 20, 10), (14, 28, 6), (5, 0, 10), (200, 1, 0)])
def test_max_crops(heads: int, fields: int, most: int) -> None:
    assert bt.max_crops(heads, fields) == most
