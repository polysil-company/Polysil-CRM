import {
  type BoqTemplate,
  type BoqTemplateProduct,
  type BoqTemplateRequest,
  type BoqTemplateRowRequest,
  type QtyKind,
  type RowProblem,
  type TemplateBlock,
  type TemplateSystem,
  TEMPLATE_ROW_LIMIT,
} from "@/features/subsidy/api/boq-templates.schemas";

/**
 * SUBS-020 · The BOQ template editor's working copy: the head-unit rows and the field-unit rows,
 * each in order, sent as one list (head first) the way the backend numbers `rows[i]`.
 */

export const TEMPLATE_SYSTEM_LABELS: Readonly<Record<TemplateSystem, string>> = {
  drip: "Drip",
  mini_sprinkler: "Mini sprinkler",
};

export const BLOCK_LABELS: Readonly<Record<TemplateBlock, string>> = {
  head: "Head unit",
  field: "Field unit",
};

export const QTY_KIND_LABELS: Readonly<Record<QtyKind, string>> = {
  fixed: "Fixed",
  per_ha: "Per hectare",
  typed: "Typed each time",
};

/** The handover's words for a row fill would leave out. */
export const ROW_PROBLEM_LABELS: Readonly<Record<RowProblem, string>> = {
  inactive: "No longer sold",
  ineligible: "Not subsidy-eligible",
  wrong_block: "Now a head-unit item",
};

/** A field-unit product that moved to the head unit reads differently from the other way round. */
export function rowProblemLabel(problem: RowProblem, block: TemplateBlock): string {
  if (problem === "wrong_block" && block === "head") return "Now a field-unit item";
  return ROW_PROBLEM_LABELS[problem];
}

export interface DraftRow {
  readonly key: string;
  readonly product: BoqTemplateProduct;
  readonly qtyKind: QtyKind;
  /** "" while typed, or while the user hasn't entered it yet. */
  readonly qty: string;
  /** As the server last said; a new pick clears it. */
  readonly problem: RowProblem | null;
}

export interface TemplateDraft {
  readonly name: string;
  readonly systemType: TemplateSystem;
  /** Null: every state. */
  readonly stateId: string | null;
  readonly notes: string;
  readonly head: readonly DraftRow[];
  readonly field: readonly DraftRow[];
}

let keyCount = 0;

/** A key for a row the editor adds; rows keep it while they move. */
export function newRowKey(): string {
  keyCount += 1;
  return `row-${String(keyCount)}`;
}

export function emptyTemplateDraft(): TemplateDraft {
  return { name: "", systemType: "drip", stateId: null, notes: "", head: [], field: [] };
}

export function draftFromTemplate(template: BoqTemplate): TemplateDraft {
  const rowsOf = (block: TemplateBlock): DraftRow[] =>
    template.rows
      .filter((row) => row.block === block)
      .map((row) => ({
        key: row.id,
        product: row.product,
        qtyKind: row.qtyKind,
        qty: row.qty ?? "",
        problem: row.problem,
      }));
  return {
    name: template.name,
    systemType: template.systemType,
    stateId: template.state?.id ?? null,
    notes: template.notes,
    head: rowsOf("head"),
    field: rowsOf("field"),
  };
}

/** Why a product can't go in a block, as the backend would refuse it; null when it can. */
export function productProblem(
  product: Pick<BoqTemplateProduct, "active" | "subsidyEligible" | "quotationCategory">,
  block: TemplateBlock,
): RowProblem | null {
  if (!product.active) return "inactive";
  if (!product.subsidyEligible) return "ineligible";
  if (product.quotationCategory !== "both" && product.quotationCategory !== block) {
    return "wrong_block";
  }
  return null;
}

const DECIMAL = /^\d+(\.\d+)?$/;

/** What's wrong with a row's quantity, or null. Typed rows take none. */
export function qtyProblem(row: DraftRow): string | null {
  if (row.qtyKind === "typed") return null;
  const qty = row.qty.trim();
  if (qty === "") return "Enter the quantity.";
  if (!DECIMAL.test(qty) || Number(qty) <= 0) return "A number above 0.";
  if ((qty.split(".")[1]?.length ?? 0) > 3) return "At most three decimals.";
  if (row.qtyKind === "fixed" && row.product.decimals === 0 && !Number.isInteger(Number(qty))) {
    return `Whole ${row.product.uom} only.`;
  }
  return null;
}

export type DraftProblems = Readonly<Record<string, string>>;

/**
 * Every problem the editor can see before saving, keyed like the backend's fields: `name`,
 * `rows`, and `<row key>.qty` or `<row key>.product` for a row.
 */
export function draftProblems(draft: TemplateDraft): DraftProblems {
  const problems: Record<string, string> = {};
  const name = draft.name.trim();
  if (name.length < 2 || name.length > 120) problems.name = "2 to 120 characters.";
  if (draft.notes.length > 1000) problems.notes = "At most 1,000 characters.";
  const count = draft.head.length + draft.field.length;
  if (count === 0) problems.rows = "Add at least one product.";
  if (count > TEMPLATE_ROW_LIMIT) {
    problems.rows = `At most ${String(TEMPLATE_ROW_LIMIT)} rows in all.`;
  }
  for (const [block, rows] of [
    ["head", draft.head],
    ["field", draft.field],
  ] as const) {
    for (const row of rows) {
      const qty = qtyProblem(row);
      if (qty !== null) problems[`${row.key}.qty`] = qty;
      const problem = row.problem ?? productProblem(row.product, block);
      if (problem !== null) {
        problems[`${row.key}.product`] =
          `${rowProblemLabel(problem, block)}. Remove the row or pick another product.`;
      }
    }
  }
  return problems;
}

function rowRequest(row: DraftRow, block: TemplateBlock): BoqTemplateRowRequest {
  return {
    block,
    product_id: row.product.id,
    qty_kind: row.qtyKind,
    qty: row.qtyKind === "typed" ? null : row.qty.trim(),
  };
}

export function draftToRequest(draft: TemplateDraft): BoqTemplateRequest {
  return {
    name: draft.name.trim(),
    system_type: draft.systemType,
    state_territory_id: draft.stateId,
    notes: draft.notes.trim(),
    rows: [
      ...draft.head.map((row) => rowRequest(row, "head")),
      ...draft.field.map((row) => rowRequest(row, "field")),
    ],
  };
}

const ROW_FIELD = /^rows\[(\d+)\]\.(\w+)$/;

/**
 * The backend's 422 `fields` in the editor's keys: `rows[i].qty` becomes `<key>.qty`, and a
 * row's `product_id` or `block` becomes `<key>.product`. Other fields keep their names.
 */
export function mapServerFields(
  draft: TemplateDraft,
  fields: Readonly<Record<string, string>>,
): DraftProblems {
  const rows = [...draft.head, ...draft.field];
  const mapped: Record<string, string> = {};
  for (const [path, message] of Object.entries(fields)) {
    const match = ROW_FIELD.exec(path);
    const row = match === null ? undefined : rows[Number(match[1])];
    if (match === null || row === undefined) {
      mapped[path] = message;
      continue;
    }
    mapped[`${row.key}.${match[2] === "qty" ? "qty" : "product"}`] = message;
  }
  return mapped;
}

/** Move the row at `from` one place up (-1) or down (+1); the ends stay put. */
export function moveRow(
  rows: readonly DraftRow[],
  from: number,
  step: -1 | 1,
): readonly DraftRow[] {
  const to = from + step;
  const moving = rows[from];
  const other = rows[to];
  if (moving === undefined || other === undefined) return rows;
  const next = [...rows];
  next[from] = other;
  next[to] = moving;
  return next;
}
