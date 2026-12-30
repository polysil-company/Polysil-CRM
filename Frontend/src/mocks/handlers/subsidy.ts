import { http, HttpResponse } from "msw";
import { z } from "zod";

import {
  systemTypeSchema,
  type BlockKey,
  type BlocksWire,
  type CalculateResponseWire,
  type SubsidyConfigWire,
  type SystemType,
  type UnitCostDate,
} from "@/features/subsidy/api/subsidy.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { readMockRole } from "@/lib/dev/mock-settings";
import { todayInIndia } from "@/lib/format";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import {
  MOCK_FORMULA_VERSION,
  MOCK_SPRINKLER_AREAS,
  MOCK_SPRINKLER_COMPONENTS,
  MOCK_SPRINKLER_NOZZLE_RATE,
  MOCK_OLDER_SEVEN_YEAR,
  MOCK_SUBSIDY_AS_OF,
  MOCK_UNIT_COST_DATES,
  MOCK_SUBSIDY_CATEGORIES,
  MOCK_SUBSIDY_CROPS,
  MOCK_SUBSIDY_PARAMETERS,
} from "@/mocks/data/subsidy";

import { applyScenario } from "./scenario";
import { errorResponse } from "./shared";
import { missingFor, mockMasters, readActiveScheme } from "./subsidy-readiness";

/**
 * SUBS-002, SUBS-003 · The subsidy calculation and its lookups. The mock's arithmetic is a
 * plausible stand-in with the same shape — blocks, unit cost, eight categories, warnings — and
 * the backend's refusals; the real figures come only from the backend's engine. Another state's
 * scheme (SUBS-014) reads its own masters, and refuses to calculate until they are complete.
 */

const DEFAULT_SCHEME = "GGRC";

function inForceToday(row: { effective_from: string; effective_to: string | null }): boolean {
  const today = todayInIndia();
  return row.effective_from <= today && (row.effective_to === null || row.effective_to > today);
}

const SEVEN_YEAR_MIN = 0.2;
const SEVEN_YEAR_MAX = 5;
const SEVEN_YEAR_SPACING_FLOOR = 1.2;
const MAX_TABLE_SPACING = 10;

function mayView(): boolean {
  return mockPermissionsFor(readMockRole()).some(
    (permission) => permission.module === "subsidy" && permission.actions.includes("view"),
  );
}

const SYSTEMS: readonly {
  systemType: SystemType;
  hasHeadUnit: boolean;
  supportsGroup: boolean;
  cropCountMax: number;
}[] = [
  { systemType: "drip", hasHeadUnit: true, supportsGroup: true, cropCountMax: 2 },
  { systemType: "mini_sprinkler", hasHeadUnit: true, supportsGroup: true, cropCountMax: 1 },
  { systemType: "sprinkler", hasHeadUnit: false, supportsGroup: false, cropCountMax: 1 },
];

/** Unit cost per hectare at a lateral spacing, before the area scales it. */
const BASE_RATE: Readonly<Record<SystemType, number>> = {
  drip: 160_000,
  mini_sprinkler: 120_000,
  sprinkler: 30_000,
};

const decimal = (places: number): z.ZodType<string> =>
  z
    .string()
    .regex(/^\d+(\.\d+)?$/)
    .refine((value) => (value.split(".")[1]?.length ?? 0) <= places, {
      message: `at most ${String(places)} decimals`,
    });

const lineSchema = z.strictObject({
  description: z.string().trim().min(1).max(300),
  uom: z.string().trim().min(1).max(20),
  // FS-056: a line's rate carries paise per metre.
  rate: decimal(4),
  qty: decimal(3),
  // SUBS-021: the catalogue row a BOQ template filled it from. The backend refuses unknown keys.
  product_id: z.uuid().optional(),
  // SUBS-025: which group of Rajasthan's printed quotation the item is in; no figure reads it.
  section: z.enum(["carrier", "distribution", "other"]).optional(),
});

const requestSchema = z.object({
  scheme: z.string().max(30).optional(),
  system_type: systemTypeSchema,
  unit_cost_as_of: z.iso.date().optional(),
  crops: z
    .array(
      z.object({
        crop: z.string().nullable(),
        inter_crop: z.string().nullable(),
        area: decimal(3),
        crop_spacing: z.string().max(60),
        lateral_spacing: decimal(2),
        lines: z.array(lineSchema).max(200),
      }),
    )
    .min(1),
  head_lines: z.array(lineSchema).max(200).optional(),
  sump: z.object({ rate_per_ha: decimal(2) }).optional(),
  group_total_area: decimal(3).optional(),
  installation_rate_per_ha: decimal(2).optional(),
  nozzle: z.enum(["plastic", "brass"]).optional(),
  pipe_size_mm: z.union([z.literal(63), z.literal(75), z.literal(90), z.literal(110)]).optional(),
  spacing_label: z.string().optional(),
  hydrocyclone_m3: z.number().nonnegative().optional(),
  gravel_filter_m3: z.number().nonnegative().optional(),
  head_unit_existing: z.boolean().optional(),
  pvc_existing: z.boolean().optional(),
  // SUBS-026: the farmer's own pipes; the backend refuses unknown keys.
  existing_pvc: z
    .array(
      z.strictObject({
        size_mm: z.number().int().min(16).max(500),
        qty: decimal(2),
        rate: decimal(2),
      }),
    )
    .max(20)
    .optional(),
  guided_cost: decimal(2).optional(),
  fittings_amount: decimal(2).optional(),
});

export type CalculateBody = z.infer<typeof requestSchema>;

/**
 * The extra inputs each state's scheme asks for, by system, as the backend's config lists
 * them (`state-subsidy-formulas.md`, `andhra-pradesh-subsidy.md`). Gujarat asks for none. A
 * scheme set up in the mock under one of these codes gets them.
 */
const SCHEME_INPUTS_BY_CODE: Readonly<Record<string, Partial<Record<string, readonly string[]>>>> =
  {
    CG: { drip: ["spacing_label"], sprinkler: ["pipe_size_mm"] },
    RJ: {
      drip: [
        "spacing_label",
        "hydrocyclone_m3",
        "gravel_filter_m3",
        "head_unit_existing",
        "pvc_existing",
      ],
      mini_sprinkler: [
        "spacing_label",
        "hydrocyclone_m3",
        "gravel_filter_m3",
        "head_unit_existing",
        "pvc_existing",
      ],
      sprinkler: ["pipe_size_mm"],
    },
    UP: { sprinkler: ["pipe_size_mm"] },
    AP: { drip: ["guided_cost", "fittings_amount"], sprinkler: ["pipe_size_mm"] },
  };

/** Invented spacing labels for the mock's CG and RJ schemes; the backend's come from masters. */
const MOCK_SPACING_LABELS = ["1.2 x 0.6 m", "1.5 x 0.6 m", "2.0 x 0.75 m"] as const;

function inputsFor(scheme: string, system: string): readonly string[] {
  return SCHEME_INPUTS_BY_CODE[scheme]?.[system] ?? [];
}

/** Invented; the backend's is the scheme's own, taken off when a design has no table. */
const MOCK_STANDARD_PVC = 12_500;

/** SUBS-026 · What the farmer's own PVC takes off the unit cost. */
function existingPvcDeduction(body: CalculateBody): number {
  if (body.pvc_existing !== true) return 0;
  return body.existing_pvc === undefined ? MOCK_STANDARD_PVC : sumLines(body.existing_pvc);
}

/** SUBS-026 · The backend's refusals of the table (BE-059). */
function existingPvcRefusals(body: CalculateBody, taken: boolean): Record<string, string> {
  const rows = body.existing_pvc;
  if (rows === undefined) return {};
  if (rows.length > 0 && !taken) {
    return { existing_pvc: `This scheme's ${body.system_type} does not take existing PVC.` };
  }
  if (rows.length > 0 && body.pvc_existing !== true) {
    return { existing_pvc: "Say that the farmer already has PVC, or remove these rows." };
  }
  const fields: Record<string, string> = {};
  rows.forEach((row, index) => {
    const at = `existing_pvc[${String(index)}]`;
    if (Number(row.qty) > 0 === Number(row.rate) > 0) return;
    if (Number(row.qty) > 0) {
      fields[`${at}.rate`] = `Enter the rate per metre of the ${String(row.size_mm)} mm pipe.`;
    } else fields[`${at}.qty`] = `Enter the metres of the ${String(row.size_mm)} mm pipe.`;
  });
  if (body.pvc_existing === true && Object.keys(fields).length === 0 && sumLines(rows) <= 0) {
    fields.existing_pvc = "Enter the metres and the rate of the PVC the farmer already has.";
  }
  return fields;
}

/** The backend's refusals of the extra inputs: a listed one missing, or one the system doesn't take. */
function schemeInputRefusals(body: CalculateBody, scheme: string): Record<string, string> {
  const asks = new Set(inputsFor(scheme, body.system_type));
  const fields: Record<string, string> = {};
  const sent: Readonly<Record<string, unknown>> = {
    guided_cost: body.guided_cost,
    fittings_amount: body.fittings_amount,
    pipe_size_mm: body.pipe_size_mm,
    spacing_label: body.spacing_label,
  };
  for (const [field, value] of Object.entries(sent)) {
    if (asks.has(field) && value === undefined) fields[field] = "required";
    if (
      !asks.has(field) &&
      value !== undefined &&
      (field === "guided_cost" || field === "fittings_amount")
    ) {
      fields[field] = "not taken by this scheme";
    }
  }
  if (
    body.spacing_label !== undefined &&
    !MOCK_SPACING_LABELS.some((label) => label === body.spacing_label)
  ) {
    fields.spacing_label = "not one of the scheme's spacings";
  }
  return { ...fields, ...existingPvcRefusals(body, asks.has("pvc_existing")) };
}

/**
 * AP drip, roughly: the designer copies the portal's lines, fittings amount and guided cost.
 * The figures here are illustrative: Gujarat's sums for the lines, the guided cost as the cap,
 * and half the GST paid by the state, so subsidy + farmer's share + that half = the total.
 */
function calculateApDrip(body: CalculateBody): CalculateResponseWire["data"] {
  const base = calculate({ ...body, scheme: undefined });
  const guided = Number(body.guided_cost ?? "0");
  const fittings = Number(body.fittings_amount ?? "0");
  const linesTotal =
    sumLines(body.head_lines ?? []) +
    body.crops.reduce((sum, crop) => sum + sumLines(crop.lines), 0);
  const warnings = [...base.warnings];
  const withState = (blocks: BlocksWire): BlocksWire => ({
    ...blocks,
    gst_paid_by_state: money(Number(blocks.total_gst) / 2),
  });
  const total = withState(base.total.blocks);
  if (guided > Number(total.cost_excl_gst)) {
    warnings.push(
      "guided_cost_above_cost: The guided cost is more than the cost; the subsidy is on the cost.",
    );
  }
  if (fittings > linesTotal) {
    warnings.push(
      "fittings_above_material: The fittings amount is more than the lines. Likely a typing slip.",
    );
  }
  return {
    ...base,
    scheme: "AP",
    masters: {
      ...base.masters,
      unit_cost_as_of: null,
      regular_matrix_id: null,
      seven_year_matrix_id: null,
    },
    crops: base.crops.map((crop) => {
      const blocks = withState(crop.blocks);
      const totalInclGst = Number(blocks.total_incl_gst);
      const stateGst = Number(blocks.gst_paid_by_state ?? "0");
      const cap = Math.min(guided, Number(blocks.cost_excl_gst));
      return {
        ...crop,
        blocks,
        jantri: {
          regular: guided.toFixed(4),
          regular_with_sump: guided.toFixed(4),
          regular_for_cap: guided.toFixed(4),
          seven_year: null,
        },
        warnings: crop.warnings.filter((warning) => !warning.startsWith("seven_year_")),
        categories: crop.categories.map((category) => {
          if (category.variant !== "regular") {
            return {
              ...category,
              applicable: false,
              reason: "AP has no seven-year rows.",
              subsidy: "0.00",
              farmer_share: "0.00",
              subsidy_pct: "0.00",
              gsdma_farmer_share: null,
            };
          }
          const subsidy = (cap * Number(category.pct)) / 100;
          return {
            ...category,
            subsidy: money(subsidy),
            farmer_share: money(Math.max(0, totalInclGst - subsidy - stateGst)),
            subsidy_pct: money(totalInclGst > 0 ? (subsidy / totalInclGst) * 100 : 0),
            gsdma_farmer_share: null,
          };
        }),
      };
    }),
    total: { blocks: total },
    warnings,
  };
}

const money = (value: number): string => value.toFixed(2);
const sumLines = (lines: readonly { rate: string; qty: string }[]): number =>
  lines.reduce((total, line) => total + Number(line.rate) * Number(line.qty), 0);

function standardSpacing(name: string | null): number {
  if (name === null) return 0;
  const key = name.trim().toLowerCase();
  return MOCK_SUBSIDY_CROPS.find((row) => row.crop.toLowerCase() === key)?.standardSpacing ?? 0;
}

function knownCrop(name: string | null): boolean {
  if (name === null) return true;
  const key = name.trim().toLowerCase();
  return MOCK_SUBSIDY_CROPS.some((row) => row.crop.toLowerCase() === key);
}

/** The refusals the backend makes, each naming its field. */
/** SUBS-027 · The dates to choose from: two for GGRC, one for a scheme set up in the mock. */
function unitCostDatesOf(scheme: string): readonly UnitCostDate[] {
  return scheme === DEFAULT_SCHEME
    ? MOCK_UNIT_COST_DATES
    : [
        {
          ...MOCK_UNIT_COST_DATES[1],
          current: true,
          tables: [{ variant: "regular", source: null }],
        },
      ];
}

/** The day the table used started: the chosen date's, else the newest. */
function unitCostDateOf(body: CalculateBody): string | undefined {
  const { unit_cost_as_of: chosen } = body;
  return unitCostDatesOf(body.scheme?.toUpperCase() ?? DEFAULT_SCHEME).find(
    ({ date }) => chosen === undefined || date <= chosen,
  )?.date;
}

function refusals(body: CalculateBody): Record<string, string> {
  const fields: Record<string, string> = {};
  if (body.unit_cost_as_of !== undefined && body.unit_cost_as_of > todayInIndia()) {
    fields.unit_cost_as_of = "A unit cost date cannot be in the future.";
  } else if (unitCostDateOf(body) === undefined) {
    fields.unit_cost_as_of = `No unit cost table is in force on ${String(body.unit_cost_as_of)}.`;
  }
  const system = SYSTEMS.find((row) => row.systemType === body.system_type);
  if (system !== undefined && body.crops.length > system.cropCountMax) {
    fields.crops = `${body.system_type} takes at most ${String(system.cropCountMax)} crop block(s)`;
  }
  body.crops.forEach((crop, index) => {
    const at = `crops[${String(index)}]`;
    if (!knownCrop(crop.crop)) fields[`${at}.crop`] = "not in the crop table";
    if (!knownCrop(crop.inter_crop)) fields[`${at}.inter_crop`] = "not in the crop table";
    if (Number(crop.area) <= 0) fields[`${at}.area`] = "must be more than 0";
    if (Number(crop.lateral_spacing) <= 0) fields[`${at}.lateral_spacing`] = "must be more than 0";
    if (body.system_type === "sprinkler") {
      // SUBS-002 · between two steps is allowed (`subsidy-completion.md` §5); outside isn't
      if (Number(crop.area) < 0.4 || Number(crop.area) > 5) {
        fields[`${at}.area`] = "Sprinkler areas run from 0.4 to 5 Ha";
      }
      if (crop.lines.length > 0) fields[`${at}.lines`] = "Sprinkler derives its own lines";
    }
  });
  const totalArea = body.crops.reduce((total, crop) => total + Number(crop.area), 0);
  if (body.group_total_area !== undefined && Number(body.group_total_area) < totalArea - 1e-9) {
    fields.group_total_area = "must be at least the sum of the crop areas";
  }
  if (body.system_type === "sprinkler" && body.nozzle === undefined) {
    fields.nozzle = "choose plastic or brass";
  }
  return fields;
}

interface Costs {
  head: number;
  field: number;
  area: number;
  areaShare: number;
  installationRate: number;
  sumpRate: number;
  inspectionFloor: number;
}

function blocksFor(costs: Costs): { blocks: BlocksWire; totalInclGst: number } {
  const gstMaterial = 0.025;
  const gstService = 0.09;
  const aPlusB = costs.head + costs.field;
  const gstAb = aPlusB * gstMaterial;
  const installation = costs.installationRate * costs.area;
  const gstC = installation * gstService;
  const totalAbc = aPlusB + 2 * gstAb + installation + 2 * gstC;
  const insurance = totalAbc * 0.0028;
  const gstD = insurance * gstService;
  const inspection = Math.max(totalAbc * 0.004, costs.inspectionFloor * costs.areaShare);
  const gstE = inspection * gstService;
  const education = 1000 * costs.areaShare;
  const sump = costs.sumpRate * costs.area;
  const costExcl = aPlusB + installation + insurance + inspection + education + sump;
  const halfGst = gstAb + gstC + gstD + gstE;
  const totalInclGst = costExcl + 2 * halfGst;
  return {
    totalInclGst,
    blocks: {
      head_unit: money(costs.head),
      field_unit: money(costs.field),
      a_plus_b: money(aPlusB),
      cgst_ab: money(gstAb),
      sgst_ab: money(gstAb),
      installation: money(installation),
      cgst_c: money(gstC),
      sgst_c: money(gstC),
      total_abc_gst: money(totalAbc),
      insurance: money(insurance),
      cgst_d: money(gstD),
      sgst_d: money(gstD),
      inspection: money(inspection),
      cgst_e: money(gstE),
      sgst_e: money(gstE),
      education: money(education),
      sump: money(sump),
      cost_excl_gst: money(costExcl),
      total_cgst: money(halfGst),
      total_sgst: money(halfGst),
      total_gst: money(2 * halfGst),
      total_incl_gst: money(totalInclGst),
    },
  };
}

function sumBlocks(columns: readonly BlocksWire[]): BlocksWire {
  const total = (key: BlockKey): string =>
    money(columns.reduce((sum, column) => sum + Number(column[key]), 0));
  return {
    head_unit: total("head_unit"),
    field_unit: total("field_unit"),
    a_plus_b: total("a_plus_b"),
    cgst_ab: total("cgst_ab"),
    sgst_ab: total("sgst_ab"),
    installation: total("installation"),
    cgst_c: total("cgst_c"),
    sgst_c: total("sgst_c"),
    total_abc_gst: total("total_abc_gst"),
    insurance: total("insurance"),
    cgst_d: total("cgst_d"),
    sgst_d: total("sgst_d"),
    inspection: total("inspection"),
    cgst_e: total("cgst_e"),
    sgst_e: total("sgst_e"),
    education: total("education"),
    sump: total("sump"),
    cost_excl_gst: total("cost_excl_gst"),
    total_cgst: total("total_cgst"),
    total_sgst: total("total_sgst"),
    total_gst: total("total_gst"),
    total_incl_gst: total("total_incl_gst"),
  };
}

function sprinklerLines(
  area: number,
  nozzle: "plastic" | "brass",
): NonNullable<CalculateResponseWire["data"]["sprinkler"]> {
  const pipe: 75 | 90 = area <= 2 ? 75 : 90;
  const rows = MOCK_SPRINKLER_COMPONENTS.map((item) => {
    const qty = Math.ceil(item.perHa * area);
    return {
      component: item.component,
      description: item.description.replace("pipe", `pipe ${String(pipe)} mm`),
      uom: item.uom,
      qty: qty.toFixed(3),
      rate: money(item.rate[pipe]),
      amount: money(qty * item.rate[pipe]),
    };
  });
  const nozzles = Math.ceil(10 * area);
  rows.push({
    component: "nozzle",
    description: `Sprinkler nozzle, 5 to 40 litre/minute (${nozzle})`,
    uom: "No.",
    qty: nozzles.toFixed(3),
    rate: money(MOCK_SPRINKLER_NOZZLE_RATE[nozzle]),
    amount: money(nozzles * MOCK_SPRINKLER_NOZZLE_RATE[nozzle]),
  });
  rows.push({
    component: "transport",
    description: "Secondary transportation",
    uom: "Set",
    qty: "1.000",
    rate: "506.45",
    amount: "506.45",
  });
  const field = rows.reduce((total, row) => total + Number(row.amount), 0);
  return {
    pipe_size_mm: pipe,
    nozzle,
    lines: rows,
    dbt_farmer_payable: money(field * 1.05),
  };
}

export function calculate(body: CalculateBody): CalculateResponseWire["data"] {
  const system = body.system_type;
  const unitCostDate = unitCostDateOf(body);
  const older =
    (body.scheme?.toUpperCase() ?? DEFAULT_SCHEME) === DEFAULT_SCHEME &&
    unitCostDate === MOCK_SUBSIDY_AS_OF;
  const totalArea = body.crops.reduce((total, crop) => total + Number(crop.area), 0);
  const groupArea = body.group_total_area === undefined ? totalArea : Number(body.group_total_area);
  const head = sumLines(body.head_lines ?? []);
  const sumpRate = Number(body.sump?.rate_per_ha ?? "0");
  const installationRate = Number(body.installation_rate_per_ha ?? "0");
  const inspectionFloor = Number(MOCK_SUBSIDY_PARAMETERS[`${system}.inspection_floor`] ?? "0");
  const sprinkler =
    system === "sprinkler" && body.nozzle !== undefined
      ? sprinklerLines(Number(body.crops[0]?.area ?? "0"), body.nozzle)
      : null;
  const responseWarnings: string[] = [];
  if (sumpRate > 0) {
    responseWarnings.push(
      "sump_ignored_by_workbook: The sump is counted here; the scheme's spreadsheet leaves it out.",
    );
  }

  if (body.pvc_existing === true && body.existing_pvc === undefined) {
    responseWarnings.push(
      `existing_pvc_standard: no quantity or rate was entered for the existing PVC; the scheme's standard figure of ${money(MOCK_STANDARD_PVC)} was taken off`,
    );
  }

  const crops = body.crops.map((crop) => {
    const area = Number(crop.area);
    const designed = Number(crop.lateral_spacing);
    // The inter-crop, when there is one, sets the standard spacing.
    const standard = standardSpacing(crop.inter_crop ?? crop.crop);
    const forSubsidy = Math.max(designed, standard);
    const warnings: string[] = [];
    if (forSubsidy > MAX_TABLE_SPACING) {
      warnings.push(
        `spacing_outside_table: ${forSubsidy.toFixed(2)} m is beyond the table; the figure uses the ${MAX_TABLE_SPACING.toFixed(2)} m row.`,
      );
    }
    if (area < 0.4) {
      warnings.push("area_below_table: The area is below the smallest the table holds (0.4 Ha).");
    }
    if (area > 5) {
      warnings.push("area_above_table: The area is above 5 Ha; the unit cost is scaled.");
    }
    if (system === "sprinkler" && !MOCK_SPRINKLER_AREAS.some((step) => Number(step) === area)) {
      warnings.push(
        `area_between_steps: ${crop.area} Ha is between table steps; quantities use the next step up and the unit cost is pro rata between the two`,
      );
    }
    const sevenYearApplies =
      area >= SEVEN_YEAR_MIN && area <= SEVEN_YEAR_MAX && forSubsidy >= SEVEN_YEAR_SPACING_FLOOR;
    if (!sevenYearApplies) {
      warnings.push(
        "seven_year_not_applicable: The seven-year rows apply from 0.2 to 5 Ha, at 1.20 m or wider.",
      );
    }

    const field =
      system === "sprinkler"
        ? (sprinkler?.lines ?? []).reduce((total, row) => total + Number(row.amount), 0)
        : sumLines(crop.lines);
    const areaShare = groupArea > 0 ? area / groupArea : 0;
    const { blocks, totalInclGst } = blocksFor({
      head: head * areaShare,
      field,
      area,
      areaShare,
      installationRate,
      sumpRate,
      inspectionFloor,
    });

    const perHa = BASE_RATE[system] * Math.pow(1.2 / Math.min(forSubsidy, MAX_TABLE_SPACING), 0.55);
    const regular = perHa * Math.min(area, 5) * (area > 5 ? area / 5 : 1);
    const withSump = regular + sumpRate * area;
    // A Mini Sprinkler block below 0.2 Ha is pro-rated.
    const allowed = system === "mini_sprinkler" && area < 0.2 ? withSump * (area / 0.2) : withSump;
    // SUBS-026: the farmer's own pipes come off what the scheme allows.
    const deductions = existingPvcDeduction(body);
    if (deductions > allowed) {
      warnings.push("unit_cost_below_zero: the deductions exceed the unit cost; 0 used");
    }
    const forCap = Math.max(0, allowed - deductions);
    const sevenYear = sevenYearApplies ? forCap * 2.4 * (older ? MOCK_OLDER_SEVEN_YEAR : 1) : null;

    const categories = MOCK_SUBSIDY_CATEGORIES[system].map((category) => {
      const applicable = category.variant === "regular" || sevenYear !== null;
      const cap = category.variant === "regular" ? forCap : (sevenYear ?? 0);
      const subsidy = applicable
        ? Math.min((totalInclGst * category.pct) / 100, (cap * category.pct) / 100)
        : 0;
      const farmerShare = applicable ? totalInclGst - subsidy : 0;
      const gsdma =
        category.gsdmaPct !== null && totalArea <= 2 && applicable
          ? money(Math.max(0, farmerShare - (totalInclGst * category.gsdmaPct) / 100))
          : null;
      return {
        code: category.code,
        name: category.name,
        pct: String(category.pct),
        variant: category.variant,
        applicable,
        reason: applicable
          ? null
          : "The seven-year rows apply from 0.2 to 5 Ha, at 1.20 m spacing or wider.",
        subsidy: money(subsidy),
        farmer_share: money(farmerShare),
        subsidy_pct: money(totalInclGst > 0 ? (subsidy / totalInclGst) * 100 : 0),
        gsdma_farmer_share: gsdma,
      };
    });

    return {
      crop: crop.crop,
      inter_crop: crop.inter_crop,
      area: area.toFixed(3),
      lateral_spacing_designed: designed.toFixed(2),
      lateral_spacing_standard: standard.toFixed(2),
      lateral_spacing_for_subsidy: forSubsidy.toFixed(2),
      blocks,
      jantri: {
        regular: regular.toFixed(4),
        regular_with_sump: withSump.toFixed(4),
        regular_for_cap: forCap.toFixed(4),
        seven_year: sevenYear === null ? null : sevenYear.toFixed(4),
        deductions: money(deductions),
      },
      categories,
      warnings,
    };
  });

  return {
    system_type: system,
    scheme: body.scheme?.toUpperCase() ?? DEFAULT_SCHEME,
    masters: {
      as_of: MOCK_SUBSIDY_AS_OF,
      unit_cost_as_of: unitCostDate ?? null,
      formula_version: MOCK_FORMULA_VERSION,
      regular_matrix_id: "mock-regular",
      seven_year_matrix_id: "mock-seven-year",
      quantity_matrix_id: system === "sprinkler" ? "mock-quantity" : null,
    },
    crops,
    total: { blocks: sumBlocks(crops.map((crop) => crop.blocks)) },
    sprinkler,
    warnings: responseWarnings,
  };
}

/** The request read and checked as the backend does: each refusal names its field path. */
export function checkCalculation(
  json: unknown,
): { readonly body: CalculateBody } | { readonly fields: Record<string, string> } {
  const parsed = requestSchema.safeParse(json);
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) {
      const path = issue.path
        .map((part, index) =>
          typeof part === "number"
            ? `[${String(part)}]`
            : `${index === 0 ? "" : "."}${String(part)}`,
        )
        .join("");
      fields[path] = issue.message;
    }
    return { fields };
  }
  const fields = refusals(parsed.data);
  return Object.keys(fields).length > 0 ? { fields } : { body: parsed.data };
}

export const subsidyHandlers = [
  http.get(buildApiUrl("/subsidy/config"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayView()) return errorResponse(403, "forbidden", "You may not see subsidy.");
    const scheme = readActiveScheme(new URL(request.url).searchParams.get("scheme"));
    if (scheme instanceof Response) return scheme;
    const own = scheme.code !== DEFAULT_SCHEME;
    const data: SubsidyConfigWire["data"] = {
      scheme: scheme.code,
      as_of: MOCK_SUBSIDY_AS_OF,
      systems: SYSTEMS.filter((system) => scheme.systems.includes(system.systemType)).map(
        (system) => ({
          system_type: system.systemType,
          has_head_unit: system.hasHeadUnit,
          supports_group: system.supportsGroup,
          crop_count_max: system.cropCountMax,
          spacing_rule: "max_of_designed_and_standard",
          seven_year_spacing_floor: SEVEN_YEAR_SPACING_FLOOR.toFixed(2),
          quantity_source: system.systemType === "sprinkler" ? "matrix" : "design",
          formula_version: MOCK_FORMULA_VERSION,
          sprinkler_areas: system.systemType === "sprinkler" ? [...MOCK_SPRINKLER_AREAS] : null,
          inputs: [...inputsFor(scheme.code, system.systemType)],
          spacing_labels: inputsFor(scheme.code, system.systemType).includes("spacing_label")
            ? [...MOCK_SPACING_LABELS]
            : [],
        }),
      ),
      parameters: own
        ? Object.fromEntries(
            mockMasters(scheme.code)
              .parameters.filter(inForceToday)
              .map((row) => [
                row.system_type === null ? row.key : `${row.system_type}.${row.key}`,
                row.value,
              ]),
          )
        : { ...MOCK_SUBSIDY_PARAMETERS },
    };
    return HttpResponse.json({ data });
  }),

  http.get(buildApiUrl("/subsidy/crops"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayView()) return errorResponse(403, "forbidden", "You may not see subsidy.");
    const scheme = readActiveScheme(new URL(request.url).searchParams.get("scheme"));
    if (scheme instanceof Response) return scheme;
    if (scheme.code !== DEFAULT_SCHEME) {
      return HttpResponse.json({
        data: mockMasters(scheme.code)
          ["crop-spacings"].filter(inForceToday)
          .map((row) => ({ crop: row.crop, standard_spacing: row.standard_spacing })),
      });
    }
    return HttpResponse.json({
      data: MOCK_SUBSIDY_CROPS.map((row) => ({
        crop: row.crop,
        standard_spacing: row.standardSpacing.toFixed(2),
      })),
    });
  }),

  http.get(buildApiUrl("/subsidy/categories"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayView()) return errorResponse(403, "forbidden", "You may not see subsidy.");
    const url = new URL(request.url);
    const system = systemTypeSchema.safeParse(url.searchParams.get("system_type"));
    if (!system.success) {
      return errorResponse(422, "validation_error", "Some fields need correcting.", {
        system_type: "drip, mini_sprinkler or sprinkler",
      });
    }
    const scheme = readActiveScheme(url.searchParams.get("scheme"));
    if (scheme instanceof Response) return scheme;
    if (scheme.code !== DEFAULT_SCHEME) {
      const rows = mockMasters(scheme.code).categories.filter(
        (row) => row.system_type === system.data && inForceToday(row),
      );
      if (rows.length === 0) {
        return errorResponse(404, "not_found", `No ${system.data} categories are in force.`);
      }
      return HttpResponse.json({
        data: rows.map((row) => ({
          code: row.code,
          name: row.name,
          pct: row.pct,
          variant: row.variant,
          gsdma_pct: row.gsdma_pct,
        })),
      });
    }
    return HttpResponse.json({
      data: MOCK_SUBSIDY_CATEGORIES[system.data].map((row) => ({
        code: row.code,
        name: row.name,
        pct: String(row.pct),
        variant: row.variant,
        gsdma_pct: row.gsdmaPct === null ? null : String(row.gsdmaPct),
      })),
    });
  }),

  // SUBS-027 · BE-066
  http.get(buildApiUrl("/subsidy/unit-cost-dates"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayView()) return errorResponse(403, "forbidden", "You may not see subsidy.");
    const url = new URL(request.url);
    const system = systemTypeSchema.safeParse(url.searchParams.get("system_type"));
    const scheme = readActiveScheme(url.searchParams.get("scheme"));
    if (scheme instanceof Response) return scheme;
    if (!system.success || !scheme.systems.includes(system.data)) {
      return errorResponse(404, "not_found", "No such system.");
    }
    if (scheme.code === "AP" && system.data === "drip") return HttpResponse.json({ data: [] });
    return HttpResponse.json({ data: unitCostDatesOf(scheme.code) });
  }),

  http.post(buildApiUrl("/subsidy/calculate"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayView()) return errorResponse(403, "forbidden", "You may not see subsidy.");
    const checked = checkCalculation(await request.json());
    if ("fields" in checked) {
      return errorResponse(422, "validation_error", "Some fields need correcting.", checked.fields);
    }
    const scheme = readActiveScheme(checked.body.scheme);
    if (scheme instanceof Response) return scheme;
    const inputProblems = schemeInputRefusals(checked.body, scheme.code);
    if (Object.keys(inputProblems).length > 0) {
      return errorResponse(422, "validation_error", "Some fields need correcting.", inputProblems);
    }
    // AP drip has no unit cost table: the portal's guided cost stands in for it (FS-063).
    if (scheme.code === "AP" && checked.body.system_type === "drip") {
      if (scheme.systems.includes("drip"))
        return HttpResponse.json({ data: calculateApDrip(checked.body) });
    }
    const missing = missingFor(scheme.code, checked.body.system_type, todayInIndia());
    if (!scheme.systems.includes(checked.body.system_type) || missing.length > 0) {
      return errorResponse(
        404,
        "not_found",
        `${scheme.code} can't calculate ${checked.body.system_type} yet: ${missing[0] ?? "not one of its systems"}.`,
      );
    }
    return HttpResponse.json({ data: calculate(checked.body) });
  }),
];
