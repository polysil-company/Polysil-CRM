"""096: the order PDF at every stage (FS-095).

* `order_print_doc(id)`: what an order's PDF prints, the `order`, `lines` and
  `internal` keys `order_render_claim` built inline. A draft prints the seller
  from its master row, as the order screen does: a returned or amended draft keeps
  an old snapshot (plan review B-2). Granted to nobody.
* `order_render_claim`: the claim's document is now the builder's, so the approved
  copy and a preview cannot drift apart. Patched by its live text (090's), each
  anchor exactly once. A builder that returns NULL raises, so a charged lease never
  reads as "nothing due" (R-4).
* `order_document(id)`: a draft or pending order's print document for the caller.
  NULL for a consumer, an order out of scope, deleted, cancelled or past
  `submitted`; no `internal` key for a dealer. Granted to `app_role`.

A new function is executable by PUBLIC on this database, so both are revoked
from PUBLIC first (B-1).

Revision ID: 096_order_pdf_every_stage
Revises: 095_order_approval_order
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision: str = "096_order_pdf_every_stage"
down_revision: str | None = "095_order_approval_order"
branch_labels = None
depends_on = None

CLAIM = "order_render_claim(interval)"
PRINT_DOC = "order_print_doc(uuid)"
DOCUMENT = "order_document(uuid)"

# the claim's own document, as 092 left it (live text)
_BODY = """        'order', to_jsonb(o) - ARRAY['pdf_lease', 'remarks', 'cancel_remark', 'close_remark',
                                     'amend_reason', 'amended_from_total', 'pdf_internal_error']
                 || jsonb_build_object(
                        'status', o.status::text, 'order_type', o.order_type::text,
                        'payment_terms', o.payment_terms::text,
                        'place_of_supply', (SELECT t.name FROM territory t
                                             WHERE t.id = COALESCE(o.place_of_supply_state_id,
                                                                   o.place_of_supply_territory_id))),
        'lines', (SELECT COALESCE(jsonb_agg(to_jsonb(l) ORDER BY l.line_no), '[]'::jsonb)
                    FROM order_line l WHERE l.sales_order_id = o.id),
        -- FS-091: staff-only, for the internal copy; never inside 'order'
        'internal', jsonb_build_object(
            'remarks', o.remarks, 'amend_reason', o.amend_reason, 'amend_count', o.amend_count,
            'approvals', (
                SELECT COALESCE(jsonb_agg(jsonb_build_object(
                           'round', q.rn, 'status', q.status::text, 'amount', q.amount::text,
                           'requested_at', q.created_at, 'requested_by', ru.full_name::text,
                           'request_remark', q.remark, 'decided_at', q.decided_at,
                           'steps', (
                               SELECT COALESCE(jsonb_agg(jsonb_build_object(
                                          'seq', s.seq, 'role', r.name,
                                          'decided_role', CASE WHEN dr.id <> r.id THEN dr.name END,
                                          'decision', s.decision::text, 'by', u.full_name::text,
                                          'decided_at', s.decided_at, 'remark', s.remark)
                                          ORDER BY s.seq), '[]'::jsonb)
                                 FROM approval_step s
                                 JOIN role r ON r.id = s.approver_role_id
                                 LEFT JOIN role dr ON dr.id = s.decided_role_id
                                 LEFT JOIN app_user u ON u.id = s.approver_user_id
                                WHERE s.request_id = q.id))
                           ORDER BY q.rn), '[]'::jsonb)
                  FROM (SELECT a.*, row_number() OVER (
                                ORDER BY a.created_at, a.decided_at NULLS LAST, a.id) AS rn
                          FROM approval_request a
                         WHERE a.doc_type = 'sales_order' AND a.entity_id = o.id) q
                  LEFT JOIN app_user ru ON ru.id = q.requested_by)));"""

_ATTEMPT = """        'attempt', CASE v_mode WHEN 'both' THEN o.pdf_attempts ELSE o.pdf_internal_attempts END + 1,
"""

DECLARE_OLD = "DECLARE o sales_order%ROWTYPE; v_token uuid; v_mode text := 'both';"
DECLARE_NEW = "DECLARE o sales_order%ROWTYPE; v_token uuid; v_mode text := 'both'; v_doc jsonb;"

RETURN_OLD = """    RETURN jsonb_build_object(
        'lease_token', v_token, 'mode', v_mode,
""" + _ATTEMPT + _BODY

RETURN_NEW = """    -- FS-095: one builder for the approved copy and the preview
    v_doc := order_print_doc(o.id);
    IF v_doc IS NULL THEN
        RAISE EXCEPTION 'order % has no print document', o.id;
    END IF;
    RETURN jsonb_build_object(
        'lease_token', v_token, 'mode', v_mode,
        'attempt', CASE v_mode WHEN 'both' THEN o.pdf_attempts ELSE o.pdf_internal_attempts END + 1)
        || v_doc;"""

PRINT_DOC_SQL = f"""CREATE FUNCTION order_print_doc(p_id uuid) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE o sales_order%ROWTYPE; v_gstin text; v_name text; v_address text; v_state text;
BEGIN
    SELECT * INTO o FROM sales_order WHERE id = p_id;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    -- FS-095 B-2: a draft prints the seller it would be submitted with, from the
    -- master, as the order screen shows it; a returned or amended draft's snapshot
    -- is the last submit's
    IF o.status = 'draft' THEN
        SELECT sg.gstin::text, sg.legal_name, sg.address, st.code::text
          INTO v_gstin, v_name, v_address, v_state
          FROM seller_gstin sg LEFT JOIN territory st ON st.id = sg.state_territory_id
         WHERE sg.id = o.seller_gstin_id;
        o.seller_gstin_no := v_gstin;
        o.seller_legal_name := v_name;
        o.seller_address := v_address;
        o.seller_state_code := v_state;
    END IF;
    RETURN jsonb_build_object(
{_BODY}
END $fn$"""

DOCUMENT_SQL = """CREATE FUNCTION order_document(p_id uuid) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_doc jsonb;
BEGIN
    -- the consumer floor is not in order_visible (FS-095 R-5)
    IF (SELECT app_is_consumer()) OR NOT order_visible(p_id) THEN
        RETURN NULL;
    END IF;
    -- a preview is for a draft or pending order; the approved copy is the stored one
    IF NOT EXISTS (SELECT 1 FROM sales_order WHERE id = p_id AND deleted_at IS NULL
                      AND status IN ('draft', 'submitted')) THEN
        RETURN NULL;
    END IF;
    v_doc := order_print_doc(p_id);
    -- the remarks and names are for staff (Client-Questions 45.1)
    IF (SELECT app_current_partner()) IS NOT NULL THEN
        v_doc := v_doc - 'internal';
    END IF;
    RETURN v_doc;
END $fn$"""


def _swap(sig: str, pairs: list[tuple[str, str]]) -> None:
    body = str(op.get_bind().execute(
        text(f"SELECT pg_get_functiondef('{sig}'::regprocedure)")).scalar_one())
    for old, new in pairs:
        if body.count(old) != 1:
            raise RuntimeError(f"096: {sig} anchor {old[:40]!r} found {body.count(old)} times")
        body = body.replace(old, new)
    op.execute(body)


def upgrade() -> None:
    op.execute(PRINT_DOC_SQL)
    op.execute(f"REVOKE ALL ON FUNCTION {PRINT_DOC} FROM PUBLIC")
    op.execute(DOCUMENT_SQL)
    op.execute(f"REVOKE ALL ON FUNCTION {DOCUMENT} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {DOCUMENT} TO app_role")
    _swap(CLAIM, [(DECLARE_OLD, DECLARE_NEW), (RETURN_OLD, RETURN_NEW)])


def downgrade() -> None:
    _swap(CLAIM, [(RETURN_NEW, RETURN_OLD), (DECLARE_NEW, DECLARE_OLD)])
    op.execute(f"DROP FUNCTION {DOCUMENT}")
    op.execute(f"DROP FUNCTION {PRINT_DOC}")
