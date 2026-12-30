# ruff: noqa: E501  (embedded SQL)

"""110: people_names() is fast again (ISS-255).

103 added `app_current_partner() IS NULL` bare inside the lead branch's OR. A bare
function call costs as much as `lead_visible(l.id)`, so the planner ran
`lead_visible` first: on every lead, once per person asked about. On prod (200
leads, 72 people) one call took 42 s and the salesperson report timed out.

* The call is wrapped in a scalar subselect (CLAUDE.md rule 8): it runs once per
  statement, the cheap column test goes first, and `lead_visible` runs only on a
  person's own leads.
* The three task branches become one. Each ran `task_visible` on every task as a
  hashed subplan; one EXISTS with the three columns ORed tests the columns first.
  Same rows: EXISTS(a) OR EXISTS(b) OR EXISTS(c) is EXISTS(a OR b OR c).

Function text is patched by anchors in its live text, as 103 did.

Revision ID: 110_people_names_speed
Revises: 109_handover_dispatch_report
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "110_people_names_speed"
down_revision: str | None = "109_handover_dispatch_report"
branch_labels = None
depends_on = None

SIG = "people_names(uuid[])"
PAIRS = [
    ("OR (l.win_requested_by = u.id AND app_current_partner() IS NULL))",
     "OR (l.win_requested_by = u.id AND (SELECT app_current_partner()) IS NULL))"),
    ("         OR EXISTS (SELECT 1 FROM task t WHERE t.assigned_to = u.id AND task_visible(t.id))\n"
     "         OR EXISTS (SELECT 1 FROM task t WHERE t.assigned_by = u.id AND task_visible(t.id))\n"
     "         OR EXISTS (SELECT 1 FROM task t WHERE t.completed_by = u.id AND task_visible(t.id))\n",
     "         OR EXISTS (SELECT 1 FROM task t\n"
     "                     WHERE (t.assigned_to = u.id OR t.assigned_by = u.id OR t.completed_by = u.id)\n"
     "                       AND task_visible(t.id))\n"),
]


def _live() -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{SIG}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _swap(pairs: list[tuple[str, str]]) -> None:
    body = _live()
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"110: {SIG} anchor {old[:60]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    op.execute(body)


def upgrade() -> None:
    _swap(PAIRS)


def downgrade() -> None:
    _swap([(new, old) for old, new in reversed(PAIRS)])
