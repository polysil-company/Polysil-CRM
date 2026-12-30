import { z } from "zod";

/**
 * SUBS-002, SUBS-003 · The subsidy calculation and its lookups, as the backend serves them
 * (`backend/docs/api/subsidy.md`, handover `subsidy-calculation.md`).
 *
 * Money, areas and unit costs cross the wire as decimal strings — money at two places, areas at
 * three, unit costs at four — and are printed as they come. The screen never adds, rounds or
 * "checks" them: a column may not visibly add up, because the engine rounds only where the
 * scheme's own workbook rounds.
 */

/** A plain decimal string: "199818.16", "0.400", "-0.01". */
const decimal = z.string().regex(/^-?\d+(\.\d+)?$/);

/** The scheme the backend calculates under when a request names none. */
export const DEFAULT_SUBSIDY_SCHEME = "GGRC";

export const SYSTEM_TYPES = ["drip", "mini_sprinkler", "sprinkler"] as const;
export const systemTypeSchema = z.enum(SYSTEM_TYPES);
export type SystemType = z.infer<typeof systemTypeSchema>;

export const NOZZLES = ["plastic", "brass"] as const;
export type Nozzle = (typeof NOZZLES)[number];

const variantSchema = z.enum(["regular", "seven_year"]);

/**
 * The extra request fields a scheme's system may ask for (`inputs` in its config): CG, RJ and UP
 * (`state-subsidy-formulas.md`), and AP drip (`andhra-pradesh-subsidy.md`). The form shows
 * each one the config lists; it never decides by state.
 */
export const SCHEME_INPUTS = [
  "pipe_size_mm",
  "spacing_label",
  "hydrocyclone_m3",
  "gravel_filter_m3",
  "head_unit_existing",
  "pvc_existing",
  "guided_cost",
  "fittings_amount",
] as const;
export type SchemeInput = (typeof SCHEME_INPUTS)[number];

/** The sprinkler set sizes the backend takes (`pipe_size_mm`). */
export const PIPE_SIZES = [63, 75, 90, 110] as const;
/** RJ's filter sizes in m³; 0 is none. */
export const HYDROCYCLONE_SIZES = [0, 20, 25, 30] as const;
export const GRAVEL_FILTER_SIZES = [0, 10, 20, 25, 30] as const;

// ── the lookups (SUBS-003) ───────────────────────────────────────────────────────

const systemConfigWireSchema = z.object({
  system_type: systemTypeSchema,
  has_head_unit: z.boolean(),
  supports_group: z.boolean(),
  crop_count_max: z.number().int().positive(),
  spacing_rule: z.string(),
  seven_year_spacing_floor: decimal.nullable(),
  quantity_source: z.string(),
  formula_version: z.string(),
  /** The tabulated areas a Sprinkler quotation may use; null for the other two systems. */
  sprinkler_areas: z.array(decimal).nullable(),
  /** The calculation model and cap (FS-056): for display or debugging only. */
  pipeline: z.string().optional(),
  cap_mode: z.string().optional(),
  /** The optional request fields this system needs. */
  inputs: z.array(z.string()).optional(),
  /** The spacing choices, when `inputs` has `spacing_label`. */
  spacing_labels: z.array(z.string()).optional(),
});

const systemConfigSchema = systemConfigWireSchema.transform((wire) => ({
  systemType: wire.system_type,
  hasHeadUnit: wire.has_head_unit,
  supportsGroup: wire.supports_group,
  cropCountMax: wire.crop_count_max,
  formulaVersion: wire.formula_version,
  sprinklerAreas: wire.sprinkler_areas,
  /** The inputs this screen can show; a code it doesn't know yet is left out. */
  inputs: (wire.inputs ?? []).filter((code): code is SchemeInput =>
    SCHEME_INPUTS.some((known) => known === code),
  ),
  /** What the config lists that the screen can't show yet, so the designer is told. */
  unknownInputs: (wire.inputs ?? []).filter(
    (code) => !SCHEME_INPUTS.some((known) => known === code),
  ),
  spacingLabels: wire.spacing_labels ?? [],
}));

export type SystemConfig = z.output<typeof systemConfigSchema>;

export const subsidyConfigSchema = z
  .object({
    data: z.object({
      scheme: z.string().min(1),
      as_of: z.iso.date(),
      systems: z.array(systemConfigSchema),
      /** The constants behind the sums, e.g. `insurance_rate` "0.0028". */
      parameters: z.record(z.string(), z.string()),
    }),
  })
  .transform(({ data }) => ({
    scheme: data.scheme,
    asOf: data.as_of,
    systems: data.systems,
    parameters: data.parameters,
  }));

export type SubsidyConfig = z.output<typeof subsidyConfigSchema>;

export const subsidyCropsSchema = z
  .object({
    data: z.array(z.object({ crop: z.string().min(1), standard_spacing: decimal })),
  })
  .transform(({ data }) =>
    data.map((row) => ({ crop: row.crop, standardSpacing: row.standard_spacing })),
  );

export type SubsidyCrop = z.output<typeof subsidyCropsSchema>[number];

export const subsidyCategoriesSchema = z
  .object({
    data: z.array(
      z.object({
        code: z.string().min(1),
        name: z.string(),
        pct: decimal,
        variant: variantSchema,
        gsdma_pct: decimal.nullable(),
      }),
    ),
  })
  .transform(({ data }) =>
    data.map((row) => ({
      code: row.code,
      name: row.name,
      pct: row.pct,
      variant: row.variant,
      gsdmaPct: row.gsdma_pct,
    })),
  );

export type SubsidyCategory = z.output<typeof subsidyCategoriesSchema>[number];

/** SUBS-027 · The days the government's unit cost tables started, newest first (BE-066). */
export const unitCostDatesSchema = z
  .object({
    data: z.array(
      z.object({
        date: z.iso.date(),
        /** The tables in force today. */
        current: z.boolean(),
        /** The tables that start on this date; one not listed is the earlier table. */
        tables: z.array(z.object({ variant: variantSchema, source: z.string().nullable() })),
      }),
    ),
  })
  .transform(({ data }) => data);

export type UnitCostDate = z.output<typeof unitCostDatesSchema>[number];

// ── the calculation (SUBS-002) ───────────────────────────────────────────────────

/** One bill-of-quantities row, as the designer typed it. Rate ≤ 4 decimals, qty ≤ 3. */
/** SUBS-025 · The groups of Rajasthan's printed quotation: B, C and D (BE-058). */
export const FIELD_SECTIONS = ["carrier", "distribution", "other"] as const;
export type FieldSection = (typeof FIELD_SECTIONS)[number];

export interface SubsidyLineRequest {
  readonly description: string;
  readonly uom: string;
  readonly rate: string;
  readonly qty: string;
  /** SUBS-021 · The catalogue product, when a BOQ template filled the line. Optional. */
  readonly product_id?: string;
  /** SUBS-025 · Rajasthan's field items only. It groups the printed sheet; no figure reads it. */
  readonly section?: FieldSection;
}

/** SUBS-026 · One size of PVC pipe the farmer already has. Metres and rupees, two decimals. */
export interface ExistingPipeRequest {
  readonly size_mm: number;
  readonly qty: string;
  readonly rate: string;
}

export interface SubsidyCropRequest {
  /** Exactly as `GET /subsidy/crops` returned it; null means no crop chosen. */
  readonly crop: string | null;
  /** When present it, not the main crop, sets the standard spacing. */
  readonly inter_crop: string | null;
  /** Hectares, at most three decimals. */
  readonly area: string;
  /** Free text such as "1.37 x 0.50", echoed on the document. */
  readonly crop_spacing: string;
  /** The designed lateral spacing in metres. */
  readonly lateral_spacing: string;
  /** Field-unit lines; none for Sprinkler, which derives its own. */
  readonly lines: readonly SubsidyLineRequest[];
}

/** POST /subsidy/calculate. Keys a system doesn't take are left out, not sent empty. */
export interface CalculateRequest {
  /** The scheme's code; left out, the backend uses GGRC. An application sends its lead's. */
  readonly scheme?: string;
  readonly system_type: SystemType;
  /** SUBS-027 · A date of `GET /subsidy/unit-cost-dates`; left out, the tables in force. */
  readonly unit_cost_as_of?: string;
  readonly crops: readonly SubsidyCropRequest[];
  readonly head_lines?: readonly SubsidyLineRequest[];
  readonly sump?: { readonly rate_per_ha: string };
  readonly group_total_area?: string;
  readonly installation_rate_per_ha?: string;
  readonly nozzle?: Nozzle;
  /** The scheme's extra inputs, sent only when the system's config lists them. */
  readonly pipe_size_mm?: number;
  readonly spacing_label?: string;
  readonly hydrocyclone_m3?: number;
  readonly gravel_filter_m3?: number;
  readonly head_unit_existing?: boolean;
  readonly pvc_existing?: boolean;
  /** SUBS-026 · Goes with `pvc_existing` on; without it the backend takes a standard amount off. */
  readonly existing_pvc?: readonly ExistingPipeRequest[];
  readonly guided_cost?: string;
  readonly fittings_amount?: string;
}

/** The 22 rows of the quotation summary, top to bottom. Every key is always present. */
export const BLOCK_KEYS = [
  "head_unit",
  "field_unit",
  "a_plus_b",
  "cgst_ab",
  "sgst_ab",
  "installation",
  "cgst_c",
  "sgst_c",
  "total_abc_gst",
  "insurance",
  "cgst_d",
  "sgst_d",
  "inspection",
  "cgst_e",
  "sgst_e",
  "education",
  "sump",
  "cost_excl_gst",
  "total_cgst",
  "total_sgst",
  "total_gst",
  "total_incl_gst",
] as const;

export type BlockKey = (typeof BLOCK_KEYS)[number];

const blocksSchema = z.object({
  head_unit: decimal,
  field_unit: decimal,
  a_plus_b: decimal,
  cgst_ab: decimal,
  sgst_ab: decimal,
  installation: decimal,
  cgst_c: decimal,
  sgst_c: decimal,
  total_abc_gst: decimal,
  insurance: decimal,
  cgst_d: decimal,
  sgst_d: decimal,
  inspection: decimal,
  cgst_e: decimal,
  sgst_e: decimal,
  education: decimal,
  sump: decimal,
  cost_excl_gst: decimal,
  total_cgst: decimal,
  total_sgst: decimal,
  total_gst: decimal,
  total_incl_gst: decimal,
  /** CG drip: the fittings add-on on the subtotal (FS-056). */
  fittings: decimal.default("0.00"),
  /** CG: the inspection charge outside the cap, added to the farmer's share (FS-056). */
  flat_inspection: decimal.default("0.00"),
  /** AP: the half of the GST the state pays; subsidy + farmer's share + this = the total. */
  gst_paid_by_state: decimal.default("0.00"),
}) satisfies z.ZodType<Record<BlockKey, string>>;

/** Rows some schemes add to the summary, shown only where a figure isn't zero. */
export const EXTRA_BLOCK_KEYS = ["fittings", "flat_inspection", "gst_paid_by_state"] as const;
export type ExtraBlockKey = (typeof EXTRA_BLOCK_KEYS)[number];

export type Blocks = z.infer<typeof blocksSchema>;

const categoryResultWireSchema = z.object({
  code: z.string().min(1),
  name: z.string(),
  pct: decimal,
  variant: variantSchema,
  applicable: z.boolean(),
  /** Why the row does not apply; null when it does. */
  reason: z.string().nullable(),
  subsidy: decimal,
  farmer_share: decimal,
  subsidy_pct: decimal,
  /** Mini Sprinkler up to 2 Ha only. */
  gsdma_farmer_share: decimal.nullable(),
});

const categoryResultSchema = categoryResultWireSchema.transform((wire) => ({
  code: wire.code,
  name: wire.name,
  pct: wire.pct,
  variant: wire.variant,
  applicable: wire.applicable,
  reason: wire.reason,
  subsidy: wire.subsidy,
  farmerShare: wire.farmer_share,
  subsidyPct: wire.subsidy_pct,
  gsdmaFarmerShare: wire.gsdma_farmer_share,
}));

export type CategoryResult = z.output<typeof categoryResultSchema>;

const cropResultWireSchema = z.object({
  crop: z.string().nullable(),
  inter_crop: z.string().nullable(),
  area: decimal,
  lateral_spacing_designed: decimal,
  lateral_spacing_standard: decimal,
  lateral_spacing_for_subsidy: decimal,
  blocks: blocksSchema,
  jantri: z.object({
    regular: decimal,
    regular_with_sump: decimal,
    /** What the subsidy is actually capped on — the figure the scheme's own sheet prints. */
    regular_for_cap: decimal,
    seven_year: decimal.nullable(),
    /** RJ: the filter add-ons on the unit cost. */
    add_ons: decimal.default("0.00"),
    /** RJ: the existing head unit and PVC taken off. */
    deductions: decimal.default("0.00"),
  }),
  categories: z.array(categoryResultSchema),
  warnings: z.array(z.string()),
});

const cropResultSchema = cropResultWireSchema.transform((wire) => ({
  crop: wire.crop,
  interCrop: wire.inter_crop,
  area: wire.area,
  spacing: {
    designed: wire.lateral_spacing_designed,
    standard: wire.lateral_spacing_standard,
    forSubsidy: wire.lateral_spacing_for_subsidy,
  },
  blocks: wire.blocks,
  unitCostForCap: wire.jantri.regular_for_cap,
  unitCostSevenYear: wire.jantri.seven_year,
  unitCostAddOns: wire.jantri.add_ons,
  unitCostDeductions: wire.jantri.deductions,
  categories: wire.categories,
  warnings: wire.warnings,
}));

export type CropResult = z.output<typeof cropResultSchema>;

const sprinklerResultSchema = z
  .object({
    /** 75 up to 2.0 Ha, 90 from 2.01; follows the area, never sent. */
    pipe_size_mm: z.number().int().positive(),
    nozzle: z.enum(NOZZLES),
    lines: z.array(
      z.object({
        component: z.string(),
        description: z.string(),
        uom: z.string(),
        qty: decimal,
        rate: decimal,
        amount: decimal,
      }),
    ),
    dbt_farmer_payable: decimal,
  })
  .transform((wire) => ({
    pipeSizeMm: wire.pipe_size_mm,
    nozzle: wire.nozzle,
    lines: wire.lines,
    dbtFarmerPayable: wire.dbt_farmer_payable,
  }));

export type SprinklerResult = z.output<typeof sprinklerResultSchema>;

export const calculateResponseSchema = z
  .object({
    data: z.object({
      system_type: systemTypeSchema,
      scheme: z.string(),
      masters: z.object({
        as_of: z.string(),
        /** SUBS-027 · Null for AP drip, and on a calculation stored before BE-066. */
        unit_cost_as_of: z.iso.date().nullish(),
        formula_version: z.string(),
        /** Null for AP drip, which has no unit cost table (FS-063). */
        regular_matrix_id: z.string().nullable(),
        seven_year_matrix_id: z.string().nullable(),
        quantity_matrix_id: z.string().nullable(),
      }),
      crops: z.array(cropResultSchema).min(1),
      total: z.object({ blocks: blocksSchema }),
      sprinkler: sprinklerResultSchema.nullable(),
      warnings: z.array(z.string()),
    }),
  })
  .transform(({ data }) => ({
    systemType: data.system_type,
    scheme: data.scheme,
    asOf: data.masters.as_of,
    unitCostAsOf: data.masters.unit_cost_as_of ?? null,
    formulaVersion: data.masters.formula_version,
    /** AP drip has no unit cost table: its "unit cost" is the portal's guided cost, a total. */
    guidedCost: data.masters.regular_matrix_id === null,
    crops: data.crops,
    total: data.total.blocks,
    sprinkler: data.sprinkler,
    warnings: data.warnings,
  }));

export type SubsidyCalculation = z.output<typeof calculateResponseSchema>;

/** The wire shapes, for the mock backend. */
export type SubsidyConfigWire = z.input<typeof subsidyConfigSchema>;
export type CalculateResponseWire = z.input<typeof calculateResponseSchema>;
export type BlocksWire = z.input<typeof blocksSchema>;
