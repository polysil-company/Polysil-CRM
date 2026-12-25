"""109: the leaver's leads can stay with their dealer, and the dispatch report's index (FS-110 Parts C and E).

- `partner_works_leads(p)`: the dealer is active and not deleted, read as the owner so
  a manager's handover does not depend on seeing a dealer outside their area (plan
  review R6, EC-16).
- `partner_unworked(p)`: no active login of the dealer and no active named staff on it,
  so the handover can say which kept leads nobody will pick up.
- `ix_dispatch_dispatched_at_live`: the dispatch report filters live dispatches by date
  (EC-26).

Revision ID: 109_handover_dispatch_report
Revises: 108_commission_per_lead
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op

revision: str = "109_handover_dispatch_report"
down_revision: str | None = "108_commission_per_lead"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"

FUNCTIONS: list[tuple[str, str]] = [
    ("partner_works_leads(uuid)", """CREATE FUNCTION partner_works_leads(p_partner uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    -- FS-110 Part C: a lead kept with a closed or deleted dealer would have nobody
    SELECT EXISTS (SELECT 1 FROM channel_partner
                    WHERE id = p_partner AND is_active AND deleted_at IS NULL)
$fn$"""),
    ("partner_unworked(uuid)", """CREATE FUNCTION partner_unworked(p_partner uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    -- FS-110 EC-16: no active login of the dealer and no active named staff
    SELECT NOT EXISTS (SELECT 1 FROM app_user u
                        WHERE u.partner_id = p_partner AND u.user_type = 'partner_user'
                          AND u.is_active AND u.deleted_at IS NULL)
       AND NOT EXISTS (SELECT 1 FROM partner_employee pe JOIN app_user u ON u.id = pe.user_id
                        WHERE pe.partner_id = p_partner AND pe.ended_at IS NULL
                          AND u.is_active AND u.deleted_at IS NULL)
$fn$"""),
]
FUNCTION_GRANTS = {sig: APP_ROLE for sig, _ in FUNCTIONS}

INDEXES = ["CREATE INDEX IF NOT EXISTS ix_dispatch_dispatched_at_live ON dispatch (dispatched_at) "
           "WHERE voided_at IS NULL"]


def upgrade() -> None:
    for sig, body in FUNCTIONS:
        op.execute(body)
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {FUNCTION_GRANTS[sig]}")
    for stmt in INDEXES:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_dispatch_dispatched_at_live")
    for sig, _ in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION IF EXISTS {sig}")
