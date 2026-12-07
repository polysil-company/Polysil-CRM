"""Which price list wins (FS-010 rule 3).

**Per product, not per document.** A document-wide resolution refuses a forty-line
quotation because one product is missing a rate, and it makes a state list a
wholesale replacement for the base rather than a partial override. Per product, a
state list carrying three corrections over a complete base list does what anyone
would expect.

**The most specific published list in force wins, and state outranks tier.** That
ordering is a deliberate guess in the reversible direction (GAP-087): the client's
own file is state-based and complete, so a tier list, when it arrives, is far more
likely a discount layer than a replacement. Tier-above-state would silently
override every state's own rates the day one tier list is loaded, which is the
expensive way to be wrong.

**When one document draws from more than one list, it says so.** That is the case
the precedence creates and cannot resolve on its own: a half-filled state list
published deliberately leaves some lines on the state's rates and some on the
base's. Right if the state list is a layer, a mispricing if it is a replacement,
and nobody has told us which.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping

from api.domain.pricing.types import PriceList, Rate, price_sales_type

MIXED = "mixed_price_lists"


def pick(rates: Iterable[Rate]) -> Rate | None:
    """The winner among the rates one product has, across the lists in force.

    Ties are resolved on the later `effective_from`, then on the list id, so the
    answer is deterministic. A tie at the same specificity should be impossible:
    the exclusion constraints refuse two published lists whose scope and range
    overlap, and this is the belt to that braces.
    """
    best: Rate | None = None
    for candidate in rates:
        if best is None or _outranks(candidate, best):
            best = candidate
    return best


def _outranks(candidate: Rate, incumbent: Rate) -> bool:
    a, b = candidate.price_list, incumbent.price_list
    if a.specificity != b.specificity:
        return a.specificity > b.specificity
    if a.effective_from != b.effective_from:
        return a.effective_from > b.effective_from
    return a.id > b.id


def mixed_list_warning(chosen: Mapping[str, Rate]) -> str | None:
    """Rule 3's warning. `None` when every line came from one list."""
    counts: dict[str, tuple[str, int]] = {}
    for rate in chosen.values():
        name, n = counts.get(rate.price_list.id, (rate.price_list.name, 0))
        counts[rate.price_list.id] = (name, n + 1)
    if len(counts) < 2:
        return None
    parts = ", ".join(f"{n} from {name!r}" for name, n in
                      sorted(counts.values(), key=lambda c: (-c[1], c[0])))
    return (f"{MIXED}: the lines resolved from more than one price list ({parts}). "
            "That is correct if a state, tier or sale-type list is a layer over a wider "
            "list and a mispricing if it was meant to replace it, which is still an open "
            "question.")


def applicable(lists: Iterable[PriceList], *, state_territory_id: str | None,
               tier: str | None, sales_type: str | None = None) -> list[PriceList]:
    """The lists whose scope a caller in this state and tier, pricing this sale
    type, may draw from.

    A list scoped to another state, another tier or another sale type is not
    applicable, regardless of what the read policy allowed. The policy stops a
    partner *seeing* a tier above them; this stops anyone *pricing* from a scope
    that is not theirs. `sales_type` is already mapped by `price_sales_type`:
    `None` draws from general lists only (FS-061 rule 2).
    """
    out = []
    for pl in lists:
        if pl.state_territory_id is not None and pl.state_territory_id != state_territory_id:
            continue
        if pl.channel_tier is not None and pl.channel_tier != tier:
            continue
        if pl.sales_type is not None and pl.sales_type != sales_type:
            continue
        out.append(pl)
    return out


# ── a list chosen for a document (FS-098) ───────────────────────────────────

SUBSIDISED = "subsidised"


def chosen_list_problems(pl: PriceList, *, status: str, is_active: bool, day: dt.date,
                         state_territory_id: str | None, tier: str | None,
                         document_type: str | None, new: bool) -> str | None:
    """Why a chosen list may not price this document, or None (FS-098 rules 1, 2, 2c).

    Checked on the list's header before any item loads, so a list that does not
    apply is named as such and never reads as every product unpriced (rule 4d).
    The sale type may differ from the document's, except that a subsidised
    document takes a subsidised or a general list only (owner, 6 Dec). `is_active`
    is read for a new choice only: a stored choice survives a later switch-off, as
    resolution never reads the flag (rule 2c, 4b)."""
    if status != "published":
        return f"{pl.name!r} is not published."
    if not (pl.effective_from <= day and (pl.effective_to is None or day < pl.effective_to)):
        return f"{pl.name!r} is not in force on {day}."
    if pl.state_territory_id is not None and pl.state_territory_id != state_territory_id:
        return f"{pl.name!r} prices another state."
    if pl.channel_tier is not None and pl.channel_tier != tier:
        return f"{pl.name!r} prices another tier."
    if document_type == SUBSIDISED and pl.sales_type not in (None, SUBSIDISED):
        return "A subsidised document is priced from a subsidy list or a general one."
    if new and not is_active:
        return f"{pl.name!r} is switched off."
    return None


def other_sale_type(pl: PriceList, document_type: str | None) -> bool:
    """Rule 2's warning: a typed list that is not the one the document's type
    resolves to. A general list never warns; an export (general lists only) warns
    on any typed list."""
    return pl.sales_type is not None and pl.sales_type != price_sales_type(document_type)


def other_sale_type_warning(name: str, list_type: str, document_type: str | None) -> str:
    return (f"price_list_other_sale_type: the lines are priced from {name!r}, a {list_type} "
            f"list, on a {document_type or 'general'} document.")
