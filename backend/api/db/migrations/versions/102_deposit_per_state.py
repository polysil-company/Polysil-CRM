# ruff: noqa: E501  (embedded SQL)

"""102: a partner's deposit set per state (FS-102, client item 9).

* `app_setting` gains the kind `state_amounts` (state code to whole rupees) and two
  settings, `dealer_deposit_by_state` and `distributor_deposit_by_state`, `{}`.
* `deposit_for()` reads the map and the type's default in one statement; the two
  definers that copy a deposit read through it and say where the amount came from.
* `territory_code_guard` refuses a change of a state's code while a map lists it.

Function texts are patched by anchors in their live text; 078 is the last writer
of each (checked).

Revision ID: 102_deposit_per_state
Revises: 101_marketing_item_picture
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "102_deposit_per_state"
down_revision: str | None = "101_marketing_item_picture"
branch_labels = None
depends_on = None

KINDS_BEFORE = "'choice', 'int', 'roles', 'bands', 'slabs', 'set', 'staff_roles'"
KINDS_AFTER = KINDS_BEFORE + ", 'state_amounts'"
KEYS = ("dealer_deposit_by_state", "distributor_deposit_by_state")

SEED = """INSERT INTO app_setting (key, kind, value, allowed, min, max, description) VALUES
('dealer_deposit_by_state', 'state_amounts', '{}', NULL, 0, 10000000,
 'A dealer''s deposit by state, in whole rupees. A state not listed uses dealer_deposit_amount.'),
('distributor_deposit_by_state', 'state_amounts', '{}', NULL, 0, 10000000,
 'A distributor''s deposit by state, in whole rupees. A state not listed uses distributor_deposit_amount.')
ON CONFLICT (key) DO NOTHING"""

DESCRIPTIONS_078 = {
    "dealer_deposit_amount": "The deposit, in rupees, a new dealer pays before approval. 0: no deposit.",
    "distributor_deposit_amount": "The deposit, in rupees, a new distributor pays before approval. 0: no deposit.",
}
DESCRIPTIONS = {
    "dealer_deposit_amount": "A dealer's deposit, in whole rupees, for any state not listed in dealer_deposit_by_state. 0: none.",
    "distributor_deposit_amount": "A distributor's deposit, in whole rupees, for any state not listed in distributor_deposit_by_state. 0: none.",
}

# ── the settings check ──
CHECK_ANCHOR = """    ELSIF NEW.kind = 'staff_roles' THEN"""
CHECK_NEW = """    ELSIF NEW.kind = 'state_amounts' THEN
        -- FS-102: a state's code to whole rupees. Keys are trimmed and stored
        -- upper-case; a key twice after that is refused, not collapsed (EC-3)
        IF jsonb_typeof(NEW.value) <> 'object' THEN
            RAISE EXCEPTION 'setting %: a map of state code to amount', NEW.key USING ERRCODE = 'SETVL';
        END IF;
        IF (SELECT count(DISTINCT upper(btrim(k))) FROM jsonb_object_keys(NEW.value) k)
           <> (SELECT count(*) FROM jsonb_object_keys(NEW.value)) THEN
            RAISE EXCEPTION 'setting %: a state is listed twice', NEW.key USING ERRCODE = 'SETVL';
        END IF;
        FOR r, e IN SELECT j.key, j.value FROM jsonb_each(NEW.value) j LOOP
            -- the shape first; the cast is in the next IF, so it never sees a non-number
            IF jsonb_typeof(e) <> 'number' OR (e #>> '{}') !~ '^[0-9]+$' THEN
                RAISE EXCEPTION 'setting %: % must be whole rupees, % to %', NEW.key, upper(btrim(r)), NEW.min, NEW.max USING ERRCODE = 'SETVL';
            END IF;
            IF (e #>> '{}')::numeric NOT BETWEEN NEW.min AND NEW.max THEN
                RAISE EXCEPTION 'setting %: % must be whole rupees, % to %', NEW.key, upper(btrim(r)), NEW.min, NEW.max USING ERRCODE = 'SETVL';
            END IF;
            -- FOR SHARE: a code change racing this save waits, or is seen (plan review R-6)
            PERFORM 1 FROM territory t WHERE t.level = 'state' AND t.deleted_at IS NULL
                AND upper(t.code::text) = upper(btrim(r)) FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'setting %: no state %', NEW.key, upper(btrim(r)) USING ERRCODE = 'SETVL';
            END IF;
        END LOOP;
        NEW.value := COALESCE((SELECT jsonb_object_agg(upper(btrim(j.key)), j.value) FROM jsonb_each(NEW.value) j),
                              '{}'::jsonb);
""" + CHECK_ANCHOR

# ── the amount ──
DEPOSIT_FOR = """CREATE FUNCTION deposit_for(p_type text, p_territory uuid, OUT amount numeric, OUT rule text)
LANGUAGE sql STABLE SET search_path = public, pg_temp AS $fn$
    -- FS-102: one statement, so the map and the default come from one snapshot (EC-5).
    -- The code upper-cased: territory.code is citext, the map's keys are not (EC-7)
    WITH st AS (
        SELECT upper(t.code::text) AS code
          FROM territory_closure tc JOIN territory t ON t.id = tc.ancestor_id
         WHERE tc.descendant_id = p_territory AND t.level = 'state'
         ORDER BY tc.depth LIMIT 1),
    s AS (
        SELECT (SELECT value FROM app_setting WHERE key = p_type || '_deposit_by_state') AS map,
               (SELECT value FROM app_setting WHERE key = p_type || '_deposit_amount') AS dflt)
    SELECT CASE WHEN st.code IS NOT NULL AND s.map ? st.code
                THEN (s.map ->> st.code)::numeric ELSE (s.dflt #>> '{}')::numeric END,
           CASE WHEN st.code IS NOT NULL AND s.map ? st.code
                THEN 'state:' || st.code ELSE 'default' END
      FROM s LEFT JOIN st ON true
$fn$"""

CREATE_SIG = "dealer_application_create(text,text,text,uuid,uuid,text,timestamptz,text)"
CREATE_PAIRS = [
    ("DECLARE v_me uuid := app_current_user_id(); v_id uuid; v_set numeric;",
     "DECLARE v_me uuid := app_current_user_id(); v_id uuid; v_set numeric; v_rule text;"),
    ("    v_set := (app_setting_json(p_type || '_deposit_amount') #>> '{}')::numeric;",
     "    SELECT d.amount, d.rule INTO v_set, v_rule FROM deposit_for(p_type, p_territory) d;  -- FS-102\n"
     "    IF v_set IS NULL THEN\n"
     "        RAISE EXCEPTION 'no setting %_deposit_amount', p_type USING ERRCODE = 'SETNF';\n"
     "    END IF;"),
    ("jsonb_build_object('firm_name', a.firm_name, 'partner_type', a.partner_type)",
     "jsonb_build_object('firm_name', a.firm_name, 'partner_type', a.partner_type, "
     "'deposit_set', v_set::numeric(14,2)::text, 'deposit_rule', v_rule)"),
]
WRITE_SIG = "dealer_application_write(uuid,jsonb,text)"
WRITE_PAIRS = [
    ("DECLARE v_pan text; v_gstin text; v_old dealer_application%ROWTYPE; v_type text; v_set numeric;",
     "DECLARE v_pan text; v_gstin text; v_old dealer_application%ROWTYPE; v_type text; v_set numeric; v_rule text;"),
    ("        v_set := (app_setting_json(v_type || '_deposit_amount') #>> '{}')::numeric;",
     "        SELECT d.amount, d.rule INTO v_set, v_rule FROM deposit_for(v_type, v_old.territory_id) d;  -- FS-102\n"
     "        IF v_set IS NULL THEN\n"
     "            RAISE EXCEPTION 'no setting %_deposit_amount', v_type USING ERRCODE = 'SETNF';\n"
     "        END IF;"),
    ("'deposit_set', v_set::numeric(14,2)::text));",
     "'deposit_set', v_set::numeric(14,2)::text, 'deposit_rule', v_rule));"),
]
_LISTED = ("EXISTS (SELECT 1 FROM app_setting s WHERE s.kind = 'state_amounts' "
           "AND t.code IS NOT NULL AND s.value ? upper(t.code::text))")
LOCKED_SIG = "territory_code_locked(uuid)"
LOCKED_PAIRS = [
    ("""        SELECT 1 FROM territory t
          JOIN inquiry_counter ic ON ic.state_code = t.code::text
         WHERE t.id = p_id AND t.level = 'state');""",
     f"""        SELECT 1 FROM territory t
         WHERE t.id = p_id AND t.level = 'state'
           AND (EXISTS (SELECT 1 FROM inquiry_counter ic WHERE ic.state_code = t.code::text)
                OR {_LISTED}));  -- FS-102"""),
]
LOCKS_SIG = "territory_codes_locked(uuid[])"
LOCKS_PAIRS = [
    ("""        SELECT t.id FROM territory t
          JOIN inquiry_counter ic ON ic.state_code = t.code::text
         WHERE t.id = ANY(p_ids) AND t.level = 'state';""",
     f"""        SELECT t.id FROM territory t
         WHERE t.id = ANY(p_ids) AND t.level = 'state'
           AND (EXISTS (SELECT 1 FROM inquiry_counter ic WHERE ic.state_code = t.code::text)
                OR {_LISTED});  -- FS-102"""),
]
GUARD_SIG = "territory_code_guard()"
GUARD_PAIRS = [
    ("""    RETURN NEW;
END""", """    -- FS-102 EC-2: a listed state keeps its code, or its deposit silently becomes the default
    IF OLD.level = 'state' AND OLD.code IS NOT NULL
       AND NEW.code IS DISTINCT FROM OLD.code
       AND EXISTS (SELECT 1 FROM app_setting s WHERE s.kind = 'state_amounts'
                     AND s.value ? upper(OLD.code::text)) THEN
        RAISE EXCEPTION 'listed in the deposit settings; remove it there first' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END"""),
]


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _apply(body: str, pairs: list[tuple[str, str]], sig: str) -> str:
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"102: {sig} anchor {old[:50]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    return body


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    op.execute(_apply(_live(sig), pairs, sig))


def _reverse(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(new, old) for old, new in reversed(pairs)]


def _kind_check(kinds: str) -> str:
    return ("ALTER TABLE app_setting DROP CONSTRAINT app_setting_kind_check, "
            f"ADD CONSTRAINT app_setting_kind_check CHECK (kind IN ({kinds}))")


def upgrade() -> None:
    op.execute(_kind_check(KINDS_AFTER))
    _swap("app_setting_check()", [(CHECK_ANCHOR, CHECK_NEW)])
    op.execute(SEED)
    for key, desc in DESCRIPTIONS.items():
        op.execute(text("UPDATE app_setting SET description = :d WHERE key = :k").bindparams(d=desc, k=key))
    op.execute(DEPOSIT_FOR)
    # only the two definers call it (EC-11)
    op.execute("REVOKE EXECUTE ON FUNCTION deposit_for(text, uuid) FROM PUBLIC")
    _swap(CREATE_SIG, CREATE_PAIRS)
    _swap(WRITE_SIG, WRITE_PAIRS)
    _swap(GUARD_SIG, GUARD_PAIRS)
    _swap(LOCKED_SIG, LOCKED_PAIRS)
    _swap(LOCKS_SIG, LOCKS_PAIRS)


def downgrade() -> None:
    # R-9: a configured map is configuration, not money (amounts are already copied
    # onto applications); it is dropped with the setting, and said so here
    _swap(LOCKS_SIG, _reverse(LOCKS_PAIRS))
    _swap(LOCKED_SIG, _reverse(LOCKED_PAIRS))
    _swap(GUARD_SIG, _reverse(GUARD_PAIRS))
    _swap(WRITE_SIG, _reverse(WRITE_PAIRS))
    _swap(CREATE_SIG, _reverse(CREATE_PAIRS))
    op.execute("DROP FUNCTION deposit_for(text, uuid)")
    # amounts already copied onto applications stay; only the settings go
    op.execute("DELETE FROM activity_event WHERE kind = 'setting.changed' "
               "AND payload ->> 'key' IN ('dealer_deposit_by_state', 'distributor_deposit_by_state')")
    op.execute("DELETE FROM app_setting WHERE key IN ('dealer_deposit_by_state', 'distributor_deposit_by_state')")
    for key, desc in DESCRIPTIONS_078.items():
        op.execute(text("UPDATE app_setting SET description = :d WHERE key = :k").bindparams(d=desc, k=key))
    _swap("app_setting_check()", [(CHECK_NEW, CHECK_ANCHOR)])
    op.execute(_kind_check(KINDS_BEFORE))
