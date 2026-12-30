"""097: website sign-in for any mobile, and the farmer's complaint, request and
feedback (FS-096, BE-050, BE-051).

Accounts
* `customer.profile_completed_at`, default now(): only a website account starts
  without it (plan review B-2). `lead_link_customer` completes such an account from
  the lead an officer qualifies (edge case 12).
* `login_attempt.purpose`, the setting `website_otp_hourly_cap`.
* `auth_issue_website_otp()`: a function of its own, beside `auth_issue_otp_challenge`
  (whose body test_drift_008 pins to 055's text). A known dealer or farmer is passed
  to the existing function; a new number (B-1) takes the website branch.
* `website_consumer_create()`: the account for a new number, after its code matched.

Portal
* `portal_profile_complete`, `portal_lead_link` (B-6), `portal_lookups`.
* `complaint_submit_apply`: the numbering, SLA, event and notify tail of
  `complaint_submit`, moved out unchanged so `portal_complaint_raise` shares it (B-3).
  Internal: granted to nobody, or staff could skip the submit checks.
* `portal_complaints`, `portal_rating_docs` and `portal_me` patched by live text.
* `rating`: target `general`, `customer_id`, `territory_id`; `rating_sel` gains a
  `general` arm on the complaints view scope (B-4); `portal_feedback`.

Every new function is revoked from PUBLIC first: a new function is PUBLIC's otherwise.

Revision ID: 097_website_farmer_sign_in
Revises: 096_order_pdf_every_stage
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "097_website_farmer_sign_in"
down_revision: str | None = "096_order_pdf_every_stage"
branch_labels = None
depends_on = None

STAND_IN_NAME = "Website visitor"
INTAKE_USER_ID = "3f962ae5-f0d3-5583-91b5-5cea037139fc"  # 015

# B-1: a new number, the same test in both functions
NEW_NUMBER = """p_mobile ~ '^91[6-9][0-9]{9}$'
           AND NOT EXISTS (SELECT 1 FROM app_user u WHERE u.mobile = p_mobile AND u.deleted_at IS NULL)
           AND NOT EXISTS (SELECT 1 FROM customer c WHERE c.mobile = '+' || p_mobile)"""

SCHEMA = [
    "ALTER TABLE customer ADD COLUMN profile_completed_at timestamptz DEFAULT now()",
    # a schema backfill, not a change to anyone's record: no updated_at, no audit row
    "ALTER TABLE customer DISABLE TRIGGER trg_customer_updated_at",
    "ALTER TABLE customer DISABLE TRIGGER trg_customer_audit",
    "UPDATE customer SET profile_completed_at = created_at",
    "ALTER TABLE customer ENABLE TRIGGER trg_customer_updated_at",
    "ALTER TABLE customer ENABLE TRIGGER trg_customer_audit",
    "ALTER TABLE login_attempt ADD COLUMN purpose text CHECK (purpose IS NULL OR purpose = 'website')",
    "CREATE INDEX ix_login_attempt_website ON login_attempt (attempted_at) WHERE purpose = 'website'",
    """INSERT INTO app_setting (key, kind, value, allowed, min, max, description) VALUES
('website_otp_hourly_cap', 'int', '50', NULL, 0, 10000,
 'Most sign-in codes sent in one hour to numbers new to the CRM, from the website. 0 sends none.'),
('portal_complaints_per_day', 'int', '3', NULL, 0, 100,
 'Most complaints one farmer may raise from the website in a day.'),
('portal_feedback_per_day', 'int', '3', NULL, 0, 100,
 'Most feedback messages one farmer may send from the website in a day.'),
('portal_enquiries_per_day', 'int', '3', NULL, 1, 100,
 'Most leads one farmer may make from the website in a day, the profile''s included. Past it, the latest is answered.')
ON CONFLICT (key) DO NOTHING""",
    """INSERT INTO complaint_type (code, name, sort_order)
VALUES ('website', 'Raised on the website', 100) ON CONFLICT DO NOTHING""",
    # feedback (B-4): the farmer, and their territory copied so the policy reads no customer
    "ALTER TABLE rating ADD COLUMN customer_id uuid REFERENCES customer(id)",
    "ALTER TABLE rating ADD COLUMN territory_id uuid REFERENCES territory(id)",
    # the farmer as given, for the Ratings screen: staff may not read the customer row
    "ALTER TABLE rating ADD COLUMN contact_name text CHECK (contact_name IS NULL OR length(contact_name) <= 200)",
    "ALTER TABLE rating ADD COLUMN contact_mobile text",
    "CREATE INDEX ix_rating_customer ON rating (customer_id) WHERE customer_id IS NOT NULL",
    "CREATE INDEX ix_rating_territory ON rating (territory_id) WHERE territory_id IS NOT NULL",
    "ALTER TABLE rating DROP CONSTRAINT rating_target_check",
    "ALTER TABLE rating ADD CONSTRAINT rating_target_check CHECK (target = ANY (ARRAY['installation', 'service', 'product', 'general']))",
    "ALTER TABLE rating DROP CONSTRAINT ck_rating_target",
    """ALTER TABLE rating ADD CONSTRAINT ck_rating_target CHECK (CASE target
    WHEN 'installation' THEN sales_order_id IS NOT NULL AND complaint_id IS NULL AND product_id IS NULL
    WHEN 'product' THEN sales_order_id IS NOT NULL AND complaint_id IS NULL AND product_id IS NOT NULL
    WHEN 'general' THEN customer_id IS NOT NULL AND sales_order_id IS NULL AND complaint_id IS NULL
                        AND product_id IS NULL
    ELSE complaint_id IS NOT NULL AND sales_order_id IS NULL AND product_id IS NULL END)""",
]

RATING_SEL_OLD = """CASE WHEN target = 'service' THEN EXISTS (SELECT 1 FROM complaint c WHERE c.id = rating.complaint_id)
     ELSE EXISTS (SELECT 1 FROM sales_order o WHERE o.id = rating.sales_order_id) END"""

RATING_SEL_NEW = """CASE WHEN target = 'service' THEN EXISTS (SELECT 1 FROM complaint c WHERE c.id = rating.complaint_id)
     -- FS-096 B-4: head office, and managers for farmers in their area; dealers never
     WHEN target = 'general' THEN
          (SELECT app_scope('complaints')) = 'global'
          OR ((SELECT app_scope('complaints')) = 'org_subtree'
              AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc
                                     JOIN org_unit ou ON ou.territory_id = tc.ancestor_id
                                    WHERE ou.id IN (SELECT descendant_id FROM org_closure
                                                     WHERE ancestor_id = (SELECT app_current_org_unit()))))
          OR ((SELECT app_scope('complaints')) = 'territory'
              AND territory_id IN (SELECT tc.descendant_id FROM territory_closure tc
                                     JOIN user_territory ut ON ut.territory_id = tc.ancestor_id
                                    WHERE ut.user_id = (SELECT app_current_user_id())
                                      AND ut.deleted_at IS NULL))
     ELSE EXISTS (SELECT 1 FROM sales_order o WHERE o.id = rating.sales_order_id) END"""

ISSUE_WEBSITE = f"""CREATE FUNCTION auth_issue_website_otp(p_mobile text, p_ip inet, p_code text, p_daily_cap integer)
RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_issued int; v_cap int; v_on boolean;
BEGIN
    -- a known dealer or farmer: today's function, today's caps (FS-096 rule 6)
    IF EXISTS (SELECT 1 FROM app_user u WHERE u.mobile = p_mobile AND u.deleted_at IS NULL
                  AND u.user_type IN ('partner_user', 'consumer') AND u.is_active) THEN
        RETURN CASE WHEN auth_issue_otp_challenge(p_mobile, p_ip, p_code, p_daily_cap)
                    THEN 'account' END;
    END IF;
    -- the number's lock first, as auth_issue_otp_challenge (namespace 1)
    PERFORM pg_advisory_xact_lock(1, hashtext(p_mobile));
    -- B-1: only a new Indian number with no account and no customer
    IF NOT ({NEW_NUMBER}) THEN
        RETURN NULL;
    END IF;
    SELECT (value #>> '{{}}') = 'on' INTO v_on FROM app_setting WHERE key = 'consumer_portal';
    IF NOT coalesce(v_on, false) THEN
        RETURN NULL;
    END IF;
    SELECT count(*) INTO v_issued FROM login_attempt la
     WHERE la.identifier = p_mobile AND la.kind = 'otp_issue'
       AND la.attempted_at > now() - interval '24 hours';
    IF v_issued >= p_daily_cap THEN
        RETURN NULL;
    END IF;
    -- website_otp_hourly_cap: an unlocked count, then under namespace 11 (8 to 10 are
    -- taken), so a flood at the cap is refused without queueing on the lock
    v_cap := (app_setting_json('website_otp_hourly_cap') #>> '{{}}')::numeric::int;
    IF v_cap IS NULL OR v_cap <= 0 OR (SELECT count(*) FROM login_attempt
                                         WHERE purpose = 'website'
                                           AND attempted_at > now() - interval '1 hour') >= v_cap THEN
        RETURN 'capped';
    END IF;
    PERFORM pg_advisory_xact_lock(11, 0);
    IF (SELECT count(*) FROM login_attempt
         WHERE purpose = 'website' AND attempted_at > now() - interval '1 hour') >= v_cap THEN
        RETURN 'capped';
    END IF;
    INSERT INTO login_attempt (identifier, ip, succeeded, kind, purpose)
    VALUES (p_mobile, p_ip, true, 'otp_issue', 'website');
    -- FS-007 rule 1a and the clock_timestamp() stamp, as auth_issue_otp_challenge
    UPDATE notification_outbox
       SET state = 'dead', error = 'superseded', payload = '{{}}'::jsonb
     WHERE id IN (SELECT o.id FROM notification_outbox o
                   WHERE o.state = 'pending' AND o.template_key = 'auth.otp'
                     AND o.recipient = p_mobile
                     FOR UPDATE SKIP LOCKED);
    INSERT INTO notification_outbox (channel, template_key, recipient, payload,
                                     created_at, next_attempt_at)
    VALUES ('whatsapp', 'auth.otp', p_mobile,
            jsonb_build_object('code', p_code), clock_timestamp(), clock_timestamp());
    RETURN 'website';
END $fn$"""

CONSUMER_CREATE = f"""CREATE FUNCTION website_consumer_create(p_mobile text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_on boolean; v_id uuid;
BEGIN
    -- B-1 again, and the portal on (FOR SHARE: a switch committing now waits for this)
    SELECT (value #>> '{{}}') = 'on' INTO v_on FROM app_setting WHERE key = 'consumer_portal' FOR SHARE;
    IF NOT coalesce(v_on, false) OR NOT ({NEW_NUMBER}) THEN
        RETURN NULL;   -- never an exception: the failed sign-in's attempt rows must commit (R-4)
    END IF;
    INSERT INTO customer (name, mobile, profile_completed_at)
    VALUES ('{STAND_IN_NAME}', '+' || p_mobile, NULL)
    ON CONFLICT (mobile) DO NOTHING
    RETURNING id INTO v_id;
    IF v_id IS NULL THEN
        RETURN NULL;
    END IF;
    INSERT INTO activity_event (entity_type, entity_id, customer_id, kind, actor_id, payload)
    VALUES ('customer', v_id, v_id, 'customer.created', NULL,
            jsonb_build_object('name', '{STAND_IN_NAME}', 'source', 'website', 'actor_name', 'Website'));
    RETURN v_id;
END $fn$"""

PROFILE = """CREATE FUNCTION portal_profile_complete(p_name text, p_territory uuid, p_village text)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_customer uuid := portal_customer(); v_done timestamptz;
BEGIN
    IF v_customer IS NULL THEN
        RAISE EXCEPTION 'not a farmer of the portal' USING ERRCODE = '42501';
    END IF;
    -- edge case 13: two submits with different keys serialise here
    SELECT profile_completed_at INTO v_done FROM customer WHERE id = v_customer FOR UPDATE;
    IF v_done IS NOT NULL THEN
        RAISE EXCEPTION 'the profile is complete' USING ERRCODE = 'PRFDN';
    END IF;
    UPDATE customer SET name = btrim(p_name), territory_id = p_territory,
           village = nullif(btrim(coalesce(p_village, '')), ''), profile_completed_at = now(),
           updated_by = app_current_user_id()
     WHERE id = v_customer;
    UPDATE app_user SET full_name = btrim(p_name)
     WHERE customer_id = v_customer AND user_type = 'consumer' AND deleted_at IS NULL;
    INSERT INTO activity_event (entity_type, entity_id, customer_id, kind, actor_id, payload)
    VALUES ('customer', v_customer, v_customer, 'customer.profile_completed', app_current_user_id(),
            jsonb_build_object('name', btrim(p_name), 'actor_name', btrim(p_name)));
    RETURN v_customer;
END $fn$"""

LEAD_LINK = f"""CREATE FUNCTION portal_lead_link(p_lead uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_customer uuid := portal_customer(); v_mobile text;
BEGIN
    IF v_customer IS NULL THEN
        RAISE EXCEPTION 'not a farmer of the portal' USING ERRCODE = '42501';
    END IF;
    SELECT mobile INTO v_mobile FROM customer WHERE id = v_customer;
    -- R-A: created_at = now() is the transaction's start and holds across the
    -- idempotency savepoint; xmin does not. Only a lead the intake principal made in
    -- this transaction, on this farmer's own mobile, and not yet linked.
    UPDATE lead SET customer_id = v_customer
     WHERE id = p_lead AND customer_id IS NULL AND created_at = now() AND mobile = v_mobile
       AND created_by = '{INTAKE_USER_ID}'::uuid;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    INSERT INTO activity_event (entity_type, entity_id, customer_id, lead_id, kind, actor_id, payload)
    VALUES ('lead', p_lead, v_customer, p_lead, 'lead.customer_linked', app_current_user_id(),
            jsonb_build_object('via', 'website',
                               'actor_name', (SELECT name FROM customer WHERE id = v_customer)));
    RETURN true;
END $fn$"""

LOOKUPS = """CREATE FUNCTION portal_lookups() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT lead_public_form() || jsonb_build_object(
        'crops', COALESCE((SELECT jsonb_agg(jsonb_build_object('code', c.code::text, 'name', c.name)
                                            ORDER BY c.sort_order, c.name)
                             FROM crop c WHERE c.is_active AND c.deleted_at IS NULL), '[]'::jsonb))
     WHERE portal_customer() IS NOT NULL
$fn$"""

# complaint_submit's tail, unchanged, so the website complaint shares it (B-3)
SUBMIT_TAIL_OLD = """    -- one statement: the number and the count are held together by a CHECK
    IF c.submit_count = 0 THEN"""
SUBMIT_TAIL_NEW = """    PERFORM complaint_submit_apply(p_id);
END $function$
-- FS-096: the rest moved to complaint_submit_apply()
"""

APPLY = """CREATE FUNCTION complaint_submit_apply(p_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE
    c complaint%ROWTYPE; v_day date; v_y int; v_fy text; v_no text; v_first timestamptz;
    p complaint_sla_policy%ROWTYPE;
BEGIN
    SELECT * INTO c FROM complaint WHERE id = p_id AND deleted_at IS NULL FOR UPDATE;
    -- one statement: the number and the count are held together by a CHECK
    IF c.submit_count = 0 THEN
        v_first := now();
        v_day := (v_first AT TIME ZONE 'Asia/Kolkata')::date;
        v_y := CASE WHEN extract(month FROM v_day) >= 4 THEN extract(year FROM v_day)::int
                    ELSE extract(year FROM v_day)::int - 1 END;
        v_fy := v_y || '-' || lpad(((v_y + 1) % 100)::text, 2, '0');
        v_no := complaint_allocate_no(c.state_code, v_fy);
        p := complaint_sla_policy_at(c.complaint_type_id, c.severity, v_day);
        UPDATE complaint SET complaint_no = v_no, first_submitted_at = v_first,
               response_due_at = complaint_due(v_first, p.response_hours, p.business_hours_only),
               resolution_due_at = complaint_due(v_first, p.resolution_hours, p.business_hours_only),
               status = 'submitted', submitted_at = now(), submit_count = 1,
               updated_by = app_current_user_id()
         WHERE id = p_id;
    ELSE
        p := complaint_sla_policy_at(c.complaint_type_id, c.severity,
                                     (c.first_submitted_at AT TIME ZONE 'Asia/Kolkata')::date);
        UPDATE complaint SET status = 'submitted', submitted_at = now(), submit_count = submit_count + 1,
               response_due_at = complaint_due(coalesce(c.clock_from, c.first_submitted_at), p.response_hours, p.business_hours_only),
               resolution_due_at = complaint_due(coalesce(c.clock_from, c.first_submitted_at), p.resolution_hours, p.business_hours_only),
               updated_by = app_current_user_id()
         WHERE id = p_id;
    END IF;
    SELECT * INTO c FROM complaint WHERE id = p_id;
    PERFORM complaint_event(p_id, 'complaint.submitted',
                            jsonb_build_object('complaint_no', c.complaint_no, 'submit_no', c.submit_count));
    IF c.submit_count = 1 THEN
        PERFORM complaint_notify(p_id, 'complaint.registered', 'registered');
    END IF;
END $fn$"""

RAISE = """CREATE FUNCTION portal_complaint_raise(p_order_no text, p_description text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE
    v_customer uuid := portal_customer(); v_me uuid := app_current_user_id();
    cu customer%ROWTYPE; o sales_order%ROWTYPE; v_territory uuid; v_state text; v_office uuid;
    v_owner uuid; v_type uuid; v_dc text; v_supply date; v_id uuid; v_cap int; c complaint%ROWTYPE;
BEGIN
    IF v_customer IS NULL THEN
        RAISE EXCEPTION 'not a farmer of the portal' USING ERRCODE = '42501';
    END IF;
    SELECT * INTO cu FROM customer WHERE id = v_customer;
    IF cu.profile_completed_at IS NULL THEN
        RAISE EXCEPTION 'the profile is not complete' USING ERRCODE = 'PRFRQ';
    END IF;
    v_cap := (app_setting_json('portal_complaints_per_day') #>> '{}')::numeric::int;
    IF (SELECT count(*) FROM complaint WHERE raised_by = v_me
          AND created_at >= ((now() AT TIME ZONE 'Asia/Kolkata')::date)::timestamp AT TIME ZONE 'Asia/Kolkata')
       >= coalesce(v_cap, 0) THEN
        RAISE EXCEPTION 'too many complaints today' USING ERRCODE = 'PRTMN';
    END IF;
    IF p_order_no IS NOT NULL THEN
        -- the farmer's own order, as portal_orders() lists it, and never a dealer's (052 edge 12)
        SELECT * INTO o FROM sales_order
         WHERE order_no::text = p_order_no AND deleted_at IS NULL
           AND lead_id IN (SELECT portal_leads(v_customer, true));
        IF NOT FOUND OR o.partner_id IS NOT NULL THEN
            RAISE EXCEPTION 'not the farmer''s order' USING ERRCODE = 'PRONY';
        END IF;
        v_territory := o.territory_id;
        -- the latest live dispatch with a challan, as complaints._from_dispatch
        SELECT d.dc_no, COALESCE(d.dc_date, (d.dispatched_at AT TIME ZONE 'Asia/Kolkata')::date)
          INTO v_dc, v_supply
          FROM dispatch d WHERE d.sales_order_id = o.id AND d.dc_no IS NOT NULL AND d.voided_at IS NULL
         ORDER BY d.dispatched_at DESC NULLS LAST LIMIT 1;
    ELSE
        v_territory := coalesce(cu.territory_id,
                                (SELECT l.territory_id FROM lead l WHERE l.customer_id = v_customer
                                    AND l.deleted_at IS NULL ORDER BY l.created_at DESC LIMIT 1));
    END IF;
    IF v_territory IS NULL THEN
        RAISE EXCEPTION 'no territory' USING ERRCODE = 'PRNTR';
    END IF;
    SELECT t.code INTO v_state FROM territory_closure tc JOIN territory t ON t.id = tc.ancestor_id
     WHERE tc.descendant_id = v_territory AND t.level = 'state' AND t.code IS NOT NULL
     ORDER BY tc.depth LIMIT 1;
    IF v_state IS NULL THEN
        RAISE EXCEPTION 'no territory' USING ERRCODE = 'PRNTR';
    END IF;
    -- the covering office, nearest first, as complaints._route. No owner: the farmer
    -- may not run lead_auto_owner (it needs leads.create); the checker names one at
    -- check (complaint_check's p_owner)
    v_owner := NULL;
    SELECT ou.id INTO v_office FROM org_unit ou
      JOIN territory_closure tc ON tc.ancestor_id = ou.territory_id AND tc.descendant_id = v_territory
     WHERE ou.territory_id IS NOT NULL
     ORDER BY tc.depth ASC, ou.id ASC LIMIT 1;
    IF v_office IS NULL THEN
        RAISE EXCEPTION 'nobody may check this complaint' USING ERRCODE = 'CMPNC';
    END IF;
    SELECT id INTO v_type FROM complaint_type WHERE code = 'website' AND deleted_at IS NULL;
    INSERT INTO complaint (complaint_type_id, description, contact_name, contact_mobile, territory_id,
                           state_code, lead_id, sales_order_id, owner_user_id, owner_org_unit_id,
                           raised_by, dc_no, supply_date, created_by, updated_by)
    VALUES (v_type, btrim(p_description), left(btrim(cu.name), 120), cu.mobile, v_territory, v_state,
            o.lead_id, o.id, v_owner, v_office, v_me, v_dc, v_supply, v_me, v_me)
    RETURNING id INTO v_id;
    INSERT INTO activity_event (entity_type, entity_id, customer_id, lead_id, kind, actor_id, payload)
    VALUES ('complaint', v_id, v_customer, o.lead_id, 'complaint.created', v_me,
            jsonb_build_object('actor_name', left(btrim(cu.name), 120), 'via', 'website'));
    IF NOT complaint_has_checker(v_id) THEN
        RAISE EXCEPTION 'nobody may check this complaint' USING ERRCODE = 'CMPNC';
    END IF;
    -- FS-096 rule 10: submitted without lines, DC or supply date; the team returns it
    PERFORM complaint_submit_apply(v_id);
    SELECT * INTO c FROM complaint WHERE id = v_id;
    RETURN jsonb_build_object('complaint_no', c.complaint_no::text, 'status', 'in_progress',
                              'raised_at', c.first_submitted_at);
END $fn$"""

FEEDBACK = """CREATE FUNCTION portal_feedback(p_score integer, p_message text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_customer uuid := portal_customer(); v_me uuid := app_current_user_id();
        cu customer%ROWTYPE; v_cap int; v_id uuid; v_at timestamptz;
BEGIN
    IF v_customer IS NULL THEN
        RAISE EXCEPTION 'not a farmer of the portal' USING ERRCODE = '42501';
    END IF;
    SELECT * INTO cu FROM customer WHERE id = v_customer;
    IF cu.profile_completed_at IS NULL THEN
        RAISE EXCEPTION 'the profile is not complete' USING ERRCODE = 'PRFRQ';
    END IF;
    v_cap := (app_setting_json('portal_feedback_per_day') #>> '{}')::numeric::int;
    IF (SELECT count(*) FROM rating WHERE target = 'general' AND customer_id = v_customer
          AND created_at >= ((now() AT TIME ZONE 'Asia/Kolkata')::date)::timestamp AT TIME ZONE 'Asia/Kolkata')
       >= coalesce(v_cap, 0) THEN
        RAISE EXCEPTION 'too much feedback today' USING ERRCODE = 'PRTMN';
    END IF;
    INSERT INTO rating (target, customer_id, territory_id, contact_name, contact_mobile, rated_by, score,
                        comment, entered_by, entered_via)
    VALUES ('general', v_customer, cu.territory_id, cu.name, cu.mobile, 'customer', p_score,
            btrim(p_message), v_me, 'portal')
    RETURNING id, created_at INTO v_id, v_at;
    INSERT INTO activity_event (entity_type, entity_id, customer_id, kind, actor_id, payload)
    VALUES ('customer', v_customer, v_customer, 'rating.given', v_me,
            jsonb_build_object('target', 'general', 'score', p_score, 'actor_name', cu.name));
    RETURN jsonb_build_object('id', v_id, 'created_at', v_at);
END $fn$"""

# ── patches by live text, each anchor exactly once ───────────────────────────

LINK_OLD = "    NEW.customer_id := v_id;\n    RETURN NEW;"
LINK_NEW = """    -- FS-096 edge case 12: a website account that never gave its name takes the lead's
    UPDATE customer SET name = left(NEW.farmer_name, 200),
           territory_id = coalesce(territory_id, NEW.territory_id),
           village = coalesce(village, left(NEW.village, 200)), profile_completed_at = now()
     WHERE id = v_id AND profile_completed_at IS NULL;
    IF FOUND THEN
        UPDATE app_user SET full_name = left(NEW.farmer_name, 200)
         WHERE customer_id = v_id AND user_type = 'consumer' AND deleted_at IS NULL;
        INSERT INTO activity_event (entity_type, entity_id, customer_id, kind, actor_id, payload)
        VALUES ('customer', v_id, v_id, 'customer.profile_completed', v_me,
                jsonb_build_object('name', NEW.farmer_name, 'from_lead', NEW.inquiry_no::text,
                                   'actor_name', coalesce((SELECT full_name FROM app_user WHERE id = v_me), 'System')));
    END IF;
    NEW.customer_id := v_id;
    RETURN NEW;"""

CHECK_GUARD_OLD = """    IF p_decision = 'return' AND (p_severity IS NOT NULL OR p_owner IS NOT NULL) THEN"""
CHECK_GUARD_NEW = """    -- FS-096 code review F-2: an owner on a return only for a complaint that has none
    -- (a website complaint), so someone below the checker can fill it in
    IF p_decision = 'return' AND (p_severity IS NOT NULL OR (p_owner IS NOT NULL AND c.owner_user_id IS NOT NULL)) THEN"""
CHECK_GATE_OLD = "    v_sev := COALESCE(p_severity, c.severity);\n"
CHECK_GATE_NEW = """    -- FS-096 code review F-2: a website complaint arrives without lines, DC or supply
    -- date; approve waits until they are filled in, so the checker returns it
    IF p_decision = 'approve' AND (c.dc_no IS NULL OR c.supply_date IS NULL
       OR NOT EXISTS (SELECT 1 FROM complaint_line WHERE complaint_id = p_id)) THEN
        RAISE EXCEPTION '%', concat_ws(',', CASE WHEN c.dc_no IS NULL THEN 'dc_no' END,
                                            CASE WHEN c.supply_date IS NULL THEN 'supply_date' END,
                                            CASE WHEN NOT EXISTS (SELECT 1 FROM complaint_line
                                                                   WHERE complaint_id = p_id) THEN 'lines' END)
            USING ERRCODE = 'CMPMS';
    END IF;
    v_sev := COALESCE(p_severity, c.severity);
"""
CHECK_SIG = "complaint_check(uuid, text, text, complaint_severity, uuid, text)"

ME_OLD = "SELECT jsonb_build_object('name', c.name, 'mobile', c.mobile,"
ME_NEW = ("SELECT jsonb_build_object('name', CASE WHEN c.profile_completed_at IS NULL THEN '' ELSE c.name END, "
          "'profile_complete', c.profile_completed_at IS NOT NULL, 'territory_id', c.territory_id, "
          "'mobile', c.mobile,")

COMPLAINTS_OLD = """         WHERE c.deleted_at IS NULL AND c.complaint_no IS NOT NULL AND c.status <> 'draft'
           AND (c.lead_id IN (SELECT portal_leads(portal_customer(), true))
"""
COMPLAINTS_NEW = """         WHERE c.deleted_at IS NULL AND c.complaint_no IS NOT NULL
           -- FS-096: a returned complaint stays listed, as in progress; one the farmer
           -- raised shows without an order
           AND (c.lead_id IN (SELECT portal_leads(portal_customer(), true))
                OR (c.raised_by = (SELECT app_current_user_id()) AND portal_customer() IS NOT NULL)
"""

DOCS_OLD = """       AND (c.lead_id IN (SELECT portal_leads(portal_customer(), true))
            OR c.sales_order_id"""
DOCS_NEW = """       AND (c.lead_id IN (SELECT portal_leads(portal_customer(), true))
            OR (c.raised_by = (SELECT app_current_user_id()) AND portal_customer() IS NOT NULL)
            OR c.sales_order_id"""

# tests/db/migration_grants.py reads this: the drift test regenerates rating_sel
# from the last migration that declares it
HAND_POLICIES: list[tuple[str, str]] = [
    ("rating", f"CREATE POLICY rating_sel ON rating FOR SELECT USING (\n  {RATING_SEL_NEW}\n)"),
]

# function -> the role that may execute it (not table grants: migration_grants
# reads GRANTS as tables)
FUNCTION_GRANTS = {
    "auth_issue_website_otp(text, inet, text, integer)": "app_anon",
    "website_consumer_create(text)": "app_anon",
    "portal_profile_complete(text, uuid, text)": "app_role",
    "portal_lead_link(uuid)": "app_role",
    "portal_lookups()": "app_role",
    "portal_complaint_raise(text, text)": "app_role",
    "portal_feedback(integer, text)": "app_role",
    "complaint_submit_apply(uuid)": None,
}


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    body = str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one())
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"097: {sig} anchor {old[:40]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    op.execute(body)


def _submit_body() -> str:
    """complaint_submit up to its checks, then the call; the tail is the old text."""
    body = str(op.get_bind().execute(
        text("SELECT pg_get_functiondef('complaint_submit(uuid)'::regprocedure)")).scalar_one())
    if body.count(SUBMIT_TAIL_OLD) != 1:
        raise RuntimeError("097: complaint_submit tail anchor not found once")
    live_tail = body[body.index(SUBMIT_TAIL_OLD):body.rindex("END $function$")]
    moved = APPLY[APPLY.index("    -- one statement:"):APPLY.rindex("END $fn$")]
    if " ".join(live_tail.split()) != " ".join(moved.split()):
        raise RuntimeError("097: complaint_submit's live tail differs from complaint_submit_apply")
    return body[:body.index(SUBMIT_TAIL_OLD)] + SUBMIT_TAIL_NEW


def upgrade() -> None:
    for stmt in SCHEMA:
        op.execute(stmt)
    op.execute(f"ALTER POLICY rating_sel ON rating USING ({RATING_SEL_NEW})")
    for stmt in (ISSUE_WEBSITE, CONSUMER_CREATE, PROFILE, LEAD_LINK, LOOKUPS, APPLY, RAISE, FEEDBACK):
        op.execute(stmt)
    for sig, role in FUNCTION_GRANTS.items():
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        if role:
            op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")
    op.execute(_submit_body())
    _swap("lead_link_customer()", [(LINK_OLD, LINK_NEW)])
    _swap("portal_me()", [(ME_OLD, ME_NEW)])
    _swap("portal_complaints()", [(COMPLAINTS_OLD, COMPLAINTS_NEW)])
    _swap("portal_rating_docs()", [(DOCS_OLD, DOCS_NEW)])
    _swap(CHECK_SIG, [(CHECK_GUARD_OLD, CHECK_GUARD_NEW), (CHECK_GATE_OLD, CHECK_GATE_NEW)])


def downgrade() -> None:
    """Website customers stay; their accounts keep the stand-in name. General ratings
    are deleted with the target."""
    _swap(CHECK_SIG, [(CHECK_GATE_NEW, CHECK_GATE_OLD), (CHECK_GUARD_NEW, CHECK_GUARD_OLD)])
    _swap("portal_rating_docs()", [(DOCS_NEW, DOCS_OLD)])
    _swap("portal_complaints()", [(COMPLAINTS_NEW, COMPLAINTS_OLD)])
    _swap("portal_me()", [(ME_NEW, ME_OLD)])
    _swap("lead_link_customer()", [(LINK_NEW, LINK_OLD)])
    body = str(op.get_bind().execute(
        text("SELECT pg_get_functiondef('complaint_submit(uuid)'::regprocedure)")).scalar_one())
    call = "    PERFORM complaint_submit_apply(p_id);\nEND $function$"
    if body.count(call) != 1:
        raise RuntimeError("097: complaint_submit call anchor not found once")
    tail = APPLY[APPLY.index("    -- one statement:"):APPLY.rindex("END $fn$")]
    op.execute(body.replace(call, tail + "END $function$"))
    for sig in FUNCTION_GRANTS:
        op.execute(f"DROP FUNCTION {sig}")
    op.execute(f"ALTER POLICY rating_sel ON rating USING ({RATING_SEL_OLD})")
    op.execute("DELETE FROM rating WHERE target = 'general'")
    op.execute("ALTER TABLE rating DROP CONSTRAINT ck_rating_target")
    op.execute("""ALTER TABLE rating ADD CONSTRAINT ck_rating_target CHECK (CASE target
    WHEN 'installation' THEN sales_order_id IS NOT NULL AND complaint_id IS NULL AND product_id IS NULL
    WHEN 'product' THEN sales_order_id IS NOT NULL AND complaint_id IS NULL AND product_id IS NOT NULL
    ELSE complaint_id IS NOT NULL AND sales_order_id IS NULL AND product_id IS NULL END)""")
    op.execute("ALTER TABLE rating DROP CONSTRAINT rating_target_check")
    op.execute("ALTER TABLE rating ADD CONSTRAINT rating_target_check CHECK (target = ANY (ARRAY['installation', 'service', 'product']))")
    op.execute("ALTER TABLE rating DROP COLUMN contact_mobile")
    op.execute("ALTER TABLE rating DROP COLUMN contact_name")
    op.execute("ALTER TABLE rating DROP COLUMN territory_id")
    op.execute("ALTER TABLE rating DROP COLUMN customer_id")
    op.execute("DELETE FROM app_setting WHERE key IN ('website_otp_hourly_cap', 'portal_complaints_per_day', "
               "'portal_feedback_per_day', 'portal_enquiries_per_day')")
    op.execute("ALTER TABLE login_attempt DROP COLUMN purpose")
    op.execute("ALTER TABLE customer DROP COLUMN profile_completed_at")
