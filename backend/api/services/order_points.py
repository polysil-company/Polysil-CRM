"""Reward points shown on a sales order (FS-104, client item 13).

Read under the caller's own policies, never a definer (FS-032: the ledger is read
that way). Expected follows `reward_earn_order()`'s arithmetic; earned is the ledger.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Any, Final, Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.schemas import orders as sch
from api.services.clock import IST, today_ist

EARNING_TYPES: Final = frozenset({"commercial", "industrial"})       # EC-1, GAP-649
EXPECTED_STATUSES: Final = frozenset({"submitted", "approved", "partially_dispatched"})
EARNED_STATUSES: Final = frozenset({"dispatched", "closed_short"})
CAP: Final = 1_000_000_000                                            # 091's balance ceiling
# the ledger says user, the API says staff (R-3); the rule says staff
_API_HOLDER: Final[dict[str, Literal["partner", "staff"]]] = {
    "partner": "partner", "user": "staff", "staff": "staff"}

# The trigger's own arithmetic (rule 4): per rule floor(value / per_amount) * points,
# summed per holder; the value is the line taxable sum under the caller's RLS, never
# sales_order.taxable (freight) or scheme_line_basis() (a definer, EC-4, R-4)
_EXPECTED = """
WITH v AS (SELECT coalesce(sum(l.taxable), 0) AS value FROM order_line l
            WHERE l.sales_order_id = CAST(:o AS uuid)),
     r AS (SELECT x.holder::text AS holder, floor(v.value / x.per_amount) * x.points AS pts
             FROM reward_rule x CROSS JOIN v
            WHERE x.basis = 'order_value' AND x.is_active
              AND x.valid_from <= :d AND (x.valid_to IS NULL OR x.valid_to >= :d)),
     h AS (SELECT holder, least(sum(pts), :cap) AS pts FROM r GROUP BY holder)
SELECT 'partner' AS holder, c.name AS name, h.pts FROM h
  JOIN channel_partner c ON c.id = CAST(:p AS uuid)
 WHERE h.holder = 'partner' AND :show_partner AND h.pts > 0
UNION ALL
SELECT 'staff', u.full_name, h.pts FROM h
  JOIN app_user u ON u.id = CAST(:u AS uuid) AND u.partner_id IS NULL
 WHERE h.holder = 'staff' AND h.pts > 0"""

_EARNED = """
SELECT l.holder_type::text AS holder, coalesce(c.name, u.full_name) AS name, sum(l.points) AS pts
  FROM reward_ledger l
  LEFT JOIN channel_partner c ON c.id = l.partner_id
  LEFT JOIN app_user u ON u.id = l.user_id
 WHERE l.source_order_id = CAST(:o AS uuid) AND l.kind = 'earned'
   AND l.rule_id IS NOT NULL AND l.reversed_at IS NULL
 GROUP BY l.holder_type, l.partner_id, l.user_id, c.name, u.full_name
HAVING sum(l.points) > 0"""


def _holders(rows: Sequence[Any]) -> list[sch.PointsHolder]:
    # both name columns are NOT NULL and read under the row's own RLS: "" is a fallback only
    out = [sch.PointsHolder(holder=_API_HOLDER[r.holder], name=r.name or "", points=int(r.pts))
           for r in rows]
    return sorted(out, key=lambda h: (h.holder != "partner", h.name))


def _last_dispatch_day(dispatches: Sequence[sch.Dispatch]) -> str | None:
    live = [dt.datetime.fromisoformat(d.dispatched_at) for d in dispatches if d.voided_at is None]
    return max(live).astimezone(IST).date().isoformat() if live else None


async def order_points(db: AsyncSession, caller: Caller, *, order_id: str, status: str,
                       order_type: str, partner_id: str | None, owner_user_id: str | None,
                       dispatches: Sequence[sch.Dispatch]) -> sch.OrderPoints | None:
    """FS-104 rules 1 to 5. Gated first, so most reads cost no query (EC-11)."""
    if (order_type not in EARNING_TYPES or "rewards" not in caller.scopes
            or status not in EXPECTED_STATUSES | EARNED_STATUSES):
        return None
    if status in EARNED_STATUSES:
        rows = (await db.execute(text(_EARNED), {"o": order_id})).all()
        return sch.OrderPoints(kind="earned", holders=_holders(rows),
                               as_of=_last_dispatch_day(dispatches))
    today = today_ist()
    # the ledger policy's partner clause, from the caller in memory (R-6)
    show_partner = caller.partner_id is not None or caller.scopes.get("rewards") != "own"
    rows = (await db.execute(text(_EXPECTED), {
        "o": order_id, "d": today, "cap": CAP, "p": partner_id, "u": owner_user_id,
        "show_partner": show_partner})).all()
    return sch.OrderPoints(kind="expected", holders=_holders(rows), as_of=today.isoformat())
