"""095: a sales order's approval order (FS-094).

* `approval_chain()`: for `sales_order`, Accounts goes first, then the manager
  ladder, then Dispatch. The sales ladder gains the MD/CEO above the Regional
  Manager. Industrial (FS-089), complaint and quotation chains are untouched; the
  Accounts position is keyed on `p_doc_type = 'sales_order'`, so complaints keep
  Accounts last. Patched by its live text (090's), as 090 did.
* `approval_threshold`: an MD/CEO `sales_order` row, unlimited, where the role
  exists. Every unlimited Regional Manager `sales_order` row becomes 25,00,000
  (the industrial stand-in, GAP-613), or the MD could never be reached. A limit
  someone set is left alone. Refused when another role than the MD would stay
  unlimited, or when the limits would not rise as the chain resolves them.

Steps are written when a request opens, so an order already in approval keeps
its chain.

Revision ID: 095_order_approval_order
Revises: 094_stock_import
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "095_order_approval_order"
down_revision: str | None = "094_stock_import"
branch_labels = None
depends_on = None

STAND_IN = "2500000"
CHAIN = "approval_chain(text, numeric, uuid, integer)"

LADDER_OLD = "ELSE ARRAY['district_manager', 'state_manager', 'regional_manager'] END)"
LADDER_NEW = ("WHEN p_doc_type = 'sales_order' "
              "THEN ARRAY['district_manager', 'state_manager', 'regional_manager', 'md_ceo'] "
              "ELSE ARRAY['district_manager', 'state_manager', 'regional_manager'] END)")

TAIL_OLD = "    SELECT v_chain || array_agg(id ORDER BY CASE code WHEN 'account_manager' THEN 1 ELSE 2 END)"
TAIL_NEW = """    -- FS-094 rule 1: a sales order goes to Accounts first, then the ladder, then Dispatch
    IF p_doc_type = 'sales_order' THEN
        RETURN ARRAY(SELECT id FROM role WHERE code = 'account_manager' AND deleted_at IS NULL)
               || v_chain
               || ARRAY(SELECT id FROM role WHERE code = 'dispatch_manager' AND deleted_at IS NULL);
    END IF;
""" + TAIL_OLD


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    body = str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one())
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"095: {sig} anchor {old[:40]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    op.execute(body)


# Run after the INSERT and the UPDATE, in the same transaction, so a refusal rolls
# both back. Review F-1: only the MD may stay unlimited, or a state's own unlimited
# State or District Manager row ends the chain below the RM and the MD. Review F-2:
# the ceilings rise as approval_chain resolves them (nearest territory row, else the
# company-wide one), checked where any row sits and company-wide. Every other
# territory resolves like its nearest ancestor that holds a row.
CHECK = """DO $$
DECLARE v_where text;
BEGIN
    SELECT string_agg(DISTINCT COALESCE(tt.name, 'company-wide') || ' (' || r.code::text || ')', ', ')
      INTO v_where
      FROM approval_threshold t
      JOIN role r ON r.id = t.role_id
      LEFT JOIN territory tt ON tt.id = t.territory_id
     WHERE t.doc_type = 'sales_order' AND t.deleted_at IS NULL AND t.max_amount IS NULL
       AND r.code::text <> 'md_ceo';
    IF v_where IS NOT NULL THEN
        RAISE EXCEPTION '095: only the MD may have no sales order limit, so these rows '
                        'would skip the managers above them: %. Give them a limit first.', v_where;
    END IF;
    WITH places AS (
        SELECT DISTINCT territory_id AS t FROM approval_threshold
         WHERE doc_type = 'sales_order' AND deleted_at IS NULL
        UNION SELECT NULL::uuid
    ), resolved AS (
        SELECT p.t, r.level, (
            SELECT x.max_amount FROM approval_threshold x
              LEFT JOIN territory_closure tc ON tc.ancestor_id = x.territory_id AND tc.descendant_id = p.t
             WHERE x.doc_type = 'sales_order' AND x.role_id = r.id AND x.deleted_at IS NULL
               AND (x.territory_id IS NULL OR tc.descendant_id IS NOT NULL)
             ORDER BY (x.territory_id IS NULL), tc.depth ASC
             LIMIT 1) AS ceiling
          FROM places p
         CROSS JOIN role r
         WHERE r.code::text IN ('district_manager', 'state_manager', 'regional_manager')
           AND r.deleted_at IS NULL AND NOT r.is_functional AND NOT r.is_portal
    ), stepped AS (
        SELECT t, ceiling, lag(ceiling) OVER (PARTITION BY t ORDER BY level) AS below
          FROM resolved WHERE ceiling IS NOT NULL
    )
    SELECT string_agg(DISTINCT COALESCE(tt.name, 'company-wide'), ', ') INTO v_where
      FROM stepped s LEFT JOIN territory tt ON tt.id = s.t
     WHERE s.ceiling <= s.below;
    IF v_where IS NOT NULL THEN
        RAISE EXCEPTION '095: with an unlimited Regional Manager at the % stand-in, the sales '
                        'order limits would not rise in: %. Set the Regional Manager''s limit '
                        'above the State Manager''s first.', {stand_in}, v_where;
    END IF;
END $$""".replace("{stand_in}", STAND_IN)


def upgrade() -> None:
    op.execute(
        "INSERT INTO approval_threshold (doc_type, role_id, territory_id, max_amount) "
        "SELECT 'sales_order', r.id, NULL, NULL FROM role r "
        "WHERE r.code = 'md_ceo' AND r.deleted_at IS NULL "
        "ON CONFLICT (doc_type, role_id, territory_id) DO NOTHING")
    # GAP-613: an unlimited RM would end every chain before the MD (review R-1)
    op.execute(
        f"UPDATE approval_threshold SET max_amount = {STAND_IN} "
        "WHERE doc_type = 'sales_order' AND deleted_at IS NULL AND max_amount IS NULL "
        "AND role_id IN (SELECT id FROM role WHERE code = 'regional_manager')")
    op.execute(CHECK)
    _swap(CHAIN, [(LADDER_OLD, LADDER_NEW), (TAIL_OLD, TAIL_NEW)])


def downgrade() -> None:
    _swap(CHAIN, [(TAIL_NEW, TAIL_OLD), (LADDER_NEW, LADDER_OLD)])
    op.execute("DELETE FROM approval_threshold WHERE doc_type = 'sales_order' "
               "AND role_id IN (SELECT id FROM role WHERE code = 'md_ceo')")
    # lossy: a limit someone set at exactly the stand-in goes back to unlimited too
    op.execute(
        f"UPDATE approval_threshold SET max_amount = NULL "
        f"WHERE doc_type = 'sales_order' AND max_amount = {STAND_IN} "
        "AND role_id IN (SELECT id FROM role WHERE code = 'regional_manager')")
