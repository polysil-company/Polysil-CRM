"""BOQ templates (FS-108): a template's rows turned into calculator lines.

Pure: no database, no rates. The service reads the rows and the products, calls
`fill_lines`, then prices what comes back. Quantities only; a line's rate is the
service's business (rule 8).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import Literal

Block = Literal["head", "field"]
QtyKind = Literal["fixed", "per_ha", "typed"]
Problem = Literal["inactive", "ineligible", "wrong_block"]

# The calculator's own limits (api/schemas/subsidy.py MAX_LINES, MAX_CROPS,
# MAX_MAGNITUDE; a test holds them equal). Repeated here because domain/ does not
# import the API's schemas.
LINE_LIMIT = 200
CROP_LIMIT = 10
QTY_LIMIT = Decimal("99999999.99")
QTY_PLACES = 3


@dataclass(frozen=True)
class Row:
    row_id: str
    block: Block
    product_id: str
    qty_kind: QtyKind
    qty: Decimal | None


@dataclass(frozen=True)
class Product:
    description: str
    uom: str
    decimals: int
    category: str          # quotation_category: head, field or both
    sold: bool             # active and not deleted
    eligible: bool         # is_subsidy_eligible


@dataclass(frozen=True)
class Line:
    row_id: str
    product_id: str
    description: str
    uom: str
    qty_kind: QtyKind
    qty: Decimal | None    # None: the co-ordinator types it
    rounded: bool          # a fixed quantity rounded up to its unit (EC-10)


@dataclass(frozen=True)
class Filled:
    head: tuple[Line, ...]
    crops: tuple[tuple[Line, ...], ...]
    skipped: tuple[tuple[str, Problem], ...]    # (row_id, reason), once per template row


def problem(block: Block, product: Product | None) -> Problem | None:
    """Why fill leaves this row out (rule 9), or None. A row is never moved to the
    other block: the block changes the group cost share."""
    if product is None or not product.sold:
        return "inactive"
    if not product.eligible:
        return "ineligible"
    if product.category not in ("both", block):
        return "wrong_block"
    return None


def round_up(value: Decimal, decimals: int) -> Decimal:
    """Up to the unit's decimals, never past the calculator's three (rule 7)."""
    places = min(max(decimals, 0), QTY_PLACES)
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_CEILING)


def fits(value: Decimal, decimals: int) -> bool:
    places = min(max(decimals, 0), QTY_PLACES)
    return value == value.quantize(Decimal(1).scaleb(-places))


def row_qty(row: Row, area: Decimal, decimals: int) -> tuple[Decimal | None, bool]:
    """The quantity for one row on this area, and whether a fixed one was rounded."""
    if row.qty_kind == "typed" or row.qty is None:
        return None, False
    if row.qty_kind == "fixed":
        # quantized either way, so 1.000 from numeric(12,3) prints "1" on NOS.
        q = round_up(row.qty, decimals)
        return q, q != row.qty
    # GAP-667: a whole-unit item per Ha rounds up (2.83 Ha of a 1-per-Ha NOS. item gives 3)
    return round_up(row.qty * area, decimals), False


def max_crops(head_rows: int, field_rows: int) -> int:
    """The most crop blocks this template fills without passing the calculator's
    line limit (EC-9): head lines once, field lines once per crop."""
    if field_rows == 0:
        return CROP_LIMIT
    return max(0, min(CROP_LIMIT, (LINE_LIMIT - head_rows) // field_rows))


def fill_lines(rows: list[Row], products: dict[str, Product], crop_areas: list[Decimal],
               group_area: Decimal | None) -> Filled:
    """Head rows once, on the group's area when given, else the crops' sum (rule 5).
    Field rows in every crop block, on that crop's area (rule 6). Rows whose product
    cannot be used are skipped once each (rule 9)."""
    usable: list[tuple[Row, Product]] = []
    skipped: list[tuple[str, Problem]] = []
    for row in rows:
        product = products.get(row.product_id)
        why = problem(row.block, product)
        if why is not None or product is None:
            skipped.append((row.row_id, why or "inactive"))
            continue
        usable.append((row, product))

    def line(row: Row, product: Product, area: Decimal) -> Line:
        qty, rounded = row_qty(row, area, product.decimals)
        return Line(row.row_id, row.product_id, product.description, product.uom, row.qty_kind,
                    qty, rounded)

    # GAP-670: a per-Ha head row is sized on the whole group's area
    head_area = group_area if group_area is not None else sum(crop_areas, Decimal(0))
    head = tuple(line(r, p, head_area) for r, p in usable if r.block == "head")
    # GAP-668: a fixed field row repeats in every crop block
    crops = tuple(tuple(line(r, p, area) for r, p in usable if r.block == "field")
                  for area in crop_areas)
    return Filled(head, crops, tuple(skipped))
