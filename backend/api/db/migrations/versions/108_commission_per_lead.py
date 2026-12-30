"""108: the dealer commission per lead (FS-110 Part D).

The client's answers of 19 Dec (Client-Questions 60.12 to 60.20):

- The percentage is set on the lead by whoever handles it (`lead.commission_pct`,
  staff only, 0 to 25). The rate table now gives TOD only (D-7); `rate_id` is
  nullable. A percentage typed when recording is kept as `recorded` (GAP-688).
- Transportation leaves the commission base (sprinkler: the calculation's transport
  line by default; drip: 0, GAP-687). TOD's base is unchanged.
- Payable a calendar month after full FP (`payable_from`); pay is refused before it,
  and a backdated payment date too (D-9, EC-20).
- Approve refuses when the lead's percentage moved since recording (EC-18). Approve
  and pay need the application still closed; reopening cancels a calculated or
  returned commission (EC-19).
- Lock order lead, application, commission in record, decide and reopen (R2).
- A dealer reads its own commissions through `partner_commission_list()` (GAP-330).

The old six-argument `commission_record` is dropped, not overloaded (plan review R1).

Revision ID: 108_commission_per_lead
Revises: 107_dealer_employee_reach
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "108_commission_per_lead"
down_revision: str | None = "107_dealer_employee_reach"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"

COLUMNS_UP = [
    "ALTER TABLE lead ADD COLUMN commission_pct numeric(5,2) "
    "CONSTRAINT ck_lead_commission_pct CHECK (commission_pct >= 0 AND commission_pct <= 25)",
    "ALTER TABLE dealer_commission ALTER COLUMN rate_id DROP NOT NULL",
    "ALTER TABLE dealer_commission ADD COLUMN transportation numeric(14,2) NOT NULL DEFAULT 0 "
    "CONSTRAINT ck_dealer_commission_transport CHECK (transportation >= 0)",
    # every existing row came from the table; the default fills them, then goes (R1)
    "ALTER TABLE dealer_commission ADD COLUMN commission_pct_source text NOT NULL DEFAULT 'table' "
    "CONSTRAINT ck_dealer_commission_pct_source CHECK (commission_pct_source IN ('lead', 'recorded', 'table'))",
    "ALTER TABLE dealer_commission ALTER COLUMN commission_pct_source DROP DEFAULT",
    "ALTER TABLE dealer_commission ADD COLUMN payable_from date",
    "ALTER TABLE dealer_commission DROP CONSTRAINT ck_dealer_commission_base",
    "ALTER TABLE dealer_commission ADD CONSTRAINT ck_dealer_commission_base "
    "CHECK (commission_base = cost_excl_gst - gi_fitting - pvc_hdpe_fitting - installation - transportation)",
    # EC-22: rows already approved or paid stay payable; open ones wait the month
    """UPDATE dealer_commission c
          SET payable_from = CASE WHEN c.status IN ('approved', 'paid') THEN a.full_fp_received_on
                                  ELSE (a.full_fp_received_on + interval '1 month')::date END
         FROM subsidy_application a
        WHERE a.id = c.application_id AND c.status <> 'cancelled'""",
]
COLUMNS_DOWN = [
    "ALTER TABLE dealer_commission DROP CONSTRAINT ck_dealer_commission_base",
    "ALTER TABLE dealer_commission ADD CONSTRAINT ck_dealer_commission_base "
    "CHECK (commission_base = cost_excl_gst - gi_fitting - pvc_hdpe_fitting - installation)",
    "ALTER TABLE dealer_commission DROP COLUMN payable_from",
    "ALTER TABLE dealer_commission DROP COLUMN commission_pct_source",
    "ALTER TABLE dealer_commission DROP COLUMN transportation",
    "ALTER TABLE dealer_commission ALTER COLUMN rate_id SET NOT NULL",
    "ALTER TABLE lead DROP COLUMN commission_pct",
]

OLD_RECORD_SIG = "commission_record(uuid, numeric, numeric, numeric, numeric, text)"
RECORD_SIG = "commission_record(uuid, numeric, numeric, numeric, numeric, numeric, numeric, text)"
DECIDE_SIG = "commission_decide(uuid, text, text, date, text)"
REOPEN_SIG = "subsidy_application_reopen(uuid, text)"

PREVIEW = "CREATE OR REPLACE FUNCTION public.commission_preview(p_app uuid)\n RETURNS jsonb\n LANGUAGE plpgsql\n STABLE SECURITY DEFINER\n SET search_path TO 'public', 'pg_temp'\nAS $function$\nDECLARE a subsidy_application%ROWTYPE; v_rate uuid; r commission_rate%ROWTYPE; v_blocks jsonb;\n        v_pct numeric; v_transport numeric;\nBEGIN\n    IF NOT subsidy_application_visible(p_app) THEN\n        RAISE EXCEPTION 'application not found' USING ERRCODE = 'SAPNF';\n    END IF;\n    SELECT * INTO a FROM subsidy_application WHERE id = p_app;\n    IF a.status <> 'full_fp_received' THEN\n        RAISE EXCEPTION 'stage 18 waits for full FP' USING ERRCODE = 'COMNC';\n    END IF;\n    IF a.partner_id IS NULL THEN\n        RAISE EXCEPTION 'the application has no dealer' USING ERRCODE = 'COMNP';\n    END IF;\n    -- FS-110: the table now gives TOD only; the commission % is the lead's (60.12)\n    v_rate := commission_rate_for(a.scheme_id, a.system_type, a.partner_id, a.full_fp_received_on);\n    SELECT * INTO r FROM commission_rate WHERE id = v_rate;\n    SELECT commission_pct INTO v_pct FROM lead WHERE id = a.lead_id;\n    v_blocks := a.calculation -> 'total' -> 'blocks';\n    -- EC-4: sprinkler carries transport as a line; drip has none (GAP-687)\n    SELECT coalesce(sum((l ->> 'amount')::numeric), 0) INTO v_transport\n      FROM jsonb_array_elements(coalesce(a.calculation -> 'sprinkler' -> 'lines', '[]'::jsonb)) l\n     WHERE l ->> 'component' = 'transport';\n    RETURN jsonb_build_object(\n        'partner_id', a.partner_id,\n        'cost_excl_gst', round((v_blocks ->> 'cost_excl_gst')::numeric, 2),\n        'installation', round(coalesce((v_blocks ->> 'installation')::numeric, 0), 2),\n        'transportation', round(v_transport, 2),\n        'a_plus_b', round((v_blocks ->> 'a_plus_b')::numeric, 2),\n        'rate_id', v_rate, 'commission_pct', v_pct, 'tod_pct', coalesce(r.tod_pct, 0),\n        'payable_from', (a.full_fp_received_on + interval '1 month')::date);\nEND $function$"
RECORD = "CREATE FUNCTION public.commission_record(p_app uuid, p_gi numeric, p_pvc numeric, p_installation numeric,\n                                         p_transportation numeric, p_pct numeric, p_tod_base numeric, p_remark text)\n RETURNS uuid\n LANGUAGE plpgsql\n SECURITY DEFINER\n SET search_path TO 'public', 'pg_temp'\nAS $function$\nDECLARE v_me uuid := app_current_user_id(); a subsidy_application%ROWTYPE; p jsonb; v_cost numeric;\n        v_base numeric; v_tod_base numeric; c dealer_commission%ROWTYPE; v_id uuid; r commission_rate%ROWTYPE;\n        v_lead_pct numeric; v_pct numeric; v_source text; v_transport numeric; v_tod_pct numeric;\nBEGIN\n    IF NOT app_has_permission('subsidy', 'edit') OR app_current_partner() IS NOT NULL THEN\n        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';\n    END IF;\n    -- FS-110 R2: lead, then application, then commission. The preview reads after\n    -- the locks, so a reopen committed meanwhile is seen (code review F-4)\n    SELECT commission_pct INTO v_lead_pct FROM lead\n     WHERE id = (SELECT lead_id FROM subsidy_application WHERE id = p_app) FOR UPDATE;\n    SELECT * INTO a FROM subsidy_application WHERE id = p_app FOR UPDATE;\n    p := commission_preview(p_app);                     -- visibility, closed, dealer\n    -- 60.12, 60.16: one percentage per lead; a typed one is kept as 'recorded' (GAP-688)\n    v_pct := coalesce(p_pct, v_lead_pct);\n    IF v_pct IS NULL THEN\n        RAISE EXCEPTION 'set the commission percentage on the lead, or type it here' USING ERRCODE = 'COMPC';\n    END IF;\n    IF v_pct < 0 OR v_pct > 25 THEN\n        RAISE EXCEPTION 'the percentage is 0 to 25' USING ERRCODE = 'COMVL';\n    END IF;\n    v_source := CASE WHEN p_pct IS NULL OR p_pct = v_lead_pct THEN 'lead' ELSE 'recorded' END;\n    IF p ->> 'rate_id' IS NOT NULL THEN\n        SELECT * INTO r FROM commission_rate WHERE id = (p ->> 'rate_id')::uuid;\n    END IF;\n    v_tod_pct := coalesce(r.tod_pct, 0);                -- D-7: TOD stays on the table, else none\n    v_cost := (p ->> 'cost_excl_gst')::numeric;\n    v_transport := coalesce(p_transportation, (p ->> 'transportation')::numeric, 0);\n    IF p_gi < 0 OR p_pvc < 0 OR p_installation < 0 OR v_transport < 0 OR coalesce(p_tod_base, 0) < 0 THEN\n        RAISE EXCEPTION 'amounts cannot be negative' USING ERRCODE = 'COMVL';\n    END IF;\n    v_base := v_cost - p_gi - p_pvc - p_installation - v_transport;\n    IF v_base < 0 THEN\n        RAISE EXCEPTION 'fittings, installation and transport exceed the cost' USING ERRCODE = 'COMVL';\n    END IF;\n    -- EC-17: TOD's base stays what it was, without the transport deduction\n    v_tod_base := coalesce(p_tod_base, v_cost - p_gi - p_pvc - p_installation);\n    SELECT * INTO c FROM dealer_commission WHERE application_id = p_app AND status <> 'cancelled' FOR UPDATE;\n    IF c.id IS NOT NULL AND c.status IN ('approved', 'paid') THEN\n        RAISE EXCEPTION 'the commission is %', c.status USING ERRCODE = 'COMEX';\n    END IF;\n    IF c.id IS NULL THEN\n        INSERT INTO dealer_commission (application_id, partner_id, rate_id, cost_excl_gst, a_plus_b, gi_fitting,\n            pvc_hdpe_fitting, installation, transportation, commission_base, commission_pct,\n            commission_pct_source, commission_amount, tod_base, tod_pct, tod_amount, total, payable_from,\n            remark, first_recorded_by, recorded_by)\n        VALUES (p_app, a.partner_id, r.id, v_cost, (p ->> 'a_plus_b')::numeric, p_gi, p_pvc, p_installation,\n                v_transport, v_base, v_pct, v_source, round(v_base * v_pct / 100, 2), v_tod_base, v_tod_pct,\n                round(v_tod_base * v_tod_pct / 100, 2),\n                round(v_base * v_pct / 100, 2) + round(v_tod_base * v_tod_pct / 100, 2),\n                (p ->> 'payable_from')::date, nullif(btrim(p_remark), ''), v_me, v_me)\n        RETURNING id INTO v_id;\n    ELSE\n        -- recorded again: new figures, the old decision cleared (review finding 9)\n        UPDATE dealer_commission SET status = 'calculated', rate_id = r.id, cost_excl_gst = v_cost,\n               a_plus_b = (p ->> 'a_plus_b')::numeric, gi_fitting = p_gi, pvc_hdpe_fitting = p_pvc,\n               installation = p_installation, transportation = v_transport, commission_base = v_base,\n               commission_pct = v_pct, commission_pct_source = v_source,\n               commission_amount = round(v_base * v_pct / 100, 2), tod_base = v_tod_base,\n               tod_pct = v_tod_pct, tod_amount = round(v_tod_base * v_tod_pct / 100, 2),\n               total = round(v_base * v_pct / 100, 2) + round(v_tod_base * v_tod_pct / 100, 2),\n               payable_from = (p ->> 'payable_from')::date,\n               remark = nullif(btrim(p_remark), ''), recorded_by = v_me, recorded_at = now(),\n               decided_by = NULL, decided_at = NULL, decision_remark = NULL, updated_at = now()\n         WHERE id = c.id;\n        v_id := c.id;\n    END IF;\n    PERFORM subsidy_event(p_app, 'subsidy.commission_recorded', jsonb_build_object('commission_id', v_id));\n    RETURN v_id;\nEND $function$"
LEAD_GUARD = "CREATE FUNCTION lead_commission_pct_guard()\n RETURNS trigger\n LANGUAGE plpgsql\n SECURITY DEFINER\n SET search_path TO 'public', 'pg_temp'\nAS $function$\nDECLARE v_app subsidy_application%ROWTYPE;\nBEGIN\n    -- a definer (R3): the checks read the application and its commission whatever\n    -- the caller's subsidy reach. Owner writes (migrations, fixtures) pass.\n    IF app_current_user_id() IS NULL THEN\n        RETURN NEW;\n    END IF;\n    -- EC-3: staff only\n    IF app_current_partner() IS NOT NULL THEN\n        RAISE EXCEPTION 'commission_pct_staff_only' USING ERRCODE = '42501';\n    END IF;\n    IF NEW.commission_pct IS NOT NULL AND NEW.assigned_partner_id IS NULL THEN\n        RAISE EXCEPTION 'a commission percentage needs a dealer on the lead' USING ERRCODE = 'COMVL';\n    END IF;\n    SELECT * INTO v_app FROM subsidy_application WHERE lead_id = NEW.id AND status <> 'cancelled';\n    -- EC-21, GAP-689: the % is for the dealer that earns it\n    IF v_app.id IS NOT NULL AND NEW.commission_pct IS NOT NULL\n       AND v_app.partner_id IS DISTINCT FROM NEW.assigned_partner_id THEN\n        RAISE EXCEPTION 'the lead''s dealer is not its application''s dealer' USING ERRCODE = 'COMDM';\n    END IF;\n    -- EC-18: frozen once a live commission is approved or paid\n    IF v_app.id IS NOT NULL AND EXISTS (\n        SELECT 1 FROM dealer_commission c WHERE c.application_id = v_app.id\n           AND c.status IN ('approved', 'paid')) THEN\n        RAISE EXCEPTION 'the commission is settled' USING ERRCODE = 'COMFZ';\n    END IF;\n    RETURN NEW;\nEND $function$"
PARTNER_LIST = "CREATE FUNCTION partner_commission_list()\n RETURNS TABLE (id uuid, application_no text, farmer_name text, status text, commission_base numeric,\n                commission_pct numeric, commission_amount numeric, tod_amount numeric, total numeric,\n                payable_from date, paid_on date, recorded_at timestamptz)\n LANGUAGE sql\n STABLE SECURITY DEFINER\n SET search_path TO 'public', 'pg_temp'\nAS $function$\n    -- 60.20, D-13 (GAP-330): a dealer's own commissions, the listed columns only:\n    -- no remarks, no partner subtree\n    SELECT c.id, a.application_no::text, a.farmer_name::text, c.status, c.commission_base, c.commission_pct,\n           c.commission_amount, c.tod_amount, c.total, c.payable_from, c.paid_on, c.recorded_at\n      FROM dealer_commission c JOIN subsidy_application a ON a.id = c.application_id\n     WHERE app_current_partner() IS NOT NULL AND c.partner_id = app_current_partner()\n       AND c.status <> 'cancelled'\n     ORDER BY c.recorded_at DESC\n$function$"
# the live texts this replaces, for the downgrade
OLD_PREVIEW = "CREATE OR REPLACE FUNCTION public.commission_preview(p_app uuid)\n RETURNS jsonb\n LANGUAGE plpgsql\n STABLE SECURITY DEFINER\n SET search_path TO 'public', 'pg_temp'\nAS $function$\nDECLARE a subsidy_application%ROWTYPE; v_rate uuid; r commission_rate%ROWTYPE; v_blocks jsonb;\nBEGIN\n    IF NOT subsidy_application_visible(p_app) THEN\n        RAISE EXCEPTION 'application not found' USING ERRCODE = 'SAPNF';\n    END IF;\n    SELECT * INTO a FROM subsidy_application WHERE id = p_app;\n    IF a.status <> 'full_fp_received' THEN\n        RAISE EXCEPTION 'stage 18 waits for full FP' USING ERRCODE = 'COMNC';\n    END IF;\n    IF a.partner_id IS NULL THEN\n        RAISE EXCEPTION 'the application has no dealer' USING ERRCODE = 'COMNP';\n    END IF;\n    v_rate := commission_rate_for(a.scheme_id, a.system_type, a.partner_id, a.full_fp_received_on);\n    SELECT * INTO r FROM commission_rate WHERE id = v_rate;\n    v_blocks := a.calculation -> 'total' -> 'blocks';\n    RETURN jsonb_build_object(\n        'partner_id', a.partner_id,\n        'cost_excl_gst', round((v_blocks ->> 'cost_excl_gst')::numeric, 2),\n        'installation', round(coalesce((v_blocks ->> 'installation')::numeric, 0), 2),\n        'a_plus_b', round((v_blocks ->> 'a_plus_b')::numeric, 2),\n        'rate_id', v_rate, 'commission_pct', r.commission_pct, 'tod_pct', r.tod_pct);\nEND $function$\n"
OLD_RECORD = "CREATE OR REPLACE FUNCTION public.commission_record(p_app uuid, p_gi numeric, p_pvc numeric, p_installation numeric, p_tod_base numeric, p_remark text)\n RETURNS uuid\n LANGUAGE plpgsql\n SECURITY DEFINER\n SET search_path TO 'public', 'pg_temp'\nAS $function$\nDECLARE v_me uuid := app_current_user_id(); a subsidy_application%ROWTYPE; p jsonb; v_cost numeric;\n        v_base numeric; v_tod_base numeric; c dealer_commission%ROWTYPE; v_id uuid; r commission_rate%ROWTYPE;\nBEGIN\n    IF NOT app_has_permission('subsidy', 'edit') OR app_current_partner() IS NOT NULL THEN\n        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';\n    END IF;\n    p := commission_preview(p_app);                     -- visibility, closed, dealer\n    SELECT * INTO a FROM subsidy_application WHERE id = p_app FOR UPDATE;\n    IF p ->> 'rate_id' IS NULL THEN\n        RAISE EXCEPTION 'no commission rate in force' USING ERRCODE = 'COMNR';\n    END IF;\n    SELECT * INTO r FROM commission_rate WHERE id = (p ->> 'rate_id')::uuid;\n    v_cost := (p ->> 'cost_excl_gst')::numeric;\n    IF p_gi < 0 OR p_pvc < 0 OR p_installation < 0 OR coalesce(p_tod_base, 0) < 0 THEN\n        RAISE EXCEPTION 'amounts cannot be negative' USING ERRCODE = 'COMVL';\n    END IF;\n    v_base := v_cost - p_gi - p_pvc - p_installation;\n    IF v_base < 0 THEN\n        RAISE EXCEPTION 'fittings and installation exceed the cost' USING ERRCODE = 'COMVL';\n    END IF;\n    v_tod_base := coalesce(p_tod_base, v_base);\n    SELECT * INTO c FROM dealer_commission WHERE application_id = p_app AND status <> 'cancelled' FOR UPDATE;\n    IF c.id IS NOT NULL AND c.status IN ('approved', 'paid') THEN\n        RAISE EXCEPTION 'the commission is %', c.status USING ERRCODE = 'COMEX';\n    END IF;\n    IF c.id IS NULL THEN\n        INSERT INTO dealer_commission (application_id, partner_id, rate_id, cost_excl_gst, a_plus_b, gi_fitting,\n            pvc_hdpe_fitting, installation, commission_base, commission_pct, commission_amount, tod_base, tod_pct,\n            tod_amount, total, remark, first_recorded_by, recorded_by)\n        VALUES (p_app, a.partner_id, r.id, v_cost, (p ->> 'a_plus_b')::numeric, p_gi, p_pvc, p_installation, v_base,\n                r.commission_pct, round(v_base * r.commission_pct / 100, 2), v_tod_base, r.tod_pct,\n                round(v_tod_base * r.tod_pct / 100, 2),\n                round(v_base * r.commission_pct / 100, 2) + round(v_tod_base * r.tod_pct / 100, 2),\n                nullif(btrim(p_remark), ''), v_me, v_me)\n        RETURNING id INTO v_id;\n    ELSE\n        -- recorded again: new figures, the old decision cleared (review finding 9)\n        UPDATE dealer_commission SET status = 'calculated', rate_id = r.id, cost_excl_gst = v_cost,\n               a_plus_b = (p ->> 'a_plus_b')::numeric, gi_fitting = p_gi, pvc_hdpe_fitting = p_pvc,\n               installation = p_installation, commission_base = v_base, commission_pct = r.commission_pct,\n               commission_amount = round(v_base * r.commission_pct / 100, 2), tod_base = v_tod_base,\n               tod_pct = r.tod_pct, tod_amount = round(v_tod_base * r.tod_pct / 100, 2),\n               total = round(v_base * r.commission_pct / 100, 2) + round(v_tod_base * r.tod_pct / 100, 2),\n               remark = nullif(btrim(p_remark), ''), recorded_by = v_me, recorded_at = now(),\n               decided_by = NULL, decided_at = NULL, decision_remark = NULL, updated_at = now()\n         WHERE id = c.id;\n        v_id := c.id;\n    END IF;\n    PERFORM subsidy_event(p_app, 'subsidy.commission_recorded', jsonb_build_object('commission_id', v_id));\n    RETURN v_id;\nEND $function$\n"
DECIDE_PAIRS = [("    SELECT * INTO c FROM dealer_commission WHERE id = p_id FOR UPDATE;\n    IF c.id IS NULL OR NOT subsidy_application_visible(c.application_id) OR app_current_partner() IS NOT NULL THEN\n        RAISE EXCEPTION 'commission not found' USING ERRCODE = 'COMNF';\n    END IF;\n", "    SELECT * INTO c FROM dealer_commission WHERE id = p_id;\n    IF c.id IS NULL OR NOT subsidy_application_visible(c.application_id) OR app_current_partner() IS NOT NULL THEN\n        RAISE EXCEPTION 'commission not found' USING ERRCODE = 'COMNF';\n    END IF;\n    -- FS-110 R2: lead, then the commission; read again under the lock\n    SELECT l.commission_pct, a.status::text INTO v_lead_pct, v_app_status\n      FROM subsidy_application a JOIN lead l ON l.id = a.lead_id\n     WHERE a.id = c.application_id FOR UPDATE OF l;\n    SELECT * INTO c FROM dealer_commission WHERE id = p_id FOR UPDATE;\n    -- EC-19: approve and pay need the application still closed\n    IF p_action IN ('approve', 'pay') AND v_app_status <> 'full_fp_received' THEN\n        RAISE EXCEPTION 'the application was reopened' USING ERRCODE = 'COMNC';\n    END IF;\n"), ("        v_to := CASE p_action WHEN 'approve' THEN 'approved' ELSE 'returned' END;\n", "        -- EC-18: the lead's % moved after recording\n        IF p_action = 'approve' AND c.commission_pct_source = 'lead'\n           AND v_lead_pct IS DISTINCT FROM c.commission_pct THEN\n            RAISE EXCEPTION 'the lead''s commission percentage changed; record it again' USING ERRCODE = 'COMPX';\n        END IF;\n        v_to := CASE p_action WHEN 'approve' THEN 'approved' ELSE 'returned' END;\n"), ("            RAISE EXCEPTION 'a payment date, not in the future, and a reference are required' USING ERRCODE = 'COMVL';\n        END IF;\n", "            RAISE EXCEPTION 'a payment date, not in the future, and a reference are required' USING ERRCODE = 'COMVL';\n        END IF;\n        -- 60.18, D-9, EC-20: paid a month after it is earned, and not backdated before\n        IF c.payable_from IS NULL OR v_today < c.payable_from OR p_paid_on < c.payable_from THEN\n            RAISE EXCEPTION 'payable from %', coalesce(c.payable_from::text, 'a date not yet set') USING ERRCODE = 'COMNY';\n        END IF;\n"), ("        v_today date := (now() AT TIME ZONE 'Asia/Kolkata')::date;\n", "        v_today date := (now() AT TIME ZONE 'Asia/Kolkata')::date;\n        v_lead_pct numeric; v_app_status text;\n")]
REOPEN_PAIRS = [('    SELECT * INTO a FROM subsidy_application WHERE id = p_app FOR UPDATE;\n', '    -- FS-110 R2: lead, then application, then commission\n    PERFORM 1 FROM lead WHERE id = (SELECT lead_id FROM subsidy_application WHERE id = p_app) FOR UPDATE;\n    SELECT * INTO a FROM subsidy_application WHERE id = p_app FOR UPDATE;\n'), ("    UPDATE subsidy_application\n       SET status = 'open',", "    -- EC-19: a commission recorded on the closed figures no longer stands\n    WITH gone AS (\n        UPDATE dealer_commission SET status = 'cancelled', decided_by = app_current_user_id(),\n               decided_at = now(), decision_remark = 'application reopened', updated_at = now()\n         WHERE application_id = p_app AND status IN ('calculated', 'returned')\n     RETURNING id)\n    SELECT count(*) INTO v_gone FROM gone;\n    IF v_gone > 0 THEN\n        PERFORM subsidy_event(p_app, 'subsidy.commission_cancelled',\n                              jsonb_build_object('reason', 'application reopened'));\n    END IF;\n    UPDATE subsidy_application\n       SET status = 'open',"), ('DECLARE a subsidy_application%ROWTYPE;\n', 'DECLARE a subsidy_application%ROWTYPE; v_gone int;\n')]

FUNCTION_GRANTS = {RECORD_SIG: APP_ROLE, "partner_commission_list()": APP_ROLE}

TRIGGER = ("CREATE TRIGGER trg_lead_commission_pct BEFORE UPDATE OF commission_pct, assigned_partner_id "
           "ON lead FOR EACH ROW WHEN ((NEW.commission_pct IS NOT NULL OR OLD.commission_pct IS NOT NULL) "
           "AND (OLD.commission_pct IS DISTINCT FROM NEW.commission_pct "
           "OR OLD.assigned_partner_id IS DISTINCT FROM NEW.assigned_partner_id)) "
           "EXECUTE FUNCTION lead_commission_pct_guard()")


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    body = _live(sig)
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"108: {sig} anchor {old[:50]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    op.execute(body)


def _back(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(new, old) for old, new in reversed(pairs)]


def upgrade() -> None:
    for stmt in COLUMNS_UP:
        op.execute(stmt)
    op.execute(PREVIEW)
    op.execute(f"DROP FUNCTION {OLD_RECORD_SIG}")
    op.execute(RECORD)
    _swap(DECIDE_SIG, DECIDE_PAIRS)
    _swap(REOPEN_SIG, REOPEN_PAIRS)
    op.execute(LEAD_GUARD)
    op.execute("REVOKE ALL ON FUNCTION lead_commission_pct_guard() FROM PUBLIC")
    op.execute(TRIGGER)
    op.execute(PARTNER_LIST)
    for sig, role in FUNCTION_GRANTS.items():
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS partner_commission_list()")
    op.execute("DROP TRIGGER IF EXISTS trg_lead_commission_pct ON lead")
    op.execute("DROP FUNCTION IF EXISTS lead_commission_pct_guard()")
    _swap(REOPEN_SIG, _back(REOPEN_PAIRS))
    _swap(DECIDE_SIG, _back(DECIDE_PAIRS))
    op.execute(f"DROP FUNCTION IF EXISTS {RECORD_SIG}")
    op.execute(OLD_RECORD)
    op.execute(f"REVOKE ALL ON FUNCTION {OLD_RECORD_SIG} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {OLD_RECORD_SIG} TO {APP_ROLE}")
    op.execute(OLD_PREVIEW)
    # a row the table did not price cannot go back under the NOT NULL rate
    left = op.get_bind().execute(text(
        "SELECT count(*) FROM dealer_commission WHERE rate_id IS NULL")).scalar_one()
    if left:
        raise RuntimeError(f"108: {left} commissions have no table rate; cancel or delete them first")
    for stmt in COLUMNS_DOWN:
        op.execute(stmt)
