import { z } from "zod";

/**
 * SUBS-020, SUBS-021 · BOQ templates (FS-108, `backend/docs/handover/boq-templates.md`, API
 * `backend/docs/api/boq-templates.md`). Head office keeps named product lists per system; a
 * co-ordinator fills one into the calculator's head-unit and field-unit lines, with rates from
 * the price list in force and quantities from the areas.
 */

/** Sprinkler derives its own lines, so it has no templates. */
export const TEMPLATE_SYSTEMS = ["drip", "mini_sprinkler"] as const;
export const templateSystemSchema = z.enum(TEMPLATE_SYSTEMS);
export type TemplateSystem = z.infer<typeof templateSystemSchema>;

/** `head`: the head unit, filled once. `field`: the field unit, filled in every crop block. */
export const TEMPLATE_BLOCKS = ["head", "field"] as const;
export const templateBlockSchema = z.enum(TEMPLATE_BLOCKS);
export type TemplateBlock = z.infer<typeof templateBlockSchema>;

/** `fixed`: the same every time. `per_ha`: this many per hectare. `typed`: left blank. */
export const QTY_KINDS = ["fixed", "per_ha", "typed"] as const;
export const qtyKindSchema = z.enum(QTY_KINDS);
export type QtyKind = z.infer<typeof qtyKindSchema>;

/** Why fill would leave a row out: no longer sold, not subsidy-eligible, or now in the other block. */
export const ROW_PROBLEMS = ["inactive", "ineligible", "wrong_block"] as const;
export const rowProblemSchema = z.enum(ROW_PROBLEMS);
export type RowProblem = z.infer<typeof rowProblemSchema>;

/** Most rows a template takes, and most crop blocks a fill takes (the calculator's limits). */
export const TEMPLATE_ROW_LIMIT = 200;
export const FILL_CROP_LIMIT = 10;

const refSchema = z.object({ id: z.string().min(1), name: z.string() });

const personSchema = z
  .object({ id: z.string().min(1), full_name: z.string().nullable() })
  .transform((wire) => ({ id: wire.id, fullName: wire.full_name }));

const templateHeadWire = {
  id: z.string().min(1),
  name: z.string(),
  system_type: templateSystemSchema,
  /** Null: every state. */
  state: refSchema.nullable(),
  notes: z.string(),
  is_active: z.boolean(),
  version: z.number().int(),
  updated_at: z.iso.datetime({ offset: true }),
  updated_by: personSchema.nullable(),
};

const templateProductSchema = z
  .object({
    id: z.string().min(1),
    description: z.string(),
    uom: z.string(),
    /** The unit's decimals: 0 for NOS, 3 for HA and MTR. */
    decimals: z.number().int().nonnegative(),
    quotation_category: z.string(),
    is_active: z.boolean(),
    is_subsidy_eligible: z.boolean(),
  })
  .transform((wire) => ({
    id: wire.id,
    description: wire.description,
    uom: wire.uom,
    decimals: wire.decimals,
    quotationCategory: wire.quotation_category,
    active: wire.is_active,
    subsidyEligible: wire.is_subsidy_eligible,
  }));

const templateRowSchema = z
  .object({
    id: z.string().min(1),
    position: z.number().int(),
    block: templateBlockSchema,
    product: templateProductSchema,
    qty_kind: qtyKindSchema,
    /** Null exactly when typed. */
    qty: z.string().nullable(),
    problem: rowProblemSchema.nullable(),
  })
  .transform((wire) => ({
    id: wire.id,
    position: wire.position,
    block: wire.block,
    product: wire.product,
    qtyKind: wire.qty_kind,
    qty: wire.qty,
    problem: wire.problem,
  }));

export type BoqTemplateRow = z.output<typeof templateRowSchema>;
export type BoqTemplateProduct = BoqTemplateRow["product"];

const templateSummaryWireSchema = z.object({
  ...templateHeadWire,
  rows: z.object({ head: z.number().int().nonnegative(), field: z.number().int().nonnegative() }),
});

const templateWireSchema = z.object({ ...templateHeadWire, rows: z.array(templateRowSchema) });

export type BoqTemplateSummaryWire = z.input<typeof templateSummaryWireSchema>;
export type BoqTemplateWire = z.input<typeof templateWireSchema>;

interface TemplateHead {
  readonly id: string;
  readonly name: string;
  readonly systemType: TemplateSystem;
  readonly state: { readonly id: string; readonly name: string } | null;
  readonly notes: string;
  readonly active: boolean;
  readonly version: number;
  readonly updatedAt: string;
  readonly updatedBy: { readonly id: string; readonly fullName: string | null } | null;
}

function toHead(
  wire: z.output<typeof templateSummaryWireSchema | typeof templateWireSchema>,
): TemplateHead {
  return {
    id: wire.id,
    name: wire.name,
    systemType: wire.system_type,
    state: wire.state,
    notes: wire.notes,
    active: wire.is_active,
    version: wire.version,
    updatedAt: wire.updated_at,
    updatedBy: wire.updated_by,
  };
}

export interface BoqTemplateSummary extends TemplateHead {
  readonly rowCounts: { readonly head: number; readonly field: number };
}

export interface BoqTemplate extends TemplateHead {
  readonly rows: readonly BoqTemplateRow[];
}

/** SUBS-020 · GET /subsidy/boq-templates. */
export const boqTemplateListSchema = z
  .object({ data: z.array(templateSummaryWireSchema) })
  .transform(({ data }): BoqTemplateSummary[] =>
    data.map((wire) => ({ ...toHead(wire), rowCounts: wire.rows })),
  );

/** SUBS-020 · One template with its rows in order: GET, POST, PUT, retire and restore. */
export const boqTemplateSchema = z
  .object({ data: templateWireSchema })
  .transform(({ data }): BoqTemplate => ({ ...toHead(data), rows: data.rows }));

export interface BoqTemplateListParams {
  readonly systemType?: TemplateSystem;
  /** A state or any territory under one: that state's templates and the all-states ones. */
  readonly stateTerritoryId?: string;
  /** Head office only (`masters.edit`). */
  readonly includeRetired?: boolean;
}

/** One row as the editor sends it. `qty` is null exactly when `typed`. */
export interface BoqTemplateRowRequest {
  readonly block: TemplateBlock;
  readonly product_id: string;
  readonly qty_kind: QtyKind;
  readonly qty: string | null;
}

/** POST /subsidy/boq-templates. */
export interface BoqTemplateRequest {
  readonly name: string;
  readonly system_type: TemplateSystem;
  /** A state, or null for every state. */
  readonly state_territory_id: string | null;
  readonly notes: string;
  readonly rows: readonly BoqTemplateRowRequest[];
}

/** PUT /subsidy/boq-templates/{id}: the whole template, with the version read. */
export interface BoqTemplatePutRequest extends BoqTemplateRequest {
  readonly version: number;
}

// ── fill (SUBS-021) ──────────────────────────────────────────────────────────────

/**
 * POST /subsidy/boq-templates/{id}/fill. Send either `quotation_id` or the place-of-supply
 * fields, never both.
 */
export type FillRequest = {
  readonly crops: readonly { readonly area: string }[];
  readonly group_total_area: string | null;
} & (
  | { readonly quotation_id: string }
  | {
      readonly place_of_supply_territory_id: string;
      readonly scheme: string | null;
      readonly as_of: string | null;
      readonly chosen_price_list_id: string | null;
    }
);

const fillLineSchema = z
  .object({
    row_id: z.string().min(1),
    product_id: z.string().min(1),
    description: z.string(),
    uom: z.string(),
    /** Null: no rate on any list in force. Type it; never default to 0. */
    rate: z.string().nullable(),
    /** Null: a typed row. Type it; never default to 0. */
    qty: z.string().nullable(),
    qty_kind: qtyKindSchema,
    price_list_id: z.string().nullable(),
  })
  .transform((wire) => ({
    rowId: wire.row_id,
    productId: wire.product_id,
    description: wire.description,
    uom: wire.uom,
    rate: wire.rate,
    qty: wire.qty,
    qtyKind: wire.qty_kind,
    priceListId: wire.price_list_id,
  }));

export type FillLine = z.output<typeof fillLineSchema>;

const fillWarningSchema = z
  .object({
    code: z.string().min(1),
    message: z.string(),
    /** A line's warning: `head_lines[j].rate`, `crops[i].lines[j].qty`. */
    path: z.string().nullish(),
    row_id: z.string().nullish(),
    reason: rowProblemSchema.nullish(),
  })
  .transform((wire) => ({
    code: wire.code,
    message: wire.message,
    path: wire.path ?? null,
    rowId: wire.row_id ?? null,
    reason: wire.reason ?? null,
  }));

export type FillWarning = z.output<typeof fillWarningSchema>;

const fillWireSchema = z.object({
  template: z.object({ id: z.string().min(1), name: z.string(), version: z.number().int() }),
  /** Null when no scheme covers the state. */
  scheme: z.object({ code: z.string(), system_type: templateSystemSchema }).nullable(),
  head_lines: z.array(fillLineSchema),
  crops: z.array(z.object({ area: z.string(), lines: z.array(fillLineSchema) })),
  price_lists: z.array(
    z
      .object({
        id: z.string().min(1),
        name: z.string(),
        sales_type: z.string().nullable(),
        is_provisional: z.boolean(),
      })
      .transform((wire) => ({
        id: wire.id,
        name: wire.name,
        salesType: wire.sales_type,
        provisional: wire.is_provisional,
      })),
  ),
  warnings: z.array(fillWarningSchema),
});

export type FillResultWire = z.input<typeof fillWireSchema>;

export const fillResultSchema = z.object({ data: fillWireSchema }).transform(({ data }) => ({
  template: data.template,
  scheme:
    data.scheme === null ? null : { code: data.scheme.code, systemType: data.scheme.system_type },
  headLines: data.head_lines,
  crops: data.crops,
  priceLists: data.price_lists,
  warnings: data.warnings,
}));

export type FillResult = z.output<typeof fillResultSchema>;
