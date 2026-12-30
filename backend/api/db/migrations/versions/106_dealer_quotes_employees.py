"""106: quotations for a dealer as the buyer, and the employees who look after a
dealer (FS-109; BE-039, BE-040).

Part A, a quotation with no lead:
- `quotation.lead_id` drops NOT NULL. `ck_quotation_buyer` keeps a lead or a
  partner on every row; `ck_quotation_partner_buyer_type` keeps a lead-less one
  commercial or industrial (subsidy, export, replacement and sample need the farmer).
- `ck_activity_event_reference` loses its quotation arm, rebuilt from
  api/authz/activity.py (`quotation` left `ENTITY_REFS`). A sales order already has
  none; both resolve through entity_id.
- `lead_stage_from_quotation()` returns NULL for a lead-less quotation, after its
  permission and visibility checks. The service never calls it for one; this is the
  floor.
- `quotation_print_block()` takes the location from the quotation's own territory
  when there is no lead, leaves the dealer block empty (the dealer is the buyer),
  and says `partner_buyer`.

Part B, `partner_employee` (FS-076's design): links with a start and an end, never
deleted. ENABLEd, not FORCEd (RBAC.md 5.2a): the two definers read past it. app_role
reads under the partner's own visibility and writes only through
`partner_employees_set()`.

Revision ID: 106_dealer_quotes_employees
Revises: 105_boq_templates
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic import op
from sqlalchemy import text

revision: str = "106_dealer_quotes_employees"
down_revision: str | None = "105_boq_templates"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"


def _module(name: str, rel: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parents[3] / "authz" / rel)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


floor = _module("consumer_floor_106", "consumer_floor.py")
activity = _module("activity_106", "activity.py")

# ── Part A ───────────────────────────────────────────────────────────────────

QUOTATION_UP = [
    "ALTER TABLE quotation ALTER COLUMN lead_id DROP NOT NULL",
    "ALTER TABLE quotation ADD CONSTRAINT ck_quotation_buyer "
    "CHECK (lead_id IS NOT NULL OR partner_id IS NOT NULL)",
    "ALTER TABLE quotation ADD CONSTRAINT ck_quotation_partner_buyer_type "
    "CHECK (lead_id IS NOT NULL OR sales_type IN ('commercial', 'industrial'))",
]
QUOTATION_DOWN = [
    "ALTER TABLE quotation DROP CONSTRAINT ck_quotation_partner_buyer_type",
    "ALTER TABLE quotation DROP CONSTRAINT ck_quotation_buyer",
    "ALTER TABLE quotation ALTER COLUMN lead_id SET NOT NULL",
]

# the CHECK before 106: activity.check_sql() with the quotation arm it had
_CHECK_BEFORE = activity.check_sql() + " AND (entity_type <> 'quotation' OR lead_id IS NOT NULL)"


def _check(expr: str) -> list[str]:
    return ["ALTER TABLE activity_event DROP CONSTRAINT ck_activity_event_reference",
            f"ALTER TABLE activity_event ADD CONSTRAINT ck_activity_event_reference CHECK ({expr})"]


STAGE_SIG = "lead_stage_from_quotation(uuid,text)"
_STAGE_ANCHOR = "    SELECT lead_id, status::text INTO v_lead, v_status FROM quotation WHERE id = p_quotation_id;\n"
STAGE_PAIRS = [(
    _STAGE_ANCHOR,
    _STAGE_ANCHOR
    + "    IF v_lead IS NULL THEN\n"
    + "        -- FS-109: a dealer's own purchase moves no lead\n"
    + "        RETURN NULL;\n"
    + "    END IF;\n",
)]

PRINT_SIG = "quotation_print_block(uuid)"
_DEALER = "FROM channel_partner p WHERE p.id = q.partner_id)"
_DEALER_NEW = "FROM channel_partner p WHERE p.id = q.partner_id AND q.lead_id IS NOT NULL)"
_WHERE = "c.descendant_id = l.territory_id"
_WHERE_NEW = "c.descendant_id = COALESCE(l.territory_id, q.territory_id)"
_MADE = "        'made_by', (SELECT u.full_name FROM app_user u WHERE u.id = q.created_by));"
_MADE_NEW = ("        'made_by', (SELECT u.full_name FROM app_user u WHERE u.id = q.created_by),\n"
             "        -- FS-109: no lead, the dealer is the buyer\n"
             "        'partner_buyer', q.lead_id IS NULL);")
# (old, new, how many times old occurs)
PRINT_PAIRS = [(_DEALER, _DEALER_NEW, 3), (_WHERE, _WHERE_NEW, 4), (_MADE, _MADE_NEW, 1)]


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _apply(body: str, pairs: list[tuple[str, str, int]], sig: str) -> str:
    for old, new, times in pairs:
        if body.count(old) != times:
            raise RuntimeError(f"106: {sig} anchor {old[:50]!r} found {body.count(old)} times, "
                               f"expected {times}")
        body = body.replace(old, new)
    return body


def _swap(sig: str, pairs: list[tuple[str, str, int]]) -> None:
    op.execute(_apply(_live(sig), pairs, sig))


def _back(pairs: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    return [(new, old, times) for old, new, times in reversed(pairs)]


# ── Part B ───────────────────────────────────────────────────────────────────

TABLES = [
    """CREATE TABLE partner_employee (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    partner_id uuid NOT NULL REFERENCES channel_partner(id),
    user_id uuid NOT NULL REFERENCES app_user(id),
    started_at timestamptz NOT NULL DEFAULT now(),
    started_by uuid NOT NULL REFERENCES app_user(id),
    ended_at timestamptz,
    ended_by uuid REFERENCES app_user(id),
    CONSTRAINT ck_partner_employee_ended CHECK ((ended_at IS NULL) = (ended_by IS NULL)),
    CONSTRAINT ck_partner_employee_order CHECK (ended_at IS NULL OR ended_at >= started_at)
)""",
]

INDEXES = [
    # one current link per pair. The set definer locks the partner row before its
    # diff, so two saves of one partner run one after the other; through the API,
    # patch_partner already holds that lock
    "CREATE UNIQUE INDEX ux_partner_employee_current ON partner_employee (partner_id, user_id) WHERE ended_at IS NULL",
    "CREATE INDEX ix_partner_employee_partner ON partner_employee (partner_id)",
    "CREATE INDEX ix_partner_employee_user ON partner_employee (user_id) WHERE ended_at IS NULL",
    "CREATE INDEX ix_partner_employee_started_by ON partner_employee (started_by)",
    "CREATE INDEX ix_partner_employee_ended_by ON partner_employee (ended_by) WHERE ended_by IS NOT NULL",
]

TRIGGERS = [
    "CREATE TRIGGER trg_partner_employee_audit AFTER INSERT OR UPDATE OR DELETE ON partner_employee FOR EACH ROW EXECUTE FUNCTION audit_row()",
]

# read by tests/db/migration_grants.py. No write grant: the definer writes.
GRANTS: dict[str, str] = {"partner_employee": "SELECT"}
RLS_TABLES = tuple(GRANTS)

HAND_POLICIES: list[tuple[str, str]] = [
    # a link is readable exactly when its partner is, under the caller's own
    # channel_partner policies (093's partner_stock_movement_sel shape)
    ("partner_employee", "CREATE POLICY partner_employee_sel ON partner_employee FOR SELECT "
                         "USING (partner_id IN (SELECT id FROM channel_partner))"),
]

MAX_EMPLOYEES = 10

FUNCTIONS: list[tuple[str, str]] = [
    ("partner_employees_set(uuid, uuid[])", f"""CREATE FUNCTION partner_employees_set(p_partner uuid, p_users uuid[])
RETURNS TABLE (added uuid[], removed uuid[])
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_me uuid := app_current_user_id();
    v_want uuid[]; v_have uuid[]; v_add uuid[]; v_rem uuid[]; v_bad uuid;
BEGIN
    -- FS-109 B2: staff with partners.edit (patch) or partners.create (create)
    IF v_me IS NULL OR app_current_partner() IS NOT NULL THEN
        RAISE EXCEPTION 'set by staff only' USING ERRCODE = '42501';
    END IF;
    IF NOT (app_has_permission('partners', 'edit') OR app_has_permission('partners', 'create')) THEN
        RAISE EXCEPTION 'not permitted to edit partners' USING ERRCODE = '42501';
    END IF;
    IF NOT partner_visible_to_caller(p_partner) THEN
        RAISE EXCEPTION 'partner not found' USING ERRCODE = '42501';
    END IF;
    -- two saves of one partner serialise here, and the diff is taken after the lock
    PERFORM 1 FROM channel_partner WHERE id = p_partner FOR UPDATE;
    v_want := ARRAY(SELECT DISTINCT x FROM unnest(COALESCE(p_users, '{{}}'::uuid[])) x
                     WHERE x IS NOT NULL ORDER BY x);
    IF cardinality(v_want) > {MAX_EMPLOYEES} THEN
        RAISE EXCEPTION 'at most {MAX_EMPLOYEES}' USING ERRCODE = '22023';
    END IF;
    v_have := ARRAY(SELECT user_id FROM partner_employee
                     WHERE partner_id = p_partner AND ended_at IS NULL ORDER BY user_id);
    v_add := ARRAY(SELECT x FROM (SELECT unnest(v_want) EXCEPT SELECT unnest(v_have)) s(x) ORDER BY x);
    v_rem := ARRAY(SELECT x FROM (SELECT unnest(v_have) EXCEPT SELECT unnest(v_want)) s(x) ORDER BY x);
    -- B3: a new link needs an active staff user from any office; one already linked
    -- stays whatever its state, so a list with a leaver on it still saves
    SELECT a INTO v_bad FROM unnest(v_add) a
     WHERE NOT EXISTS (SELECT 1 FROM app_user u WHERE u.id = a AND u.user_type = 'staff'
                         AND u.partner_id IS NULL AND u.is_active AND u.deleted_at IS NULL)
     ORDER BY a LIMIT 1;
    IF v_bad IS NOT NULL THEN
        RAISE EXCEPTION 'not an active staff user: %', v_bad USING ERRCODE = '22023';
    END IF;
    UPDATE partner_employee SET ended_at = now(), ended_by = v_me
     WHERE partner_id = p_partner AND ended_at IS NULL AND user_id = ANY(v_rem);
    INSERT INTO partner_employee (partner_id, user_id, started_by)
    SELECT p_partner, a, v_me FROM unnest(v_add) a;
    RETURN QUERY SELECT v_add, v_rem;
END $$"""),
    ("partner_employee_list(uuid[])", """CREATE FUNCTION partner_employee_list(p_ids uuid[])
RETURNS TABLE (partner_id uuid, user_id uuid, full_name text, is_active boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    -- a definer: a field officer may not read other offices' app_user rows, and the
    -- names of the people looking after a partner it can see are its to read
    SELECT e.partner_id, e.user_id, u.full_name::text, (u.is_active AND u.deleted_at IS NULL)
      FROM partner_employee e JOIN app_user u ON u.id = e.user_id
     WHERE e.partner_id = ANY(p_ids) AND e.ended_at IS NULL
       AND partner_visible_to_caller(e.partner_id)
     ORDER BY e.partner_id, u.full_name, e.user_id
$$"""),
]

FUNCTIONS.append(
    ("quotation_buyer_open(uuid)", """CREATE FUNCTION quotation_buyer_open(p_quotation uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    -- FS-109 A13: whether a dealer's purchase may still move on. A definer, because
    -- whoever sees the quotation may not see its dealer under channel_partner's own
    -- policies. NULL for a quotation the caller cannot see; true for a lead's.
    SELECT CASE WHEN q.lead_id IS NOT NULL THEN true
                ELSE EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = q.partner_id
                               AND p.is_active AND p.deleted_at IS NULL) END
      FROM quotation q
     WHERE q.id = p_quotation AND quotation_visible(q.id)
$$"""))

FUNCTION_GRANTS = {sig: APP_ROLE for sig, _ in FUNCTIONS}


def upgrade() -> None:
    for stmt in QUOTATION_UP + _check(activity.check_sql()):
        op.execute(stmt)
    _swap(STAGE_SIG, [(o, n, 1) for o, n in STAGE_PAIRS])
    _swap(PRINT_SIG, PRINT_PAIRS)
    for stmt in TABLES + INDEXES + TRIGGERS:
        op.execute(stmt)
    for table, verbs in GRANTS.items():
        op.execute(f"GRANT {verbs} ON {table} TO {APP_ROLE}")
    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(floor.policy_sql(table))
    for _table, stmt in HAND_POLICIES:
        op.execute(stmt)
    for sig, body in FUNCTIONS:
        op.execute(body)
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {FUNCTION_GRANTS[sig]}")


def downgrade() -> None:
    lead_less = op.get_bind().execute(
        text("SELECT count(*) FROM quotation WHERE lead_id IS NULL")).scalar_one()
    if lead_less:
        raise RuntimeError(f"106: {lead_less} quotations have no lead (a dealer as the buyer). "
                           "Delete them, and their events, before downgrading.")
    for sig, _ in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION IF EXISTS {sig}")
    op.execute("DROP TABLE partner_employee")
    _swap(PRINT_SIG, _back(PRINT_PAIRS))
    _swap(STAGE_SIG, _back([(o, n, 1) for o, n in STAGE_PAIRS]))
    for stmt in _check(_CHECK_BEFORE) + QUOTATION_DOWN:
        op.execute(stmt)
