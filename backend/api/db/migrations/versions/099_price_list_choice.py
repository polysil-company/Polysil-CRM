"""099: a price list chosen on a quotation or an order; the refund limits (FS-098).

* `quotation` and `sales_order` gain `chosen_price_list_id`: the list the user
  picked, null for the automatic resolution (FS-010 rule 3). Written on drafts only;
  the freeze triggers of 012 and 013 refuse it after send and submit, as every
  column not on their allow-lists.
* `sales_order` is column-granted (013, 077, 089), so the new column is granted
  here (plan review B-1). `quotation` is granted at table level.
* No index: no policy reads the column (rule 9), and `price_list` has no DELETE
  grant, so the foreign key never checks a delete.
* The refund limits 026 meant to seed (`REFUND_LIMITS`) are inserted where the
  roles exist. On prod 026 ran before seed-prod created the roles, so refunds found
  no manager step (ISS-245). An existing row, live or soft-deleted, is left as it is
  (the unique key has no `deleted_at`), and the live count is reported (EC-10).

Revision ID: 099_price_list_choice
Revises: 098_website_content
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op

revision: str = "099_price_list_choice"
down_revision: str | None = "098_website_content"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"
TABLES = ("quotation", "sales_order")
COLUMN = "chosen_price_list_id"

GRANTS: dict[str, str] = {
    "sales_order": f"INSERT ({COLUMN}), UPDATE ({COLUMN})",
}

# 026's REFUND_LIMITS, as it declared them
REFUND_LIMITS = {"district_manager": "25000", "state_manager": "100000", "regional_manager": None}


def _refund_limits() -> str:
    rows = ", ".join(f"('{code}', {('NULL' if v is None else v)})" for code, v in REFUND_LIMITS.items())
    return f"""INSERT INTO approval_threshold (doc_type, role_id, territory_id, max_amount)
SELECT 'complaint', r.id, NULL, v.max_amount
  FROM (VALUES {rows}) AS v(code, max_amount)
  JOIN role r ON r.code = v.code AND r.deleted_at IS NULL
ON CONFLICT (doc_type, role_id, territory_id) DO NOTHING"""


def upgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ADD COLUMN {COLUMN} uuid REFERENCES price_list(id)")
    for table, verbs in GRANTS.items():
        op.execute(f"GRANT {verbs} ON {table} TO {APP_ROLE}")
    op.execute(_refund_limits())
    op.execute("""DO $$ DECLARE n int; BEGIN
        SELECT count(*) INTO n FROM approval_threshold WHERE doc_type = 'complaint' AND deleted_at IS NULL;
        RAISE NOTICE '099: % live refund limits', n;
    END $$""")


def downgrade() -> None:
    # the refund limits stay: 026 owns them, and an administrator may have edited them
    for table, verbs in GRANTS.items():
        op.execute(f"REVOKE {verbs} ON {table} FROM {APP_ROLE}")
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DROP COLUMN {COLUMN}")
