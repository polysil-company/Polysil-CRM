"""The `stock` import's rows (FS-093): a product, a quantity, and maybe its unit.

Pure. `parse_stock` reads each row; the service then reads the warehouse's stock
once and `finish_stock` works out each row's change, by mode:

- `add`: the quantity came in. The change is the quantity.
- `count`: the warehouse holds the quantity. The change is the count less the stock,
  or less the stock before the count date when one is given (rule 10).

Not `parse_lines`: a stock row has no pack multiple, a far higher cap (metres of
dripline run past a million), and the switched-off rule depends on the mode
(plan review R-3).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Literal

from api.domain.imports.cells import CellError, key, to_decimal
from api.domain.imports.reader import SheetRow
from api.domain.imports.rows import ProductLookups, RowResult, _get, _matched_column, _product

Mode = Literal["add", "count"]

# FS-093 rule 9, a stand-in (GAP-611). stock_count (094) refuses above it too.
# Room is left in numeric(14,3) for a change of a count plus a stock below zero.
STOCK_MAX = Decimal("99999999")
ZERO = Decimal(0)

# "1,250.000 Mtr": a number, then a unit's text (EC-5)
_NUMBER_THEN_UNIT = re.compile(r"^\s*(?P<n>[-+]?[\d,]*\.?\d+)\s*(?P<u>[^\d\s,.+-][^\d]*?)\s*$")

# EC-3: header words that say the column is a balance, or a movement
_BALANCE_WORDS = ("closing", "balance", "onhand", "physical", "count")
_MOVEMENT_WORDS = ("inward", "received", "receipt", "grn", "purchase", "arrival")
# "stock" alone reads as a balance; "Stock Inward" is a movement (code review F-4)
_WEAK_BALANCE = ("stock",)


def qty_text(v: Decimal) -> str:
    """As the stock list shows it (FS-023): `900`, not the ledger's `900.000`."""
    return format(v.normalize(), "f") if v != 0 else "0"


def split_unit(text: str) -> tuple[str, str]:
    """The number and the unit text after it. No unit: the text and ''."""
    m = _NUMBER_THEN_UNIT.match(text)
    if m is None:
        return text, ""
    return m.group("n"), m.group("u").strip()


def _unit(res: RowResult, field: str, text: str, units: Mapping[str, str],
          product_uom: str | None) -> None:
    """EC-5: a unit on the sheet must be the product's, by code or name."""
    if not text or product_uom is None:
        return
    code = units.get(key(text))
    if code is None:
        res.errors.setdefault(field, f"{text!r} is not a unit")
    elif key(code) != key(product_uom):
        res.errors.setdefault(field, f"the sheet's unit is {text!r}; this product is counted "
                                     f"in {product_uom}")


def parse_stock(rows: Sequence[SheetRow], mapping: Mapping[str, int], lk: ProductLookups,
                units: Mapping[str, str], mode: Mode) -> list[RowResult]:
    """Each row's product and quantity. `units` maps `key(code or name)` to a unit's
    code. A blank quantity is an error, never 0 (rule 5, GAP-609)."""
    out = []
    for r in rows:
        res = RowResult(r.row)
        product = _product(r, mapping, lk, res)
        if product is not None:
            res.values["item_code"] = product.item_code
            res.values["uom"] = product.uom_code
        uom = product.uom_code if product else None
        _unit(res, "uom", _get(r, mapping, "uom"), units, uom)
        raw = _get(r, mapping, "qty")
        number, cell_unit = split_unit(raw)
        _unit(res, "qty", cell_unit, units, uom)
        if not number:
            res.errors.setdefault("qty", "required")
        elif "qty" not in res.errors:
            places = product.uom_decimals if product else 3
            try:
                q = to_decimal(number, places=places, minimum=ZERO, maximum=STOCK_MAX,
                               exclusive_min=mode == "add")
                res.values["qty"] = format(q, "f")
            except CellError as exc:
                msg = str(exc)
                if product and ("decimal" in msg or "whole number" in msg):
                    msg = f"{product.uom_code} takes {places} decimal places"
                res.errors["qty"] = msg
        out.append(res)
    _repeats(out, mapping)
    return out


def _repeats(results: list[RowResult], mapping: Mapping[str, int]) -> None:
    """Rule 4: one row per product. Every row of a repeated product is an error, the
    first too: which figure was meant?"""
    where = _matched_column(mapping)
    rows: dict[str, list[int]] = {}
    for res in results:
        pid = res.values.get("product_id")
        if pid is not None:
            rows.setdefault(pid, []).append(res.row)
    for res in results:
        found = rows.get(res.values.get("product_id") or "", [])
        if len(found) > 1:
            other = next(n for n in found if n != res.row)
            res.errors.setdefault(where(res), f"also on row {other}; add the rows up into one")


def finish_stock(results: list[RowResult], *, mode: Mode, now: Mapping[str, Decimal],
                 active: Mapping[str, bool], base: Mapping[str, Decimal] | None = None,
                 adjusted: Mapping[str, str] | None = None) -> None:
    """Each good row's `on_hand` (now), `change` and `after`, and the refusals that
    need the stock. `base` is the stock before the count date and `adjusted` the
    products adjusted after it, as an IST date (count mode with a date only)."""
    for res in results:
        if not res.ok:
            continue
        pid = res.values["product_id"]
        qty = Decimal(res.values["qty"])
        on_hand = now.get(pid, ZERO)
        if mode == "add":
            change = qty
            if not active.get(pid, True):
                res.errors["qty"] = "switched off: stock cannot come in. Switch it on first."
                continue
        else:
            if adjusted is not None and pid in adjusted:
                res.errors["qty"] = (f"adjusted on {adjusted[pid]}, after the count date. Count "
                                     f"again, or import without a count date.")
                continue
            before = (base if base is not None else now).get(pid, ZERO)
            change = qty - before
            if change > 0 and not active.get(pid, True):
                # GAP-610: a count above the stock is stock coming in
                res.errors["qty"] = (f"switched off, and the count is above its stock "
                                     f"({before:f}). Switch it on, or record the count after.")
                continue
        res.values["on_hand"] = qty_text(on_hand)
        res.values["change"] = qty_text(change)
        res.values["after"] = qty_text(on_hand + change)


def counts(results: Sequence[RowResult], mode: Mode) -> dict[str, int]:
    good = [r for r in results if r.ok]
    changes = [r for r in good if Decimal(r.values["change"]) != 0]
    return {"changes": len(changes),
            "unchanged": len(good) - len(changes),
            "decreases": sum(1 for r in changes if Decimal(r.values["change"]) < 0),
            "below_zero": sum(1 for r in good if Decimal(r.values["on_hand"]) < 0)
            if mode == "add" else 0}


def fingerprint(results: Sequence[RowResult]) -> str:
    """EC-9: every good row's product, unit and quantity. A unit swapped for another
    with the same decimals keeps every quantity valid; this still changes."""
    rows = sorted((r.values["product_id"], r.values.get("uom") or "", r.values["qty"])
                  for r in results if r.ok)
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def preview_order(res: RowResult) -> tuple[int, Decimal, int]:
    """EC-17: decreases first, then the largest change for its stock, so a pump
    corrected by 40 is not hidden behind metres of pipe."""
    change = Decimal(res.values["change"])
    on_hand = abs(Decimal(res.values["on_hand"]))
    return (0 if change < 0 else 1, -(abs(change) / max(on_hand, Decimal(1))), res.row)


def header_warning(mode: Mode, header: str) -> str | None:
    """EC-3: a balance column read as receipts doubles the stock."""
    k = key(header)
    balance = any(w in k for w in _BALANCE_WORDS)
    movement = any(w in k for w in _MOVEMENT_WORDS)
    if mode == "add" and (balance or any(w in k for w in _WEAK_BALANCE)) and not movement:
        return (f"{header!r} looks like a balance. Add to stock writes each figure as stock "
                f"that came in. If the sheet is what the warehouse holds, use Set to the count.")
    if mode == "count" and movement and not balance:
        return (f"{header!r} looks like what came in. Set to the count makes each figure the "
                f"whole stock. If the sheet lists a delivery, use Add to stock.")
    return None
