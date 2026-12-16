import { http, HttpResponse } from "msw";
import { z } from "zod";

import {
  FILL_CROP_LIMIT,
  TEMPLATE_ROW_LIMIT,
  qtyKindSchema,
  templateBlockSchema,
  templateSystemSchema,
  type BoqTemplateSummaryWire,
  type BoqTemplateWire,
  type FillResultWire,
  type RowProblem,
  type TemplateBlock,
} from "@/features/subsidy/api/boq-templates.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { can } from "@/lib/auth/permissions";
import { readMockRole } from "@/lib/dev/mock-settings";
import { todayInIndia } from "@/lib/format";
import {
  MOCK_TEMPLATE_EDITOR,
  nextTemplateRowId,
  type MockBoqTemplate,
  type MockBoqTemplateRow,
} from "@/mocks/data/boq-templates";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import type { MockPriceList, MockProductRecord } from "@/mocks/data/products";
import { findMockTerritory, mockTerritoryLineage } from "@/mocks/data/territories";
import { mockDb } from "@/mocks/db";

import { applyScenario } from "./scenario";
import { errorResponse } from "./shared";

/**
 * SUBS-020, SUBS-021 · BOQ templates (FS-108), with the backend's rules: `masters.edit` writes
 * and sees retired templates, `subsidy.view` reads and fills; names are unique across retired
 * ones; a row's product must suit its block; and fill rounds per-hectare quantities up to the
 * unit, never turns a missing rate or quantity into 0, and says why with warnings.
 */

const permissions = (): ReturnType<typeof mockPermissionsFor> => mockPermissionsFor(readMockRole());
const mayEdit = (): boolean => can(permissions(), "masters", "edit");
const mayRead = (): boolean => mayEdit() || can(permissions(), "subsidy", "view");

const FORBIDDEN = (): Response => errorResponse(403, "forbidden", "Not permitted.");
const NOT_FOUND = (): Response => errorResponse(404, "not_found", "No such template.");

function invalid(fields: Record<string, string>): Response {
  return errorResponse(422, "validation_error", "Some fields need correcting.", fields);
}

const decimalText = z.union([z.string(), z.number()]).transform(String);

const rowSchema = z.object({
  block: templateBlockSchema,
  product_id: z.string().min(1),
  qty_kind: qtyKindSchema,
  qty: decimalText.nullable().default(null),
});

const templateBodySchema = z.object({
  name: z.string().trim().min(2, "2 to 120 characters").max(120, "2 to 120 characters"),
  system_type: templateSystemSchema,
  state_territory_id: z.string().min(1).nullable().default(null),
  notes: z.string().max(1000, "At most 1,000 characters").default(""),
  rows: z
    .array(rowSchema)
    .min(1, "Add at least one row")
    .max(TEMPLATE_ROW_LIMIT, `At most ${String(TEMPLATE_ROW_LIMIT)} rows`),
});

const putSchema = templateBodySchema.extend({ version: z.number().int() });

const fillSchema = z.object({
  crops: z.array(z.object({ area: decimalText })).min(1, "At least one crop block"),
  group_total_area: decimalText.nullable().default(null),
  quotation_id: z.string().min(1).nullable().default(null),
  place_of_supply_territory_id: z.string().min(1).nullable().default(null),
  scheme: z.string().nullable().default(null),
  as_of: z.iso.date().nullable().default(null),
  chosen_price_list_id: z.string().nullable().default(null),
});

function fieldsOf(error: z.ZodError): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const issue of error.issues) {
    const path = issue.path
      .map((part, index) =>
        typeof part === "number"
          ? `[${String(part)}]`
          : index === 0
            ? String(part)
            : `.${String(part)}`,
      )
      .join("");
    fields[path || "body"] = issue.message;
  }
  return fields;
}

const DECIMAL = /^\d+(\.\d+)?$/;
const placesOf = (value: string): number => value.split(".")[1]?.length ?? 0;

/** Round up to `places` decimals, as the backend's ROUND_CEILING does. */
function roundUp(value: number, places: number): number {
  const scale = 10 ** places;
  return Math.ceil(value * scale - 1e-9) / scale;
}

function productOf(id: string): MockProductRecord | undefined {
  return mockDb.products.find((product) => product.id === id);
}

function fitsBlock(product: MockProductRecord, block: TemplateBlock): boolean {
  return product.quotation_category === "both" || product.quotation_category === block;
}

function problemOf(
  product: MockProductRecord | undefined,
  block: TemplateBlock,
): RowProblem | null {
  if (product === undefined || !product.is_active) return "inactive";
  if (!product.is_subsidy_eligible) return "ineligible";
  return fitsBlock(product, block) ? null : "wrong_block";
}

function stateRef(id: string | null): { id: string; name: string } | null {
  if (id === null) return null;
  const territory = findMockTerritory(id);
  return territory === undefined ? null : { id: territory.id, name: territory.name };
}

function stateIdOf(territoryId: string): string | null {
  return mockTerritoryLineage(territoryId).find((item) => item.level === "state")?.id ?? null;
}

function headOf(template: MockBoqTemplate): Omit<BoqTemplateWire, "rows"> {
  return {
    id: template.id,
    name: template.name,
    system_type: template.system_type,
    state: stateRef(template.state_territory_id),
    notes: template.notes,
    is_active: template.is_active,
    version: template.version,
    updated_at: template.updated_at,
    // Field officers can't read staff names.
    updated_by:
      template.updated_by === null
        ? null
        : {
            id: template.updated_by.id,
            full_name: can(permissions(), "users", "view") ? template.updated_by.full_name : null,
          },
  };
}

function toSummary(template: MockBoqTemplate): BoqTemplateSummaryWire {
  return {
    ...headOf(template),
    rows: {
      head: template.rows.filter((row) => row.block === "head").length,
      field: template.rows.filter((row) => row.block === "field").length,
    },
  };
}

function toDetail(template: MockBoqTemplate): BoqTemplateWire {
  return {
    ...headOf(template),
    rows: template.rows.map((row, index) => {
      const product = productOf(row.product_id);
      return {
        id: row.id,
        position: index + 1,
        block: row.block,
        product: {
          id: row.product_id,
          description: product?.description ?? "Unknown product",
          uom: product?.uom ?? "",
          decimals: product?.uom_decimals ?? 0,
          quotation_category: product?.quotation_category ?? "field",
          is_active: product?.is_active ?? false,
          is_subsidy_eligible: product?.is_subsidy_eligible ?? false,
        },
        qty_kind: row.qty_kind,
        qty: row.qty,
        problem: problemOf(product, row.block),
      };
    }),
  };
}

function findTemplate(id: string): MockBoqTemplate | undefined {
  return mockDb.boqTemplates.find((template) => template.id === id);
}

/** A template a reader may open: retired ones only for head office. */
function readable(id: string): MockBoqTemplate | Response {
  const template = findTemplate(id);
  if (template === undefined || (!template.is_active && !mayEdit())) return NOT_FOUND();
  return template;
}

type CheckedBody = z.output<typeof templateBodySchema>;

/** The backend's checks on a template, past the schema. */
function checkTemplate(body: CheckedBody, exceptId: string | null): Response | null {
  if (
    body.state_territory_id !== null &&
    findMockTerritory(body.state_territory_id)?.level !== "state"
  ) {
    return invalid({ state_territory_id: "Pick a state, or every state." });
  }
  const fields: Record<string, string> = {};
  body.rows.forEach((row, index) => {
    const at = `rows[${String(index)}]`;
    const product = productOf(row.product_id);
    if (product === undefined) {
      fields[`${at}.product_id`] = "No such product.";
      return;
    }
    if (!product.is_active) fields[`${at}.product_id`] = "This product is no longer sold.";
    else if (!product.is_subsidy_eligible) fields[`${at}.product_id`] = "Not subsidy-eligible.";
    else if (!fitsBlock(product, row.block)) {
      fields[`${at}.product_id`] =
        row.block === "head" ? "Not a head-unit item." : "A head-unit item, not a field one.";
    }
    if (row.qty_kind === "typed") {
      if (row.qty !== null) fields[`${at}.qty`] = "Leave it blank for a typed row.";
      return;
    }
    if (row.qty === null) {
      fields[`${at}.qty`] = "Enter the quantity.";
      return;
    }
    if (!DECIMAL.test(row.qty) || Number(row.qty) <= 0) {
      fields[`${at}.qty`] = "Above 0.";
    } else if (placesOf(row.qty) > 3) {
      fields[`${at}.qty`] = "At most three decimals.";
    } else if (
      row.qty_kind === "fixed" &&
      placesOf(row.qty) > product.uom_decimals &&
      Number(row.qty) % 1 !== 0
    ) {
      fields[`${at}.qty`] = `Whole ${product.uom} only.`;
    }
  });
  if (Object.keys(fields).length > 0) return invalid(fields);
  const name = body.name.trim().toLowerCase();
  if (
    mockDb.boqTemplates.some(
      (template) => template.id !== exceptId && template.name.trim().toLowerCase() === name,
    )
  ) {
    return errorResponse(409, "name_taken", "A template with this name exists.", {
      name: "A template with this name exists (it may be retired).",
    });
  }
  return null;
}

function toRows(rows: CheckedBody["rows"]): MockBoqTemplateRow[] {
  return rows.map((row) => ({
    id: nextTemplateRowId(),
    block: row.block,
    product_id: row.product_id,
    qty_kind: row.qty_kind,
    qty: row.qty_kind === "typed" ? null : row.qty,
  }));
}

function stamp(template: MockBoqTemplate): void {
  template.updated_at = new Date().toISOString();
  template.updated_by = MOCK_TEMPLATE_EDITOR;
}

/** Most crop blocks this template fills within the calculator's 200 lines, at most ten. */
function maxCrops(template: MockBoqTemplate): number {
  const head = template.rows.filter((row) => row.block === "head").length;
  const field = template.rows.filter((row) => row.block === "field").length;
  if (field === 0) return FILL_CROP_LIMIT;
  return Math.min(FILL_CROP_LIMIT, Math.floor((TEMPLATE_ROW_LIMIT - head) / field));
}

function inForce(list: MockPriceList, on: string): boolean {
  return (
    list.is_active &&
    list.status === "published" &&
    list.effective_from <= on &&
    (list.effective_to === null || list.effective_to > on)
  );
}

/** The subsidy (or general) list in force for a state; a state's own list first. */
function listFor(stateId: string | null, on: string, chosen: string | null): MockPriceList | null {
  if (chosen !== null) return mockDb.priceLists.find((list) => list.id === chosen) ?? null;
  const usable = mockDb.priceLists.filter(
    (list) =>
      inForce(list, on) &&
      (list.sales_type === undefined ||
        list.sales_type === null ||
        list.sales_type === "subsidised") &&
      (list.state_territory === null || list.state_territory.id === stateId),
  );
  return usable.find((list) => list.state_territory !== null) ?? usable[0] ?? null;
}

const SKIPPED: Readonly<Record<RowProblem, string>> = {
  inactive: "is no longer sold",
  ineligible: "is not eligible for subsidy",
  wrong_block: "now belongs in the other block",
};

type Line = FillResultWire["head_lines"][number];
type Warning = FillResultWire["warnings"][number];

interface FillContext {
  readonly list: MockPriceList | null;
  readonly warnings: Warning[];
}

function lineFor(
  row: MockBoqTemplateRow,
  product: MockProductRecord,
  area: number,
  path: string,
  context: FillContext,
): Line {
  const rate = context.list?.rates.get(product.id);
  if (context.list !== null && rate === undefined) {
    context.warnings.push({
      code: "no_rate",
      message: "No rate on the price list. Type it.",
      path: `${path}.rate`,
      row_id: row.id,
    });
  } else if (context.list?.is_provisional === true) {
    context.warnings.push({
      code: "provisional_rate",
      message: "Provisional rate",
      path: `${path}.rate`,
      row_id: row.id,
    });
  }
  let qty: string | null = null;
  if (row.qty !== null && row.qty_kind !== "typed") {
    const raw = row.qty_kind === "per_ha" ? Number(row.qty) * area : Number(row.qty);
    const rounded = roundUp(raw, product.uom_decimals);
    if (row.qty_kind === "fixed" && rounded !== Number(row.qty)) {
      context.warnings.push({
        code: "qty_rounded",
        message: "Quantity rounded up to a whole unit",
        path: `${path}.qty`,
        row_id: row.id,
      });
    }
    qty = rounded.toFixed(product.uom_decimals);
  }
  return {
    row_id: row.id,
    product_id: product.id,
    description: product.description,
    uom: product.uom,
    rate: rate === undefined ? null : Number(rate).toFixed(4),
    qty,
    qty_kind: row.qty_kind,
    price_list_id: rate === undefined ? null : (context.list?.id ?? null),
  };
}

const base = (rest = ""): string => buildApiUrl(`/subsidy/boq-templates${rest}`);

export const boqTemplateHandlers = [
  http.get(base(), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayRead()) return FORBIDDEN();
    const query = new URL(request.url).searchParams;
    const includeRetired = query.get("include_retired") === "true";
    if (includeRetired && !mayEdit()) return FORBIDDEN();
    const system = query.get("system_type");
    const territory = query.get("state_territory_id");
    const state = territory === null ? null : stateIdOf(territory);
    if (territory !== null && state === null) {
      return invalid({ state_territory_id: "Not a state or a territory under one." });
    }
    const rows = mockDb.boqTemplates
      .filter(
        (template) =>
          (includeRetired || template.is_active) &&
          (system === null || template.system_type === system) &&
          (state === null ||
            template.state_territory_id === null ||
            template.state_territory_id === state),
      )
      .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name))
      .map(toSummary);
    return HttpResponse.json({ data: rows });
  }),

  http.post(base(), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayEdit()) return FORBIDDEN();
    const parsed = templateBodySchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const refused = checkTemplate(parsed.data, null);
    if (refused !== null) return refused;
    const template: MockBoqTemplate = {
      id: crypto.randomUUID(),
      name: parsed.data.name,
      system_type: parsed.data.system_type,
      state_territory_id: parsed.data.state_territory_id,
      notes: parsed.data.notes,
      is_active: true,
      version: 1,
      rows: toRows(parsed.data.rows),
      updated_at: new Date().toISOString(),
      updated_by: MOCK_TEMPLATE_EDITOR,
    };
    mockDb.boqTemplates.push(template);
    return HttpResponse.json({ data: toDetail(template) }, { status: 201 });
  }),

  http.get(base("/:id"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayRead()) return FORBIDDEN();
    const template = readable(String(params.id));
    if (template instanceof Response) return template;
    return HttpResponse.json({ data: toDetail(template) });
  }),

  http.put(base("/:id"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayEdit()) return FORBIDDEN();
    const template = findTemplate(String(params.id));
    if (template === undefined) return NOT_FOUND();
    const parsed = putSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    if (!template.is_active) {
      return errorResponse(409, "template_retired", "Restore the template before editing it.");
    }
    if (parsed.data.version !== template.version) {
      return errorResponse(
        409,
        "stale_version",
        "Someone changed this template since you read it.",
      );
    }
    if (parsed.data.system_type !== template.system_type) {
      return invalid({ system_type: "The system cannot change." });
    }
    const refused = checkTemplate(parsed.data, template.id);
    if (refused !== null) return refused;
    template.name = parsed.data.name;
    template.state_territory_id = parsed.data.state_territory_id;
    template.notes = parsed.data.notes;
    template.rows = toRows(parsed.data.rows);
    template.version += 1;
    stamp(template);
    return HttpResponse.json({ data: toDetail(template) });
  }),

  ...(["retire", "restore"] as const).map((action) =>
    http.post(base(`/:id/${action}`), async ({ params }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      if (!mayEdit()) return FORBIDDEN();
      const template = findTemplate(String(params.id));
      if (template === undefined) return NOT_FOUND();
      const active = action === "restore";
      if (template.is_active !== active) {
        template.is_active = active;
        template.version += 1;
        stamp(template);
      }
      return HttpResponse.json({ data: toDetail(template) });
    }),
  ),

  http.post(base("/:id/fill"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!can(permissions(), "subsidy", "view")) return FORBIDDEN();
    const template = findTemplate(String(params.id));
    if (template === undefined || (!template.is_active && !mayEdit())) return NOT_FOUND();
    if (!template.is_active) {
      return errorResponse(409, "template_retired", "This template was retired.");
    }
    const parsed = fillSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;

    const most = maxCrops(template);
    if (body.crops.length > most) {
      return invalid({ crops: `This template fills at most ${String(most)} crop blocks.` });
    }
    const areaFields: Record<string, string> = {};
    body.crops.forEach((crop, index) => {
      if (!DECIMAL.test(crop.area) || Number(crop.area) <= 0 || placesOf(crop.area) > 3) {
        areaFields[`crops[${String(index)}].area`] = "Above 0, at most three decimals.";
      }
    });
    if (Object.keys(areaFields).length > 0) return invalid(areaFields);
    const cropTotal = body.crops.reduce((sum, crop) => sum + Number(crop.area), 0);
    if (body.group_total_area !== null && Number(body.group_total_area) + 1e-9 < cropTotal) {
      return invalid({ group_total_area: "At least the total of the crops." });
    }

    const today = todayInIndia();
    let place: string;
    let schemeCode: string | null = body.scheme;
    let asOf = body.as_of ?? today;
    let chosen = body.chosen_price_list_id;
    if (body.quotation_id !== null) {
      if (
        body.place_of_supply_territory_id !== null ||
        body.scheme !== null ||
        body.as_of !== null ||
        body.chosen_price_list_id !== null
      ) {
        return invalid({ quotation_id: "Send the quotation, or the place of supply, not both." });
      }
      const quotation = mockDb.quotations.find((item) => item.id === body.quotation_id);
      if (quotation === undefined || quotation.sales_type !== "subsidised") {
        return invalid({ quotation_id: "Not a subsidised quotation." });
      }
      const lead = mockDb.leads.find((item) => item.id === quotation.lead?.id);
      if (lead !== undefined && lead.mis_system !== template.system_type) {
        return invalid({ system_type: "This template is for another system than the lead's." });
      }
      place = quotation.place_of_supply.territory.id;
      asOf = quotation.price_effective_date;
      chosen = quotation.chosen_price_list?.id ?? null;
      schemeCode = null;
    } else if (body.place_of_supply_territory_id === null) {
      return invalid({ place_of_supply_territory_id: "Required without a quotation." });
    } else {
      place = body.place_of_supply_territory_id;
    }
    if (asOf > today) return invalid({ as_of: "Not in the future." });
    const state = stateIdOf(place);
    if (state === null) return invalid({ place_of_supply_territory_id: "Not under a state." });
    if (chosen !== null && mockDb.priceLists.every((list) => list.id !== chosen)) {
      return invalid({ chosen_price_list_id: "price_list_not_applicable" });
    }

    const warnings: Warning[] = [];
    const scheme =
      schemeCode === null
        ? mockDb.subsidySchemes.find((item) => item.is_active && item.state_territory_id === state)
        : mockDb.subsidySchemes.find((item) => item.code === schemeCode);
    if (scheme === undefined) {
      warnings.push({ code: "no_scheme", message: "No subsidy scheme covers this state." });
    }
    if (template.state_territory_id !== null && template.state_territory_id !== state) {
      warnings.push({
        code: "template_other_state",
        message: "This template is for another state",
      });
    }
    const list = listFor(state, asOf, chosen);
    if (list === null) {
      warnings.push({
        code: "no_price_list",
        message: "No price list in force for this state. Type the rates.",
      });
    }
    const context: FillContext = { list, warnings };

    const usable: { row: MockBoqTemplateRow; product: MockProductRecord }[] = [];
    for (const row of template.rows) {
      const product = productOf(row.product_id);
      const problem = problemOf(product, row.block);
      if (problem !== null || product === undefined) {
        const reason = problem ?? "inactive";
        warnings.push({
          code: "row_skipped",
          message: `${product?.description ?? "A product"} ${SKIPPED[reason]}, so it was left out.`,
          row_id: row.id,
          reason,
        });
        continue;
      }
      usable.push({ row, product });
    }
    const headArea = body.group_total_area === null ? cropTotal : Number(body.group_total_area);
    const headLines = usable
      .filter(({ row }) => row.block === "head")
      .map(({ row, product }, index) =>
        lineFor(row, product, headArea, `head_lines[${String(index)}]`, context),
      );
    const crops = body.crops.map((crop, cropIndex) => ({
      area: Number(crop.area).toFixed(3),
      lines: usable
        .filter(({ row }) => row.block === "field")
        .map(({ row, product }, index) =>
          lineFor(
            row,
            product,
            Number(crop.area),
            `crops[${String(cropIndex)}].lines[${String(index)}]`,
            context,
          ),
        ),
    }));

    const data: FillResultWire = {
      template: { id: template.id, name: template.name, version: template.version },
      scheme:
        scheme === undefined ? null : { code: scheme.code, system_type: template.system_type },
      head_lines: headLines,
      crops,
      price_lists:
        list === null
          ? []
          : [
              {
                id: list.id,
                name: list.name,
                sales_type: list.sales_type ?? null,
                is_provisional: list.is_provisional,
              },
            ],
      warnings,
    };
    return HttpResponse.json({ data });
  }),
];
