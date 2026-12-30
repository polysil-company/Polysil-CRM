"""FS-110 Part A (Client-Questions 60.2, 60.3): on a GGRC subsidy document every
material line is an item from the price list, at the list's rate on the price date,
in the item's own unit. The designer picks; nothing is typed.

Checked where a calculation is saved: a subsidised quotation's subsidy and a
subsidy application. The standalone calculator is a preview that stores nothing
and stays open to typed lines (GAP-690). Installation, transport and the sump keep
their scheme rates. Other schemes are unchanged (GAP-669).

The rates are resolved as the BOQ template fill resolves them (FS-108): the place
of supply's state, the buyer's tier, and a chosen list when there is one."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.domain.pricing.resolve import pick
from api.domain.pricing.types import PriceList, Rate, price_sales_type
from api.errors import ValidationFailed
from api.schemas.subsidy import CalculateRequest, Line
from api.services import pricing

LOCKED_SCHEMES = frozenset({"GGRC"})
SALE_TYPE = "subsidised"


def _lines(req: CalculateRequest) -> list[tuple[str, Line]]:
    out = [(f"calculation.head_lines[{i}]", ln) for i, ln in enumerate(req.head_lines)]
    for c, crop in enumerate(req.crops):
        out += [(f"calculation.crops[{c}].lines[{i}]", ln) for i, ln in enumerate(crop.lines)]
    return out


async def check_quantities(db: AsyncSession, req: CalculateRequest) -> None:
    """BE-060: a saved design's quantity fits the decimals of its item's unit, as a
    quotation's does. Every scheme. A line with no item, or in a unit other than the
    item's own, is left alone: its quantity is not in the item's unit."""
    lines = [(path, ln) for path, ln in _lines(req) if ln.product_id]
    if not lines:
        return
    units = {r.id: r for r in (await db.execute(text(
        "SELECT p.id::text AS id, u.code::text AS uom, u.decimals FROM product p "
        "JOIN uom u ON u.id = p.uom_id WHERE p.id = ANY(CAST(:i AS uuid[]))"),
        {"i": sorted({str(ln.product_id).lower() for _, ln in lines})})).all()}
    bad: dict[str, str] = {}
    for path, ln in lines:
        unit = units.get(str(ln.product_id).lower())
        if unit is None or _unit(ln.uom) != _unit(unit.uom):
            continue
        if problem := pricing.decimals_problem(unit.uom, unit.decimals, Decimal(ln.qty)):
            bad[f"{path}.qty"] = problem
    if bad:
        raise ValidationFailed(fields=bad)


def _unit(code: str) -> str:
    return code.strip().rstrip(".").lower()


async def _listed(db: AsyncSession, req: CalculateRequest, *, place_territory_id: str,
                  partner_id: str | None, chosen_list_id: str | None,
                  as_of: dt.date) -> dict[str, Rate]:
    """The price list's winning rate for each of the request's items, by product id."""
    ids = sorted({str(ln.product_id).lower() for _, ln in _lines(req) if ln.product_id})
    _, tier, state = await pricing.resolve_scope(db, partner_id=partner_id,
                                                 place_of_supply_territory_id=place_territory_id)
    only: PriceList | None = None
    if chosen_list_id is not None:
        only = await pricing.chosen_list(db, chosen_list_id, day=as_of, state_territory_id=state,
                                         tier=tier, document_type=SALE_TYPE, new=False)
    rates = await pricing.load_rates(db, ids, as_of=as_of, state_territory_id=state, tier=tier,
                                     sales_type=price_sales_type(SALE_TYPE), only=only)
    return {pid: rate for pid in ids if (rate := pick(rates.get(pid, []))) is not None}


async def reprice(db: AsyncSession, req: CalculateRequest, *, place_territory_id: str,
                  partner_id: str | None, chosen_list_id: str | None,
                  as_of: dt.date) -> CalculateRequest:
    """FS-112 rev 2: a stored design at the list's rates on another document's price
    date. Only the rate moves. The unit stays as stored, so a unit changed since is
    still `check`'s refusal: the stored quantity is in the old one. A line with no
    product or no price is left for `check` too."""
    if req.scheme.upper() not in LOCKED_SCHEMES:
        return req
    listed = await _listed(db, req, place_territory_id=place_territory_id, partner_id=partner_id,
                           chosen_list_id=chosen_list_id, as_of=as_of)

    def at_list(lines: list[Line]) -> list[Line]:
        return [ln.model_copy(update={"rate": listed[str(ln.product_id).lower()].rate})
                if ln.product_id and str(ln.product_id).lower() in listed else ln for ln in lines]
    return req.model_copy(update={
        "head_lines": at_list(req.head_lines),
        "crops": [c.model_copy(update={"lines": at_list(c.lines)}) for c in req.crops]})


async def check(db: AsyncSession, req: CalculateRequest, *, place_territory_id: str,
                partner_id: str | None, chosen_list_id: str | None, as_of: dt.date) -> None:
    """Refuse a GGRC request whose material lines are not the price list's."""
    if req.scheme.upper() not in LOCKED_SCHEMES:
        return
    lines = _lines(req)
    missing = {f"{path}.product_id": "Pick the item from the price list."
               for path, ln in lines if not ln.product_id}
    if missing:
        raise ValidationFailed("On a GGRC quotation every item comes from the price list.",
                               code="product_required", fields=missing)
    ids = sorted({str(ln.product_id).lower() for _, ln in lines})
    listed = await _listed(db, req, place_territory_id=place_territory_id, partner_id=partner_id,
                           chosen_list_id=chosen_list_id, as_of=as_of)
    uoms = {r.id: r.uom for r in (await db.execute(text(
        "SELECT p.id::text AS id, u.code::text AS uom FROM product p JOIN uom u ON u.id = p.uom_id "
        "WHERE p.id = ANY(CAST(:i AS uuid[]))"), {"i": ids})).all()}
    bad: dict[str, str] = {}
    code = "rate_locked"
    for path, ln in lines:
        pid = str(ln.product_id).lower()
        rate = listed.get(pid)
        if rate is None:
            bad[f"{path}.product_id"] = f"No price on {as_of.isoformat()} in the price list."
            code = "product_not_priced"
        elif uoms.get(pid) is not None and ln.uom.strip().lower() != str(uoms[pid]).lower():
            bad[f"{path}.uom"] = f"This item is sold per {uoms[pid]}."
            code = "uom_mismatch" if code == "rate_locked" else code
        elif Decimal(ln.rate) != Decimal(rate.rate):
            bad[f"{path}.rate"] = f"The price list says {rate.rate} on {as_of.isoformat()}."
    if bad:
        raise ValidationFailed("GGRC rates come from the price list on the price date.",
                               code=code, fields=bad)
