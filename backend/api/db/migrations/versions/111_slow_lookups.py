# ruff: noqa: E501  (embedded SQL)

"""111: partner_names() and user_open_leads_bulk() stop scanning every lead (ISS-256).

* `partner_names()` ran `lead_visible`, `quotation_visible` and `order_visible` on
  every row in those tables, whichever dealers were asked about: 0.9 s on prod's 200
  leads. Each dealer's own rows are now read by index, and the look-up stops at the
  first visible one. Limiting the scan to the dealers asked about is not enough: it
  still checks every lead those dealers have, so it slows down as leads grow.
* `user_open_leads_bulk()` ran `authz_user_in_scope` once per lead. The leads are now
  counted per owner first, and each owner is checked once. MATERIALIZED keeps the
  planner from pushing the check back below the count.

Both return the same rows as before. Function text is patched by anchors in its live
text, as 103 and 110 did.

Revision ID: 111_slow_lookups
Revises: 110_people_names_speed
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "111_slow_lookups"
down_revision: str | None = "110_people_names_speed"
branch_labels = None
depends_on = None

PARTNERS = "partner_names(uuid[])"
OPEN_LEADS = "user_open_leads_bulk(uuid[])"

# function, the text up to 110, the text from 111
SWAPS = [
    (PARTNERS,
     "       AND (EXISTS (SELECT 1 FROM lead l WHERE l.assigned_partner_id = cp.id AND lead_visible(l.id))\n"
     "         OR EXISTS (SELECT 1 FROM quotation q WHERE q.partner_id = cp.id AND quotation_visible(q.id))\n"
     "         OR EXISTS (SELECT 1 FROM sales_order o WHERE o.partner_id = cp.id AND order_visible(o.id)))\n",
     "       AND COALESCE(\n"
     "            (SELECT true FROM sales_order o WHERE o.partner_id = cp.id AND order_visible(o.id) LIMIT 1),\n"
     "            (SELECT true FROM quotation q WHERE q.partner_id = cp.id AND quotation_visible(q.id) LIMIT 1),\n"
     "            (SELECT true FROM lead l WHERE l.assigned_partner_id = cp.id AND lead_visible(l.id) LIMIT 1),\n"
     "            false)\n"),
    (OPEN_LEADS,
     "        SELECT l.owner_user_id, count(*)::int\n"
     "          FROM lead l\n"
     "         WHERE l.owner_user_id = ANY(p_ids)\n"
     "           AND authz_user_in_scope(l.owner_user_id)\n"
     "           AND l.deleted_at IS NULL\n"
     "           AND l.stage NOT IN ('won', 'lost', 'merged')\n"
     "         GROUP BY l.owner_user_id;\n",
     "        WITH counted AS MATERIALIZED (\n"
     "            SELECT l.owner_user_id AS owner_id, count(*)::int AS n\n"
     "              FROM lead l\n"
     "             WHERE l.owner_user_id = ANY(p_ids)\n"
     "               AND l.deleted_at IS NULL\n"
     "               AND l.stage NOT IN ('won', 'lost', 'merged')\n"
     "             GROUP BY l.owner_user_id)\n"
     "        SELECT c.owner_id, c.n FROM counted c WHERE authz_user_in_scope(c.owner_id);\n"),
]


def _swap(sig: str, old: str, new: str) -> None:
    body = str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")
    if body.count(old) != 1:
        raise RuntimeError(f"111: {sig} anchor {old[:60]!r} found {body.count(old)} times")
    op.execute(body.replace(old, new))


def upgrade() -> None:
    for sig, old, new in SWAPS:
        _swap(sig, old, new)


def downgrade() -> None:
    for sig, old, new in reversed(SWAPS):
        _swap(sig, new, old)
