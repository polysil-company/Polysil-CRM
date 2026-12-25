"""093: a dealer's own stock and invoices (FS-092, BE-046).

- `partner_stock_movement`: a signed ledger per partner and product, never edited.
  Receipts come from Polysil's dispatches by trigger. Sales and adjustments are typed
  by the partner through `partner_stock_record()`, which serialises each (partner,
  product) with a transaction advisory lock (032's pattern, PgBouncer-safe).
- Only a commercial or industrial order the partner bought makes a receipt: a
  `partner_id`, no `lead_id` (D1, GAP-603). A void negates the stored receipts; it
  never recomputes from the order (EC-6).
- `partner_invoice`: number, date, amount, buyer, and a file through
  `record_document` (record type `partner_invoice`). Voided, never deleted.
- Reach is the caller's `partners` reach: the policies read `channel_partner` under
  its own RLS, and the documents path asks `partner_visible_to_caller()` (040), which
  holds 088's live area text (plan review B-1).
- `record_document`'s functions are patched by their live text (062, 078), one
  branch each for an invoice.
- Both modules' matrix rows are inserted here, as 032 and 049 did, so prod does not
  depend on seed-prod for them.

Revision ID: 093_partner_stock_invoices
Revises: 092_order_pdf_internal_copy
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from alembic import op

revision: str = "093_partner_stock_invoices"
down_revision: str | None = "092_order_pdf_internal_copy"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"

_floor_spec = importlib.util.spec_from_file_location(
    "consumer_floor_093", Path(__file__).resolve().parents[3] / "authz" / "consumer_floor.py")
assert _floor_spec is not None and _floor_spec.loader is not None
floor = importlib.util.module_from_spec(_floor_spec)
_floor_spec.loader.exec_module(floor)


def _load(prefix: str) -> ModuleType:
    (path,) = Path(__file__).parent.glob(f"{prefix}_*.py")
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}_for_093", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"093: migration {prefix} not found beside it")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise RuntimeError(f"093: anchor not found once: {old[:70]!r}")
    return text.replace(old, new)


def _text(value: object) -> str:
    return str(value() if callable(value) else value)


M062 = _load("062")
M078 = _load("078")
REFUSAL_062 = _text(M062.REFUSAL_062)
ADD_062 = _text(M062.ADD_062)
EVENT_062 = _text(M062.EVENT_062)
SELECT_POLICY_062 = _text(M062.DOC_SELECT_POLICY)
REMOVE_078 = _text(M078.REMOVE_078)

RECORD_TYPES_062 = "('lead', 'quotation', 'sales_order', 'dispatch', 'payment', 'dealer_application')"
RECORD_TYPES_093 = "('lead', 'quotation', 'sales_order', 'dispatch', 'payment', 'dealer_application', 'partner_invoice')"

# ── tables ──────────────────────────────────────────────────────────────────

ENUMS = ["CREATE TYPE partner_stock_kind AS ENUM ('receipt', 'receipt_void', 'sale', 'adjustment')"]

TABLES = [
    """CREATE TABLE partner_stock_movement (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    partner_id uuid NOT NULL REFERENCES channel_partner(id),
    product_id uuid NOT NULL REFERENCES product(id),
    qty numeric(14,3) NOT NULL CHECK (qty <> 0),
    uom text NOT NULL CHECK (length(uom) BETWEEN 1 AND 20),
    kind partner_stock_kind NOT NULL,
    reference text CHECK (reference IS NULL OR length(reference) <= 200),
    note text CHECK (note IS NULL OR length(note) <= 1000),
    dispatch_line_id uuid REFERENCES dispatch_line(id),
    sales_order_id uuid REFERENCES sales_order(id),
    created_by uuid REFERENCES app_user(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_partner_stock_source CHECK (
        (kind IN ('receipt', 'receipt_void')) = (dispatch_line_id IS NOT NULL)
        AND (dispatch_line_id IS NULL) = (sales_order_id IS NULL)),
    CONSTRAINT ck_partner_stock_sign CHECK (
        kind = 'adjustment' OR (kind = 'receipt') = (qty > 0))
)""",
    """CREATE TABLE partner_invoice (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    partner_id uuid NOT NULL REFERENCES channel_partner(id),
    invoice_no text NOT NULL CHECK (length(invoice_no) BETWEEN 1 AND 50 AND invoice_no = btrim(invoice_no)),
    invoice_date date NOT NULL,
    amount numeric(14,2) NOT NULL CHECK (amount > 0),
    buyer_name text NOT NULL CHECK (length(btrim(buyer_name)) BETWEEN 1 AND 200),
    buyer_mobile text CHECK (buyer_mobile IS NULL OR buyer_mobile ~ '^\\+91[6-9][0-9]{9}$'),
    note text CHECK (note IS NULL OR length(note) <= 1000),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'voided')),
    void_reason text CHECK (void_reason IS NULL OR length(btrim(void_reason)) BETWEEN 1 AND 300),
    voided_at timestamptz,
    voided_by uuid REFERENCES app_user(id),
    created_by uuid REFERENCES app_user(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES app_user(id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_partner_invoice_void CHECK (
        (status = 'voided') = (voided_at IS NOT NULL)
        AND (status = 'voided') = (void_reason IS NOT NULL))
)""",
    "CREATE TRIGGER trg_partner_invoice_updated_at BEFORE UPDATE ON partner_invoice FOR EACH ROW EXECUTE FUNCTION set_updated_at()",
    "CREATE TRIGGER trg_partner_invoice_audit AFTER INSERT OR UPDATE OR DELETE ON partner_invoice FOR EACH ROW EXECUTE FUNCTION audit_row()",
    "CREATE TRIGGER trg_partner_stock_movement_audit AFTER INSERT OR UPDATE OR DELETE ON partner_stock_movement FOR EACH ROW EXECUTE FUNCTION audit_row()",
]

INDEXES = [
    "CREATE INDEX ix_partner_stock_pp ON partner_stock_movement (partner_id, product_id)",
    "CREATE INDEX ix_partner_stock_product ON partner_stock_movement (product_id)",
    "CREATE INDEX ix_partner_stock_created ON partner_stock_movement (partner_id, created_at DESC, id DESC)",
    "CREATE INDEX ix_partner_stock_created_by ON partner_stock_movement (created_by)",
    "CREATE INDEX ix_partner_stock_order ON partner_stock_movement (sales_order_id)",
    # a dispatch line is received once and reversed once
    "CREATE UNIQUE INDEX uq_partner_stock_dispatch ON partner_stock_movement (dispatch_line_id, kind) WHERE dispatch_line_id IS NOT NULL",
    "CREATE UNIQUE INDEX uq_partner_invoice_no ON partner_invoice (partner_id, lower(invoice_no)) WHERE status = 'active'",
    "CREATE INDEX ix_partner_invoice_date ON partner_invoice (partner_id, invoice_date DESC, id DESC)",
    "CREATE INDEX ix_partner_invoice_created_by ON partner_invoice (created_by)",
    "CREATE INDEX ix_partner_invoice_updated_by ON partner_invoice (updated_by)",
    "CREATE INDEX ix_partner_invoice_voided_by ON partner_invoice (voided_by)",
]

# tests/db/migration_grants.py reads these two
GRANTS: dict[str, str] = {
    "partner_stock_movement": "SELECT",
    "partner_invoice": "SELECT",
}

# the partner's reach is channel_partner's own policies, read once per statement
# through an uncorrelated subselect (rule 8; 078's pattern)
DOC_SELECT_POLICY = _replace(
    SELECT_POLICY_062,
    "    WHEN 'dealer_application' THEN EXISTS (SELECT 1 FROM dealer_application a WHERE a.id = record_id)\n",
    "    WHEN 'dealer_application' THEN EXISTS (SELECT 1 FROM dealer_application a WHERE a.id = record_id)\n"
    "    WHEN 'partner_invoice' THEN partner_invoice_visible(record_id)\n")

HAND_POLICIES: list[tuple[str, str]] = [
    ("partner_stock_movement",
     "CREATE POLICY partner_stock_movement_sel ON partner_stock_movement FOR SELECT USING (\n"
     "  (SELECT app_has_permission('partner_stock', 'view')) AND partner_id IN (SELECT id FROM channel_partner)\n)"),
    ("partner_invoice",
     "CREATE POLICY partner_invoice_sel ON partner_invoice FOR SELECT USING (\n"
     "  (SELECT app_has_permission('partner_invoices', 'view')) AND partner_id IN (SELECT id FROM channel_partner)\n)"),
    ("record_document", DOC_SELECT_POLICY),
]

# ── permissions: RBAC.md §6, both modules alike ─────────────────────────────

_VIEW_ONLY = [("field_officer", "org_subtree"), ("district_manager", "org_subtree"),
              ("state_manager", "org_subtree"), ("regional_manager", "org_subtree"),
              ("admin_sales", "global"), ("md_ceo", "global"), ("account_manager", "global"),
              ("board", "global")]
_PORTAL = ("distributor", "dealer", "sub_dealer")
MODULES = ("partner_stock", "partner_invoices")


def _permission_sql() -> list[str]:
    rows = ([(r, "view", s) for r, s in _VIEW_ONLY]
            + [(r, a, "partner_subtree") for r in _PORTAL for a in ("view", "create")])
    values = ", ".join(f"('{r}', '{a}', '{s}')" for r, a, s in rows)
    return [f"""INSERT INTO role_permission (role_id, module, action, scope)
SELECT r.id, m.module, CAST(v.action AS permission_action), CAST(v.scope AS permission_scope)
  FROM (VALUES {values}) AS v(code, action, scope)
  JOIN role r ON r.code = v.code
 CROSS JOIN (VALUES ('partner_stock'), ('partner_invoices')) AS m(module)
ON CONFLICT (role_id, module, action) DO NOTHING"""]


# ── functions ───────────────────────────────────────────────────────────────

_OWN_PARTNER = """
    v_partner := app_current_partner();
    IF v_partner IS NULL OR NOT app_has_permission('{module}', 'create') THEN
        RAISE EXCEPTION 'only the partner records its own books' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM channel_partner WHERE id = v_partner AND is_active AND deleted_at IS NULL) THEN
        RAISE EXCEPTION 'the partner is closed' USING ERRCODE = '42501';
    END IF;"""

FUNCTIONS = [
    # the documents path's reach: a definer cannot ask partner_invoice's RLS (EC-1)
    """CREATE FUNCTION partner_invoice_visible(p_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT app_has_permission('partner_invoices', 'view')
       AND EXISTS (SELECT 1 FROM partner_invoice i WHERE i.id = p_id AND partner_visible_to_caller(i.partner_id))
$fn$""",
    # who recorded a partner's books, for a caller who can see that partner: the
    # app_user join runs under users' own scope, which partner users and line
    # managers do not reach for these people (code review F-3)
    """CREATE FUNCTION partner_book_names(p_partner uuid, p_ids uuid[]) RETURNS TABLE (id uuid, full_name text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT u.id, u.full_name FROM app_user u
     WHERE u.id = ANY(p_ids) AND partner_visible_to_caller(p_partner)
       AND (EXISTS (SELECT 1 FROM partner_stock_movement m WHERE m.partner_id = p_partner AND m.created_by = u.id)
            OR EXISTS (SELECT 1 FROM partner_invoice i WHERE i.partner_id = p_partner AND i.created_by = u.id))
$fn$""",
    """CREATE FUNCTION partner_stock_on_hand(p_partner uuid, p_product uuid) RETURNS numeric
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
    SELECT COALESCE(sum(qty), 0) FROM partner_stock_movement WHERE partner_id = p_partner AND product_id = p_product
$fn$""",
    # a sale's qty arrives positive and is stored negative; the field key is the
    # message, so the API names the line (FS-092 §4)
    """CREATE FUNCTION partner_stock_record(p_kind text, p_reference text, p_note text, p_lines jsonb)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE
    v_me uuid := app_current_user_id(); v_partner uuid; r record; v_id uuid; v_qty numeric; v_after numeric;
    v_out jsonb := '[]'::jsonb; v_dec smallint; v_active boolean; v_uom text; v_n int := 0;
BEGIN""" + _OWN_PARTNER.format(module="partner_stock") + """
    IF p_kind NOT IN ('sale', 'adjustment') THEN
        RAISE EXCEPTION 'kind must be sale or adjustment' USING ERRCODE = '22023';
    END IF;
    -- sorted, so two writers never take the locks in opposite orders
    FOR r IN SELECT (x.v ->> 'product_id')::uuid AS product_id, (x.v ->> 'qty')::numeric AS qty, x.i - 1 AS idx
               FROM jsonb_array_elements(p_lines) WITH ORDINALITY AS x(v, i) ORDER BY 1 LOOP
        v_n := v_n + 1;
        PERFORM pg_advisory_xact_lock(hashtextextended('partner_stock' || v_partner::text || r.product_id::text, 0));
        -- a deleted product is held like a switched-off one: sold off, never taken in
        -- (prod had 183 deleted products on 3 Dec; code review nit)
        SELECT u.decimals, p.is_active AND p.deleted_at IS NULL, u.code INTO v_dec, v_active, v_uom
          FROM product p JOIN uom u ON u.id = p.uom_id WHERE p.id = r.product_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION USING ERRCODE = 'PSKNF', MESSAGE = 'lines.' || r.idx || '.product_id';
        END IF;
        IF r.qty IS NULL OR r.qty = 0 OR (p_kind = 'sale' AND r.qty < 0) THEN
            RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'lines.' || r.idx || '.qty';
        END IF;
        IF r.qty <> round(r.qty, v_dec) THEN
            RAISE EXCEPTION USING ERRCODE = 'PSKPR', MESSAGE = 'lines.' || r.idx || '.qty';
        END IF;
        v_qty := CASE WHEN p_kind = 'sale' THEN -r.qty ELSE r.qty END;
        IF v_qty > 0 AND NOT v_active THEN
            RAISE EXCEPTION USING ERRCODE = 'PSKPI', MESSAGE = 'lines.' || r.idx || '.product_id';
        END IF;
        v_after := partner_stock_on_hand(v_partner, r.product_id) + v_qty;
        IF v_qty < 0 AND v_after < 0 THEN
            RAISE EXCEPTION USING ERRCODE = 'PSKNG', MESSAGE = 'lines.' || r.idx || '.qty';
        END IF;
        INSERT INTO partner_stock_movement (partner_id, product_id, qty, uom, kind, reference, note, created_by)
        VALUES (v_partner, r.product_id, v_qty, v_uom, p_kind::partner_stock_kind, NULLIF(btrim(p_reference), ''),
                NULLIF(btrim(p_note), ''), v_me)
        RETURNING id INTO v_id;
        v_out := v_out || jsonb_build_object('id', v_id, 'product_id', r.product_id, 'qty', v_qty,
                                             'on_hand_after', v_after, 'idx', r.idx);
    END LOOP;
    IF v_n = 0 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'lines';
    END IF;
    -- ids, kind and count only: partner events reach everyone with partners view (ADR-045)
    INSERT INTO activity_event (entity_type, entity_id, partner_id, kind, actor_id, payload)
    VALUES ('channel_partner', v_partner, v_partner, 'partner_stock.recorded', v_me,
            jsonb_build_object('kind', p_kind, 'lines', v_n));
    RETURN v_out;
END $fn$""",
    # Fired inside dispatch_record as the owner. No lock, no check: a receipt never
    # refuses a dispatch.
    """CREATE FUNCTION partner_stock_on_dispatch_line() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_order uuid; v_partner uuid; v_lead uuid; v_type text; v_product uuid; v_uom text;
BEGIN
    SELECT o.id, o.partner_id, o.lead_id, o.order_type::text, l.product_id, l.uom
      INTO v_order, v_partner, v_lead, v_type, v_product, v_uom
      FROM dispatch d JOIN sales_order o ON o.id = d.sales_order_id
      JOIN order_line l ON l.id = NEW.order_line_id
     WHERE d.id = NEW.dispatch_id;
    -- D1 (GAP-603): the partner bought it; a farmer's order, a replacement, a sample
    -- and an export write nothing
    IF v_partner IS NULL OR v_lead IS NOT NULL OR v_type NOT IN ('commercial', 'industrial') THEN
        RETURN NULL;
    END IF;
    INSERT INTO partner_stock_movement (partner_id, product_id, qty, uom, kind, dispatch_line_id, sales_order_id)
    VALUES (v_partner, v_product, NEW.qty, v_uom, 'receipt', NEW.id, v_order);
    RETURN NULL;
END $fn$""",
    "CREATE TRIGGER trg_dispatch_line_partner_stock AFTER INSERT ON dispatch_line FOR EACH ROW WHEN (NEW.qty > 0) "
    "EXECUTE FUNCTION partner_stock_on_dispatch_line()",
    # the stored receipts, negated: never recomputed from the order (EC-6)
    """CREATE FUNCTION partner_stock_on_dispatch_void() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
    INSERT INTO partner_stock_movement (partner_id, product_id, qty, uom, kind, dispatch_line_id, sales_order_id)
    SELECT m.partner_id, m.product_id, -m.qty, m.uom, 'receipt_void', m.dispatch_line_id, m.sales_order_id
      FROM partner_stock_movement m JOIN dispatch_line dl ON dl.id = m.dispatch_line_id
     WHERE dl.dispatch_id = NEW.id AND m.kind = 'receipt';
    RETURN NULL;
END $fn$""",
    "CREATE TRIGGER trg_dispatch_void_partner_stock AFTER UPDATE OF voided_at ON dispatch FOR EACH ROW "
    "WHEN (OLD.voided_at IS NULL AND NEW.voided_at IS NOT NULL) EXECUTE FUNCTION partner_stock_on_dispatch_void()",
    """CREATE FUNCTION partner_invoice_add(p_no text, p_date date, p_amount numeric, p_buyer text, p_mobile text,
        p_note text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_me uuid := app_current_user_id(); v_partner uuid; v_id uuid;
BEGIN""" + _OWN_PARTNER.format(module="partner_invoices") + """
    IF p_date IS NULL OR p_date > (now() AT TIME ZONE 'Asia/Kolkata')::date THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'invoice_date';
    END IF;
    IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 2) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'amount';
    END IF;
    BEGIN
        INSERT INTO partner_invoice (partner_id, invoice_no, invoice_date, amount, buyer_name, buyer_mobile, note,
                                     created_by, updated_by)
        VALUES (v_partner, btrim(p_no), p_date, p_amount, btrim(p_buyer), p_mobile, NULLIF(btrim(p_note), ''),
                v_me, v_me)
        RETURNING id INTO v_id;
    EXCEPTION WHEN unique_violation THEN
        RAISE EXCEPTION USING ERRCODE = 'PSIDU', MESSAGE = 'invoice_no';
    END;
    INSERT INTO activity_event (entity_type, entity_id, partner_id, kind, actor_id, payload)
    VALUES ('channel_partner', v_partner, v_partner, 'partner_invoice.created', v_me,
            jsonb_build_object('invoice_id', v_id));
    RETURN v_id;
END $fn$""",
    """CREATE FUNCTION partner_invoice_void(p_id uuid, p_reason text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE v_me uuid := app_current_user_id(); v_partner uuid; i partner_invoice%ROWTYPE;
BEGIN
    SELECT * INTO i FROM partner_invoice WHERE id = p_id FOR UPDATE;
    IF NOT FOUND OR NOT partner_invoice_visible(p_id) THEN
        RAISE EXCEPTION 'no such invoice' USING ERRCODE = 'PSINF';
    END IF;""" + _OWN_PARTNER.format(module="partner_invoices") + """
    IF i.partner_id <> v_partner THEN
        RAISE EXCEPTION 'only the partner voids its own invoice' USING ERRCODE = '42501';
    END IF;
    IF i.status = 'voided' THEN
        RAISE EXCEPTION 'already voided' USING ERRCODE = 'PSIAV';
    END IF;
    IF p_reason IS NULL OR length(btrim(p_reason)) NOT BETWEEN 1 AND 300 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'reason';
    END IF;
    UPDATE partner_invoice SET status = 'voided', void_reason = btrim(p_reason), voided_at = now(),
           voided_by = v_me, updated_by = v_me
     WHERE id = p_id;
    INSERT INTO activity_event (entity_type, entity_id, partner_id, kind, actor_id, payload)
    VALUES ('channel_partner', v_partner, v_partner, 'partner_invoice.voided', v_me,
            jsonb_build_object('invoice_id', p_id));
END $fn$""",
]

GRANTED = ["partner_invoice_visible(uuid)", "partner_book_names(uuid, uuid[])",
           "partner_stock_record(text, text, text, jsonb)",
           "partner_invoice_add(text, date, numeric, text, text, text)", "partner_invoice_void(uuid, text)"]
# no grant: on_hand reads any partner's stock with no reach check, so only the
# definers call it (code review F-2)
INTERNAL = ["partner_stock_on_hand(uuid, uuid)", "partner_stock_on_dispatch_line()", "partner_stock_on_dispatch_void()"]

# ── record_document: one branch per function for an invoice ─────────────────

REFUSAL_093 = _replace(
    REFUSAL_062,
    "        RETURN NULL;\n    END IF;\n    RETURN 'DOCNF';",
    "        RETURN NULL;\n"
    "    ELSIF p_type = 'partner_invoice' THEN\n"
    "        -- FS-092 EC-1: 404, then voided 409, then not the owning partner's 403\n"
    "        IF NOT partner_invoice_visible(p_id) THEN RETURN 'DOCNF'; END IF;\n"
    "        IF EXISTS (SELECT 1 FROM partner_invoice WHERE id = p_id AND status = 'voided') THEN\n"
    "            RETURN 'DOCCL';\n"
    "        END IF;\n"
    "        IF NOT app_has_permission('partner_invoices', 'create')\n"
    "           OR NOT EXISTS (SELECT 1 FROM partner_invoice WHERE id = p_id\n"
    "                            AND partner_id = app_current_partner()) THEN\n"
    "            RETURN 'DOCFB';\n"
    "        END IF;\n"
    "        RETURN NULL;\n"
    "    END IF;\n"
    "    RETURN 'DOCNF';")

ADD_093 = _replace(
    _replace(
        ADD_062,
        "    ELSIF p_type = 'dealer_application' THEN PERFORM 1 FROM dealer_application WHERE dealer_application.id = p_id FOR UPDATE;\n",
        "    ELSIF p_type = 'dealer_application' THEN PERFORM 1 FROM dealer_application WHERE dealer_application.id = p_id FOR UPDATE;\n"
        "    -- FS-092 EC-2: the invoice's row, so a void and an upload never race\n"
        "    ELSIF p_type = 'partner_invoice' THEN PERFORM 1 FROM partner_invoice WHERE partner_invoice.id = p_id FOR UPDATE;\n"),
    "    -- the record's row, so two uploads",
    "    -- FS-092: an invoice takes its file and other papers only\n"
    "    IF p_type = 'partner_invoice' AND p_doc_type NOT IN ('invoice', 'other') THEN\n"
    "        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'doc_type';\n"
    "    END IF;\n"
    "    -- the record's row, so two uploads")

EVENT_093 = _replace(
    EVENT_062,
    "    ELSE\n        INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload)\n        SELECT DISTINCT",
    "    ELSIF d.record_type = 'partner_invoice' THEN\n"
    "        -- FS-092 EC-4: on the partner's own timeline\n"
    "        INSERT INTO activity_event (entity_type, entity_id, partner_id, kind, actor_id, payload)\n"
    "        SELECT 'channel_partner', i.partner_id, i.partner_id, p_kind, app_current_user_id(), v_payload\n"
    "          FROM partner_invoice i WHERE i.id = d.record_id;\n"
    "    ELSE\n        INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, actor_id, payload)\n        SELECT DISTINCT")

REMOVE_093 = _replace(
    _replace(
        REMOVE_078,
        "        PERFORM 1 FROM dealer_application WHERE id = v_record FOR UPDATE;\n    END IF;",
        "        PERFORM 1 FROM dealer_application WHERE id = v_record FOR UPDATE;\n"
        "    ELSIF v_type = 'partner_invoice' THEN\n"
        "        PERFORM 1 FROM partner_invoice WHERE id = v_record FOR UPDATE;\n"
        "    END IF;"),
    "    IF d.record_type = 'dealer_application' THEN\n        -- frozen",
    "    IF d.record_type = 'partner_invoice' THEN\n"
    "        -- FS-092 EC-3: any user of the owning partner while active, not only the uploader\n"
    "        IF v_why = 'DOCCL' THEN\n"
    "            RAISE EXCEPTION 'the invoice is voided' USING ERRCODE = 'DOCCL';\n"
    "        END IF;\n"
    "        IF v_why IS NOT NULL THEN\n"
    "            RAISE EXCEPTION 'only the partner removes its own invoice files' USING ERRCODE = 'DOCFB';\n"
    "        END IF;\n"
    "        UPDATE record_document SET deleted_at = now(), deleted_by = app_current_user_id() WHERE id = p_doc;\n"
    "        PERFORM record_document_event(p_doc, 'document.removed');\n"
    "        RETURN;\n"
    "    END IF;\n"
    "    IF d.record_type = 'dealer_application' THEN\n        -- frozen")


def _or_replace(fn: str) -> str:
    return fn if "CREATE OR REPLACE FUNCTION" in fn else _replace(fn, "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")


_DOC_FUNCTIONS = ["record_document_refusal(text, uuid)",
                  "record_document_add(text, uuid, text, text, text, text, text, integer, text)",
                  "record_document_remove(uuid)"]


def upgrade() -> None:
    for stmt in ENUMS + TABLES + INDEXES:
        op.execute(stmt)
    for table, verbs in GRANTS.items():
        op.execute(f"GRANT {verbs} ON {table} TO {APP_ROLE}")
    for t in ("partner_stock_movement", "partner_invoice"):
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(floor.policy_sql(t))
    # the visibility helper exists before the policy that names it
    for stmt in FUNCTIONS:
        op.execute(stmt)
    op.execute("ALTER TABLE record_document DROP CONSTRAINT ck_record_document_record_type")
    op.execute(f"ALTER TABLE record_document ADD CONSTRAINT ck_record_document_record_type CHECK (record_type IN {RECORD_TYPES_093})")
    op.execute("DROP POLICY record_document_sel ON record_document")
    for _, stmt in HAND_POLICIES:
        op.execute(stmt)
    for fn in (REFUSAL_093, ADD_093, EVENT_093, REMOVE_093):
        op.execute(_or_replace(fn))
    for stmt in _permission_sql():
        op.execute(stmt)
    # created and re-created functions are PUBLIC-executable until this runs (028)
    op.execute("REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC")
    for sig in GRANTED + _DOC_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {APP_ROLE}")


def downgrade() -> None:
    # refuse rather than lose a partner's books or an invoice file
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM partner_stock_movement) OR EXISTS (SELECT 1 FROM partner_invoice)
           OR EXISTS (SELECT 1 FROM record_document WHERE record_type = 'partner_invoice') THEN
            RAISE EXCEPTION '093 downgrade: partners have recorded stock or invoices; remove them first';
        END IF;
    END $$""")
    for fn in (REFUSAL_062, ADD_062, EVENT_062, REMOVE_078):
        op.execute(_or_replace(fn))
    op.execute("DROP POLICY record_document_sel ON record_document")
    op.execute(SELECT_POLICY_062)
    op.execute("ALTER TABLE record_document DROP CONSTRAINT ck_record_document_record_type")
    op.execute(f"ALTER TABLE record_document ADD CONSTRAINT ck_record_document_record_type CHECK (record_type IN {RECORD_TYPES_062})")
    op.execute("DROP TRIGGER IF EXISTS trg_dispatch_line_partner_stock ON dispatch_line")
    op.execute("DROP TRIGGER IF EXISTS trg_dispatch_void_partner_stock ON dispatch")
    for sig in GRANTED + INTERNAL:
        op.execute(f"DROP FUNCTION IF EXISTS {sig}")
    op.execute("DELETE FROM role_permission WHERE module IN ('partner_stock', 'partner_invoices')")
    op.execute("DROP TABLE IF EXISTS partner_stock_movement, partner_invoice")
    op.execute("DROP TYPE IF EXISTS partner_stock_kind")
    op.execute("REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC")
    for sig in _DOC_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {APP_ROLE}")
