# ruff: noqa: E501  (embedded SQL)

"""103: a partner's lead is won only when the partner confirms (FS-105, client item 14).

* `lead` gains a win request (`win_requested_at`, `_by`, `_via`), held only on a
  qualified, quoted or negotiation lead.
* A staff win on a partner's lead, by a stage change, an accepted quotation or a new
  subsidy application, opens a request in place of the win; the partner confirms or
  declines (`lead_win_confirm`), staff withdraw (`lead_win_withdraw`).
* `trg_lead_aa_win_guard` refuses won on a partner's lead outside the partner's chain,
  and clears a request when the partner changes or the partner wins directly.
* A request holds the lead: the dormant sweep skips it and a merge refuses it.
* The bell: `lead_win_requested` to the partner's users, `lead_win_declined` to the
  requester and the owner; settled on every close.

Function texts are patched by anchors in their live text (checked against dev).

Revision ID: 103_partner_confirmed_win
Revises: 102_deposit_per_state
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "103_partner_confirmed_win"
down_revision: str | None = "102_deposit_per_state"
branch_labels = None
depends_on = None

_CHAIN = ("EXISTS (SELECT 1 FROM partner_closure pc WHERE pc.descendant_id = {p} "
          "AND pc.ancestor_id = (SELECT app_current_partner()))")

COLUMNS = [
    "ALTER TABLE lead ADD COLUMN win_requested_at timestamptz, "
    "ADD COLUMN win_requested_by uuid REFERENCES app_user (id), "
    "ADD COLUMN win_requested_via text",
    "ALTER TABLE lead ADD CONSTRAINT ck_lead_win_request_via CHECK "
    "(win_requested_via IN ('stage_change', 'quotation', 'subsidy_application'))",
    "ALTER TABLE lead ADD CONSTRAINT ck_lead_win_request_all CHECK "
    "((win_requested_at IS NULL) = (win_requested_by IS NULL) "
    "AND (win_requested_at IS NULL) = (win_requested_via IS NULL))",
    "ALTER TABLE lead ADD CONSTRAINT ck_lead_win_request_stage CHECK "
    "(win_requested_at IS NULL OR stage IN ('qualified', 'quoted', 'negotiation'))",
    "CREATE INDEX ix_lead_win_pending ON lead (win_requested_at) WHERE win_requested_at IS NOT NULL",
]

NEEDS = f"""CREATE FUNCTION lead_win_needs_partner(p_lead uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    -- a partner on the lead, not a dealership inquiry (GAP-651), and the caller outside its chain
    SELECT l.assigned_partner_id IS NOT NULL AND l.inquiry_type::text IS DISTINCT FROM 'dealership'
           AND NOT {_CHAIN.format(p='l.assigned_partner_id')}
      FROM lead l WHERE l.id = p_lead
$$"""

CLEARED = """CREATE FUNCTION lead_win_cleared(p_lead uuid, p_reason text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    -- the event and the bell only: the caller has already cleared the row (a BEFORE
    -- trigger cannot update the row it guards, plan review B-1)
    INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload)
    VALUES ('lead', p_lead, p_lead, 'lead.win_withdrawn', app_current_user_id(),
            jsonb_build_object('reason', p_reason, 'actor_name',
                               (SELECT full_name FROM app_user WHERE id = app_current_user_id())));
    PERFORM notify_settle('lead', p_lead);
END $$"""

REQUEST = """CREATE FUNCTION lead_win_request(p_lead uuid, p_via text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE l lead%ROWTYPE; v_allowed boolean;
BEGIN
    IF p_via IS NULL OR p_via NOT IN ('stage_change', 'quotation', 'subsidy_application') THEN
        RAISE EXCEPTION 'unknown win path %', p_via USING ERRCODE = '22023';
    END IF;
    -- staff ask; a partner in the chain wins directly (FS-105 rule 1)
    IF app_current_partner() IS NOT NULL
       OR (SELECT user_type::text FROM app_user WHERE id = app_current_user_id()) IS DISTINCT FROM 'staff' THEN
        RAISE EXCEPTION 'only staff ask a partner to confirm' USING ERRCODE = '42501';
    END IF;
    -- each path's own permission (plan review B-2): a lead viewer may not open requests.
    -- Into a variable: an IF condition ends at its first THEN, a CASE's included
    v_allowed := CASE p_via WHEN 'stage_change' THEN app_has_permission('leads', 'edit')
                            WHEN 'quotation' THEN app_has_permission('quotations', 'edit')
                            ELSE app_has_permission('subsidy', 'create') END;
    IF NOT v_allowed THEN
        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';
    END IF;
    IF NOT lead_visible(p_lead) THEN
        RAISE EXCEPTION 'lead not found' USING ERRCODE = 'LEADN';
    END IF;
    SELECT * INTO l FROM lead WHERE id = p_lead AND deleted_at IS NULL FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'lead not found' USING ERRCODE = 'LEADN';
    END IF;
    IF NOT COALESCE(lead_win_needs_partner(p_lead), false) THEN
        RAISE EXCEPTION 'this lead has no partner to ask' USING ERRCODE = 'LWNNP';
    END IF;
    IF l.win_requested_at IS NOT NULL THEN
        RETURN;   -- one request at a time; it keeps its first basis
    END IF;
    -- the basis, checked here so a direct call never opens a request with nothing behind it
    IF p_via IN ('stage_change', 'quotation') THEN
        IF l.stage::text NOT IN ('quoted', 'negotiation') OR NOT quotation_accepted_for_lead(p_lead) THEN
            RAISE EXCEPTION 'the lead has no accepted quotation' USING ERRCODE = 'LWBAS';
        END IF;
    ELSIF l.stage::text NOT IN ('qualified', 'quoted', 'negotiation')
          OR NOT EXISTS (SELECT 1 FROM subsidy_application
                          WHERE lead_id = p_lead AND status <> 'cancelled') THEN
        RAISE EXCEPTION 'the lead has no subsidy application' USING ERRCODE = 'LWBAS';
    END IF;
    UPDATE lead SET win_requested_at = date_trunc('milliseconds', now()),
                    win_requested_by = app_current_user_id(), win_requested_via = p_via,
                    last_activity_at = now()
     WHERE id = p_lead;
    INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload)
    VALUES ('lead', p_lead, p_lead, 'lead.win_requested', app_current_user_id(),
            jsonb_build_object('via', p_via, 'actor_name',
                               (SELECT full_name FROM app_user WHERE id = app_current_user_id())));
END $$"""

WITHDRAW = """CREATE FUNCTION lead_win_withdraw(p_lead uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF app_current_partner() IS NOT NULL OR NOT app_has_permission('leads', 'edit') THEN
        RAISE EXCEPTION 'staff withdraw a request; a partner declines it' USING ERRCODE = '42501';
    END IF;
    IF NOT lead_visible(p_lead) THEN
        RAISE EXCEPTION 'lead not found' USING ERRCODE = 'LEADN';
    END IF;
    UPDATE lead SET win_requested_at = NULL, win_requested_by = NULL, win_requested_via = NULL,
                    last_activity_at = now()
     WHERE id = p_lead AND deleted_at IS NULL AND win_requested_at IS NOT NULL;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no open request' USING ERRCODE = 'LWNRQ';
    END IF;
    PERFORM lead_win_cleared(p_lead, 'withdrawn');
END $$"""

CONFIRM = f"""CREATE FUNCTION lead_win_confirm(p_lead uuid, p_requested_at timestamptz,
                                 p_decision text, p_remark text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE l lead%ROWTYPE; v_actor text;
BEGIN
    IF app_current_partner() IS NULL THEN
        RAISE EXCEPTION 'the partner confirms' USING ERRCODE = 'LWPRT';
    END IF;
    IF NOT app_has_permission('leads', 'edit') THEN
        RAISE EXCEPTION 'not permitted to edit leads' USING ERRCODE = '42501';
    END IF;
    IF p_decision IS NULL OR p_decision NOT IN ('confirm', 'decline') THEN
        RAISE EXCEPTION 'unknown decision %', p_decision USING ERRCODE = '22023';
    END IF;
    IF NOT lead_visible(p_lead) THEN
        RAISE EXCEPTION 'lead not found' USING ERRCODE = 'LEADN';
    END IF;
    SELECT * INTO l FROM lead WHERE id = p_lead AND deleted_at IS NULL FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'lead not found' USING ERRCODE = 'LEADN';
    END IF;
    IF NOT {_CHAIN.format(p='l.assigned_partner_id')} THEN
        RAISE EXCEPTION 'the lead''s partner confirms' USING ERRCODE = 'LWPRT';
    END IF;
    IF l.win_requested_at IS NULL THEN
        RAISE EXCEPTION 'no open request' USING ERRCODE = 'LWNRQ';
    END IF;
    -- the request the partner read, to the millisecond (EC-11, R-3)
    IF p_requested_at IS NULL OR date_trunc('milliseconds', p_requested_at) <> l.win_requested_at THEN
        RAISE EXCEPTION 'the request changed' USING ERRCODE = 'LWCHG';
    END IF;
    SELECT full_name INTO v_actor FROM app_user WHERE id = app_current_user_id();
    IF p_decision = 'decline' THEN
        IF NULLIF(btrim(COALESCE(p_remark, '')), '') IS NULL THEN
            RAISE EXCEPTION 'a reason is required' USING ERRCODE = 'LWRMK';
        END IF;
        -- the event first: its bell reads the requester from the row (R-2)
        INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload)
        VALUES ('lead', p_lead, p_lead, 'lead.win_declined', app_current_user_id(),
                jsonb_build_object('remark', left(btrim(p_remark), 500), 'actor_name', v_actor));
        UPDATE lead SET win_requested_at = NULL, win_requested_by = NULL, win_requested_via = NULL,
                        last_activity_at = now()
         WHERE id = p_lead AND win_requested_at IS NOT NULL;   -- a backstop to the row lock
        PERFORM notify_settle('lead', p_lead);
        RETURN 'declined';
    END IF;
    -- won from the request, whatever the stage machine says (EC-5): its path passed its own checks
    UPDATE lead SET stage = 'won', win_requested_at = NULL, win_requested_by = NULL,
                    win_requested_via = NULL, last_activity_at = now()
     WHERE id = p_lead;
    INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload)
    VALUES ('lead', p_lead, p_lead, 'lead.stage_changed', app_current_user_id(),
            jsonb_build_object('from', l.stage::text, 'to', 'won', 'via', 'win_confirmation',
                               'requested_at', l.win_requested_at, 'actor_name', v_actor));
    PERFORM notify_settle('lead', p_lead);
    RETURN 'won';
END $$"""

GUARD = f"""CREATE FUNCTION lead_win_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_chain boolean;
BEGIN
    -- a definer: the service's own UPDATE runs as app_role, which may not call lead_win_cleared
    v_chain := NEW.assigned_partner_id IS NOT NULL AND {_CHAIN.format(p='NEW.assigned_partner_id')};
    IF NEW.stage = 'won' AND OLD.stage IS DISTINCT FROM 'won'
       AND NEW.assigned_partner_id IS NOT NULL AND NEW.inquiry_type::text IS DISTINCT FROM 'dealership'
       AND NOT v_chain THEN
        RAISE EXCEPTION 'a partner''s lead is won only by the partner' USING ERRCODE = 'LWPND';
    END IF;
    IF NEW.win_requested_at IS NOT NULL THEN
        IF NEW.assigned_partner_id IS DISTINCT FROM OLD.assigned_partner_id THEN
            NEW.win_requested_at := NULL; NEW.win_requested_by := NULL; NEW.win_requested_via := NULL;
            PERFORM lead_win_cleared(NEW.id, 'partner_changed');
        ELSIF NEW.stage = 'won' AND OLD.stage IS DISTINCT FROM 'won' THEN
            NEW.win_requested_at := NULL; NEW.win_requested_by := NULL; NEW.win_requested_via := NULL;
            PERFORM lead_win_cleared(NEW.id, 'won_by_partner');
        ELSIF NEW.inquiry_type::text = 'dealership' AND OLD.inquiry_type::text IS DISTINCT FROM 'dealership' THEN
            RAISE EXCEPTION 'a lead waiting for its partner cannot become a dealership inquiry'
                USING ERRCODE = 'LWOPN';
        END IF;
    END IF;
    RETURN NEW;
END $$"""

TRIGGER = ("CREATE TRIGGER trg_lead_aa_win_guard BEFORE UPDATE OF stage, assigned_partner_id, inquiry_type "
           "ON lead FOR EACH ROW WHEN (OLD.stage IS DISTINCT FROM NEW.stage "
           "OR OLD.assigned_partner_id IS DISTINCT FROM NEW.assigned_partner_id "
           "OR OLD.inquiry_type IS DISTINCT FROM NEW.inquiry_type) EXECUTE FUNCTION lead_win_guard()")

NEW_FUNCTIONS = (
    ("lead_win_needs_partner(uuid)", NEEDS, False),
    ("lead_win_cleared(uuid, text)", CLEARED, False),
    ("lead_win_request(uuid, text)", REQUEST, True),
    ("lead_win_withdraw(uuid)", WITHDRAW, True),
    ("lead_win_confirm(uuid, timestamptz, text, text)", CONFIRM, True),
    ("lead_win_guard()", GUARD, False),
)

QUOTATION_SIG = "lead_stage_from_quotation(uuid,text)"
QUOTATION_PAIRS = [(
    "    UPDATE lead SET stage = v_new::lead_stage, last_activity_at = now() WHERE id = v_lead;\n",
    "    IF v_new = 'won' AND COALESCE(lead_win_needs_partner(v_lead), false) THEN\n"
    "        -- FS-105: a partner's lead waits for the partner and keeps its stage\n"
    "        PERFORM lead_win_request(v_lead, 'quotation');\n"
    "        RETURN v_stage;\n"
    "    END IF;\n"
    "    UPDATE lead SET stage = v_new::lead_stage, last_activity_at = now() WHERE id = v_lead;\n",
)]

SUBSIDY_SIG = ("subsidy_application_create(uuid,text,text,numeric,jsonb,jsonb,numeric,numeric,"
               "numeric,numeric,numeric,text,uuid,uuid,date,text,text,text)")
SUBSIDY_PAIRS = [(
    "    IF l.stage::text <> 'won' THEN\n        UPDATE lead SET stage = 'won'",
    "    IF l.stage::text <> 'won' AND COALESCE(lead_win_needs_partner(p_lead), false) THEN\n"
    "        PERFORM lead_win_request(p_lead, 'subsidy_application');   -- FS-105: the partner confirms\n"
    "    ELSIF l.stage::text <> 'won' THEN\n        UPDATE lead SET stage = 'won'",
)]

SWEEP_SIG = "lead_dormant_sweep(timestamp with time zone,integer)"
SWEEP_PAIRS = [(
    "           AND l.last_activity_at < v_cut\n",
    "           AND l.last_activity_at < v_cut\n"
    "           AND l.win_requested_at IS NULL   -- FS-105: waiting on the partner is not neglect\n",
)]

MERGE_SIG = "lead_merge(uuid,uuid)"
MERGE_PAIRS = [(
    "    IF EXISTS (SELECT 1 FROM lead WHERE id IN (p_loser, p_survivor)\n                 AND stage IN ('won', 'lost', 'merged')) THEN",
    "    IF EXISTS (SELECT 1 FROM lead WHERE id IN (p_loser, p_survivor) AND win_requested_at IS NOT NULL) THEN\n"
    "        RAISE EXCEPTION 'a lead waiting for its partner cannot be merged' USING ERRCODE = 'LWMRG';\n"
    "    END IF;\n"
    "    IF EXISTS (SELECT 1 FROM lead WHERE id IN (p_loser, p_survivor)\n                 AND stage IN ('won', 'lost', 'merged')) THEN",
)]

CANCEL_SIG = "subsidy_application_cancel(uuid,text)"
CANCEL_PAIRS = [
    ("    SELECT * INTO a FROM subsidy_application WHERE id = p_app FOR UPDATE;\n",
     "    -- FS-105: the lead first, as every other lead-and-application write locks them (R-10)\n"
     "    PERFORM 1 FROM lead WHERE id = (SELECT lead_id FROM subsidy_application WHERE id = p_app) FOR UPDATE;\n"
     "    SELECT * INTO a FROM subsidy_application WHERE id = p_app FOR UPDATE;\n"),
    ("    PERFORM subsidy_event(p_app, 'subsidy.cancelled'",
     "    -- FS-105: a request that rested on this file goes with it, unless a quotation was accepted\n"
     "    UPDATE lead SET win_requested_at = NULL, win_requested_by = NULL, win_requested_via = NULL\n"
     "     WHERE id = a.lead_id AND win_requested_via = 'subsidy_application'\n"
     "       AND NOT EXISTS (SELECT 1 FROM quotation q WHERE q.lead_id = a.lead_id\n"
     "                         AND q.status = 'accepted' AND q.deleted_at IS NULL);\n"
     "    IF FOUND THEN\n"
     "        PERFORM lead_win_cleared(a.lead_id, 'basis_cancelled');\n"
     "    END IF;\n"
     "    PERFORM subsidy_event(p_app, 'subsidy.cancelled'"),
]

SETTLE_SIG = "notify_settle(text,uuid)"
SETTLE_PAIRS = [("WHERE kind = 'approval_requested' AND",
                 "WHERE kind IN ('approval_requested', 'lead_win_requested') AND")]

NOTIFY_SIG = "notify_from_event()"
NOTIFY_PAIRS = [(
    "        ELSE\n            NULL;\n        END CASE;",
    """        WHEN 'lead.win_requested' THEN
            -- FS-105: the partner's users and its parents'; never who asked (question 15.14)
            SELECT l.inquiry_no::text, l.assigned_partner_id INTO v_label, v_who FROM lead l WHERE l.id = e.entity_id;
            FOR v_to IN SELECT u.id FROM app_user u JOIN partner_closure pc ON pc.ancestor_id = u.partner_id
                         WHERE pc.descendant_id = v_who AND u.user_type = 'partner_user' LOOP
                PERFORM notify_one(e, v_to, 'lead_win_requested',
                                   'Lead ' || v_label || ' is waiting for your confirmation',
                                   NULL, 'lead', e.entity_id, v_label, true);
            END LOOP;
        WHEN 'lead.win_declined' THEN
            -- the event is written before the request is cleared, so the requester is on the row
            SELECT l.inquiry_no::text, l.owner_user_id, l.win_requested_by, c.name
              INTO v_label, v_owner, v_who, v_msg
              FROM lead l LEFT JOIN channel_partner c ON c.id = l.assigned_partner_id WHERE l.id = e.entity_id;
            FOR v_to IN SELECT u.id FROM app_user u
                         WHERE u.id IN (v_owner, v_who) AND u.user_type = 'staff' LOOP
                PERFORM notify_one(e, v_to, 'lead_win_declined',
                                   COALESCE(v_msg, 'The partner') || ' said lead ' || v_label || ' is not won',
                                   e.payload ->> 'remark', 'lead', e.entity_id, v_label, false);
            END LOOP;
        ELSE
            NULL;
        END CASE;""",
)]

# FS-105 code review F-1: staff read who asked, through the two name definers; a partner never does
PEOPLE_SIG = "lead_people(uuid)"
PEOPLE_PAIRS = [(
    "        UNION ALL\n        SELECT 'merged_into'",
    "        UNION ALL\n        SELECT 'win_requested_by', u.id, u.full_name, NULL::text\n"
    "          FROM lead l JOIN app_user u ON u.id = l.win_requested_by\n"
    "         WHERE l.id = p_lead_id AND app_current_partner() IS NULL\n"
    "        UNION ALL\n        SELECT 'merged_into'",
)]

NAMES_SIG = "people_names(uuid[])"
NAMES_PAIRS = [(
    "WHERE (l.owner_user_id = u.id OR l.created_by = u.id) AND lead_visible(l.id))",
    "WHERE (l.owner_user_id = u.id OR l.created_by = u.id\n"
    "                            OR (l.win_requested_by = u.id AND app_current_partner() IS NULL))\n"
    "                       AND lead_visible(l.id))",
)]

TRIGGER_OLD = "'subsidy.reopened'::text]"
TRIGGER_NEW = "'subsidy.reopened'::text, 'lead.win_requested'::text, 'lead.win_declined'::text]"


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _apply(body: str, pairs: list[tuple[str, str]], sig: str) -> str:
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"103: {sig} anchor {old[:50]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    return body


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    op.execute(_apply(_live(sig), pairs, sig))


def _reverse(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(new, old) for old, new in reversed(pairs)]


def _notify_trigger(old: str, new: str) -> None:
    body = str(op.get_bind().execute(text(
        "SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE tgname = 'trg_notify_from_event'")).scalar_one())
    if body.count(old) != 1:
        raise RuntimeError(f"103: trg_notify_from_event anchor {old!r} found {body.count(old)} times")
    op.execute("DROP TRIGGER trg_notify_from_event ON activity_event")
    op.execute(body.replace(old, new))


PATCHES = (
    (SETTLE_SIG, SETTLE_PAIRS),
    (NOTIFY_SIG, NOTIFY_PAIRS),
    (QUOTATION_SIG, QUOTATION_PAIRS),
    (SUBSIDY_SIG, SUBSIDY_PAIRS),
    (SWEEP_SIG, SWEEP_PAIRS),
    (MERGE_SIG, MERGE_PAIRS),
    (CANCEL_SIG, CANCEL_PAIRS),
    (PEOPLE_SIG, PEOPLE_PAIRS),
    (NAMES_SIG, NAMES_PAIRS),
)


def upgrade() -> None:
    for stmt in COLUMNS:
        op.execute(stmt)
    for sig, body, granted in NEW_FUNCTIONS:
        op.execute(body)
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        if granted:
            op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO app_role")
    op.execute(TRIGGER)
    for sig, pairs in PATCHES:
        _swap(sig, pairs)
    _notify_trigger(TRIGGER_OLD, TRIGGER_NEW)


def downgrade() -> None:
    _notify_trigger(TRIGGER_NEW, TRIGGER_OLD)
    for sig, pairs in reversed(PATCHES):
        _swap(sig, _reverse(pairs))
    op.execute("DROP TRIGGER trg_lead_aa_win_guard ON lead")
    for sig, _body, _granted in reversed(NEW_FUNCTIONS):
        op.execute(f"DROP FUNCTION {sig}")
    op.execute("DELETE FROM notification WHERE kind IN ('lead_win_requested', 'lead_win_declined')")
    op.execute("DELETE FROM activity_event WHERE kind IN ('lead.win_requested', 'lead.win_declined', 'lead.win_withdrawn')")
    op.execute("DROP INDEX ix_lead_win_pending")
    op.execute("ALTER TABLE lead DROP CONSTRAINT ck_lead_win_request_stage, "
               "DROP CONSTRAINT ck_lead_win_request_all, DROP CONSTRAINT ck_lead_win_request_via, "
               "DROP COLUMN win_requested_via, DROP COLUMN win_requested_by, DROP COLUMN win_requested_at")
