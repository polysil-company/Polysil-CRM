"""The pricing engine's inputs and outputs: frozen dataclasses of `Decimal`,
nothing from SQLAlchemy or pydantic (CLAUDE.md rule 1).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

ZERO = Decimal("0")


class PricingError(Exception):
    """A refusal the service turns into a 422 naming the field."""

    def __init__(self, code: str, message: str, field_path: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field_path = field_path


class Tier(StrEnum):
    """`channel_tier`, created by migration 004 and shared with `price_list`.
    `FARMER` is the tier no partner holds: a request with no partner resolves it."""

    DISTRIBUTOR = "distributor"
    DEALER = "dealer"
    SUB_DEALER = "sub_dealer"
    FARMER = "farmer"


# ── masters, as the service hands them to the domain ─────────────────────────

@dataclass(frozen=True)
class PriceList:
    id: str
    name: str
    state_territory_id: str | None
    channel_tier: Tier | None
    effective_from: dt.date
    effective_to: dt.date | None
    is_provisional: bool
    sales_type: str | None = None

    @property
    def specificity(self) -> int:
        """Rule 3's precedence, as a number. State outranks tier: a tier list is
        far more likely a discount layer than a wholesale replacement, and the
        other order would silently override every state's own rates the day one
        tier list arrives (GAP-087).

        A list for one sale type outranks every general list, whatever their state
        or tier (FS-061 rule 3, GAP-475): a separate commercial or subsidy list is
        the price meant for that sale."""
        rank = 4 if self.sales_type is not None else 0
        if self.state_territory_id is not None and self.channel_tier is not None:
            return rank + 3
        if self.state_territory_id is not None:
            return rank + 2
        if self.channel_tier is not None:
            return rank + 1
        return rank


# FS-061: the sale types a price list may be scoped to.
PRICE_LIST_SALES_TYPES: tuple[str, ...] = ("commercial", "industrial", "subsidised")

# FS-098 (ISS-245): a free replacement and a sample price from the commercial lists,
# then the general ones. The rate only records the value of goods given away, and
# prod keeps no general list in force. GAP-628: a product only an industrial or a
# subsidy list prices is still unpriced. Export stays on general lists (GAP-469).
_PRICED_AS_COMMERCIAL: tuple[str, ...] = ("replacement", "sample")


def price_sales_type(kind: str | None) -> str | None:
    """The price-list sale type a quotation sale type or an order type prices from.
    `None` means general lists only."""
    if kind in _PRICED_AS_COMMERCIAL:
        return "commercial"
    return kind if kind in PRICE_LIST_SALES_TYPES else None


@dataclass(frozen=True)
class Rate:
    """One product's rate inside one list."""

    price_list_item_id: str
    price_list: PriceList
    rate: Decimal


@dataclass(frozen=True)
class TaxRate:
    """The slab for an HSN code, and the classification that reached it. Two dated
    masters, so both ids travel: a document snapshots what it was taxed with."""

    gst_rate_id: str
    hsn_code: str
    slab: Decimal                  # a percentage: 5.00, 18.00
    is_provisional: bool


@dataclass(frozen=True)
class Product:
    id: str
    description: str
    uom_code: str
    uom_decimals: int
    pack_multiple: Decimal | None
    is_active: bool
    provisional_fields: frozenset[str] = field(default_factory=frozenset)


# ── a line, in and out ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class LineInput:
    product: Product
    qty: Decimal
    discount_pct: Decimal = ZERO


@dataclass(frozen=True)
class DiscountStep:
    """One tier of the cascade (FS-005 rule 6): its percentage, the amount it took
    off the running balance, and the balance it left. Stored, never recomputed."""

    pct: Decimal
    amount: Decimal
    after: Decimal


@dataclass(frozen=True)
class LineTax:
    """Every figure the invoice prints, in the order it prints them. `gross` is
    returned so no client derives it and lands on a different paisa. `discount` is
    the sum of every tier's amount; `steps` are the tiers themselves."""

    gross: Decimal
    discount: Decimal
    taxable: Decimal
    cgst_rate: Decimal
    sgst_rate: Decimal
    igst_rate: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal
    steps: tuple[DiscountStep, ...] = ()


@dataclass(frozen=True)
class PricedLine:
    product: Product
    qty: Decimal
    discount_pct: Decimal
    rate: Rate
    tax: TaxRate
    money: LineTax
    # the cascade as requested, tier one first; `discount_pct` is its first entry
    discounts: tuple[Decimal, ...] = ()
    # FS-069: the slab the user chose, when it differs from the HSN's. None means
    # the line follows `tax.slab`.
    chosen_slab: Decimal | None = None

    @property
    def slab(self) -> Decimal:
        """The line's slab: the chosen one, else the HSN's. Under a LUT the rates
        charged are 0 and this still holds the line's own slab."""
        return self.chosen_slab if self.chosen_slab is not None else self.tax.slab

    @property
    def chosen(self) -> bool:
        return self.chosen_slab is not None

    @property
    def provisional_fields(self) -> tuple[str, ...]:
        """What on this line is still a stand-in of ours rather than the client's.
        `rate` comes from the list, the tax fields from the product. A chosen slab
        is the user's, so it is never a stand-in (FS-069 rule 17)."""
        out = {f for f in self.product.provisional_fields if f in ("hsn_code", "gst_slab")}
        if self.rate.price_list.is_provisional:
            out.add("rate")
        if self.tax.is_provisional:
            out.add("gst_slab")
        if self.chosen:
            out.discard("gst_slab")
        return tuple(sorted(out))


@dataclass(frozen=True)
class FreightTax:
    """FS-069: the document's freight, taxed like a line of quantity one. No
    discount and no price list (rule 6)."""

    amount: Decimal
    slab: Decimal
    chosen: bool
    money: LineTax
    kind: str = "freight"


@dataclass(frozen=True)
class DocumentTotals:
    gross: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal


@dataclass(frozen=True)
class PricedDocument:
    lines: tuple[PricedLine, ...]
    totals: DocumentTotals
    intra_state: bool
    warnings: tuple[str, ...]
    freight: FreightTax | None = None
    # FS-088: every charge but freight, by kind
    extra_charges: tuple[FreightTax, ...] = ()

    def charge(self, kind: str) -> FreightTax | None:
        if kind == "freight":
            return self.freight
        return next((c for c in self.extra_charges if c.kind == kind), None)
