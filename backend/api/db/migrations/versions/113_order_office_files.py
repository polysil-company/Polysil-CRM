"""113: a sales order's documents may be Word or Excel files (FS-113).

061 wrote the content type check inline, so Postgres named it. It is replaced by a
named one: the five types on any record, and `.docx` and `.xlsx` on a sales order.

112 (FS-111) is not merged yet; whichever merges second re-points.

Revision ID: 113_order_office_files
Revises: 111_slow_lookups
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op

revision: str = "113_order_office_files"
down_revision: str | None = "111_slow_lookups"
branch_labels = None
depends_on = None

BASE = "'image/jpeg', 'image/png', 'image/webp', 'image/heic', 'application/pdf'"
OFFICE = ("'application/vnd.openxmlformats-officedocument.wordprocessingml.document', "
          "'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'")


def upgrade() -> None:
    op.execute("ALTER TABLE record_document DROP CONSTRAINT record_document_content_type_check")
    op.execute("ALTER TABLE record_document ADD CONSTRAINT ck_record_document_content_type CHECK ("
               f"content_type IN ({BASE}) OR (record_type = 'sales_order' AND content_type IN ({OFFICE})))")


def downgrade() -> None:
    # A removed document keeps its row, so it counts too.
    op.execute(f"""DO $do$ BEGIN
    IF EXISTS (SELECT 1 FROM record_document WHERE content_type IN ({OFFICE})) THEN
        RAISE EXCEPTION '113 downgrade: Word or Excel documents exist, removed ones included';
    END IF;
END $do$""")
    op.execute("ALTER TABLE record_document DROP CONSTRAINT ck_record_document_content_type")
    op.execute("ALTER TABLE record_document ADD CONSTRAINT record_document_content_type_check "
               f"CHECK (content_type IN ({BASE}))")
