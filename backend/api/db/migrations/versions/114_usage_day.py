# ruff: noqa: E501  (embedded SQL)

"""114: usage counts kept by day for the managing agency (FS-111).

`usage_day` holds one row per finished day and group: counts only, no person's id.
A bill is made from it, so a saved day is never written again.

* `usage_save_days(p_today, p_skip)` saves every finished day not saved yet. Only the
  system principal may call it. Sign-in records are purged after 90 days, so a month
  is started only while its first records are at most 85 days old: a day whose
  records are gone must stay missing, not be saved too low.
* `usage_month(p_from)` returns one month's rows, or the latest saved month's when
  `p_from` is null. It is the pre-auth role's only way in; the API checks the key.
  It leaves the role rows out: a role with one holder would show what one person did.

An account's past state is read forward: the first change after the day holds the
values the day ended with. Reading back would tie, because one request can write two
audit rows with the same time.

RLS is on, not forced: FORCE would stop the definer functions, which run as the
table's owner (FS-002 5.2, ISS-049).

Revision ID: 114_usage_day
Revises: 113_order_office_files
"""

from __future__ import annotations

from alembic import op

from api.authz import consumer_floor

revision: str = "114_usage_day"
down_revision: str | None = "113_order_office_files"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"
ANON_ROLE = "app_anon"

TABLE = """CREATE TABLE usage_day (
    day date NOT NULL,
    grp text NOT NULL CHECK (grp IN ('all', 'staff', 'dealer') OR grp LIKE 'role:%'),
    accounts int NOT NULL CHECK (accounts >= 0),
    active_day int NOT NULL CHECK (active_day >= 0),
    active_month int NOT NULL CHECK (active_month >= active_day),
    peak int NOT NULL CHECK (peak >= 0 AND peak <= active_day),
    peak_at timestamptz,
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (day, grp),
    CHECK ((peak = 0) = (peak_at IS NULL))
)"""

SAVE = """CREATE FUNCTION usage_save_days(p_today date, p_skip uuid[]) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE
    v_first date; v_start date; v_day date; v_from timestamptz; v_to timestamptz;
    v_month timestamptz; v_saved int := 0;
BEGIN
    IF NOT app_is_system() THEN
        RAISE EXCEPTION 'only the system principal saves usage' USING ERRCODE = '42501';
    END IF;
    -- today is not finished, and a saved day is never corrected
    IF p_today IS NULL OR p_today > (now() AT TIME ZONE 'Asia/Kolkata')::date THEN
        RAISE EXCEPTION 'usage is saved for finished days only' USING ERRCODE = '22023';
    END IF;
    -- a mistyped id would leave nobody out and say nothing
    IF EXISTS (SELECT 1 FROM unnest(p_skip) AS s(id)
                WHERE NOT EXISTS (SELECT 1 FROM app_user u
                                   WHERE u.id = s.id AND u.user_type IN ('staff', 'partner_user'))) THEN
        RAISE EXCEPTION 'an account to leave out is not a staff or dealer account' USING ERRCODE = '22023';
    END IF;
    -- one run at a time; the next one finds the days saved
    PERFORM pg_advisory_xact_lock(hashtext('usage_save_days'));

    SELECT min((u.created_at AT TIME ZONE 'Asia/Kolkata')::date) INTO v_first
      FROM app_user u JOIN role r ON r.id = u.role_id
     WHERE u.user_type IN ('staff', 'partner_user') AND r.code NOT IN ('system', 'intake');
    IF v_first IS NULL THEN
        RETURN 0;
    END IF;
    v_start := date_trunc('month', p_today - 85)::date;
    IF greatest(v_start, v_first) < p_today - 85 THEN
        v_start := (v_start + interval '1 month')::date;
    END IF;
    v_start := greatest(v_start, date_trunc('month', v_first)::date);

    FOR v_day IN SELECT g::date FROM generate_series(v_start, p_today - 1, interval '1 day') AS g
                  WHERE NOT EXISTS (SELECT 1 FROM usage_day d WHERE d.day = g::date AND d.grp = 'all')
                  ORDER BY g LOOP
        v_from := v_day::timestamp AT TIME ZONE 'Asia/Kolkata';
        v_to := (v_day + 1)::timestamp AT TIME ZONE 'Asia/Kolkata';
        v_month := date_trunc('month', v_day::timestamp) AT TIME ZONE 'Asia/Kolkata';
        INSERT INTO usage_day (day, grp, accounts, active_day, active_month, peak, peak_at)
        WITH person AS (
            SELECT u.id, u.is_active, u.deleted_at, u.created_at,
                   CASE WHEN u.user_type = 'staff' THEN 'staff' ELSE 'dealer' END AS typ,
                   'role:' || r.code::text AS rol
              FROM app_user u JOIN role r ON r.id = u.role_id
             WHERE u.user_type IN ('staff', 'partner_user') AND r.code NOT IN ('system', 'intake')
               AND NOT (u.id = ANY(coalesce(p_skip, '{}')))),
        opened AS (
            SELECT p.id FROM person p
              LEFT JOIN LATERAL (
                   SELECT a.old_jsonb AS was FROM audit_log a
                    WHERE a.table_name = 'app_user' AND a.row_id = p.id AND a.action = 'UPDATE' AND a.at >= v_to
                    ORDER BY a.at, (a.old_jsonb ->> 'updated_at')::timestamptz LIMIT 1) x ON true
             WHERE p.created_at < v_to
               AND CASE WHEN x.was IS NULL THEN p.is_active AND p.deleted_at IS NULL
                        ELSE (x.was ->> 'is_active')::boolean AND x.was ->> 'deleted_at' IS NULL END),
        seen AS (
            SELECT s.user_id, s.issued_at FROM session s
             WHERE s.issued_at >= v_month AND s.issued_at < v_to),
        member AS (
            SELECT p.id, g.grp FROM person p CROSS JOIN LATERAL (VALUES ('all'), (p.typ), (p.rol)) AS g(grp)),
        slots AS (
            SELECT m.grp, date_bin('15 minutes', s.issued_at, v_from) AS slot, count(DISTINCT s.user_id) AS n
              FROM seen s JOIN member m ON m.id = s.user_id
             WHERE s.issued_at >= v_from GROUP BY 1, 2),
        top AS (SELECT DISTINCT ON (grp) grp, n, slot FROM slots ORDER BY grp, n DESC, slot),
        used AS (
            SELECT m.grp, count(DISTINCT s.user_id) AS month_n,
                   count(DISTINCT s.user_id) FILTER (WHERE s.issued_at >= v_from) AS day_n
              FROM seen s JOIN member m ON m.id = s.user_id GROUP BY 1),
        held AS (SELECT m.grp, count(*) AS n FROM opened o JOIN member m ON m.id = o.id GROUP BY 1),
        grps AS (SELECT grp FROM (VALUES ('all'), ('staff'), ('dealer')) AS v(grp)
                 UNION SELECT grp FROM held UNION SELECT grp FROM used)
        SELECT v_day, g.grp, coalesce(h.n, 0), coalesce(u.day_n, 0), coalesce(u.month_n, 0), coalesce(t.n, 0), t.slot
          FROM grps g LEFT JOIN held h USING (grp) LEFT JOIN used u USING (grp) LEFT JOIN top t USING (grp);
        v_saved := v_saved + 1;
    END LOOP;
    RETURN v_saved;
END $fn$"""

MONTH = """CREATE FUNCTION usage_month(p_from date)
RETURNS TABLE (day date, grp text, accounts int, active_day int, active_month int,
               peak int, peak_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    WITH m AS (SELECT date_trunc('month', coalesce(p_from, (SELECT max(d.day) FROM usage_day d)))::date AS first)
    SELECT u.day, u.grp, u.accounts, u.active_day, u.active_month, u.peak, u.peak_at
      FROM m JOIN usage_day u ON u.day >= m.first AND u.day < (m.first + interval '1 month')::date
     WHERE u.grp IN ('all', 'staff', 'dealer')
     ORDER BY u.day, u.grp
$fn$"""

SIGS = {"usage_save_days(date, uuid[])": APP_ROLE, "usage_month(date)": ANON_ROLE}


def upgrade() -> None:
    op.execute(TABLE)
    op.execute("ALTER TABLE usage_day ENABLE ROW LEVEL SECURITY")
    op.execute(consumer_floor.policy_sql("usage_day"))
    op.execute(SAVE)
    op.execute(MONTH)
    for sig, role in SIGS.items():
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")


def downgrade() -> None:
    for sig in SIGS:
        op.execute(f"DROP FUNCTION IF EXISTS {sig}")
    op.execute("DROP TABLE IF EXISTS usage_day")
