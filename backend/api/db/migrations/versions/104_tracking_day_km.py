# ruff: noqa: E501  (embedded SQL)

"""104: each person's km per day, saved (FS-106, client item 3).

* `tracking_day`: one row per person per day, the km of that day's GPS track, so the
  visits and km report reads a month without the points, and km outlives their purge.
* `tracking_day_dirty`: the days whose points changed. A statement trigger on
  `location_point` marks each (person, IST day) with its transaction id; the worker
  clears a mark only if its id is unchanged, so a batch that lands during a save is
  never lost (plan review B-1). The migration marks every day already stored: that is
  the backfill.
* `tracking_view_log` gains `km_report` and `viewed_to`.
* `people_names()` names a tracked person on a day, visit or duty the caller may see.

Revision ID: 104_tracking_day_km
Revises: 103_partner_confirmed_win
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

from api.authz import consumer_floor

revision: str = "104_tracking_day_km"
down_revision: str | None = "103_partner_confirmed_win"
branch_labels = None
depends_on = None

_ME = "(SELECT app_current_user_id())"
_SCOPE = "(SELECT app_scope('tracking'))"
_VIEW = "(SELECT app_has_permission('tracking', 'view'))"
_SUBTREE = "(SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))"
_READ = (f"(({_SCOPE} = 'own' AND user_id = {_ME})\n"
         f"  OR ({_SCOPE} = 'org_subtree' AND org_unit_id IN {_SUBTREE})\n"
         f"  OR ({_SCOPE} = 'global'))")
_IST_DAY = "(recorded_at AT TIME ZONE 'Asia/Kolkata')::date"

# read by tests/db/migration_grants.py: the policy-drift and grant-table tests
GRANTS: dict[str, str] = {"tracking_day": "SELECT"}
HAND_POLICIES: list[tuple[str, str]] = [
    ("tracking_day", f"CREATE POLICY tracking_day_sel ON tracking_day FOR SELECT USING (\n  {_READ}\n)"),
    ("tracking_day", f"CREATE POLICY tracking_day_res_perm ON tracking_day AS RESTRICTIVE FOR SELECT USING (\n  {_VIEW}\n)"),
]

TABLES = [
    """CREATE TABLE tracking_day (
    user_id uuid NOT NULL REFERENCES app_user(id),
    day date NOT NULL,
    org_unit_id uuid REFERENCES org_unit(id),
    km numeric(8,1) NOT NULL CHECK (km >= 0),
    point_count int NOT NULL CHECK (point_count >= 0),
    kept_points int NOT NULL CHECK (kept_points >= 0),
    mock_points int NOT NULL CHECK (mock_points >= 0),
    computed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, day)
)""",
    "CREATE INDEX ix_tracking_day_org_day ON tracking_day (org_unit_id, day)",
    "CREATE INDEX ix_tracking_day_day ON tracking_day (day)",
    """CREATE TABLE tracking_day_dirty (
    user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    day date NOT NULL,
    marked_xid xid8 NOT NULL,
    PRIMARY KEY (user_id, day)
)""",
    "ALTER TABLE tracking_day ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE tracking_day_dirty ENABLE ROW LEVEL SECURITY",
    *(f"GRANT {verbs} ON {t} TO app_role" for t, verbs in GRANTS.items()),
    *(stmt for _t, stmt in HAND_POLICIES),
    consumer_floor.policy_sql("tracking_day"),
    consumer_floor.policy_sql("tracking_day_dirty"),
]

MARK = f"""CREATE FUNCTION tracking_day_mark() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
    -- once per statement; under executemany that is once per point, so the WHERE keeps
    -- a batch to one row version per day (plan review R-1)
    INSERT INTO tracking_day_dirty (user_id, day, marked_xid)
    SELECT DISTINCT user_id, {_IST_DAY}, pg_current_xact_id() FROM new_rows ORDER BY 1, 2
    ON CONFLICT (user_id, day) DO UPDATE SET marked_xid = excluded.marked_xid
     WHERE tracking_day_dirty.marked_xid <> excluded.marked_xid;
    RETURN NULL;
END $fn$"""

TRIGGER = ("CREATE TRIGGER trg_location_point_mark_day AFTER INSERT ON location_point "
           "REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION tracking_day_mark()")

BACKFILL = f"""INSERT INTO tracking_day_dirty (user_id, day, marked_xid)
SELECT DISTINCT user_id, {_IST_DAY}, pg_current_xact_id() FROM location_point
ON CONFLICT (user_id, day) DO NOTHING"""

TAKE = """CREATE FUNCTION tracking_day_take(p_today date, p_after date DEFAULT NULL)
RETURNS TABLE (day date, user_id uuid, marked_xid xid8)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_days int; v_floor date; v_day date;
BEGIN
    IF NOT app_is_system() THEN
        RAISE EXCEPTION 'system only' USING ERRCODE = '42501';
    END IF;
    SELECT retention_days INTO v_days FROM tracking_policy
     WHERE effective_from <= now() ORDER BY effective_from DESC LIMIT 1;
    IF v_days IS NOT NULL THEN
        v_floor := p_today - (v_days - 1);
        -- a day the purge has started on is never recomputed (EC-8)
        DELETE FROM tracking_day_dirty d WHERE d.day < v_floor;
    END IF;
    SELECT min(d.day) INTO v_day FROM tracking_day_dirty d
     WHERE d.day < p_today AND (p_after IS NULL OR d.day > p_after);
    IF v_day IS NULL THEN
        RETURN;
    END IF;
    RETURN QUERY SELECT d.day, d.user_id, d.marked_xid FROM tracking_day_dirty d
                  WHERE d.day = v_day ORDER BY d.user_id;
END $fn$"""

POINTS = """CREATE FUNCTION tracking_day_points(p_users uuid[], p_day date)
RETURNS TABLE (user_id uuid, org_unit_id uuid, recorded_at timestamptz, lat numeric, lng numeric,
               accuracy_m numeric, is_mock boolean)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
    IF NOT app_is_system() THEN
        RAISE EXCEPTION 'system only' USING ERRCODE = '42501';
    END IF;
    -- the route's own order (services/tracking.py route()): route_fixes keeps the first of two
    RETURN QUERY
        SELECT p.user_id, p.org_unit_id, p.recorded_at, p.lat, p.lng, p.accuracy_m, p.is_mock
          FROM location_point p
         WHERE p.user_id = ANY(p_users)
           AND p.recorded_at >= p_day::timestamp AT TIME ZONE 'Asia/Kolkata'
           AND p.recorded_at < (p_day + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'
         ORDER BY p.user_id, p.recorded_at, p.id;
END $fn$"""

SAVE = """CREATE FUNCTION tracking_day_save(p_user uuid, p_day date, p_org uuid, p_km numeric,
                                  p_points int, p_kept int, p_mock int, p_xid xid8) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_saved boolean;
BEGIN
    IF NOT app_is_system() THEN
        RAISE EXCEPTION 'system only' USING ERRCODE = '42501';
    END IF;
    -- never with fewer points than saved: only the purge removes points (EC-8)
    INSERT INTO tracking_day AS t (user_id, day, org_unit_id, km, point_count, kept_points, mock_points)
    VALUES (p_user, p_day, p_org, p_km, p_points, p_kept, p_mock)
    ON CONFLICT (user_id, day) DO UPDATE
       SET org_unit_id = excluded.org_unit_id, km = excluded.km, point_count = excluded.point_count,
           kept_points = excluded.kept_points, mock_points = excluded.mock_points, computed_at = now()
     WHERE t.point_count <= excluded.point_count;
    v_saved := FOUND;
    -- cleared only if no batch marked the day again meanwhile (plan review B-1)
    DELETE FROM tracking_day_dirty WHERE user_id = p_user AND day = p_day AND marked_xid = p_xid;
    RETURN v_saved;
END $fn$"""

FUNCTIONS = (
    ("tracking_day_mark()", MARK),
    ("tracking_day_take(date, date)", TAKE),
    ("tracking_day_points(uuid[], date)", POINTS),
    ("tracking_day_save(uuid, date, uuid, numeric, int, int, int, xid8)", SAVE),
)

SYSTEM_ONLY = ("tracking_day_take(date, date)", "tracking_day_points(uuid[], date)",
               "tracking_day_save(uuid, date, uuid, numeric, int, int, int, xid8)")

VIEW_LOG = [
    "ALTER TABLE tracking_view_log DROP CONSTRAINT tracking_view_log_what_check",
    "ALTER TABLE tracking_view_log ADD CONSTRAINT tracking_view_log_what_check "
    "CHECK (what IN ('route', 'visits', 'team', 'km_report'))",
    "ALTER TABLE tracking_view_log ADD COLUMN viewed_to date",
    "ALTER TABLE tracking_view_log ADD CONSTRAINT ck_tracking_view_log_range "
    "CHECK (viewed_to IS NULL OR (what = 'km_report' AND viewed_to >= viewed_date))",
]
VIEW_LOG_DOWN = [
    "DELETE FROM tracking_view_log WHERE what = 'km_report'",
    "ALTER TABLE tracking_view_log DROP CONSTRAINT ck_tracking_view_log_range",
    "ALTER TABLE tracking_view_log DROP COLUMN viewed_to",
    "ALTER TABLE tracking_view_log DROP CONSTRAINT tracking_view_log_what_check",
    "ALTER TABLE tracking_view_log ADD CONSTRAINT tracking_view_log_what_check "
    "CHECK (what IN ('route', 'visits', 'team'))",
]

NAMES_SIG = "people_names(uuid[])"
_TRACKED = """         -- FS-106: a tracked person on a day, visit or duty the caller may see, for staff
         OR ((SELECT app_current_partner()) IS NULL AND (SELECT app_has_permission('tracking', 'view'))
             AND (SELECT app_scope('tracking')) IN ('global', 'org_subtree')
             AND (EXISTS (SELECT 1 FROM tracking_day td WHERE td.user_id = u.id
                            AND ((SELECT app_scope('tracking')) = 'global'
                                 OR td.org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))))
                  OR EXISTS (SELECT 1 FROM visit v WHERE v.user_id = u.id
                            AND ((SELECT app_scope('tracking')) = 'global'
                                 OR v.org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))))
                  OR EXISTS (SELECT 1 FROM duty_session ds WHERE ds.user_id = u.id
                            AND ((SELECT app_scope('tracking')) = 'global'
                                 OR ds.org_unit_id IN (SELECT descendant_id FROM org_closure WHERE ancestor_id = (SELECT app_current_org_unit()))))))
"""
NAMES_PAIRS = [(
    "         -- who approved and who dispatched are internal to Polysil (question 15.14)\n",
    _TRACKED + "         -- who approved and who dispatched are internal to Polysil (question 15.14)\n",
)]


def _live(sig: str) -> str:
    return str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one()).replace("\r\n", "\n")


def _apply(body: str, pairs: list[tuple[str, str]], sig: str) -> str:
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"104: {sig} anchor {old[:50]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    return body


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    op.execute(_apply(_live(sig), pairs, sig))


def upgrade() -> None:
    # the migration waits at most this long for its locks. Once it has them, CREATE
    # TRIGGER blocks every upload and the view-log ALTER every route view until commit,
    # backfill included: deploy off-hours (phones keep their queue and retry)
    op.execute("SET LOCAL lock_timeout = '5s'")
    for stmt in TABLES:
        op.execute(stmt)
    for sig, body in FUNCTIONS:
        op.execute(body)
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
    # the worker connects as app_role; the definers refuse anyone but the system
    # principal (030's SYSTEM_ONLY pattern)
    for sig in SYSTEM_ONLY:
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO app_role")
    # the trigger before the backfill, so a batch committing between them is still marked
    op.execute(TRIGGER)
    op.execute(BACKFILL)
    for stmt in VIEW_LOG:
        op.execute(stmt)
    _swap(NAMES_SIG, NAMES_PAIRS)


def downgrade() -> None:
    _swap(NAMES_SIG, [(new, old) for old, new in NAMES_PAIRS])
    for stmt in VIEW_LOG_DOWN:
        op.execute(stmt)
    op.execute("DROP TRIGGER trg_location_point_mark_day ON location_point")
    for sig, _body in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {sig}")
    op.execute("DROP TABLE tracking_day_dirty")
    op.execute("DROP TABLE tracking_day")
