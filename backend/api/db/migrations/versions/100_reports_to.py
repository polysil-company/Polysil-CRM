"""100: reports to, and requests that follow the named chain (FS-099).

* `app_user.reports_to_user_id`: one named manager, optional (rule 1). ON DELETE
  SET NULL, because tests and scripts hard-delete people. Two CHECKs: not
  themselves, staff only.
* `reports_to_rule()`: rule 2, the one copy. `trg_app_user_reports_to_guard`
  calls it as the backstop; `reports_to_check()`, `reports_to_breaks()` and
  `reports_to_choices()` are the service's granted wrappers.
* `reports_chain()`: the named chain above a person.
* `approval_step_target()` and `complaint_check_target()`: who a step or a
  complaint check waits on (rules 5 and 7): a person, an escalated floor, or
  nobody (the role decides, as before).
* `approval_refusal`, `approval_step_stalled`: their bodies move to `_for`
  forms that take the target; the old names become wrappers. `approval_queue`
  works the target out once per row. `notify_step`, `order_notify_step`,
  `complaint_refusal`, `complaint_has_checker`, `reporting_lines`: patched by
  their live text, as 095 did.

The guard takes advisory lock 14 only when a line is set or could break, never
on a deactivation or a deletion: handover, delete and the cascade lock the
person's row first and then deactivate (plan review B-1).

Revision ID: 100_reports_to
Revises: 099_price_list_choice
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "100_reports_to"
down_revision: str | None = "099_price_list_choice"
branch_labels = None
depends_on = None

SYSTEM_USER_ID = "26809c63-290b-5bd9-9d6a-a717dc0b32e3"  # 005
INTAKE_USER_ID = "3f962ae5-f0d3-5583-91b5-5cea037139fc"  # 015
SYSTEM_ORG_ID = "a1c3b0dd-6f0c-5f0e-8c1c-1b4f2f6a9e51"   # 005
_NOT_PEOPLE = f"'{SYSTEM_USER_ID}'::uuid, '{INTAKE_USER_ID}'::uuid"
_HEAD = "LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp"

SCHEMA = [
    "ALTER TABLE app_user ADD COLUMN reports_to_user_id uuid REFERENCES app_user(id) ON DELETE SET NULL",
    "ALTER TABLE app_user ADD CONSTRAINT ck_app_user_reports_to_self CHECK (reports_to_user_id IS DISTINCT FROM id)",
    "ALTER TABLE app_user ADD CONSTRAINT ck_app_user_reports_to_staff "
    "CHECK (reports_to_user_id IS NULL OR user_type = 'staff')",
    "CREATE INDEX ix_app_user_reports_to ON app_user (reports_to_user_id) WHERE reports_to_user_id IS NOT NULL",
]

REPORTS_CHAIN = f"""CREATE FUNCTION reports_chain(p_user uuid)
RETURNS TABLE (user_id uuid, level int, line boolean, usable boolean, org_unit_id uuid,
               role_id uuid, depth int)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    -- FS-099: the named chain above a person, nearest first. The path and the depth
    -- are guards only: the trigger refuses a loop
    WITH RECURSIVE w(id, depth, path) AS (
        SELECT u.reports_to_user_id, 1, ARRAY[u.id]
          FROM app_user u WHERE u.id = p_user AND u.reports_to_user_id IS NOT NULL
        UNION ALL
        SELECT u.reports_to_user_id, w.depth + 1, w.path || w.id
          FROM w JOIN app_user u ON u.id = w.id
         WHERE u.reports_to_user_id IS NOT NULL AND w.depth < 20
           AND NOT u.reports_to_user_id = ANY(w.path || w.id)
    )
    SELECT u.id, COALESCE(r.level, 0), COALESCE(NOT r.is_functional AND NOT r.is_portal, false),
           u.is_active AND u.deleted_at IS NULL AND u.user_type = 'staff'
               AND u.id NOT IN ({_NOT_PEOPLE}),
           u.org_unit_id, u.role_id, w.depth
      FROM w JOIN app_user u ON u.id = w.id LEFT JOIN role r ON r.id = u.role_id
     ORDER BY w.depth
$fn$"""

REPORTS_TO_RULE = f"""CREATE FUNCTION reports_to_rule(p_person uuid, p_role uuid, p_org uuid, p_manager uuid,
                                p_mgr_role uuid, p_mgr_org uuid, p_check_active boolean)
RETURNS text {_HEAD} AS $fn$
DECLARE m app_user%ROWTYPE; v_level int; v_line boolean; v_portal boolean; v_m_level int; v_m_line boolean;
BEGIN
    -- FS-099 rule 2, the one copy: the trigger, the service and the picker call it
    IF p_manager IS NULL THEN
        RETURN NULL;
    END IF;
    IF p_person IS NOT NULL AND p_manager = p_person THEN
        RETURN 'A person cannot report to themselves.';
    END IF;
    SELECT * INTO m FROM app_user WHERE id = p_manager;
    IF NOT FOUND OR m.user_type <> 'staff' OR m.id IN ({_NOT_PEOPLE})
       OR (p_check_active AND (NOT m.is_active OR m.deleted_at IS NOT NULL)) THEN
        RETURN COALESCE(m.full_name, 'That person') || ' is not an active staff member.';
    END IF;
    SELECT level, NOT is_functional AND NOT is_portal, is_portal INTO v_level, v_line, v_portal
      FROM role WHERE id = p_role;
    IF v_portal IS DISTINCT FROM false THEN
        RETURN 'Only staff have a manager.';
    END IF;
    IF p_org = '{SYSTEM_ORG_ID}'::uuid THEN
        RETURN 'Nobody in the System office has a manager. Clear their Reports to, or place them in an office.';
    END IF;
    IF p_mgr_org = '{SYSTEM_ORG_ID}'::uuid THEN
        RETURN m.full_name || ' is in the System office. Place them in an office first.';
    END IF;
    SELECT level, NOT is_functional AND NOT is_portal INTO v_m_level, v_m_line FROM role WHERE id = p_mgr_role;
    IF v_m_level IS NULL OR v_m_level <= v_level THEN
        RETURN m.full_name || ' is not at a higher level.';
    END IF;
    IF v_line AND NOT v_m_line THEN
        RETURN m.full_name || ' holds a functional role; a line role reports to a line manager.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM org_closure oc WHERE oc.ancestor_id = p_mgr_org AND oc.descendant_id = p_org) THEN
        RETURN m.full_name || ' is not in this person''s office or an office above it.';
    END IF;
    IF p_person IS NOT NULL AND EXISTS (SELECT 1 FROM reports_chain(p_manager) c WHERE c.user_id = p_person) THEN
        RETURN m.full_name || ' already reports to this person, directly or through others.';
    END IF;
    RETURN NULL;
END $fn$"""

REPORTS_TO_CHECK = """CREATE FUNCTION reports_to_check(p_person uuid, p_role uuid, p_org uuid, p_manager uuid,
                                 p_check_active boolean)
RETURNS text LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE m app_user%ROWTYPE;
BEGIN
    IF NOT (app_has_permission('users', 'create') OR app_has_permission('users', 'edit')) THEN
        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';
    END IF;
    SELECT * INTO m FROM app_user WHERE id = p_manager;
    RETURN reports_to_rule(p_person, p_role, p_org, p_manager, m.role_id, m.org_unit_id, p_check_active);
END $fn$"""

REPORTS_TO_BREAKS = """CREATE FUNCTION reports_to_breaks(p_user uuid, p_role uuid, p_org uuid)
RETURNS TABLE (user_id uuid, full_name text, is_active boolean)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
    -- FS-099 rule 3: whose line a new role or office for p_user would break. Deleted
    -- people aside, inactive people included (EC-6)
    IF NOT app_has_permission('users', 'edit') THEN
        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';
    END IF;
    RETURN QUERY
    SELECT d.id, d.full_name, d.is_active FROM app_user d
     WHERE d.reports_to_user_id = p_user AND d.deleted_at IS NULL
       AND reports_to_rule(d.id, d.role_id, d.org_unit_id, p_user, p_role, p_org, false) IS NOT NULL
     ORDER BY d.full_name, d.id;
END $fn$"""

GUARD = """CREATE FUNCTION app_user_reports_to_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_set boolean; v_moved boolean; v_back boolean; v_problem text; m app_user%ROWTYPE; d record;
BEGIN
    -- FS-099 rules 2 and 3, the backstop. No lock and no check on a deactivation, a
    -- deletion, or an insert with no manager: handover, delete and the cascade lock
    -- the row and then deactivate, so a lock here would deadlock (plan review B-1).
    -- ck_app_user_reports_to_staff covers partner users and consumers
    IF NEW.user_type <> 'staff' AND (TG_OP = 'INSERT' OR OLD.user_type <> 'staff') THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        v_set := NEW.reports_to_user_id IS NOT NULL; v_moved := false; v_back := false;
    ELSE
        v_set := NEW.reports_to_user_id IS NOT NULL
                 AND NEW.reports_to_user_id IS DISTINCT FROM OLD.reports_to_user_id;
        v_moved := NEW.role_id IS DISTINCT FROM OLD.role_id
                   OR NEW.org_unit_id IS DISTINCT FROM OLD.org_unit_id
                   OR NEW.user_type IS DISTINCT FROM OLD.user_type;
        v_back := NEW.is_active AND NOT OLD.is_active AND NEW.reports_to_user_id IS NOT NULL;
    END IF;
    -- FS-099 code review F-1: nobody picks their own manager (rule 4), clearing included
    IF TG_OP = 'UPDATE' AND NEW.id = app_current_user_id()
       AND NEW.reports_to_user_id IS DISTINCT FROM OLD.reports_to_user_id THEN
        RAISE EXCEPTION 'You cannot pick your own manager.' USING ERRCODE = 'USRRT';
    END IF;
    IF NOT (v_set OR v_moved OR v_back) THEN
        RETURN NEW;
    END IF;
    PERFORM pg_advisory_xact_lock(14, 0);
    IF NEW.reports_to_user_id IS NOT NULL THEN
        SELECT * INTO m FROM app_user WHERE id = NEW.reports_to_user_id;
        v_problem := reports_to_rule(NEW.id, NEW.role_id, NEW.org_unit_id, NEW.reports_to_user_id,
                                     m.role_id, m.org_unit_id, v_set);
        IF v_problem IS NOT NULL THEN
            RAISE EXCEPTION '%', v_problem USING ERRCODE = 'USRRT';
        END IF;
    END IF;
    IF v_moved THEN
        FOR d IN SELECT u.id, u.full_name, u.role_id, u.org_unit_id FROM app_user u
                  WHERE u.reports_to_user_id = NEW.id AND u.deleted_at IS NULL LOOP
            IF NEW.user_type <> 'staff'
               OR reports_to_rule(d.id, d.role_id, d.org_unit_id, NEW.id, NEW.role_id, NEW.org_unit_id, false) IS NOT NULL THEN
                RAISE EXCEPTION '% reports to this person; re-point them first', d.full_name USING ERRCODE = 'USRRB';
            END IF;
        END LOOP;
    END IF;
    RETURN NEW;
END $fn$"""

TRIGGER = ("CREATE TRIGGER trg_app_user_reports_to_guard BEFORE INSERT OR UPDATE OF "
           "reports_to_user_id, role_id, org_unit_id, user_type, is_active ON app_user "
           "FOR EACH ROW EXECUTE FUNCTION app_user_reports_to_guard()")

LOCK_PAIR = """CREATE FUNCTION reports_to_lock_pair(p_user uuid, p_manager uuid) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
    -- FS-099 code review F-2: naming a manager takes a key-share lock on them through
    -- the foreign key. Handover locks both its people FOR UPDATE in id order, so lock
    -- the person and the manager the same way first, or the two can deadlock.
    -- Locks only: no row is returned, so no permission check is needed
    PERFORM 1 FROM app_user WHERE id IN (p_user, p_manager) ORDER BY id FOR UPDATE;
END $fn$"""

# The module a document's approval permission and coverage are read from.
_MODULE = "CASE v_req.doc_type WHEN 'quotation' THEN 'quotations' WHEN 'complaint' THEN 'complaints' ELSE 'sales_orders' END"

STEP_TARGET = f"""CREATE FUNCTION approval_step_target(p_step uuid, OUT person uuid, OUT floor_level int)
{_HEAD} AS $fn$
DECLARE
    v_role uuid; v_level int; v_line boolean; v_req approval_request%ROWTYPE;
    v_owner uuid; v_creator uuid; v_org uuid; v_module text; c record; v_top int;
BEGIN
    -- FS-099 rule 5: who a line step waits on, walked up the owner's named chain
    SELECT s.approver_role_id, r.level, NOT r.is_functional AND NOT r.is_portal INTO v_role, v_level, v_line
      FROM approval_step s JOIN role r ON r.id = s.approver_role_id WHERE s.id = p_step;
    IF NOT FOUND OR NOT v_line THEN
        RETURN;
    END IF;
    SELECT q.* INTO v_req FROM approval_request q JOIN approval_step s ON s.request_id = q.id WHERE s.id = p_step;
    IF v_req.doc_type = 'quotation' THEN
        SELECT owner_user_id, created_by, owner_org_unit_id INTO v_owner, v_creator, v_org
          FROM quotation WHERE id = v_req.entity_id;
    ELSIF v_req.doc_type = 'complaint' THEN
        SELECT owner_user_id, raised_by, owner_org_unit_id INTO v_owner, v_creator, v_org
          FROM complaint WHERE id = v_req.entity_id;
    ELSE
        SELECT owner_user_id, created_by, owner_org_unit_id INTO v_owner, v_creator, v_org
          FROM sales_order WHERE id = v_req.entity_id;
    END IF;
    IF v_owner IS NULL THEN
        RETURN;
    END IF;
    v_module := {_MODULE};
    FOR c IN SELECT * FROM reports_chain(v_owner) ORDER BY depth LOOP
        -- 5.1: functional and portal people never decide a line step, nor raise the floor
        CONTINUE WHEN NOT c.line;
        -- 5.2: unavailable, or would approve their own document: the floor rises past them
        IF NOT c.usable OR c.user_id = v_req.requested_by OR c.user_id = v_owner
           OR c.user_id IS NOT DISTINCT FROM v_creator THEN
            floor_level := greatest(COALESCE(floor_level, 0), c.level + 1);
            CONTINUE;
        END IF;
        -- 5.3: could not decide it today. The floor stays (EC-1, EC-2)
        CONTINUE WHEN NOT (c.role_id = v_role OR c.level > v_level);
        CONTINUE WHEN floor_level IS NOT NULL AND c.level < floor_level;
        CONTINUE WHEN NOT EXISTS (SELECT 1 FROM role_permission rp
                                   WHERE rp.role_id = c.role_id AND rp.module = v_module
                                     AND rp.action = 'approve' AND rp.deleted_at IS NULL);
        CONTINUE WHEN NOT EXISTS (SELECT 1 FROM role_permission vp
                                   WHERE vp.role_id = c.role_id AND vp.module = v_module
                                     AND vp.action = 'view' AND vp.deleted_at IS NULL
                                     AND (vp.scope = 'global'
                                          OR (vp.scope = 'org_subtree' AND EXISTS (
                                                SELECT 1 FROM org_closure oc
                                                 WHERE oc.ancestor_id = c.org_unit_id
                                                   AND oc.descendant_id = v_org))));
        -- 5.4
        person := c.user_id;
        floor_level := NULL;
        RETURN;
    END LOOP;
    -- 5.5: escalated only when the floor passed the step's level and a line role is there
    SELECT max(level) INTO v_top FROM role WHERE NOT is_functional AND NOT is_portal AND deleted_at IS NULL;
    IF floor_level IS NOT NULL AND (floor_level <= v_level OR floor_level > v_top) THEN
        floor_level := NULL;
    END IF;
END $fn$"""

CHECK_TARGET = f"""CREATE FUNCTION complaint_check_target(p_id uuid, OUT person uuid, OUT floor_level int)
{_HEAD} AS $fn$
DECLARE c complaint%ROWTYPE; v_ref int; v_min int; x record; v_top int;
BEGIN
    -- FS-099 rule 7: who a complaint's check waits on, with today's check conditions
    SELECT * INTO c FROM complaint WHERE id = p_id;
    IF NOT FOUND OR c.owner_user_id IS NULL THEN
        RETURN;
    END IF;
    v_ref := COALESCE(approval_owner_level(c.owner_user_id), 0);
    v_min := CASE WHEN v_ref >= 5 THEN 5 ELSE v_ref + 1 END;
    FOR x IN SELECT * FROM reports_chain(c.owner_user_id) ORDER BY depth LOOP
        CONTINUE WHEN NOT x.line;
        IF NOT x.usable OR x.user_id = c.raised_by OR x.user_id = c.owner_user_id THEN
            floor_level := greatest(COALESCE(floor_level, 0), x.level + 1);
            CONTINUE;
        END IF;
        CONTINUE WHEN x.level < v_min;
        CONTINUE WHEN floor_level IS NOT NULL AND x.level < floor_level;
        CONTINUE WHEN NOT EXISTS (SELECT 1 FROM role_permission ap
                                   WHERE ap.role_id = x.role_id AND ap.module = 'complaints'
                                     AND ap.action = 'approve' AND ap.deleted_at IS NULL);
        CONTINUE WHEN NOT EXISTS (SELECT 1 FROM role_permission vp
                                   WHERE vp.role_id = x.role_id AND vp.module = 'complaints'
                                     AND vp.action = 'view' AND vp.deleted_at IS NULL
                                     AND (vp.scope = 'global'
                                          OR (vp.scope = 'org_subtree' AND EXISTS (
                                                SELECT 1 FROM org_closure oc
                                                 WHERE oc.ancestor_id = x.org_unit_id
                                                   AND oc.descendant_id = c.owner_org_unit_id))));
        person := x.user_id;
        floor_level := NULL;
        RETURN;
    END LOOP;
    SELECT max(level) INTO v_top FROM role WHERE NOT is_functional AND NOT is_portal AND deleted_at IS NULL;
    IF floor_level IS NOT NULL AND (floor_level <= v_min OR floor_level > v_top) THEN
        floor_level := NULL;
    END IF;
END $fn$"""

WAITING_PERSON = f"""CREATE FUNCTION approval_waiting_person(p_step uuid)
RETURNS TABLE (user_id uuid, full_name text) {_HEAD} AS $fn$
DECLARE s approval_step%ROWTYPE; r approval_request%ROWTYPE; v_visible boolean; v_person uuid;
BEGIN
    -- FS-099: the person the step waiting now waits on, for a caller who sees the document
    SELECT * INTO s FROM approval_step WHERE id = p_step;
    IF NOT FOUND OR s.decision IS NOT NULL THEN
        RETURN;
    END IF;
    SELECT * INTO r FROM approval_request WHERE id = s.request_id;
    IF r.status <> 'pending' OR EXISTS (SELECT 1 FROM approval_step e WHERE e.request_id = s.request_id
                                                                         AND e.seq < s.seq AND e.decision IS NULL) THEN
        RETURN;
    END IF;
    v_visible := CASE r.doc_type WHEN 'sales_order' THEN order_visible(r.entity_id)
                                 WHEN 'quotation' THEN quotation_visible(r.entity_id)
                                 WHEN 'complaint' THEN complaint_visible(r.entity_id)
                                 ELSE false END;
    IF NOT COALESCE(v_visible, false) THEN
        RETURN;
    END IF;
    SELECT t.person INTO v_person FROM approval_step_target(p_step) t;
    RETURN QUERY SELECT u.id, u.full_name FROM app_user u WHERE u.id = v_person;
END $fn$"""

WAITING_CHECKER = f"""CREATE FUNCTION complaint_waiting_checker(p_id uuid)
RETURNS TABLE (user_id uuid, full_name text) {_HEAD} AS $fn$
DECLARE v_person uuid;
BEGIN
    IF NOT complaint_visible(p_id) OR NOT EXISTS (SELECT 1 FROM complaint WHERE id = p_id
                                                     AND status = 'submitted' AND deleted_at IS NULL) THEN
        RETURN;
    END IF;
    SELECT t.person INTO v_person FROM complaint_check_target(p_id) t;
    RETURN QUERY SELECT u.id, u.full_name FROM app_user u WHERE u.id = v_person;
END $fn$"""

USER_REPORTS_TO = f"""CREATE FUNCTION user_reports_to(p_ids uuid[])
RETURNS TABLE (user_id uuid, manager_id uuid, full_name text, usable boolean) {_HEAD} AS $fn$
BEGIN
    -- the named manager's name, which the caller's users scope may not reach (C-4)
    IF NOT app_has_permission('users', 'view') THEN
        RETURN;
    END IF;
    RETURN QUERY
    SELECT u.id, m.id, m.full_name, m.is_active AND m.deleted_at IS NULL
      FROM app_user u JOIN app_user m ON m.id = u.reports_to_user_id
     WHERE u.id = ANY(p_ids);
END $fn$"""

CHOICES = f"""CREATE FUNCTION reports_to_choices(p_role text, p_org uuid, p_user uuid)
RETURNS TABLE (id uuid, full_name text, role_code text, role_name text, level int,
               org_unit_id uuid, org_unit_name text) {_HEAD} AS $fn$
#variable_conflict use_column
DECLARE v_role uuid; v_level int;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM app_user WHERE id = app_current_user_id() AND user_type = 'staff')
       OR NOT (app_has_permission('users', 'create') OR app_has_permission('users', 'edit')) THEN
        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';
    END IF;
    SELECT r.id, r.level INTO v_role, v_level FROM role r
     WHERE r.code::text = p_role AND r.deleted_at IS NULL AND NOT r.is_portal;
    IF v_role IS NULL OR p_org = '{SYSTEM_ORG_ID}'::uuid THEN
        RETURN;
    END IF;
    RETURN QUERY
    SELECT m.id, m.full_name, r.code::text, r.name, r.level, m.org_unit_id, o.name::text
      FROM app_user m
      JOIN role r ON r.id = m.role_id
      JOIN org_unit o ON o.id = m.org_unit_id
      JOIN org_closure oc ON oc.ancestor_id = m.org_unit_id AND oc.descendant_id = p_org
     WHERE m.user_type = 'staff' AND m.is_active AND m.deleted_at IS NULL
       AND m.id NOT IN ({_NOT_PEOPLE}) AND r.level > v_level
       AND reports_to_rule(p_user, v_role, p_org, m.id, m.role_id, m.org_unit_id, true) IS NULL
     ORDER BY r.level, m.full_name, m.id
     LIMIT 500;
END $fn$"""

# name -> the role that may execute it; None for internal helpers
FUNCTION_GRANTS: dict[str, str | None] = {
    "reports_chain(uuid)": None,
    "reports_to_rule(uuid, uuid, uuid, uuid, uuid, uuid, boolean)": None,
    "reports_to_check(uuid, uuid, uuid, uuid, boolean)": "app_role",
    "reports_to_breaks(uuid, uuid, uuid)": "app_role",
    "app_user_reports_to_guard()": None,
    "approval_step_target(uuid)": None,
    "complaint_check_target(uuid)": None,
    "approval_waiting_person(uuid)": "app_role",
    "complaint_waiting_checker(uuid)": "app_role",
    "user_reports_to(uuid[])": "app_role",
    "reports_to_choices(text, uuid, uuid)": "app_role",
    "reports_to_lock_pair(uuid, uuid)": "app_role",
    "approval_refusal_for(uuid, uuid, integer)": None,
    "approval_step_stalled_for(uuid, uuid, integer)": None,
}

# ── patches to live function text ─────────────────────────────────────────────

REFUSAL_SIG = "approval_refusal(uuid)"
STALLED_SIG = "approval_step_stalled(uuid)"

REFUSAL_NAME_OLD = "FUNCTION public.approval_refusal(p_step_id uuid)"
REFUSAL_NAME_NEW = "FUNCTION public.approval_refusal_for(p_step_id uuid, p_person uuid, p_floor integer)"
REFUSAL_TAIL_OLD = "    IF v_my_role = v_step_role THEN\n"
REFUSAL_TAIL_NEW = """    -- FS-099 rule 6: a step the named chain gives to a person is theirs, or a line
    -- manager's above them; an escalated step is a line manager's at or above the floor
    IF p_person IS NOT NULL THEN
        IF v_me = p_person OR (v_my_line AND v_my_level > (
               SELECT r.level FROM app_user u JOIN role r ON r.id = u.role_id WHERE u.id = p_person)) THEN
            RETURN NULL;
        END IF;
        RETURN 'not_your_step';
    END IF;
    IF p_floor IS NOT NULL THEN
        IF v_my_line AND v_my_level >= p_floor THEN
            RETURN NULL;
        END IF;
        RETURN 'not_your_step';
    END IF;
""" + REFUSAL_TAIL_OLD

STALLED_NAME_OLD = "FUNCTION public.approval_step_stalled(p_step_id uuid)"
STALLED_NAME_NEW = "FUNCTION public.approval_step_stalled_for(p_step_id uuid, p_person uuid, p_floor integer)"
STALLED_HEAD_OLD = "BEGIN\n    SELECT s.approver_role_id, NOT r.is_functional AND NOT r.is_portal INTO v_role, v_line\n"
STALLED_HEAD_NEW = """BEGIN
    -- FS-099: a step waiting on a named person never stalls; an escalated one is with
    -- the managers above its own role, as a stalled step is
    IF p_person IS NOT NULL THEN
        RETURN false;
    END IF;
    IF p_floor IS NOT NULL THEN
        RETURN true;
    END IF;
    SELECT s.approver_role_id, NOT r.is_functional AND NOT r.is_portal INTO v_role, v_line
"""

REFUSAL_WRAPPER = """CREATE OR REPLACE FUNCTION approval_refusal(p_step_id uuid) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT approval_refusal_for(p_step_id, t.person, t.floor_level) FROM approval_step_target(p_step_id) t
$fn$"""

STALLED_WRAPPER = """CREATE OR REPLACE FUNCTION approval_step_stalled(p_step_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT approval_step_stalled_for(p_step_id, t.person, t.floor_level) FROM approval_step_target(p_step_id) t
$fn$"""

QUEUE_SIG = "approval_queue(timestamp with time zone, uuid, integer, boolean)"
QUEUE_OLD = """    SELECT o.id, o.seq, o.code, approval_step_stalled(o.id), o.doc_type, o.entity_id, o.since
      FROM open o
     WHERE approval_refusal(o.id) IS NULL
       AND (o.approver_role_id = v_my_role OR p_include_below OR approval_step_stalled(o.id))"""
QUEUE_NEW = """    -- FS-099: the target once per row (EC-14); a step waiting on me is in my inbox (EC-3)
    SELECT o.id, o.seq, o.code, approval_step_stalled_for(o.id, t.person, t.floor_level), o.doc_type, o.entity_id, o.since
      FROM open o CROSS JOIN LATERAL approval_step_target(o.id) t
     WHERE approval_refusal_for(o.id, t.person, t.floor_level) IS NULL
       AND (o.approver_role_id = v_my_role OR p_include_below OR t.person = app_current_user_id()
            OR approval_step_stalled_for(o.id, t.person, t.floor_level))"""

NOTIFY_SIG = "notify_step(activity_event, uuid)"
NOTIFY_DECL_OLD = "    s approval_step%ROWTYPE; r approval_request%ROWTYPE; u record; v_ok boolean;\n"
NOTIFY_DECL_NEW = "    s approval_step%ROWTYPE; r approval_request%ROWTYPE; u record; v_ok boolean; v_t record; v_hit int;\n"
NOTIFY_LOOP_OLD = """    FOR u IN
        SELECT au.id FROM app_user au
         WHERE au.role_id = s.approver_role_id AND au.user_type = 'staff'
           AND au.is_active AND au.deleted_at IS NULL AND au.id IS DISTINCT FROM r.requested_by
    LOOP
"""
NOTIFY_LOOP_NEW = """    -- FS-099 rule 8: the named person only; an escalated step, the lowest level above
    -- the floor that may decide it; else the step's role, as before
    SELECT * INTO v_t FROM approval_step_target(p_step);
    FOR u IN
        SELECT au.id, ro.level FROM app_user au JOIN role ro ON ro.id = au.role_id
         WHERE CASE WHEN v_t.person IS NOT NULL THEN au.id = v_t.person
                    WHEN v_t.floor_level IS NOT NULL THEN NOT ro.is_functional AND NOT ro.is_portal
                                                         AND ro.level >= v_t.floor_level
                    ELSE au.role_id = s.approver_role_id END
           AND au.user_type = 'staff'
           AND au.is_active AND au.deleted_at IS NULL AND au.id IS DISTINCT FROM r.requested_by
         ORDER BY ro.level, au.id
    LOOP
        EXIT WHEN v_hit IS NOT NULL AND u.level > v_hit;
"""
NOTIFY_HIT_OLD = "        IF v_ok THEN\n"
NOTIFY_HIT_NEW = "        IF v_ok THEN\n            v_hit := u.level;\n"

ORDER_NOTIFY_SIG = "order_notify_step(uuid)"
ORDER_DECL_OLD = "    v_line boolean; v_tpl text; v_n int := 0; u record;\n"
ORDER_DECL_NEW = "    v_line boolean; v_tpl text; v_n int := 0; u record; v_t record; v_esc int;\n"
ORDER_ROW_OLD = "    SELECT * INTO o FROM sales_order WHERE id = v_req.entity_id;\n"
ORDER_ROW_NEW = ORDER_ROW_OLD + """    -- FS-099 rule 8: the named person only; an escalated step, the lowest line level
    -- at or above the floor that covers the order
    SELECT * INTO v_t FROM approval_step_target(v_step.id);
    IF v_t.floor_level IS NOT NULL THEN
        SELECT min(ro.level) INTO v_esc FROM app_user au JOIN role ro ON ro.id = au.role_id
         WHERE NOT ro.is_functional AND NOT ro.is_portal AND ro.level >= v_t.floor_level
           AND au.user_type = 'staff' AND au.is_active AND au.deleted_at IS NULL
           AND au.mobile IS NOT NULL
           AND au.id IS DISTINCT FROM v_req.requested_by
           AND au.id IS DISTINCT FROM o.owner_user_id AND au.id IS DISTINCT FROM o.created_by
           AND EXISTS (SELECT 1 FROM role_permission rp WHERE rp.role_id = ro.id
                          AND rp.module = 'sales_orders' AND rp.action = 'approve'
                          AND rp.deleted_at IS NULL)
           AND au.org_unit_id IN (SELECT oc.ancestor_id FROM org_closure oc
                                   WHERE oc.descendant_id = o.owner_org_unit_id);
    END IF;
"""
ORDER_WHO_OLD = "         WHERE au.role_id = v_step.approver_role_id AND au.user_type = 'staff'\n"
ORDER_WHO_NEW = """         WHERE CASE WHEN v_t.person IS NOT NULL THEN au.id = v_t.person
                    WHEN v_t.floor_level IS NOT NULL THEN au.role_id IN (
                        SELECT ro.id FROM role ro WHERE NOT ro.is_functional AND NOT ro.is_portal
                                                    AND ro.level = v_esc)
                    ELSE au.role_id = v_step.approver_role_id END
           AND au.user_type = 'staff'
"""
ORDER_COVER_OLD = "           AND (NOT v_line OR au.org_unit_id IN ("
ORDER_COVER_NEW = "           AND (NOT v_line OR v_t.person IS NOT NULL OR au.org_unit_id IN ("

C_REFUSAL_SIG = "complaint_refusal(uuid, text)"
C_DECL_OLD = "    v_level int; v_line boolean; v_functional boolean; v_ref int;\n"
C_DECL_NEW = "    v_level int; v_line boolean; v_functional boolean; v_ref int; v_t record;\n"
C_CHECK_OLD = """        IF v_me IN (c.raised_by, c.owner_user_id) THEN RETURN 'self'; END IF;
        v_ref := COALESCE(approval_owner_level(c.owner_user_id), 0);
"""
C_CHECK_NEW = """        IF v_me IN (c.raised_by, c.owner_user_id) THEN RETURN 'self'; END IF;
        -- FS-099 rule 7: the owner's named chain picks the checker
        SELECT * INTO v_t FROM complaint_check_target(p_id);
        IF v_t.person IS NOT NULL THEN
            IF v_me = v_t.person OR v_level > (SELECT r.level FROM app_user u JOIN role r ON r.id = u.role_id
                                                 WHERE u.id = v_t.person) THEN
                RETURN NULL;
            END IF;
            RETURN 'not_their_manager';
        END IF;
        IF v_t.floor_level IS NOT NULL THEN
            IF v_level >= v_t.floor_level THEN RETURN NULL; END IF;
            RETURN 'not_their_manager';
        END IF;
        v_ref := COALESCE(approval_owner_level(c.owner_user_id), 0);
"""

HAS_CHECKER_SIG = "complaint_has_checker(uuid)"
HC_DECL_OLD = "DECLARE c complaint%ROWTYPE; v_ref int;\n"
HC_DECL_NEW = "DECLARE c complaint%ROWTYPE; v_ref int; v_t record;\n"
HC_REF_OLD = "    v_ref := COALESCE(approval_owner_level(c.owner_user_id), 0);\n"
HC_REF_NEW = HC_REF_OLD + """    -- FS-099 rule 7: a named checker is enough; an escalated check needs someone at the floor
    SELECT * INTO v_t FROM complaint_check_target(p_id);
    IF v_t.person IS NOT NULL THEN
        RETURN true;
    END IF;
"""
HC_LEVEL_OLD = "           AND ((v_ref >= 5 AND r.level >= 5) OR r.level > v_ref)\n"
HC_LEVEL_NEW = ("           AND ((v_ref >= 5 AND r.level >= 5) OR r.level > v_ref)\n"
                "           AND (v_t.floor_level IS NULL OR r.level >= v_t.floor_level)\n")

LINES_SIG = "reporting_lines()"
LINES_CTE_OLD = """         GROUP BY sl.org_unit_id, sl.level
    )"""
LINES_CTE_NEW = """         GROUP BY sl.org_unit_id, sl.level
    ),
    walk AS (
        -- FS-099 rule 10: up a named chain, past anyone not in staff (inactive, deleted)
        SELECT s.id AS person_id, u.reports_to_user_id AS cur, 1 AS depth
          FROM staff s JOIN app_user u ON u.id = s.id
         WHERE u.reports_to_user_id IS NOT NULL AND NOT s.unplaced
        UNION ALL
        SELECT w.person_id, m.reports_to_user_id, w.depth + 1
          FROM walk w JOIN app_user m ON m.id = w.cur
         WHERE w.depth < 20 AND m.reports_to_user_id IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM staff x WHERE x.id = w.cur)
    ),
    named AS MATERIALIZED (
        SELECT DISTINCT ON (w.person_id) w.person_id, w.cur AS manager_id
          FROM walk w JOIN staff x ON x.id = w.cur AND NOT x.unplaced
         ORDER BY w.person_id, w.depth
    ),
    line_of AS MATERIALIZED (
        -- the named manager when the chain has a usable one, else the worked-out ones
        SELECT s.id AS person_id,
               CASE WHEN n.manager_id IS NOT NULL THEN ARRAY[n.manager_id]
                    ELSE COALESCE(si.ids, '{}'::uuid[]) END AS ids
          FROM staff s
          LEFT JOIN named n ON n.person_id = s.id
          LEFT JOIN slot_ids si ON si.org_unit_id = s.org_unit_id AND si.level = s.level
         WHERE NOT s.unplaced
    )"""
LINES_MGR_OLD = """    mgr AS (
        SELECT s.id AS person_id, si.ids
          FROM staff s
          JOIN slot_ids si ON si.org_unit_id = s.org_unit_id AND si.level = s.level
         WHERE NOT s.unplaced
    ),"""
LINES_MGR_NEW = """    mgr AS (
        SELECT lo.person_id, lo.ids FROM line_of lo
    ),"""
LINES_IDS_OLD = "           COALESCE(si.ids, '{}'::uuid[]),\n"
LINES_IDS_NEW = "           COALESCE(lo.ids, '{}'::uuid[]),\n"
LINES_JOIN_G_OLD = """      LEFT JOIN slot_ids si ON NOT s.unplaced AND si.org_unit_id = s.org_unit_id
                           AND si.level = s.level;"""
LINES_JOIN_G_NEW = "      LEFT JOIN line_of lo ON lo.person_id = s.id;"
LINES_JOIN_R_OLD = """      LEFT JOIN slot_ids si ON NOT rel.unplaced AND si.org_unit_id = rel.org_unit_id
                           AND si.level = rel.level"""
LINES_JOIN_R_NEW = "      LEFT JOIN line_of lo ON lo.person_id = rel.id"


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _apply(body: str, pairs: list[tuple[str, str, int]], sig: str) -> str:
    for old, new, times in pairs:
        if body.count(old) != times:
            raise RuntimeError(f"100: {sig} anchor {old[:50]!r} found {body.count(old)} times, not {times}")
        body = body.replace(old, new)
    return body


def _swap(sig: str, pairs: list[tuple[str, str, int]]) -> None:
    op.execute(_apply(_live(sig), pairs, sig))


def _reverse(pairs: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    return [(new, old, times) for old, new, times in reversed(pairs)]


NOTIFY_PAIRS = [(NOTIFY_DECL_OLD, NOTIFY_DECL_NEW, 1), (NOTIFY_LOOP_OLD, NOTIFY_LOOP_NEW, 1),
                (NOTIFY_HIT_OLD, NOTIFY_HIT_NEW, 1)]
ORDER_PAIRS = [(ORDER_DECL_OLD, ORDER_DECL_NEW, 1), (ORDER_ROW_OLD, ORDER_ROW_NEW, 1),
               (ORDER_WHO_OLD, ORDER_WHO_NEW, 1), (ORDER_COVER_OLD, ORDER_COVER_NEW, 1)]
C_PAIRS = [(C_DECL_OLD, C_DECL_NEW, 1), (C_CHECK_OLD, C_CHECK_NEW, 1)]
HC_PAIRS = [(HC_DECL_OLD, HC_DECL_NEW, 1), (HC_REF_OLD, HC_REF_NEW, 1), (HC_LEVEL_OLD, HC_LEVEL_NEW, 1)]
LINES_PAIRS = [(LINES_CTE_OLD, LINES_CTE_NEW, 2), (LINES_MGR_OLD, LINES_MGR_NEW, 1),
               (LINES_IDS_OLD, LINES_IDS_NEW, 2), (LINES_JOIN_G_OLD, LINES_JOIN_G_NEW, 1),
               (LINES_JOIN_R_OLD, LINES_JOIN_R_NEW, 1)]
QUEUE_PAIRS = [(QUEUE_OLD, QUEUE_NEW, 1)]


def upgrade() -> None:
    for stmt in SCHEMA:
        op.execute(stmt)
    for stmt in (REPORTS_CHAIN, REPORTS_TO_RULE, REPORTS_TO_CHECK, REPORTS_TO_BREAKS, GUARD,
                 STEP_TARGET, CHECK_TARGET, LOCK_PAIR):
        op.execute(stmt)
    op.execute(TRIGGER)
    # the bodies move to the _for forms; the old names become wrappers (C-2)
    op.execute(_apply(_live(REFUSAL_SIG), [(REFUSAL_NAME_OLD, REFUSAL_NAME_NEW, 1),
                                           (REFUSAL_TAIL_OLD, REFUSAL_TAIL_NEW, 1)], REFUSAL_SIG))
    op.execute(_apply(_live(STALLED_SIG), [(STALLED_NAME_OLD, STALLED_NAME_NEW, 1),
                                           (STALLED_HEAD_OLD, STALLED_HEAD_NEW, 1)], STALLED_SIG))
    op.execute(REFUSAL_WRAPPER)
    op.execute(STALLED_WRAPPER)
    for stmt in (WAITING_PERSON, WAITING_CHECKER, USER_REPORTS_TO, CHOICES):
        op.execute(stmt)
    for sig, role in FUNCTION_GRANTS.items():
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        if role:
            op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")
    _swap(QUEUE_SIG, QUEUE_PAIRS)
    _swap(NOTIFY_SIG, NOTIFY_PAIRS)
    _swap(ORDER_NOTIFY_SIG, ORDER_PAIRS)
    _swap(C_REFUSAL_SIG, C_PAIRS)
    _swap(HAS_CHECKER_SIG, HC_PAIRS)
    _swap(LINES_SIG, LINES_PAIRS)


def downgrade() -> None:
    _swap(LINES_SIG, _reverse(LINES_PAIRS))
    _swap(HAS_CHECKER_SIG, _reverse(HC_PAIRS))
    _swap(C_REFUSAL_SIG, _reverse(C_PAIRS))
    _swap(ORDER_NOTIFY_SIG, _reverse(ORDER_PAIRS))
    _swap(NOTIFY_SIG, _reverse(NOTIFY_PAIRS))
    _swap(QUEUE_SIG, _reverse(QUEUE_PAIRS))
    # the _for bodies, renamed back over the wrappers (CREATE OR REPLACE keeps the grants)
    refusal = _apply(_live("approval_refusal_for(uuid, uuid, integer)"),
                     [(REFUSAL_TAIL_NEW, REFUSAL_TAIL_OLD, 1), (REFUSAL_NAME_NEW, REFUSAL_NAME_OLD, 1)],
                     "approval_refusal_for")
    stalled = _apply(_live("approval_step_stalled_for(uuid, uuid, integer)"),
                     [(STALLED_HEAD_NEW, STALLED_HEAD_OLD, 1), (STALLED_NAME_NEW, STALLED_NAME_OLD, 1)],
                     "approval_step_stalled_for")
    op.execute(refusal)
    op.execute(stalled)
    op.execute("DROP TRIGGER trg_app_user_reports_to_guard ON app_user")
    for sig in ("reports_to_lock_pair(uuid, uuid)", "reports_to_choices(text, uuid, uuid)", "user_reports_to(uuid[])",
                "complaint_waiting_checker(uuid)", "approval_waiting_person(uuid)",
                "approval_refusal_for(uuid, uuid, integer)", "approval_step_stalled_for(uuid, uuid, integer)",
                "complaint_check_target(uuid)", "approval_step_target(uuid)",
                "app_user_reports_to_guard()", "reports_to_breaks(uuid, uuid, uuid)",
                "reports_to_check(uuid, uuid, uuid, uuid, boolean)",
                "reports_to_rule(uuid, uuid, uuid, uuid, uuid, uuid, boolean)", "reports_chain(uuid)"):
        op.execute(f"DROP FUNCTION {sig}")
    op.execute("DROP INDEX ix_app_user_reports_to")
    op.execute("ALTER TABLE app_user DROP CONSTRAINT ck_app_user_reports_to_staff")
    op.execute("ALTER TABLE app_user DROP CONSTRAINT ck_app_user_reports_to_self")
    op.execute("ALTER TABLE app_user DROP COLUMN reports_to_user_id")
