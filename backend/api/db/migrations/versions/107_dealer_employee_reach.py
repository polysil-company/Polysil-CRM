"""107: the staff named on a dealer reach it, and only they quote and order for it (FS-110 Part B).

FS-109 recorded which employees look after a dealer. The client's answers of 19 Dec
(Client-Questions 60.5 to 60.7, D-11) give the link its meaning:

1. **Reach.** A named employee reads the dealer, and reads and works its leads,
   quotations and orders, wherever they sit. Generated from
   `ScopeSpec.looked_after`: one permissive branch
   `{col} IN (SELECT app_looked_after_partners())` on the four tables' select,
   insert and update policies (the dealer row itself is read only, and nothing
   deletes through it). The restrictive permission policies are unchanged, so a
   named employee still needs, say, `quotations.create` to quote.
2. **Every pasted guard follows.** The seven definers that paste one of these
   guards are swapped in place from their live text. Hand-written scope logic
   (`order_area_partner_ids`, `dealer_application_visible`, the reparent and
   guarded-columns checks) is not built from the guard and is not widened.
3. **Only they.** `partner_employee_can_act(partner, module)` and a trigger on
   quotation and sales_order: with active named staff, only they, global-scope
   staff, or the dealer's own login create or re-point a document for it. An insert
   made inside a definer (complaint replacements) runs as the owner and is exempt.
4. **Only admin names them.** `partner_employees_set` refuses a change to the list
   unless the caller holds partners edit at global scope. A save that changes
   nothing passes.
5. **Contact edits.** `partner_contact_update()` lets a named employee change the
   contact name, mobile, email and address of their dealer, and nothing else.

Revision ID: 107_dealer_employee_reach
Revises: 106_dealer_quotes_employees
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "107_dealer_employee_reach"
down_revision: str | None = "106_dealer_quotes_employees"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _swap(sig: str, old: str, new: str) -> None:
    body = _live(sig)
    if body.count(old) != 1:
        raise RuntimeError(f"107: {sig} holds the guard {body.count(old)} times, expected 1")
    op.execute(body.replace(old, new))


# ── functions ────────────────────────────────────────────────────────────────
FUNCTIONS: list[tuple[str, str]] = [
    ("app_looked_after_partners()", """CREATE FUNCTION app_looked_after_partners()
RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    -- the dealers the caller is named on. A definer: as the owner it reads
    -- partner_employee without RLS, so a policy that calls it cannot recurse
    -- through partner_employee_sel. Staff only (delta review R3).
    SELECT pe.partner_id FROM partner_employee pe
     WHERE pe.user_id = app_current_user_id() AND pe.ended_at IS NULL
       AND app_current_partner() IS NULL
       AND EXISTS (SELECT 1 FROM app_user u WHERE u.id = pe.user_id AND u.user_type = 'staff'
                     AND u.is_active AND u.deleted_at IS NULL)
$fn$"""),
    ("partner_employee_can_act(uuid, text)", """CREATE FUNCTION partner_employee_can_act(p_partner uuid, p_module text)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    -- FS-110 rule 5 (60.7, D-3): with active named staff, only they act for the dealer
    SELECT p_partner IS NULL
        OR app_current_partner() IS NOT NULL          -- a dealer login acts as itself (EC-2)
        OR app_current_user_id() IS NULL
        OR (SELECT user_type FROM app_user WHERE id = app_current_user_id()) <> 'staff'
        OR app_scope(p_module) = 'global'
        OR p_partner IN (SELECT app_looked_after_partners())
        OR NOT EXISTS (SELECT 1 FROM partner_employee pe JOIN app_user u ON u.id = pe.user_id
                        WHERE pe.partner_id = p_partner AND pe.ended_at IS NULL
                          AND u.user_type = 'staff' AND u.is_active AND u.deleted_at IS NULL)
$fn$"""),
    ("lead_dealer_of(uuid)", """CREATE FUNCTION lead_dealer_of(p_lead uuid)
RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    -- the lead's dealer, for the guard below; a definer so the check does not
    -- depend on the caller seeing the lead (the parent check does that)
    SELECT assigned_partner_id FROM lead WHERE id = p_lead
$fn$"""),
    ("dealer_document_guard()", """CREATE FUNCTION dealer_document_guard()
RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = public, pg_temp AS $fn$
DECLARE
    v_module text := CASE TG_TABLE_NAME WHEN 'quotation' THEN 'quotations' ELSE 'sales_orders' END;
    v_dealer uuid;
BEGIN
    -- a definer's own insert (a complaint replacement, 026) runs as the owner
    IF current_user = (SELECT tableowner FROM pg_tables
                        WHERE schemaname = 'public' AND tablename = TG_TABLE_NAME) THEN
        RETURN NEW;
    END IF;
    IF NEW.lead_id IS NOT NULL THEN
        v_dealer := lead_dealer_of(NEW.lead_id);
    END IF;
    IF NOT partner_employee_can_act(v_dealer, v_module) THEN
        RAISE EXCEPTION 'only the dealer''s employees can do this' USING ERRCODE = 'DLEMP';
    END IF;
    -- an order's partner on a farmer lead can be the supplying distributor (087),
    -- which is not "the dealer"; on a quotation it is the pricing dealer (EC-23)
    IF NEW.partner_id IS DISTINCT FROM v_dealer
       AND (TG_TABLE_NAME = 'quotation' OR NEW.lead_id IS NULL)
       AND NOT partner_employee_can_act(NEW.partner_id, v_module) THEN
        RAISE EXCEPTION 'only the dealer''s employees can do this' USING ERRCODE = 'DLEMP';
    END IF;
    RETURN NEW;
END $fn$"""),
    ("partner_contact_update(uuid, text[], text, text, text, text)", """CREATE FUNCTION partner_contact_update(p_partner uuid, p_set text[], p_contact_name text,
                                       p_mobile text, p_email text, p_address text)
RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
    -- FS-110 EC-13, GAP-685: a named employee edits the contact fields only
    IF NOT (p_partner IN (SELECT app_looked_after_partners())) THEN
        RAISE EXCEPTION 'not named on this dealer' USING ERRCODE = '42501';
    END IF;
    IF p_set IS NULL OR NOT (p_set <@ ARRAY['contact_name', 'mobile', 'email', 'address']) THEN
        RAISE EXCEPTION 'contact fields only' USING ERRCODE = '22023';
    END IF;
    UPDATE channel_partner SET
        contact_name = CASE WHEN 'contact_name' = ANY(p_set) THEN p_contact_name ELSE contact_name END,
        mobile = CASE WHEN 'mobile' = ANY(p_set) THEN p_mobile ELSE mobile END,
        email = CASE WHEN 'email' = ANY(p_set) THEN p_email ELSE email END,
        address = CASE WHEN 'address' = ANY(p_set) THEN p_address ELSE address END,
        updated_at = now(), updated_by = app_current_user_id()
     WHERE id = p_partner AND deleted_at IS NULL;
    RETURN FOUND;
END $fn$"""),
]
# the trigger function needs no grant: EXECUTE is not checked when it fires
FUNCTION_GRANTS = {sig: APP_ROLE for sig, _ in FUNCTIONS if sig != "dealer_document_guard()"}

TRIGGERS = [
    "CREATE TRIGGER trg_quotation_dealer_ins BEFORE INSERT ON quotation FOR EACH ROW EXECUTE FUNCTION dealer_document_guard()",
    "CREATE TRIGGER trg_quotation_dealer_upd BEFORE UPDATE OF partner_id, lead_id ON quotation FOR EACH ROW "
    "WHEN (NEW.partner_id IS DISTINCT FROM OLD.partner_id OR NEW.lead_id IS DISTINCT FROM OLD.lead_id) "
    "EXECUTE FUNCTION dealer_document_guard()",
    "CREATE TRIGGER trg_sales_order_dealer_ins BEFORE INSERT ON sales_order FOR EACH ROW EXECUTE FUNCTION dealer_document_guard()",
    "CREATE TRIGGER trg_sales_order_dealer_upd BEFORE UPDATE OF partner_id, lead_id ON sales_order FOR EACH ROW "
    "WHEN (NEW.partner_id IS DISTINCT FROM OLD.partner_id OR NEW.lead_id IS DISTINCT FROM OLD.lead_id) "
    "EXECUTE FUNCTION dealer_document_guard()",
]
TRIGGER_DROPS = [
    "DROP TRIGGER IF EXISTS trg_quotation_dealer_ins ON quotation",
    "DROP TRIGGER IF EXISTS trg_quotation_dealer_upd ON quotation",
    "DROP TRIGGER IF EXISTS trg_sales_order_dealer_ins ON sales_order",
    "DROP TRIGGER IF EXISTS trg_sales_order_dealer_upd ON sales_order",
]

# ── partner_employees_set: only admin changes the list (60.5, EC-14) ─────────
SET_SIG = "partner_employees_set(uuid, uuid[])"
SET_PAIRS = [
    ("""    IF NOT (app_has_permission('partners', 'edit') OR app_has_permission('partners', 'create')) THEN
        RAISE EXCEPTION 'not permitted to edit partners' USING ERRCODE = '42501';
    END IF;
""", """    -- FS-110: the partners permission check is after the diff, below
"""),
    ("""    v_rem := ARRAY(SELECT x FROM (SELECT unnest(v_have) EXCEPT SELECT unnest(v_want)) s(x) ORDER BY x);
""", """    v_rem := ARRAY(SELECT x FROM (SELECT unnest(v_have) EXCEPT SELECT unnest(v_want)) s(x) ORDER BY x);
    -- FS-110 (60.5): only admin changes the list; a save that changes nothing passes
    IF (cardinality(v_add) > 0 OR cardinality(v_rem) > 0)
       AND NOT (app_has_permission('partners', 'edit') AND app_scope('partners') = 'global') THEN
        RAISE EXCEPTION 'employees_admin_only' USING ERRCODE = '42501';
    END IF;
"""),
]

# ── generated: policy_sql over api/authz/modules.py, verbatim ────────────────
# guard_sql(spec) before (looked_after=None) and after, for the definers that paste it
OLD_GUARD = {
    'partners': "(((SELECT app_scope('partners')) = 'org_subtree'\n  AND (territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state'))\n    OR territory_id IN (SELECT tc.ancestor_id FROM territory_closure tc WHERE tc.descendant_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state'))))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('partners')) = 'global')\n  OR (id = (SELECT app_current_partner())))\n  AND (id = (SELECT app_current_partner()) OR (SELECT app_has_permission('partners', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('partners', 'delete')))",
    'leads': "(((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global'))\n  AND ((SELECT app_has_permission('leads', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('leads', 'delete')))",
    'quotations': "(((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global'))\n  AND ((SELECT app_has_permission('quotations', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('quotations', 'delete')))",
    'sales_orders': "(((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global'))\n  AND ((SELECT app_has_permission('sales_orders', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('sales_orders', 'delete')))",
}
NEW_GUARD = {
    'partners': "(((SELECT app_scope('partners')) = 'org_subtree'\n  AND (territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state'))\n    OR territory_id IN (SELECT tc.ancestor_id FROM territory_closure tc WHERE tc.descendant_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state'))))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('partners')) = 'global')\n  OR (id IN (SELECT app_looked_after_partners()))\n  OR (id = (SELECT app_current_partner())))\n  AND (id = (SELECT app_current_partner()) OR (SELECT app_has_permission('partners', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('partners', 'delete')))",
    'leads': "(((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n  OR (assigned_partner_id IN (SELECT app_looked_after_partners())))\n  AND ((SELECT app_has_permission('leads', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('leads', 'delete')))",
    'quotations': "(((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners())))\n  AND ((SELECT app_has_permission('quotations', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('quotations', 'delete')))",
    'sales_orders': "(((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners())))\n  AND ((SELECT app_has_permission('sales_orders', 'view')))\n  AND (deleted_at IS NULL OR (SELECT app_has_permission('sales_orders', 'delete')))",
}
# pinned from the live survey of dev, 20 Dec: every function whose body holds a
# current guard of these four modules
GUARDED: list[tuple[str, str]] = [
    "channel_partner_user_counts(uuid[])|partners",
    "lead_visible(uuid)|leads",
    "minutes_visible(uuid)|partners",
    "order_visible(uuid)|sales_orders",
    "partner_visible_to_caller(uuid)|partners",
    "quotation_visible(uuid)|quotations",
    "task_link_visible_as(uuid,uuid,uuid,uuid)|partners",
]
TABLES = {
    'partners': 'channel_partner',
    'leads': 'lead',
    'quotations': 'quotation',
    'sales_orders': 'sales_order',
}
OLD_POLICIES_PARTNERS = [
    'ALTER TABLE channel_partner ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY channel_partner_sel_org_subtree ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'org_subtree'\n  AND (territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state'))\n    OR territory_id IN (SELECT tc.ancestor_id FROM territory_closure tc WHERE tc.descendant_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n)",
    "CREATE POLICY channel_partner_sel_territory ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY channel_partner_sel_partner_subtree ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY channel_partner_sel_global ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'global'\n)",
    'CREATE POLICY channel_partner_sel_self ON channel_partner FOR SELECT USING (\n  id = (SELECT app_current_partner())\n)',
    "CREATE POLICY channel_partner_res_perm ON channel_partner AS RESTRICTIVE FOR SELECT USING (\n  id = (SELECT app_current_partner()) OR (SELECT app_has_permission('partners', 'view'))\n)",
    "CREATE POLICY channel_partner_res_deleted ON channel_partner AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('partners', 'delete'))\n)",
    "CREATE POLICY channel_partner_ins ON channel_partner FOR INSERT WITH CHECK (\n  (((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND ((id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))) OR (parent_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))))\n  OR ((SELECT app_scope('partners')) = 'global'))\n  AND (parent_id IS NULL OR authz_visible('channel_partner', parent_id))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n)",
    "CREATE POLICY channel_partner_ins_perm ON channel_partner AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('partners', 'create'))\n)",
    "CREATE POLICY channel_partner_upd ON channel_partner FOR UPDATE USING (\n  ((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('partners')) = 'global')\n) WITH CHECK (\n  ((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND ((id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))) OR (parent_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))))\n  OR ((SELECT app_scope('partners')) = 'global')\n)",
    "CREATE POLICY channel_partner_upd_perm ON channel_partner AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('partners', 'edit'))\n)",
    "CREATE POLICY channel_partner_del ON channel_partner FOR DELETE USING (\n  ((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('partners')) = 'global')\n)",
    "CREATE POLICY channel_partner_del_perm ON channel_partner AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('partners', 'delete'))\n)",
]
NEW_POLICIES_PARTNERS = [
    'ALTER TABLE channel_partner ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY channel_partner_sel_org_subtree ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'org_subtree'\n  AND (territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state'))\n    OR territory_id IN (SELECT tc.ancestor_id FROM territory_closure tc WHERE tc.descendant_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n)",
    "CREATE POLICY channel_partner_sel_territory ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY channel_partner_sel_partner_subtree ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY channel_partner_sel_global ON channel_partner FOR SELECT USING (\n  (SELECT app_scope('partners')) = 'global'\n)",
    'CREATE POLICY channel_partner_sel_looked_after ON channel_partner FOR SELECT USING (\n  id IN (SELECT app_looked_after_partners())\n)',
    'CREATE POLICY channel_partner_sel_self ON channel_partner FOR SELECT USING (\n  id = (SELECT app_current_partner())\n)',
    "CREATE POLICY channel_partner_res_perm ON channel_partner AS RESTRICTIVE FOR SELECT USING (\n  id = (SELECT app_current_partner()) OR (SELECT app_has_permission('partners', 'view'))\n)",
    "CREATE POLICY channel_partner_res_deleted ON channel_partner AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('partners', 'delete'))\n)",
    "CREATE POLICY channel_partner_ins ON channel_partner FOR INSERT WITH CHECK (\n  (((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND ((id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))) OR (parent_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))))\n  OR ((SELECT app_scope('partners')) = 'global'))\n  AND (parent_id IS NULL OR authz_visible('channel_partner', parent_id))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n)",
    "CREATE POLICY channel_partner_ins_perm ON channel_partner AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('partners', 'create'))\n)",
    "CREATE POLICY channel_partner_upd ON channel_partner FOR UPDATE USING (\n  ((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('partners')) = 'global')\n) WITH CHECK (\n  ((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND ((id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))) OR (parent_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))))\n  OR ((SELECT app_scope('partners')) = 'global')\n)",
    "CREATE POLICY channel_partner_upd_perm ON channel_partner AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('partners', 'edit'))\n)",
    "CREATE POLICY channel_partner_del ON channel_partner FOR DELETE USING (\n  ((SELECT app_scope('partners')) = 'org_subtree'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc WHERE tc.ancestor_id IN (SELECT ou.territory_id FROM org_unit ou WHERE ou.id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())) UNION SELECT ut.territory_id FROM user_territory ut JOIN territory t ON t.id = ut.territory_id WHERE ut.user_id = (SELECT app_current_user_id()) AND ut.deleted_at IS NULL AND (SELECT app_current_org_unit()) IS NOT NULL AND t.deleted_at IS NULL AND t.level <> 'state')))\n  OR ((SELECT app_scope('partners')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('partners')) = 'partner_subtree'\n  AND id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('partners')) = 'global')\n)",
    "CREATE POLICY channel_partner_del_perm ON channel_partner AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('partners', 'delete'))\n)",
]
NEW_DROPS_PARTNERS = [
    'DROP POLICY IF EXISTS channel_partner_sel_org_subtree ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_sel_territory ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_sel_partner_subtree ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_sel_global ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_sel_looked_after ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_sel_self ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_res_perm ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_res_deleted ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_ins ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_ins_perm ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_upd ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_upd_perm ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_del ON channel_partner',
    'DROP POLICY IF EXISTS channel_partner_del_perm ON channel_partner',
]
OLD_POLICIES_LEADS = [
    'ALTER TABLE lead ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY lead_sel_own ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id())\n)",
    "CREATE POLICY lead_sel_org_subtree ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))\n)",
    "CREATE POLICY lead_sel_territory ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY lead_sel_partner_subtree ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY lead_sel_global ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'global'\n)",
    "CREATE POLICY lead_res_perm ON lead AS RESTRICTIVE FOR SELECT USING (\n  (SELECT app_has_permission('leads', 'view'))\n)",
    "CREATE POLICY lead_res_deleted ON lead AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('leads', 'delete'))\n)",
    "CREATE POLICY lead_ins ON lead FOR INSERT WITH CHECK (\n  (((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global'))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n  AND (owner_org_unit_id IS NULL OR EXISTS (SELECT 1 FROM org_unit p WHERE p.id = owner_org_unit_id))\n  AND (assigned_partner_id IS NULL OR EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = assigned_partner_id))\n)",
    "CREATE POLICY lead_ins_perm ON lead AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('leads', 'create'))\n)",
    "CREATE POLICY lead_upd ON lead FOR UPDATE USING (\n  ((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n) WITH CHECK (\n  ((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n)",
    "CREATE POLICY lead_upd_perm ON lead AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('leads', 'edit'))\n)",
    "CREATE POLICY lead_del ON lead FOR DELETE USING (\n  ((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n)",
    "CREATE POLICY lead_del_perm ON lead AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('leads', 'delete'))\n)",
]
NEW_POLICIES_LEADS = [
    'ALTER TABLE lead ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY lead_sel_own ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id())\n)",
    "CREATE POLICY lead_sel_org_subtree ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))\n)",
    "CREATE POLICY lead_sel_territory ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY lead_sel_partner_subtree ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY lead_sel_global ON lead FOR SELECT USING (\n  (SELECT app_scope('leads')) = 'global'\n)",
    'CREATE POLICY lead_sel_looked_after ON lead FOR SELECT USING (\n  assigned_partner_id IN (SELECT app_looked_after_partners())\n)',
    "CREATE POLICY lead_res_perm ON lead AS RESTRICTIVE FOR SELECT USING (\n  (SELECT app_has_permission('leads', 'view'))\n)",
    "CREATE POLICY lead_res_deleted ON lead AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('leads', 'delete'))\n)",
    "CREATE POLICY lead_ins ON lead FOR INSERT WITH CHECK (\n  (((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n  OR (assigned_partner_id IN (SELECT app_looked_after_partners())))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n  AND (owner_org_unit_id IS NULL OR EXISTS (SELECT 1 FROM org_unit p WHERE p.id = owner_org_unit_id))\n  AND (assigned_partner_id IS NULL OR EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = assigned_partner_id))\n)",
    "CREATE POLICY lead_ins_perm ON lead AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('leads', 'create'))\n)",
    "CREATE POLICY lead_upd ON lead FOR UPDATE USING (\n  ((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n  OR (assigned_partner_id IN (SELECT app_looked_after_partners()))\n) WITH CHECK (\n  ((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n  OR (assigned_partner_id IN (SELECT app_looked_after_partners()))\n)",
    "CREATE POLICY lead_upd_perm ON lead AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('leads', 'edit'))\n)",
    "CREATE POLICY lead_del ON lead FOR DELETE USING (\n  ((SELECT app_scope('leads')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('leads')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('leads')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('leads')) = 'partner_subtree'\n  AND assigned_partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('leads')) = 'global')\n)",
    "CREATE POLICY lead_del_perm ON lead AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('leads', 'delete'))\n)",
]
NEW_DROPS_LEADS = [
    'DROP POLICY IF EXISTS lead_sel_own ON lead',
    'DROP POLICY IF EXISTS lead_sel_org_subtree ON lead',
    'DROP POLICY IF EXISTS lead_sel_territory ON lead',
    'DROP POLICY IF EXISTS lead_sel_partner_subtree ON lead',
    'DROP POLICY IF EXISTS lead_sel_global ON lead',
    'DROP POLICY IF EXISTS lead_sel_looked_after ON lead',
    'DROP POLICY IF EXISTS lead_res_perm ON lead',
    'DROP POLICY IF EXISTS lead_res_deleted ON lead',
    'DROP POLICY IF EXISTS lead_ins ON lead',
    'DROP POLICY IF EXISTS lead_ins_perm ON lead',
    'DROP POLICY IF EXISTS lead_upd ON lead',
    'DROP POLICY IF EXISTS lead_upd_perm ON lead',
    'DROP POLICY IF EXISTS lead_del ON lead',
    'DROP POLICY IF EXISTS lead_del_perm ON lead',
]
OLD_POLICIES_QUOTATIONS = [
    'ALTER TABLE quotation ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY quotation_sel_own ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id())\n)",
    "CREATE POLICY quotation_sel_org_subtree ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))\n)",
    "CREATE POLICY quotation_sel_territory ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY quotation_sel_partner_subtree ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY quotation_sel_global ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'global'\n)",
    "CREATE POLICY quotation_res_perm ON quotation AS RESTRICTIVE FOR SELECT USING (\n  (SELECT app_has_permission('quotations', 'view'))\n)",
    "CREATE POLICY quotation_res_deleted ON quotation AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('quotations', 'delete'))\n)",
    "CREATE POLICY quotation_ins ON quotation FOR INSERT WITH CHECK (\n  (((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global'))\n  AND (lead_id IS NULL OR EXISTS (SELECT 1 FROM lead p WHERE p.id = lead_id))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n  AND (owner_org_unit_id IS NULL OR EXISTS (SELECT 1 FROM org_unit p WHERE p.id = owner_org_unit_id))\n  AND (partner_id IS NULL OR EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = partner_id) OR partner_orderable(partner_id))\n)",
    "CREATE POLICY quotation_ins_perm ON quotation AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('quotations', 'create'))\n)",
    "CREATE POLICY quotation_upd ON quotation FOR UPDATE USING (\n  ((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n) WITH CHECK (\n  ((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n)",
    "CREATE POLICY quotation_upd_perm ON quotation AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('quotations', 'edit'))\n)",
    "CREATE POLICY quotation_del ON quotation FOR DELETE USING (\n  ((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n)",
    "CREATE POLICY quotation_del_perm ON quotation AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('quotations', 'delete'))\n)",
]
NEW_POLICIES_QUOTATIONS = [
    'ALTER TABLE quotation ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY quotation_sel_own ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id())\n)",
    "CREATE POLICY quotation_sel_org_subtree ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))\n)",
    "CREATE POLICY quotation_sel_territory ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY quotation_sel_partner_subtree ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY quotation_sel_global ON quotation FOR SELECT USING (\n  (SELECT app_scope('quotations')) = 'global'\n)",
    'CREATE POLICY quotation_sel_looked_after ON quotation FOR SELECT USING (\n  partner_id IN (SELECT app_looked_after_partners())\n)',
    "CREATE POLICY quotation_res_perm ON quotation AS RESTRICTIVE FOR SELECT USING (\n  (SELECT app_has_permission('quotations', 'view'))\n)",
    "CREATE POLICY quotation_res_deleted ON quotation AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('quotations', 'delete'))\n)",
    "CREATE POLICY quotation_ins ON quotation FOR INSERT WITH CHECK (\n  (((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners())))\n  AND (lead_id IS NULL OR EXISTS (SELECT 1 FROM lead p WHERE p.id = lead_id))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n  AND (owner_org_unit_id IS NULL OR EXISTS (SELECT 1 FROM org_unit p WHERE p.id = owner_org_unit_id))\n  AND (partner_id IS NULL OR EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = partner_id) OR partner_orderable(partner_id))\n)",
    "CREATE POLICY quotation_ins_perm ON quotation AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('quotations', 'create'))\n)",
    "CREATE POLICY quotation_upd ON quotation FOR UPDATE USING (\n  ((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners()))\n) WITH CHECK (\n  ((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners()))\n)",
    "CREATE POLICY quotation_upd_perm ON quotation AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('quotations', 'edit'))\n)",
    "CREATE POLICY quotation_del ON quotation FOR DELETE USING (\n  ((SELECT app_scope('quotations')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('quotations')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('quotations')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('quotations')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('quotations')) = 'global')\n)",
    "CREATE POLICY quotation_del_perm ON quotation AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('quotations', 'delete'))\n)",
]
NEW_DROPS_QUOTATIONS = [
    'DROP POLICY IF EXISTS quotation_sel_own ON quotation',
    'DROP POLICY IF EXISTS quotation_sel_org_subtree ON quotation',
    'DROP POLICY IF EXISTS quotation_sel_territory ON quotation',
    'DROP POLICY IF EXISTS quotation_sel_partner_subtree ON quotation',
    'DROP POLICY IF EXISTS quotation_sel_global ON quotation',
    'DROP POLICY IF EXISTS quotation_sel_looked_after ON quotation',
    'DROP POLICY IF EXISTS quotation_res_perm ON quotation',
    'DROP POLICY IF EXISTS quotation_res_deleted ON quotation',
    'DROP POLICY IF EXISTS quotation_ins ON quotation',
    'DROP POLICY IF EXISTS quotation_ins_perm ON quotation',
    'DROP POLICY IF EXISTS quotation_upd ON quotation',
    'DROP POLICY IF EXISTS quotation_upd_perm ON quotation',
    'DROP POLICY IF EXISTS quotation_del ON quotation',
    'DROP POLICY IF EXISTS quotation_del_perm ON quotation',
]
OLD_POLICIES_SALES_ORDERS = [
    'ALTER TABLE sales_order ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY sales_order_sel_own ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id())\n)",
    "CREATE POLICY sales_order_sel_org_subtree ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))\n)",
    "CREATE POLICY sales_order_sel_territory ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY sales_order_sel_partner_subtree ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY sales_order_sel_global ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'global'\n)",
    "CREATE POLICY sales_order_res_perm ON sales_order AS RESTRICTIVE FOR SELECT USING (\n  (SELECT app_has_permission('sales_orders', 'view'))\n)",
    "CREATE POLICY sales_order_res_deleted ON sales_order AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('sales_orders', 'delete'))\n)",
    "CREATE POLICY sales_order_ins ON sales_order FOR INSERT WITH CHECK (\n  (((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global'))\n  AND (lead_id IS NULL OR EXISTS (SELECT 1 FROM lead p WHERE p.id = lead_id))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n  AND (owner_org_unit_id IS NULL OR EXISTS (SELECT 1 FROM org_unit p WHERE p.id = owner_org_unit_id))\n  AND (partner_id IS NULL OR EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = partner_id) OR partner_orderable(partner_id))\n)",
    "CREATE POLICY sales_order_ins_perm ON sales_order AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('sales_orders', 'create'))\n)",
    "CREATE POLICY sales_order_upd ON sales_order FOR UPDATE USING (\n  ((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n) WITH CHECK (\n  ((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n)",
    "CREATE POLICY sales_order_upd_perm ON sales_order AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('sales_orders', 'edit'))\n)",
    "CREATE POLICY sales_order_del ON sales_order FOR DELETE USING (\n  ((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n)",
    "CREATE POLICY sales_order_del_perm ON sales_order AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('sales_orders', 'delete'))\n)",
]
NEW_POLICIES_SALES_ORDERS = [
    'ALTER TABLE sales_order ENABLE ROW LEVEL SECURITY',
    "CREATE POLICY sales_order_sel_own ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id())\n)",
    "CREATE POLICY sales_order_sel_org_subtree ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))\n)",
    "CREATE POLICY sales_order_sel_territory ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id()))\n)",
    "CREATE POLICY sales_order_sel_partner_subtree ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner()))\n)",
    "CREATE POLICY sales_order_sel_global ON sales_order FOR SELECT USING (\n  (SELECT app_scope('sales_orders')) = 'global'\n)",
    'CREATE POLICY sales_order_sel_looked_after ON sales_order FOR SELECT USING (\n  partner_id IN (SELECT app_looked_after_partners())\n)',
    "CREATE POLICY sales_order_res_perm ON sales_order AS RESTRICTIVE FOR SELECT USING (\n  (SELECT app_has_permission('sales_orders', 'view'))\n)",
    "CREATE POLICY sales_order_res_deleted ON sales_order AS RESTRICTIVE FOR SELECT USING (\n  deleted_at IS NULL OR (SELECT app_has_permission('sales_orders', 'delete'))\n)",
    "CREATE POLICY sales_order_ins ON sales_order FOR INSERT WITH CHECK (\n  (((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners())))\n  AND (lead_id IS NULL OR EXISTS (SELECT 1 FROM lead p WHERE p.id = lead_id))\n  AND (territory_id IS NULL OR EXISTS (SELECT 1 FROM territory p WHERE p.id = territory_id))\n  AND (owner_org_unit_id IS NULL OR EXISTS (SELECT 1 FROM org_unit p WHERE p.id = owner_org_unit_id))\n  AND (partner_id IS NULL OR EXISTS (SELECT 1 FROM channel_partner p WHERE p.id = partner_id) OR partner_orderable(partner_id))\n)",
    "CREATE POLICY sales_order_ins_perm ON sales_order AS RESTRICTIVE FOR INSERT WITH CHECK (\n  (SELECT app_has_permission('sales_orders', 'create'))\n)",
    "CREATE POLICY sales_order_upd ON sales_order FOR UPDATE USING (\n  ((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners()))\n) WITH CHECK (\n  ((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n  OR (partner_id IN (SELECT app_looked_after_partners()))\n)",
    "CREATE POLICY sales_order_upd_perm ON sales_order AS RESTRICTIVE FOR UPDATE USING (\n  (SELECT app_has_permission('sales_orders', 'edit'))\n)",
    "CREATE POLICY sales_order_del ON sales_order FOR DELETE USING (\n  ((SELECT app_scope('sales_orders')) = 'own'\n  AND owner_user_id = (SELECT app_current_user_id()))\n  OR ((SELECT app_scope('sales_orders')) = 'org_subtree'\n  AND owner_org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit())))\n  OR ((SELECT app_scope('sales_orders')) = 'territory'\n  AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc JOIN user_territory ut ON ut.territory_id = tc.ancestor_id WHERE ut.user_id = (SELECT app_current_user_id())))\n  OR ((SELECT app_scope('sales_orders')) = 'partner_subtree'\n  AND partner_id IN (SELECT descendant_id FROM partner_closure WHERE ancestor_id = (SELECT app_current_partner())))\n  OR ((SELECT app_scope('sales_orders')) = 'global')\n)",
    "CREATE POLICY sales_order_del_perm ON sales_order AS RESTRICTIVE FOR DELETE USING (\n  (SELECT app_has_permission('sales_orders', 'delete'))\n)",
]
NEW_DROPS_SALES_ORDERS = [
    'DROP POLICY IF EXISTS sales_order_sel_own ON sales_order',
    'DROP POLICY IF EXISTS sales_order_sel_org_subtree ON sales_order',
    'DROP POLICY IF EXISTS sales_order_sel_territory ON sales_order',
    'DROP POLICY IF EXISTS sales_order_sel_partner_subtree ON sales_order',
    'DROP POLICY IF EXISTS sales_order_sel_global ON sales_order',
    'DROP POLICY IF EXISTS sales_order_sel_looked_after ON sales_order',
    'DROP POLICY IF EXISTS sales_order_res_perm ON sales_order',
    'DROP POLICY IF EXISTS sales_order_res_deleted ON sales_order',
    'DROP POLICY IF EXISTS sales_order_ins ON sales_order',
    'DROP POLICY IF EXISTS sales_order_ins_perm ON sales_order',
    'DROP POLICY IF EXISTS sales_order_upd ON sales_order',
    'DROP POLICY IF EXISTS sales_order_upd_perm ON sales_order',
    'DROP POLICY IF EXISTS sales_order_del ON sales_order',
    'DROP POLICY IF EXISTS sales_order_del_perm ON sales_order',
]
OLD_POLICIES = {'partners': OLD_POLICIES_PARTNERS, 'leads': OLD_POLICIES_LEADS, 'quotations': OLD_POLICIES_QUOTATIONS, 'sales_orders': OLD_POLICIES_SALES_ORDERS}
NEW_POLICIES = {'partners': NEW_POLICIES_PARTNERS, 'leads': NEW_POLICIES_LEADS, 'quotations': NEW_POLICIES_QUOTATIONS, 'sales_orders': NEW_POLICIES_SALES_ORDERS}
NEW_DROPS = {'partners': NEW_DROPS_PARTNERS, 'leads': NEW_DROPS_LEADS, 'quotations': NEW_DROPS_QUOTATIONS, 'sales_orders': NEW_DROPS_SALES_ORDERS}


def _guarded() -> list[tuple[str, str]]:
    return [(g.split("|")[0], g.split("|")[1]) for g in GUARDED]


def _check_guarded() -> None:
    """Refuse when the live set of functions holding a current guard differs from the
    pinned list: a definer written since would otherwise keep a stale guard."""
    found = set()
    for module in TABLES:
        rows = op.get_bind().execute(text(
            "SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' AND strpos(p.prosrc, :g) > 0"), {"g": OLD_GUARD[module]}).scalars().all()
        found |= {(str(r).replace(", ", ","), module) for r in rows}
    want = {(s.replace(", ", ","), m) for s, m in _guarded()}
    if found != want:
        raise RuntimeError(f"107: functions holding a guard differ from the pinned list: "
                           f"extra {sorted(found - want)}, missing {sorted(want - found)}")


def upgrade() -> None:
    _check_guarded()
    for sig, body in FUNCTIONS:
        op.execute(body)
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        if sig in FUNCTION_GRANTS:
            op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {FUNCTION_GRANTS[sig]}")
    for module in TABLES:
        for stmt in NEW_DROPS[module] + NEW_POLICIES[module]:
            op.execute(stmt)
    for sig, module in _guarded():
        _swap(sig, OLD_GUARD[module], NEW_GUARD[module])
    for old, new in SET_PAIRS:
        _swap(SET_SIG, old, new)
    for stmt in TRIGGERS:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in TRIGGER_DROPS:
        op.execute(stmt)
    for old, new in reversed(SET_PAIRS):
        _swap(SET_SIG, new, old)
    for sig, module in _guarded():
        _swap(sig, NEW_GUARD[module], OLD_GUARD[module])
    for module in TABLES:
        for stmt in NEW_DROPS[module] + OLD_POLICIES[module]:
            op.execute(stmt)
    for sig, _ in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION IF EXISTS {sig}")
