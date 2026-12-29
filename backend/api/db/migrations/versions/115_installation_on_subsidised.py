"""Installation on subsidised documents (FS-118).

089 lets a charge sit on commercial and industrial documents only. A subsidised
quotation now carries its calculation's installation, and the order made from it does
too. Only `installation`: a design holds its fittings and transport as items.

The new CHECKs are wider than the old, so every stored row passes. Each table is locked
until the migration commits: one short scan at today's size.

Revision ID: 115_installation_on_subsidised
Revises: 114_usage_day
"""



from __future__ import annotations

from alembic import op

revision: str = "115_installation_on_subsidised"
down_revision: str | None = "114_usage_day"
branch_labels = None
depends_on = None

_TYPE_COLUMN = {"quotation": "sales_type", "sales_order": "order_type"}
BEFORE = ("commercial", "industrial")
AFTER = (*BEFORE, "subsidised")


def _type_check(table: str, types: tuple[str, ...]) -> None:
    name = f"ck_{table}_installation_type"
    listed = ", ".join(f"'{t}'" for t in types)
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK (installation_amount IS NULL "
               f"OR {_TYPE_COLUMN[table]}::text IN ({listed}))")


def upgrade() -> None:
    for table in _TYPE_COLUMN:
        _type_check(table, AFTER)


GUARD = """DO $$ BEGIN
    IF {carried} THEN
        RAISE EXCEPTION '115 downgrade: subsidised documents carry installation; remove it first';
    END IF;
END $$""".format(carried=" OR ".join(
    f"EXISTS (SELECT 1 FROM {t} WHERE {c}::text = 'subsidised' AND installation_amount IS NOT NULL)"
    for t, c in _TYPE_COLUMN.items()))


def downgrade() -> None:
    op.execute(GUARD)
    for table in _TYPE_COLUMN:
        _type_check(table, BEFORE)
