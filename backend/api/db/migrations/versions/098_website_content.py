"""098: the website's content (FS-097, BE-049).

- `website_media`: an uploaded picture or file, stored in the private bucket and
  served at `/public/media/{id}` through a presigned redirect. Never updated.
- `website_item`: one row per item of every section, positions dense within a
  kind, soft deleted. `website_item_media`: its pictures in order.
- `website_setting`: one row, a fixed id (activity_event needs a uuid).
- Staff-only RLS behind the new module `website` (049's shape), UPDATE for `edit`
  or `delete` (the soft delete is an UPDATE), the consumer floor on every table.
- Definers: `website_public_site()` (app_anon, app_role), `website_member_site()`,
  `website_media_target(uuid)` (app_anon), `website_product_titles(uuid[])`.
  Media objects carry no `url`: the API adds it from `public_web_url`.
- `activity_event_sel` gains the three website arms (api/authz/activity.py).
- `website` granted to admin_sales; RBAC.md 6.1 and seed_prod RELEASED carry it.

Revision ID: 098_website_content
Revises: 097_website_farmer_sign_in
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from alembic import op

revision: str = "098_website_content"
down_revision: str | None = "097_website_farmer_sign_in"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"
SETTING_ID = "b0a7c2f4-6e1d-4b8a-9f3e-0970000000a1"
KINDS = ("vision", "mission", "core_value", "milestone", "brand_story", "certification",
         "team_group", "team_member", "service", "product", "gallery", "download", "csr", "social")
_KINDS_SQL = ", ".join(f"'{k}'" for k in KINDS)
_KIND_ORDER = f"array_position(ARRAY[{_KINDS_SQL}]::text[], i.kind)"

_floor_spec = importlib.util.spec_from_file_location(
    "consumer_floor_098", Path(__file__).resolve().parents[3] / "authz" / "consumer_floor.py")
assert _floor_spec is not None and _floor_spec.loader is not None
floor = importlib.util.module_from_spec(_floor_spec)
_floor_spec.loader.exec_module(floor)


def _load(prefix: str) -> ModuleType:
    (path,) = Path(__file__).parent.glob(f"{prefix}_*.py")
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}_for_098", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"098: migration {prefix} not found beside it")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TABLES = [
    """CREATE TABLE website_media (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind text NOT NULL CHECK (kind IN ('image', 'file')),
    content_type text NOT NULL CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp', 'application/pdf')),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
    size_bytes integer NOT NULL CHECK (size_bytes > 0),
    width integer CHECK (width IS NULL OR width > 0),
    height integer CHECK (height IS NULL OR height > 0),
    alt text CHECK (alt IS NULL OR length(alt) <= 300),
    storage_key text NOT NULL,
    sha256 text NOT NULL,
    created_by uuid REFERENCES app_user(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_website_media_sha256 UNIQUE (sha256),
    CONSTRAINT ck_website_media_size CHECK ((kind = 'image') = (width IS NOT NULL AND height IS NOT NULL))
)""",
    f"""CREATE TABLE website_item (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind text NOT NULL CHECK (kind IN ({_KINDS_SQL})),
    visible boolean NOT NULL DEFAULT true,
    position integer NOT NULL CHECK (position >= 0),
    title text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
    subtitle text CHECK (subtitle IS NULL OR length(subtitle) <= 120),
    body text CHECK (body IS NULL OR length(body) <= 4000),
    group_id uuid REFERENCES website_item(id),
    url text CHECK (url IS NULL OR (length(url) <= 500 AND url ~ '^https?://')),
    lists jsonb NOT NULL DEFAULT '{{"sizes": [], "features": [], "benefits": [], "advantages": []}}'::jsonb,
    on_front_page boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by uuid REFERENCES app_user(id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES app_user(id),
    deleted_at timestamptz,
    CONSTRAINT ck_website_item_group CHECK ((kind = 'team_member') = (group_id IS NOT NULL)),
    CONSTRAINT ck_website_item_front CHECK (NOT on_front_page OR kind = 'product')
)""",
    """CREATE TABLE website_item_media (
    item_id uuid NOT NULL REFERENCES website_item(id),
    media_id uuid NOT NULL REFERENCES website_media(id),
    position integer NOT NULL CHECK (position >= 0),
    PRIMARY KEY (item_id, position),
    CONSTRAINT uq_website_item_media UNIQUE (item_id, media_id)
)""",
    """CREATE TABLE website_setting (
    id uuid PRIMARY KEY,
    singleton boolean NOT NULL DEFAULT true UNIQUE CHECK (singleton),
    welcome_message text NOT NULL CHECK (length(welcome_message) BETWEEN 1 AND 300),
    hero_headline text NOT NULL CHECK (length(hero_headline) BETWEEN 1 AND 90),
    hero_subline text NOT NULL DEFAULT '' CHECK (length(hero_subline) <= 220),
    hero_image_id uuid REFERENCES website_media(id),
    intro text NOT NULL DEFAULT '' CHECK (length(intro) <= 600),
    contact jsonb NOT NULL,
    seo jsonb NOT NULL,
    share_image_id uuid REFERENCES website_media(id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES app_user(id)
)""",
]

INDEXES = [
    "CREATE INDEX ix_website_item_kind_position ON website_item (kind, position) WHERE deleted_at IS NULL",
    "CREATE INDEX ix_website_item_group ON website_item (group_id) WHERE group_id IS NOT NULL",
    "CREATE INDEX ix_website_item_media_media ON website_item_media (media_id)",
    "CREATE INDEX ix_website_media_created_by ON website_media (created_by)",
    "CREATE INDEX ix_website_setting_hero ON website_setting (hero_image_id) WHERE hero_image_id IS NOT NULL",
    "CREATE INDEX ix_website_setting_share ON website_setting (share_image_id) WHERE share_image_id IS NOT NULL",
]

TRIGGERS = [
    "CREATE TRIGGER trg_website_item_updated_at BEFORE UPDATE ON website_item FOR EACH ROW EXECUTE FUNCTION set_updated_at()",
    "CREATE TRIGGER trg_website_item_audit AFTER INSERT OR UPDATE OR DELETE ON website_item FOR EACH ROW EXECUTE FUNCTION audit_row()",
    "CREATE TRIGGER trg_website_setting_updated_at BEFORE UPDATE ON website_setting FOR EACH ROW EXECUTE FUNCTION set_updated_at()",
    "CREATE TRIGGER trg_website_setting_audit AFTER INSERT OR UPDATE OR DELETE ON website_setting FOR EACH ROW EXECUTE FUNCTION audit_row()",
]

GRANTS: dict[str, str] = {
    "website_media": "SELECT, INSERT",
    "website_item": "SELECT, INSERT, UPDATE",
    "website_item_media": "SELECT, INSERT, DELETE",
    "website_setting": "SELECT, UPDATE",
}
RLS_TABLES = tuple(GRANTS)

_STAFF = "(SELECT app_current_user_id()) IS NOT NULL AND (SELECT app_current_partner()) IS NULL"


def _can(*actions: str) -> str:
    return "(" + " OR ".join(f"(SELECT app_has_permission('website', '{a}'))" for a in actions) + ")"


# activity_event_sel with the three website arms (api/authz/activity.py policy_sql())
_ACTIVITY_ANCHOR = "    WHEN 'dealer_application' THEN EXISTS (SELECT 1 FROM dealer_application c WHERE c.id = entity_id)\n"


def _activity_062() -> str:
    return next(st for t, st in _load("062").HAND_POLICIES if t == "activity_event")  # type: ignore[attr-defined]


def _activity_098() -> str:
    old = _activity_062()
    if old.count(_ACTIVITY_ANCHOR) != 1:
        raise RuntimeError("098: activity_event_sel anchor not found once")
    arms = "".join(f"    WHEN '{t}' THEN EXISTS (SELECT 1 FROM {t} c WHERE c.id = entity_id)\n"
                   for t in ("website_item", "website_setting", "website_media"))
    return old.replace(_ACTIVITY_ANCHOR, _ACTIVITY_ANCHOR + arms)


HAND_POLICIES: list[tuple[str, str]] = [
    ("website_media", f"CREATE POLICY website_media_sel ON website_media FOR SELECT USING ({_STAFF} AND {_can('view', 'create', 'edit')})"),
    ("website_media", f"CREATE POLICY website_media_ins ON website_media FOR INSERT WITH CHECK ({_STAFF} AND {_can('create', 'edit')})"),
    ("website_item", f"CREATE POLICY website_item_sel ON website_item FOR SELECT USING ({_STAFF} AND {_can('view')})"),
    ("website_item", f"CREATE POLICY website_item_ins ON website_item FOR INSERT WITH CHECK ({_STAFF} AND {_can('create')})"),
    ("website_item", f"CREATE POLICY website_item_upd ON website_item FOR UPDATE USING ({_STAFF} AND {_can('edit', 'delete')}) WITH CHECK ({_STAFF} AND {_can('edit', 'delete')})"),
    ("website_item_media", f"CREATE POLICY website_item_media_sel ON website_item_media FOR SELECT USING ({_STAFF} AND {_can('view')})"),
    ("website_item_media", f"CREATE POLICY website_item_media_ins ON website_item_media FOR INSERT WITH CHECK ({_STAFF} AND {_can('create', 'edit')})"),
    ("website_item_media", f"CREATE POLICY website_item_media_del ON website_item_media FOR DELETE USING ({_STAFF} AND {_can('create', 'edit')})"),
    ("website_setting", f"CREATE POLICY website_setting_sel ON website_setting FOR SELECT USING ({_STAFF} AND {_can('view')})"),
    ("website_setting", f"CREATE POLICY website_setting_upd ON website_setting FOR UPDATE USING ({_STAFF} AND {_can('edit')}) WITH CHECK ({_STAFF} AND {_can('edit')})"),
    ("activity_event", _activity_098()),
]

_CONTACT = ('{"toll_free": "+91 9033210996", "phone": null, "whatsapp": null, '
            '"email": "info@polysilirrigation.com", '
            '"address": "Survey No-340/1, At-Post-Raniya, Sakarda-Bhadrava Road, Ta-Savli, Dist-Vadodara 391780, Gujarat.", '
            '"map_url": null}')
_SEO = ('{"title": "Polysil Irrigation Systems · Drip & sprinkler irrigation, Vadodara", '
        '"description": "Drip irrigation, sprinklers and HDPE pipes made in Vadodara, Gujarat. Survey, design, installation, subsidy help and service.", '
        '"keywords": ["drip irrigation", "sprinkler irrigation", "HDPE pipe", "micro irrigation Gujarat"], '
        '"site_url": null, "google_verification": null}')
_WELCOME = "Welcome to Polysil Irrigation Systems Limited, Leading Industrial and Farm Water Management Company in India"
_HEADLINE = "Water every root. Waste no drop."
_SUBLINE = "Drip and sprinkler systems, pipes and service for Indian farms and industry, made in Vadodara, Gujarat."
_INTRO = ("Polysil Irrigation Systems Limited designs, makes and services micro-irrigation systems. "
          "From a survey of your field to the last fitting, one team, one toll-free number.")


def _q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


SEED = [
    f"""INSERT INTO website_setting (id, welcome_message, hero_headline, hero_subline, intro, contact, seo)
VALUES ('{SETTING_ID}', {_q(_WELCOME)}, {_q(_HEADLINE)}, {_q(_SUBLINE)}, {_q(_INTRO)}, {_q(_CONTACT)}::jsonb, {_q(_SEO)}::jsonb)""",
    """INSERT INTO role_permission (role_id, module, action, scope)
SELECT r.id, 'website', a.action::permission_action, 'global' FROM role r
  CROSS JOIN (VALUES ('view'), ('create'), ('edit'), ('approve'), ('delete')) AS a(action)
 WHERE r.code = 'admin_sales'
ON CONFLICT (role_id, module, action) DO NOTHING""",
    # ISS-250: RBAC.md 6.1 gives the board view on every module but tracking and stock
    """INSERT INTO role_permission (role_id, module, action, scope)
SELECT r.id, 'website', 'view', 'global' FROM role r WHERE r.code = 'board'
ON CONFLICT (role_id, module, action) DO NOTHING""",
]

_MEDIA_JSON = """jsonb_build_object('id', m.id, 'kind', m.kind, 'content_type', m.content_type, 'name', m.name,
                   'size_bytes', m.size_bytes, 'width', m.width, 'height', m.height, 'alt', m.alt)"""

# the settings row, or the seeded defaults if a script removed it (edge case 33)
_SETTINGS_CTE = f"""s AS (
        SELECT welcome_message, hero_headline, hero_subline, hero_image_id, intro, contact, seo,
               share_image_id, updated_at FROM website_setting
        UNION ALL
        SELECT {_q(_WELCOME)}, {_q(_HEADLINE)}, {_q(_SUBLINE)}, NULL::uuid, {_q(_INTRO)},
               {_q(_CONTACT)}::jsonb, {_q(_SEO)}::jsonb, NULL::uuid, '2026-12-05T00:00:00+05:30'::timestamptz
         WHERE NOT EXISTS (SELECT 1 FROM website_setting)
    )"""

FUNCTIONS = [
    f"""CREATE FUNCTION website_media_json(p_id uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT {_MEDIA_JSON} FROM website_media m WHERE m.id = p_id
$fn$""",
    f"""CREATE FUNCTION website_item_json(p_id uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT jsonb_build_object(
        'id', i.id, 'kind', i.kind, 'visible', i.visible, 'position', i.position, 'title', i.title,
        'subtitle', i.subtitle, 'body', i.body, 'group_id', i.group_id, 'url', i.url,
        'media', coalesce((SELECT jsonb_agg({_MEDIA_JSON} ORDER BY im.position)
                             FROM website_item_media im JOIN website_media m ON m.id = im.media_id
                            WHERE im.item_id = i.id), '[]'::jsonb),
        'lists', i.lists, 'on_front_page', i.on_front_page, 'updated_at', i.updated_at)
      FROM website_item i WHERE i.id = p_id
$fn$""",
    # SITE-001: what the front page shows without sign-in (rule 13)
    f"""CREATE FUNCTION website_public_site() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    WITH {_SETTINGS_CTE}
    SELECT jsonb_build_object(
        'hero_headline', s.hero_headline, 'hero_subline', s.hero_subline,
        'hero_image', website_media_json(s.hero_image_id), 'intro', s.intro, 'contact', s.contact,
        'seo', s.seo || jsonb_build_object('share_image', website_media_json(s.share_image_id)),
        'products', coalesce((
            SELECT jsonb_agg(jsonb_build_object('id', i.id, 'title', i.title, 'subtitle', i.subtitle,
                       'image', (SELECT website_media_json(im.media_id) FROM website_item_media im
                                  WHERE im.item_id = i.id ORDER BY im.position LIMIT 1))
                       ORDER BY i.position)
              FROM website_item i
             WHERE i.kind = 'product' AND i.on_front_page AND i.visible AND i.deleted_at IS NULL), '[]'::jsonb),
        'socials', coalesce((
            SELECT jsonb_agg(jsonb_build_object('id', i.id, 'platform', i.subtitle, 'title', i.title, 'url', i.url)
                       ORDER BY i.position)
              FROM website_item i
             WHERE i.kind = 'social' AND i.visible AND i.deleted_at IS NULL), '[]'::jsonb),
        -- hidden and deleted ones too: taking one off the page is a change (edge case 13)
        'updated_at', greatest(s.updated_at,
                               (SELECT max(i.updated_at) FROM website_item i WHERE i.kind IN ('product', 'social'))))
      FROM s
$fn$""",
    # SITE-004: everything, for anyone signed in; a farmer only while the portal is on
    f"""CREATE FUNCTION website_member_site() RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v jsonb;
BEGIN
    IF app_current_user_id() IS NULL OR (app_is_consumer() AND portal_customer() IS NULL) THEN
        RAISE EXCEPTION 'not permitted' USING ERRCODE = '42501';
    END IF;
    WITH {_SETTINGS_CTE}
    SELECT jsonb_build_object(
        'welcome_message', s.welcome_message, 'contact', s.contact,
        'items', coalesce((
            SELECT jsonb_agg(website_item_json(i.id) ORDER BY {_KIND_ORDER}, i.position)
              FROM website_item i
             WHERE i.visible AND i.deleted_at IS NULL
               -- a member of a hidden or deleted group is not shown (rule 14)
               AND (i.group_id IS NULL OR EXISTS (
                     SELECT 1 FROM website_item g
                      WHERE g.id = i.group_id AND g.visible AND g.deleted_at IS NULL))), '[]'::jsonb))
      INTO v FROM s;
    RETURN v;
END $fn$""",
    # every upload is served at its address (rule 11)
    """CREATE FUNCTION website_media_target(p_id uuid)
RETURNS TABLE (storage_key text, content_type text, name text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT m.storage_key, m.content_type, m.name FROM website_media m WHERE m.id = p_id
$fn$""",
    # FS-096 requests name website products; hidden and deleted ones drop out (GAP-624)
    """CREATE FUNCTION website_product_titles(p_ids uuid[]) RETURNS SETOF text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT i.title FROM website_item i
     WHERE i.id = ANY(p_ids) AND i.kind = 'product' AND i.visible AND i.deleted_at IS NULL
     ORDER BY i.position
$fn$""",
]

INTERNAL = ["website_media_json(uuid)", "website_item_json(uuid)"]
GRANTED: dict[str, tuple[str, ...]] = {
    "website_public_site()": ("app_anon", APP_ROLE),
    "website_member_site()": (APP_ROLE,),
    "website_media_target(uuid)": ("app_anon",),
    "website_product_titles(uuid[])": (APP_ROLE,),
}


def upgrade() -> None:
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
    for stmt in SEED:
        op.execute(stmt)
    for stmt in FUNCTIONS:
        op.execute(stmt)
    for sig in INTERNAL + list(GRANTED):
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
    for sig, roles in GRANTED.items():
        for role in roles:
            op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {role}")


def downgrade() -> None:
    op.execute("DROP POLICY activity_event_sel ON activity_event")
    op.execute(_activity_062())
    op.execute("DELETE FROM activity_event WHERE entity_type IN ('website_item', 'website_setting', 'website_media')")
    op.execute("DELETE FROM role_permission WHERE module = 'website'")
    for sig in reversed(list(GRANTED) + INTERNAL):
        op.execute(f"DROP FUNCTION IF EXISTS {sig}")
    for table in ("website_item_media", "website_setting", "website_item", "website_media"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
