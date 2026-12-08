"""094: a `stock` import kind (FS-093).

- `import_batch.kind` gains `stock`.
- `stock_count()`: a count from a sheet becomes one `adjustment` per product whose
  count differs from its stock. The change is computed under `stock_record`'s own
  advisory lock key and order, so it serialises with Record stock and another
  import. A count date (`p_before`) compares with the stock before it; later
  dispatches and receipts stay, and an adjustment after it refuses the line (STKCL).
- The `add` mode needs nothing new: it calls `stock_record` with `receipt`.

Revision ID: 094_stock_import
Revises: 093_partner_stock_invoices
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

from alembic import op

revision: str = "094_stock_import"
down_revision: str | None = "093_partner_stock_invoices"
branch_labels = None
depends_on = None

APP_ROLE = "app_role"
OLD = ("partners", "price_list_items", "lines", "products")
NEW = (*OLD, "stock")
SIGNATURE = "stock_count(uuid, timestamptz, text, text, jsonb)"

# FS-093 rule 9: the same cap as the import's own check (domain/imports/stock.py)
STOCK_MAX = "99999999"

STOCK_COUNT = f"""CREATE FUNCTION stock_count(p_warehouse uuid, p_before timestamptz, p_reference text,
                            p_note text, p_lines jsonb)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
DECLARE
    v_me uuid := app_current_user_id(); w warehouse%ROWTYPE; r record; v_id uuid;
    v_base numeric; v_change numeric; v_after numeric; v_out jsonb := '[]'::jsonb;
    v_dec smallint; v_active boolean;
BEGIN
    IF app_current_partner() IS NOT NULL OR NOT app_has_permission('stock', 'create') THEN
        RAISE EXCEPTION 'not permitted to record stock' USING ERRCODE = '42501';
    END IF;
    SELECT * INTO w FROM warehouse WHERE id = p_warehouse;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'warehouse not found' USING ERRCODE = 'STKNF';
    END IF;
    IF NOT w.is_active THEN
        RAISE EXCEPTION 'the warehouse is inactive' USING ERRCODE = 'STKWI';
    END IF;
    -- stock_record's key and order, so the two never deadlock and always serialise
    FOR r IN SELECT (x ->> 'product_id')::uuid AS product_id, (x ->> 'qty')::numeric AS qty
               FROM jsonb_array_elements(p_lines) x ORDER BY 1 LOOP
        PERFORM pg_advisory_xact_lock(hashtextextended(p_warehouse::text || r.product_id::text, 0));
        SELECT u.decimals, p.is_active INTO v_dec, v_active
          FROM product p JOIN uom u ON u.id = p.uom_id
         WHERE p.id = r.product_id AND p.deleted_at IS NULL;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'product % not found', r.product_id USING ERRCODE = 'STKNF';
        END IF;
        IF r.qty IS NULL OR r.qty < 0 OR r.qty > {STOCK_MAX} OR r.qty <> round(r.qty, v_dec) THEN
            RAISE EXCEPTION 'product % takes a count of 0 to {STOCK_MAX} with % decimal places',
                r.product_id, v_dec USING ERRCODE = 'STKPR';
        END IF;
        IF p_before IS NULL THEN
            v_base := stock_on_hand(p_warehouse, r.product_id);
        ELSE
            -- a correction after the count date and this count cannot both stand
            IF EXISTS (SELECT 1 FROM stock_movement m
                        WHERE m.warehouse_id = p_warehouse AND m.product_id = r.product_id
                          AND m.kind = 'adjustment' AND m.created_at >= p_before) THEN
                RAISE EXCEPTION 'product % was adjusted after the count date', r.product_id
                    USING ERRCODE = 'STKCL';
            END IF;
            SELECT COALESCE(sum(m.qty), 0) INTO v_base FROM stock_movement m
             WHERE m.warehouse_id = p_warehouse AND m.product_id = r.product_id
               AND m.created_at < p_before;
        END IF;
        v_change := r.qty - v_base;
        CONTINUE WHEN v_change = 0;
        IF v_change > 0 AND NOT v_active THEN
            RAISE EXCEPTION 'product % is inactive', r.product_id USING ERRCODE = 'STKPI';
        END IF;
        INSERT INTO stock_movement (warehouse_id, product_id, qty, kind, reference, note, created_by)
        VALUES (p_warehouse, r.product_id, v_change, 'adjustment', NULLIF(btrim(p_reference), ''),
                NULLIF(btrim(p_note), ''), v_me)
        RETURNING id INTO v_id;
        v_after := stock_on_hand(p_warehouse, r.product_id);
        v_out := v_out || jsonb_build_object('id', v_id, 'product_id', r.product_id, 'qty', v_change,
                                             'on_hand_after', v_after);
    END LOOP;
    RETURN v_out;
END $fn$"""


def _check(kinds: tuple[str, ...]) -> None:
    values = ", ".join(f"'{k}'" for k in kinds)
    op.execute("ALTER TABLE import_batch DROP CONSTRAINT import_batch_kind_check")
    op.execute(f"ALTER TABLE import_batch ADD CONSTRAINT import_batch_kind_check "
               f"CHECK (kind IN ({values}))")


def upgrade() -> None:
    _check(NEW)
    op.execute(STOCK_COUNT)
    # pg_default_acl is empty: a new function is PUBLIC until revoked (plan review)
    op.execute(f"REVOKE EXECUTE ON FUNCTION {SIGNATURE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO {APP_ROLE}")


def downgrade() -> None:
    # a stock batch would break the old check; it is history (085's pattern)
    op.execute("DELETE FROM import_batch WHERE kind = 'stock'")
    _check(OLD)
    op.execute(f"DROP FUNCTION {SIGNATURE}")
