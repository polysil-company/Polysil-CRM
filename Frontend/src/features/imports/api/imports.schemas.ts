import { z } from "zod";

/**
 * MSTR-007 · Excel import with column matching (FS-062). Contract: `backend/docs/api/imports.md`,
 * handover `excel-import.md`. One backend for four screens: partners, a draft price list's
 * rates, an order's or quotation's lines, and a warehouse's stock (MSTR-020, handover
 * `stock-import.md`).
 *
 * Every count and value arrives ready to show: the backend normalises the rows (a mobile as
 * 91XXXXXXXXXX, money with two decimals) and names what it looked up.
 */

export const IMPORT_KINDS = ["partners", "price_list_items", "lines", "stock"] as const;
export type ImportKind = (typeof IMPORT_KINDS)[number];

export const IMPORT_STATUSES = ["uploaded", "checked", "committed", "discarded"] as const;

/** `replace`: the file becomes the whole list. `merge`: rates not in the file stay. */
export const IMPORT_MODES = ["replace", "merge"] as const;
export type ImportMode = (typeof IMPORT_MODES)[number];

/**
 * MSTR-020 · How a stock sheet is read. `add`: it lists what came in, each row a receipt.
 * `count`: it lists what the warehouse holds, each row that differs an adjustment.
 */
export const STOCK_IMPORT_MODES = ["add", "count"] as const;
export type StockImportMode = (typeof STOCK_IMPORT_MODES)[number];

/** Field key to column index, 0-based into the headers. */
export type ImportMapping = Readonly<Record<string, number>>;

const mappingSchema = z.record(z.string(), z.number().int().nonnegative());

const fieldSchema = z.object({
  key: z.string().min(1),
  label: z.string().min(1),
  required: z.boolean(),
  help: z.string(),
});

export type ImportField = z.output<typeof fieldSchema>;

const lineWireSchema = z.object({
  row: z.number().int(),
  product_id: z.string().min(1),
  product: z.string(),
  qty: z.string(),
  discount_pct: z.string(),
  discount2_pct: z.string(),
  discount3_pct: z.string(),
});

/** A good row of a `lines` import, ready for the line editor. */
export interface ImportLine {
  readonly row: number;
  readonly productId: string;
  readonly product: string;
  readonly qty: string;
  readonly discounts: readonly [string, string, string];
}

const stockSummaryWireSchema = z.object({
  warehouse: z.object({ id: z.string().min(1), code: z.string(), name: z.string() }),
  mode: z.enum(STOCK_IMPORT_MODES),
  /** Written on every movement. */
  reference: z.string(),
  /** The count date, count mode only. */
  as_of: z.iso.date().nullable(),
  /** Rows that write a movement. */
  changes: z.number().int().nonnegative(),
  /** Count rows equal to the stock: nothing is written for them. */
  unchanged: z.number().int().nonnegative(),
  /** Rows that take stock down. */
  decreases: z.number().int().nonnegative(),
  /** Add only: rows whose product is below zero in the warehouse now. */
  below_zero: z.number().int().nonnegative(),
  /** Add only: receipts with this reference already exist in the warehouse. */
  earlier: z.object({ at: z.string(), by: z.string().nullable() }).nullable(),
  fingerprint: z.string(),
});

/** MSTR-020 · What a checked stock import will write. */
export interface StockImportSummary {
  readonly warehouse: { readonly id: string; readonly code: string; readonly name: string };
  readonly mode: StockImportMode;
  readonly reference: string;
  readonly asOf: string | null;
  readonly changes: number;
  readonly unchanged: number;
  readonly decreases: number;
  readonly belowZero: number;
  readonly earlier: { readonly at: string; readonly by: string | null } | null;
}

const checkWireSchema = z.object({
  total: z.number().int().nonnegative(),
  ok: z.number().int().nonnegative(),
  /** The true count, even when `error_rows` stops at 500. */
  errors: z.number().int().nonnegative(),
  error_rows: z.array(
    z.object({ row: z.number().int(), errors: z.record(z.string(), z.string()) }),
  ),
  preview: z.array(z.object({ row: z.number().int(), values: z.record(z.string(), z.unknown()) })),
  column_warnings: z.record(z.string(), z.string()),
  lines: z.array(lineWireSchema).nullable(),
  /** `stock` imports only (MSTR-020); absent for the others. */
  stock: stockSummaryWireSchema.nullish(),
});

export interface ImportCheck {
  readonly total: number;
  readonly ok: number;
  readonly errors: number;
  /** Each bad row (at most 500), in sheet order: field key to reason. */
  readonly errorRows: readonly { readonly row: number; readonly errors: Record<string, string> }[];
  /** The first 20 good rows as they will be saved: field key to a value to show. */
  readonly preview: readonly { readonly row: number; readonly values: Record<string, string> }[];
  /** Field key to a warning about the whole column. */
  readonly columnWarnings: Readonly<Record<string, string>>;
  /** `lines` imports only: every good row. */
  readonly lines: readonly ImportLine[] | null;
  /**
   * `stock` imports only. The preview then holds the first 20 rows that write a movement,
   * decreases first: `product`, `item_code`, `uom`, `qty`, `on_hand`, `change` and `after`.
   */
  readonly stock: StockImportSummary | null;
}

/** A preview value as text: the backend sends strings, numbers, booleans and nulls. */
function cellText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string" || typeof value === "number") return String(value);
  return JSON.stringify(value);
}

function toCheck(wire: z.output<typeof checkWireSchema>): ImportCheck {
  return {
    total: wire.total,
    ok: wire.ok,
    errors: wire.errors,
    errorRows: wire.error_rows,
    preview: wire.preview.map((row) => ({
      row: row.row,
      values: Object.fromEntries(
        Object.entries(row.values).map(([key, value]) => [key, cellText(value)]),
      ),
    })),
    columnWarnings: wire.column_warnings,
    lines:
      wire.lines?.map((line) => ({
        row: line.row,
        productId: line.product_id,
        product: line.product,
        qty: line.qty,
        discounts: [line.discount_pct, line.discount2_pct, line.discount3_pct],
      })) ?? null,
    stock:
      wire.stock === null || wire.stock === undefined
        ? null
        : {
            warehouse: wire.stock.warehouse,
            mode: wire.stock.mode,
            reference: wire.stock.reference,
            asOf: wire.stock.as_of,
            changes: wire.stock.changes,
            unchanged: wire.stock.unchanged,
            decreases: wire.stock.decreases,
            belowZero: wire.stock.below_zero,
            earlier: wire.stock.earlier,
          },
  };
}

const batchWireSchema = z.object({
  id: z.string().min(1),
  kind: z.enum(IMPORT_KINDS),
  status: z.enum(IMPORT_STATUSES),
  target_id: z.string().nullable(),
  file_name: z.string(),
  /** Null for a CSV. */
  sheet: z.string().nullable(),
  /** Every sheet in the workbook; empty for a CSV. */
  sheets: z.array(z.string()),
  header_row: z.number().int().positive(),
  row_count: z.number().int().nonnegative(),
  headers: z.array(z.string()),
  sample: z.array(z.array(z.string())),
  fields: z.array(fieldSchema),
  suggested_mapping: mappingSchema,
  mapping: mappingSchema.nullable(),
  check: checkWireSchema.nullable(),
  created_at: z.string(),
});

export type ImportBatchWire = z.input<typeof batchWireSchema>;
export type ImportCheckWire = z.input<typeof checkWireSchema>;

export interface ImportBatch {
  readonly id: string;
  readonly kind: ImportKind;
  readonly fileName: string;
  readonly sheet: string | null;
  readonly sheets: readonly string[];
  readonly headerRow: number;
  readonly rowCount: number;
  readonly headers: readonly string[];
  /** The first five rows, cell by cell. */
  readonly sample: readonly (readonly string[])[];
  readonly fields: readonly ImportField[];
  readonly suggestedMapping: ImportMapping;
}

export const importBatchSchema = z
  .object({ data: batchWireSchema })
  .transform(({ data }): ImportBatch => ({
    id: data.id,
    kind: data.kind,
    fileName: data.file_name,
    sheet: data.sheet,
    sheets: data.sheets,
    headerRow: data.header_row,
    rowCount: data.row_count,
    headers: data.headers,
    sample: data.sample,
    fields: data.fields,
    suggestedMapping: data.suggested_mapping,
  }));

export const importCheckSchema = z
  .object({ data: checkWireSchema })
  .transform(({ data }) => toCheck(data));

export const importCommitSchema = z
  .object({
    data: z.object({
      status: z.enum(IMPORT_STATUSES),
      /** Partners created, rates written, or stock movements written. */
      created: z.number().int().nonnegative(),
      skipped: z.number().int().nonnegative(),
      /** Stock rows that wrote nothing (and product rows that matched already). */
      unchanged: z.number().int().nonnegative().optional(),
      price_list_id: z.string().nullish(),
    }),
  })
  .transform(({ data }) => ({
    created: data.created,
    skipped: data.skipped,
    unchanged: data.unchanged ?? 0,
  }));

export type ImportCommitResult = z.output<typeof importCommitSchema>;

/** MSTR-020 · A stock import's options, sent with every check; the commit uses the last check's. */
export interface StockImportOptions {
  readonly warehouse_id: string;
  readonly stock_mode: StockImportMode;
  /** Blank: the backend writes "Import <file name>". */
  readonly reference: string | null;
  /** Count only: the day the count was taken, today or earlier. */
  readonly as_of: string | null;
}

/** POST /imports/{id}/check */
export interface ImportCheckRequest {
  readonly mapping: ImportMapping;
  readonly options?: { readonly mode: ImportMode } | StockImportOptions;
}
