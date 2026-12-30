"""105: BOQ templates for the subsidy calculator (FS-108, client item 6).

- `uom` gains `HA` (Hectares, 3 decimals), for products priced per hectare: the
  workbook's fittings and transport lines keep the area (1.61 Ha gives 1.61).
- `boq_template`: a named product list for one system, for one state or all.
  Edited in place with a version (ADR-033's test: nothing priced reads it).
- `boq_template_row`: its rows in order, head or field block, a quantity kind.
- Written directly by app_role under RLS, as the website and masters tables are:
  staff with `masters.edit` write, staff with `subsidy.view` or `masters.edit`
  read. The consumer floor on both.
- `activity_event_sel` gains the `boq_template` arm (api/authz/activity.py),
  built from 098's, the last writer.

Revision ID: 105_boq_templates
Revises: 104_tracking_day_km
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from alembic import op
from sqlalchemy import text

revision: str = "105_boq_templates"
down_revision: str | None = "104_tracking_day_km"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"

_floor_spec = importlib.util.spec_from_file_location(
    "consumer_floor_105", Path(__file__).resolve().parents[3] / "authz" / "consumer_floor.py")
assert _floor_spec is not None and _floor_spec.loader is not None
floor = importlib.util.module_from_spec(_floor_spec)
_floor_spec.loader.exec_module(floor)


def _load(prefix: str) -> ModuleType:
    (path,) = Path(__file__).parent.glob(f"{prefix}_*.py")
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}_for_105", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"105: migration {prefix} not found beside it")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


UNIT = "INSERT INTO uom (code, name, decimals) VALUES ('HA', 'Hectares', 3) ON CONFLICT (code) DO NOTHING"

TABLES = [
    """CREATE TABLE boq_template (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name citext NOT NULL,
    system_type subsidy_system_type NOT NULL,
    state_territory_id uuid REFERENCES territory(id),
    notes text NOT NULL DEFAULT '',
    is_active boolean NOT NULL DEFAULT true,
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by uuid REFERENCES app_user(id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES app_user(id),
    CONSTRAINT uq_boq_template_name UNIQUE (name),
    CONSTRAINT ck_boq_template_name CHECK (length(name) BETWEEN 2 AND 120 AND name::text = btrim(name::text)),
    CONSTRAINT ck_boq_template_system CHECK (system_type <> 'sprinkler'),
    CONSTRAINT ck_boq_template_notes CHECK (length(notes) <= 1000),
    CONSTRAINT ck_boq_template_version CHECK (version >= 1)
)""",
    """CREATE TABLE boq_template_row (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    template_id uuid NOT NULL REFERENCES boq_template(id) ON DELETE CASCADE,
    position integer NOT NULL,
    block text NOT NULL,
    product_id uuid NOT NULL REFERENCES product(id),
    qty_kind text NOT NULL,
    qty numeric(12,3),
    CONSTRAINT uq_boq_template_row_position UNIQUE (template_id, position),
    CONSTRAINT ck_boq_template_row_position CHECK (position BETWEEN 1 AND 200),
    CONSTRAINT ck_boq_template_row_block CHECK (block IN ('head', 'field')),
    CONSTRAINT ck_boq_template_row_kind CHECK (qty_kind IN ('fixed', 'per_ha', 'typed')),
    CONSTRAINT ck_boq_template_row_qty CHECK ((qty_kind = 'typed') = (qty IS NULL)
                                              AND (qty IS NULL OR (qty > 0 AND qty <= 99999999.99)))
)""",
]

INDEXES = [
    "CREATE INDEX ix_boq_template_system ON boq_template (system_type, is_active)",
    "CREATE INDEX ix_boq_template_state ON boq_template (state_territory_id) WHERE state_territory_id IS NOT NULL",
    "CREATE INDEX ix_boq_template_created_by ON boq_template (created_by)",
    "CREATE INDEX ix_boq_template_updated_by ON boq_template (updated_by)",
    "CREATE INDEX ix_boq_template_row_product ON boq_template_row (product_id)",
]

TRIGGERS = [
    "CREATE TRIGGER trg_boq_template_updated_at BEFORE UPDATE ON boq_template FOR EACH ROW EXECUTE FUNCTION set_updated_at()",
    "CREATE TRIGGER trg_boq_template_audit AFTER INSERT OR UPDATE OR DELETE ON boq_template FOR EACH ROW EXECUTE FUNCTION audit_row()",
    "CREATE TRIGGER trg_boq_template_row_audit AFTER INSERT OR UPDATE OR DELETE ON boq_template_row FOR EACH ROW EXECUTE FUNCTION audit_row()",
]

# read by tests/db/migration_grants.py: the policy-drift and grant-table tests.
# No DELETE on templates (retired, never deleted), no UPDATE on rows (replaced whole).
GRANTS: dict[str, str] = {
    "boq_template": "SELECT, INSERT, UPDATE",
    "boq_template_row": "SELECT, INSERT, DELETE",
}
RLS_TABLES = tuple(GRANTS)

_STAFF = "(SELECT app_current_user_id()) IS NOT NULL AND (SELECT app_current_partner()) IS NULL"
_READ = "((SELECT app_has_permission('subsidy', 'view')) OR (SELECT app_has_permission('masters', 'edit')))"
_EDIT = "(SELECT app_has_permission('masters', 'edit'))"

# activity_event_sel with the boq_template arm, after 098's last (website_media)
_ACTIVITY_ANCHOR = "    WHEN 'website_media' THEN EXISTS (SELECT 1 FROM website_media c WHERE c.id = entity_id)\n"


def _activity_098() -> str:
    return str(_load("098")._activity_098())


def _activity_105() -> str:
    old = _activity_098()
    if old.count(_ACTIVITY_ANCHOR) != 1:
        raise RuntimeError("105: activity_event_sel anchor not found once")
    arm = "    WHEN 'boq_template' THEN EXISTS (SELECT 1 FROM boq_template c WHERE c.id = entity_id)\n"
    return old.replace(_ACTIVITY_ANCHOR, _ACTIVITY_ANCHOR + arm)


HAND_POLICIES: list[tuple[str, str]] = [
    ("boq_template", f"CREATE POLICY boq_template_sel ON boq_template FOR SELECT USING ({_STAFF} AND {_READ})"),
    ("boq_template", f"CREATE POLICY boq_template_ins ON boq_template FOR INSERT WITH CHECK ({_STAFF} AND {_EDIT})"),
    ("boq_template", f"CREATE POLICY boq_template_upd ON boq_template FOR UPDATE USING ({_STAFF} AND {_EDIT}) WITH CHECK ({_STAFF} AND {_EDIT})"),
    ("boq_template_row", f"CREATE POLICY boq_template_row_sel ON boq_template_row FOR SELECT USING ({_STAFF} AND {_READ})"),
    ("boq_template_row", f"CREATE POLICY boq_template_row_ins ON boq_template_row FOR INSERT WITH CHECK ({_STAFF} AND {_EDIT})"),
    ("boq_template_row", f"CREATE POLICY boq_template_row_del ON boq_template_row FOR DELETE USING ({_STAFF} AND {_EDIT})"),
    ("activity_event", _activity_105()),
]


def upgrade() -> None:
    op.execute(UNIT)
    decimals = op.get_bind().execute(text("SELECT decimals FROM uom WHERE code = 'HA'")).scalar_one()
    if decimals != 3:
        raise RuntimeError(f"105: a unit HA exists with {decimals} decimals; per-hectare items need 3")
    for stmt in TABLES + INDEXES + TRIGGERS:
        op.execute(stmt)
    for table, verbs in GRANTS.items():
        op.execute(f"GRANT {verbs} ON {table} TO {APP_ROLE}")
    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(floor.policy_sql(table))
    for table, stmt in HAND_POLICIES:
        if table == "activity_event":
            op.execute("DROP POLICY activity_event_sel ON activity_event")
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP POLICY activity_event_sel ON activity_event")
    op.execute(_activity_098())
    op.execute("DELETE FROM activity_event WHERE entity_type = 'boq_template'")
    op.execute("DROP TABLE IF EXISTS boq_template_row")
    op.execute("DROP TABLE IF EXISTS boq_template")
    # only while nothing uses it: a product priced per hectare keeps its unit
    op.execute("DELETE FROM uom WHERE code = 'HA' AND NOT EXISTS (SELECT 1 FROM product p WHERE p.uom_id = uom.id)")
