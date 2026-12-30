import type {
  CalculateRequest,
  ExistingPipeRequest,
  FieldSection,
  SubsidyCalculation,
  Nozzle,
  SchemeInput,
  SubsidyCropRequest,
  SubsidyLineRequest,
  SystemConfig,
  SystemType,
} from "@/features/subsidy/api/subsidy.schemas";
import { createRequestId } from "@/lib/api/request-id";

/**
 * SUBS-002 · What the designer has typed on one system's calculator, and how it becomes a
 * `POST /subsidy/calculate` request. Every value stays the string the designer typed, so a
 * decimal never passes through floating point on its way to the backend. Problems are keyed by
 * the backend's own field paths (`crops[0].area`), so a local check and a 422 land on the same
 * input.
 */

export interface DraftLine {
  readonly key: string;
  readonly description: string;
  readonly uom: string;
  readonly rate: string;
  readonly qty: string;
  /**
   * SUBS-021 · The catalogue product a BOQ template filled this line from, sent as `product_id`
   * so the backend can check its block and eligibility. Editing the item's name drops it.
   */
  readonly productId?: string;
  /** SUBS-025 · The group a Rajasthan field item prints in; absent until chosen. */
  readonly section?: FieldSection;
  /** SUBS-021 · What the fill said about the rate or quantity; typing that field clears it. */
  readonly notes?: readonly LineNote[];
}

/** SUBS-021 · A fill warning on one of a line's fields. */
export interface LineNote {
  readonly field: "rate" | "qty";
  readonly text: string;
}

/** SUBS-021 · The BOQ template the lines were filled from, and the areas it was filled for. */
export interface FilledFrom {
  readonly templateId: string;
  readonly templateName: string;
  /** The crop areas and group area the per-hectare quantities were worked out for. */
  readonly areas: string;
}

export interface DraftCrop {
  readonly key: string;
  readonly crop: string | null;
  readonly interCrop: string | null;
  readonly area: string;
  readonly cropSpacing: string;
  readonly lateralSpacing: string;
  readonly lines: readonly DraftLine[];
}

export interface CalculatorDraft {
  readonly systemType: SystemType;
  readonly crops: readonly DraftCrop[];
  readonly headLines: readonly DraftLine[];
  readonly sumpRate: string;
  /** Empty for a farmer quoting alone. */
  readonly groupTotalArea: string;
  readonly installationRate: string;
  readonly nozzle: Nozzle;
  /** The scheme's extra inputs; each is sent only when the system's config lists it. */
  readonly scheme: SchemeInputsDraft;
  /** SUBS-021 · Null until a BOQ template fills the lines. */
  readonly filledFrom: FilledFrom | null;
  /** SUBS-027 · The unit cost date chosen, or the one a saved subsidy has; null is neither. */
  readonly unitCostAsOf: string | null;
}

/** SUBS-026 · One size of PVC pipe the farmer already has, as typed. */
export interface DraftPipe {
  readonly key: string;
  readonly sizeMm: string;
  /** Metres. */
  readonly qty: string;
  /** Rupees per metre. */
  readonly rate: string;
}

/** What the designer chose for a scheme's extra inputs, as typed. */
export interface SchemeInputsDraft {
  /** "" until a set size is chosen. */
  readonly pipeSizeMm: string;
  readonly spacingLabel: string;
  /** "0" is none. */
  readonly hydrocycloneM3: string;
  readonly gravelFilterM3: string;
  readonly headUnitExisting: boolean;
  readonly pvcExisting: boolean;
  /** SUBS-026 · Kept while the switch is off, and sent only while it is on. */
  readonly existingPvc: readonly DraftPipe[];
  /** Rupees, as the AP MIP portal prints them. */
  readonly guidedCost: string;
  readonly fittingsAmount: string;
}

/** SUBS-026 · The sizes the table starts with (BE-059). */
const STARTING_PIPE_SIZES = ["63", "75", "90"] as const;
/** The most rows the backend takes. */
export const MAX_PIPES = 20;

export function emptyPipe(sizeMm = ""): DraftPipe {
  return { key: createRequestId(), sizeMm, qty: "", rate: "" };
}

export function startingPipes(): readonly DraftPipe[] {
  return STARTING_PIPE_SIZES.map((size) => emptyPipe(size));
}

export function emptySchemeInputs(): SchemeInputsDraft {
  return {
    pipeSizeMm: "",
    spacingLabel: "",
    hydrocycloneM3: "0",
    gravelFilterM3: "0",
    headUnitExisting: false,
    pvcExisting: false,
    existingPvc: startingPipes(),
    guidedCost: "",
    fittingsAmount: "",
  };
}

/** Field path → what is wrong, in words. */
export type DraftProblems = Readonly<Record<string, string>>;

export interface CalculationPlan {
  /** Null while something required is missing or wrong: nothing is sent. */
  readonly request: CalculateRequest | null;
  readonly problems: DraftProblems;
  /** Required inputs not given yet — not mistakes, so they are not shown as errors. */
  readonly missing: readonly string[];
}

/** A line's rate takes paise per metre (four decimals, FS-056); other money takes two. */
const MAX_DECIMALS = { money: 2, rate: 4, area: 3, spacing: 2, qty: 3, pipe: 2 } as const;

export function emptyLine(): DraftLine {
  return { key: createRequestId(), description: "", uom: "", rate: "", qty: "" };
}

export function emptyCrop(): DraftCrop {
  return {
    key: createRequestId(),
    crop: null,
    interCrop: null,
    area: "",
    cropSpacing: "",
    lateralSpacing: "",
    lines: [emptyLine()],
  };
}

export function emptyDraft(systemType: SystemType): CalculatorDraft {
  return {
    systemType,
    crops: [emptyCrop()],
    headLines: [emptyLine()],
    sumpRate: "",
    groupTotalArea: "",
    installationRate: "",
    nozzle: "plastic",
    scheme: emptySchemeInputs(),
    filledFrom: null,
    unitCostAsOf: null,
  };
}

/** "12.50" with at most `places` decimals, never negative; null when it isn't one. */
function decimalProblem(value: string, places: number, what: string): string | null {
  const trimmed = value.trim();
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return `Enter ${what} as a number, like 1.25.`;
  const decimals = trimmed.split(".")[1]?.length ?? 0;
  if (decimals > places) {
    return `Use at most ${String(places)} decimal${places === 1 ? "" : "s"}.`;
  }
  return null;
}

function positiveProblem(value: string, places: number, what: string): string | null {
  const problem = decimalProblem(value, places, what);
  if (problem !== null) return problem;
  return /[1-9]/.test(value) ? null : `${capitalise(what)} must be more than 0.`;
}

function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** A row the designer hasn't started is left out rather than refused. */
export function isBlankLine(line: DraftLine): boolean {
  return (
    line.description.trim() === "" &&
    line.uom.trim() === "" &&
    line.rate.trim() === "" &&
    line.qty.trim() === ""
  );
}

/** SUBS-025 · The scheme whose printed quotation groups its field items (BE-058). */
const SECTIONED_SCHEME = "RJ";

/** Whether a design's field items take a section: Rajasthan's drip and mini sprinkler. */
export function takesSections(scheme: string | null, systemType: SystemType): boolean {
  return scheme === SECTIONED_SCHEME && systemType !== "sprinkler";
}

/**
 * A field item with a quantity and no section yet. It isn't refused, but one such item makes the
 * sheet print them all as one group, so the form asks for it.
 */
export function needsSection(line: DraftLine): boolean {
  return line.section === undefined && Number(line.qty.trim()) > 0;
}

/** FS-110 · A locked line names no item yet. */
export const PICK_FROM_PRICE_LIST = "Pick the item from the price list.";
/** FS-110 · A locked line's item has no price on the price date, so it can't be used. */
export const NOT_ON_PRICE_LIST = "No price for this item on the price list. Pick another.";

function lineProblems(
  lines: readonly DraftLine[],
  path: string,
  problems: Record<string, string>,
  locked: boolean,
  sectioned: boolean,
): SubsidyLineRequest[] {
  const out: SubsidyLineRequest[] = [];
  lines
    .filter((line) => !isBlankLine(line))
    .forEach((line, index) => {
      const at = `${path}[${String(index)}]`;
      // FS-110 · On a locked scheme the item, its unit and its rate come from the price list.
      if (locked && line.productId === undefined) {
        problems[`${at}.product_id`] = PICK_FROM_PRICE_LIST;
      } else if (locked && line.rate.trim() === "") {
        problems[`${at}.product_id`] = NOT_ON_PRICE_LIST;
      } else {
        if (line.description.trim() === "") problems[`${at}.description`] = "Name the item.";
        if (line.uom.trim() === "") problems[`${at}.uom`] = "Give its unit, like Mtr. or No.";
        const rate =
          line.rate.trim() === "" && line.productId !== undefined
            ? "No rate on the price list. Type it."
            : decimalProblem(line.rate, MAX_DECIMALS.rate, "the rate");
        if (rate !== null) problems[`${at}.rate`] = rate;
      }
      const qty =
        line.qty.trim() === "" && line.productId !== undefined
          ? "Type the quantity."
          : decimalProblem(line.qty, MAX_DECIMALS.qty, "the quantity");
      if (qty !== null) problems[`${at}.qty`] = qty;
      out.push({
        description: line.description.trim(),
        uom: line.uom.trim(),
        rate: line.rate.trim(),
        qty: line.qty.trim(),
        ...(line.productId === undefined ? {} : { product_id: line.productId }),
        ...(sectioned && line.section !== undefined ? { section: line.section } : {}),
      });
    });
  return out;
}

/**
 * The request for a draft, or why there isn't one yet. Keys a system doesn't take are left
 * out: Sprinkler sends no lines, no head unit and no group; the others send no nozzle.
 */
export function planCalculation(
  draft: CalculatorDraft,
  system: SystemConfig,
  /** The lead's scheme for an application; null leaves the backend's default (GGRC). */
  scheme: string | null = null,
  /** FS-110 · Lines must be price-list items (a GGRC calculation that will be saved). */
  locked = false,
  /** SUBS-027 · The unit cost date to send; null sends none. */
  unitCostAsOf: string | null = null,
): CalculationPlan {
  const problems: Record<string, string> = {};
  const missing: string[] = [];
  const isSprinkler = draft.systemType === "sprinkler";
  const sectioned = takesSections(scheme, draft.systemType);

  const crops: SubsidyCropRequest[] = draft.crops
    .slice(0, system.cropCountMax)
    .map((crop, index) => {
      const at = `crops[${String(index)}]`;
      if (crop.area.trim() === "") {
        missing.push(`${at}.area`);
      } else {
        const problem = positiveProblem(crop.area, MAX_DECIMALS.area, "the area");
        const range = isSprinkler ? sprinklerAreaRange(system.sprinklerAreas) : null;
        if (problem !== null) problems[`${at}.area`] = problem;
        else if (
          range !== null &&
          (Number(crop.area) < Number(range.min) || Number(crop.area) > Number(range.max))
        ) {
          problems[`${at}.area`] = `Between ${range.min} and ${range.max} Ha.`;
        }
      }
      if (crop.lateralSpacing.trim() === "") {
        missing.push(`${at}.lateral_spacing`);
      } else {
        const problem = positiveProblem(crop.lateralSpacing, MAX_DECIMALS.spacing, "the spacing");
        if (problem !== null) problems[`${at}.lateral_spacing`] = problem;
      }
      return {
        crop: crop.crop,
        inter_crop: crop.interCrop,
        area: crop.area.trim(),
        crop_spacing: crop.cropSpacing.trim(),
        lateral_spacing: crop.lateralSpacing.trim(),
        lines: isSprinkler
          ? []
          : lineProblems(crop.lines, `${at}.lines`, problems, locked, sectioned),
      };
    });

  const headLines = system.hasHeadUnit
    ? lineProblems(draft.headLines, "head_lines", problems, locked, false)
    : [];

  const optionalMoney = (value: string, field: string): string | undefined => {
    if (value.trim() === "") return undefined;
    const problem = decimalProblem(value, MAX_DECIMALS.money, "the rate");
    if (problem !== null) problems[field] = problem;
    return value.trim();
  };
  const installation = optionalMoney(draft.installationRate, "installation_rate_per_ha");
  const sump = isSprinkler ? undefined : optionalMoney(draft.sumpRate, "sump.rate_per_ha");

  let group: string | undefined;
  if (system.supportsGroup && draft.groupTotalArea.trim() !== "") {
    const problem = positiveProblem(draft.groupTotalArea, MAX_DECIMALS.area, "the group's area");
    if (problem === null) group = draft.groupTotalArea.trim();
    else problems.group_total_area = problem;
  }

  const extras = schemeInputsRequest(draft.scheme, system, problems, missing);

  if (missing.length > 0 || Object.keys(problems).length > 0) {
    return { request: null, problems, missing };
  }

  const request: CalculateRequest = {
    ...(scheme === null ? {} : { scheme }),
    system_type: draft.systemType,
    ...(unitCostAsOf === null ? {} : { unit_cost_as_of: unitCostAsOf }),
    crops,
    ...(system.hasHeadUnit ? { head_lines: headLines } : {}),
    ...(sump === undefined ? {} : { sump: { rate_per_ha: sump } }),
    ...(group === undefined ? {} : { group_total_area: group }),
    ...(installation === undefined ? {} : { installation_rate_per_ha: installation }),
    ...(isSprinkler ? { nozzle: draft.nozzle } : {}),
    ...extras,
  };
  return { request, problems, missing };
}

/** SUBS-026 · A row with neither metres nor a rate is left out, whatever its size. */
export function isBlankPipe(pipe: DraftPipe): boolean {
  return Number(pipe.qty) === 0 && Number(pipe.rate) === 0;
}

function pipeSizeProblem(value: string): string | null {
  if (value.trim() === "") return "Enter the pipe size in mm.";
  const size = Number(value);
  return /^\d+$/.test(value.trim()) && size >= 16 && size <= 500
    ? null
    : "The size is a whole number of mm, from 16 to 500.";
}

function pipeFigureProblem(value: string, what: string): string | null {
  return value.trim() === "" ? `Enter ${what}.` : positiveProblem(value, MAX_DECIMALS.pipe, what);
}

function existingPvcRequest(
  pipes: readonly DraftPipe[],
  problems: Record<string, string>,
): ExistingPipeRequest[] {
  return pipes
    .filter((pipe) => !isBlankPipe(pipe))
    .map((pipe, index) => {
      const at = `existing_pvc[${String(index)}]`;
      const size = pipeSizeProblem(pipe.sizeMm);
      const qty = pipeFigureProblem(pipe.qty, "the metres");
      const rate = pipeFigureProblem(pipe.rate, "the rate per metre");
      if (size !== null) problems[`${at}.size_mm`] = size;
      if (qty !== null) problems[`${at}.qty`] = qty;
      if (rate !== null) problems[`${at}.rate`] = rate;
      return { size_mm: Number(pipe.sizeMm), qty: pipe.qty.trim(), rate: pipe.rate.trim() };
    });
}

/**
 * SUBS-026 · Metres x rate in rupees, or null while either isn't a figure the backend takes. Both
 * have at most two decimals, so the product is exact in hundredths of a paisa.
 */
export function pipeAmount(pipe: DraftPipe): number | null {
  if (
    pipeFigureProblem(pipe.qty, "the metres") !== null ||
    pipeFigureProblem(pipe.rate, "the rate") !== null
  ) {
    return null;
  }
  return (Math.round(Number(pipe.qty) * 100) * Math.round(Number(pipe.rate) * 100)) / 10_000;
}

/** What the table takes off the unit cost, rounded to the paisa once, as the backend does. */
export function pipesTotal(pipes: readonly DraftPipe[]): number {
  const parts = pipes.reduce((sum, pipe) => sum + Math.round((pipeAmount(pipe) ?? 0) * 10_000), 0);
  return Math.round(parts / 100) / 100;
}

type SchemeInputsRequest = Pick<
  CalculateRequest,
  | "pipe_size_mm"
  | "spacing_label"
  | "hydrocyclone_m3"
  | "gravel_filter_m3"
  | "head_unit_existing"
  | "pvc_existing"
  | "existing_pvc"
  | "guided_cost"
  | "fittings_amount"
>;

/**
 * The scheme's extra inputs as the request takes them: only those the config lists, so a
 * Gujarat request is unchanged and AP's guided cost is never sent to another scheme (the
 * backend refuses it there). A required one not given yet is missing, not a mistake.
 */
function schemeInputsRequest(
  scheme: SchemeInputsDraft,
  system: SystemConfig,
  problems: Record<string, string>,
  missing: string[],
): SchemeInputsRequest {
  const asks = (input: SchemeInput): boolean => system.inputs.includes(input);
  const out: { -readonly [K in keyof SchemeInputsRequest]: SchemeInputsRequest[K] } = {};
  if (asks("pipe_size_mm")) {
    if (scheme.pipeSizeMm === "") missing.push("pipe_size_mm");
    else out.pipe_size_mm = Number(scheme.pipeSizeMm);
  }
  if (asks("spacing_label")) {
    if (scheme.spacingLabel === "") missing.push("spacing_label");
    else if (!system.spacingLabels.includes(scheme.spacingLabel)) {
      problems.spacing_label = "Choose one of the scheme's spacings.";
    } else out.spacing_label = scheme.spacingLabel;
  }
  if (asks("hydrocyclone_m3")) out.hydrocyclone_m3 = Number(scheme.hydrocycloneM3 || "0");
  if (asks("gravel_filter_m3")) out.gravel_filter_m3 = Number(scheme.gravelFilterM3 || "0");
  if (asks("head_unit_existing")) out.head_unit_existing = scheme.headUnitExisting;
  if (asks("pvc_existing")) {
    out.pvc_existing = scheme.pvcExisting;
    if (scheme.pvcExisting) {
      // SUBS-026 · Never the switch without its table: the backend would take a standard amount
      // off in its place. Until a pipe is typed there is nothing to send.
      out.existing_pvc = existingPvcRequest(scheme.existingPvc, problems);
      if (out.existing_pvc.length === 0) missing.push("existing_pvc");
    }
  }
  if (asks("guided_cost")) {
    if (scheme.guidedCost.trim() === "") missing.push("guided_cost");
    else {
      const problem = positiveProblem(scheme.guidedCost, MAX_DECIMALS.money, "the guided cost");
      if (problem === null) out.guided_cost = scheme.guidedCost.trim();
      else problems.guided_cost = problem;
    }
  }
  if (asks("fittings_amount")) {
    if (scheme.fittingsAmount.trim() === "") missing.push("fittings_amount");
    else {
      const problem = decimalProblem(scheme.fittingsAmount, MAX_DECIMALS.money, "the amount");
      if (problem === null) out.fittings_amount = scheme.fittingsAmount.trim();
      else problems.fittings_amount = problem;
    }
  }
  return out;
}

function rowPaths<TRow extends { readonly key: string }>(
  rows: readonly TRow[],
  base: string,
  isBlank: (row: TRow) => boolean,
): Readonly<Record<string, string>> {
  return Object.fromEntries(
    rows.filter((row) => !isBlank(row)).map((row, index) => [row.key, `${base}[${String(index)}]`]),
  );
}

/**
 * Each row's field path. A path counts only the rows that are sent, skipping blank ones, so
 * `crops[0].lines[1]` is the second filled row, wherever it sits on screen.
 */
export function linePaths(
  lines: readonly DraftLine[],
  base: string,
): Readonly<Record<string, string>> {
  return rowPaths(lines, base, isBlankLine);
}

/** SUBS-026 · The same for the farmer's own pipes. */
export function pipePaths(pipes: readonly DraftPipe[]): Readonly<Record<string, string>> {
  return rowPaths(pipes, "existing_pvc", isBlankPipe);
}

/**
 * Categories that apply on every crop block: the only ones an application or a subsidised
 * quotation may take (the backend refuses the rest on `category_code`).
 */
export function applicableEverywhere(
  result: SubsidyCalculation,
): SubsidyCalculation["crops"][number]["categories"] {
  const [first, ...rest] = result.crops;
  if (first === undefined) return [];
  return first.categories.filter(
    (category) =>
      category.applicable &&
      rest.every(
        (crop) => crop.categories.find((row) => row.code === category.code)?.applicable === true,
      ),
  );
}

/** Splits `code: sentence` on the first colon. A warning without a code is all sentence. */
export function readWarning(warning: string): { code: string; sentence: string } {
  const at = warning.indexOf(":");
  if (at <= 0) return { code: "", sentence: warning.trim() };
  return { code: warning.slice(0, at).trim(), sentence: warning.slice(at + 1).trim() };
}

/**
 * SUBS-002 · The Sprinkler table's range, from its steps ("0.4", "5"); null when the scheme
 * lists none. An area between two steps is calculated too (`subsidy-completion.md` §5).
 */
export function sprinklerAreaRange(
  areas: readonly string[] | null,
): { min: string; max: string } | null {
  const steps = (areas ?? []).map(Number).filter((area) => Number.isFinite(area));
  if (steps.length === 0) return null;
  return { min: String(Math.min(...steps)), max: String(Math.max(...steps)) };
}

export function sprinklerAreaHint(areas: readonly string[] | null): string {
  const range = sprinklerAreaRange(areas);
  return range === null
    ? "In hectares, up to three decimals."
    : `${range.min} to ${range.max} Ha. Between two of the table's steps, quantities use the next step up.`;
}
