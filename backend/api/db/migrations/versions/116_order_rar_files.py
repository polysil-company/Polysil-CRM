"""116: a sales order's documents may be RAR files (FS-113 rev 4).

113's check with one more type, on a sales order only.

Revision ID: 116_order_rar_files
Revises: 115_installation_on_subsidised
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op

revision: str = "116_order_rar_files"
down_revision: str | None = "115_installation_on_subsidised"
branch_labels = None
depends_on = None

BASE = "'image/jpeg', 'image/png', 'image/webp', 'image/heic', 'application/pdf'"
OFFICE = ("'application/vnd.openxmlformats-officedocument.wordprocessingml.document', "
          "'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'")
RAR = "'application/vnd.rar'"


def _check(on_order: str) -> None:
    op.execute("ALTER TABLE record_document DROP CONSTRAINT ck_record_document_content_type")
    op.execute("ALTER TABLE record_document ADD CONSTRAINT ck_record_document_content_type CHECK ("
               f"content_type IN ({BASE}) OR (record_type = 'sales_order' AND content_type IN ({on_order})))")


def upgrade() -> None:
    _check(f"{OFFICE}, {RAR}")


def downgrade() -> None:
    # A removed document keeps its row, so it counts too.
    op.execute(f"""DO $do$ BEGIN
    IF EXISTS (SELECT 1 FROM record_document WHERE content_type = {RAR}) THEN
        RAISE EXCEPTION '116 downgrade: RAR documents exist, removed ones included';
    END IF;
END $do$""")
    _check(OFFICE)
