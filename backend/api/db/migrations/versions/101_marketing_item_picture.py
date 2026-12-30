"""101: a picture for each marketing material item (FS-100, BE-047).

Five columns on `marketing_material`, set or cleared together. The table is
table-granted to app_role (038) and audited (`audit_row`), so no grant, policy
or trigger changes. The objects live in storage under `marketing/`.

Revision ID: 101_marketing_item_picture
Revises: 100_reports_to
"""

from __future__ import annotations

from alembic import op

revision: str = "101_marketing_item_picture"
down_revision: str | None = "100_reports_to"
branch_labels = None
depends_on = None

COLUMNS = ("image_key", "image_thumb_key", "image_content_type", "image_sha256", "image_updated_at")


def upgrade() -> None:
    op.execute("ALTER TABLE marketing_material ADD COLUMN image_key text, "
               "ADD COLUMN image_thumb_key text, ADD COLUMN image_content_type text, "
               "ADD COLUMN image_sha256 text, ADD COLUMN image_updated_at timestamptz")
    # FS-100 rule 4: one statement sets or clears all five, so a picture is whole or absent
    op.execute("ALTER TABLE marketing_material ADD CONSTRAINT ck_marketing_material_image CHECK ("
               "(image_key IS NULL) = (image_thumb_key IS NULL) "
               "AND (image_key IS NULL) = (image_content_type IS NULL) "
               "AND (image_key IS NULL) = (image_sha256 IS NULL) "
               "AND (image_key IS NULL) = (image_updated_at IS NULL))")


def downgrade() -> None:
    op.execute("ALTER TABLE marketing_material DROP CONSTRAINT ck_marketing_material_image")
    op.execute("ALTER TABLE marketing_material " + ", ".join(f"DROP COLUMN {c}" for c in COLUMNS))
