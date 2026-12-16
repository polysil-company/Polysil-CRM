import type {
  FillLine,
  FillResult,
  FillWarning,
} from "@/features/subsidy/api/boq-templates.schemas";
import type { SystemConfig } from "@/features/subsidy/api/subsidy.schemas";
import { createRequestId } from "@/lib/api/request-id";

import {
  emptyLine,
  isBlankLine,
  type CalculatorDraft,
  type DraftLine,
  type LineNote,
} from "./calculator-draft";

/**
 * SUBS-021 · Start from a BOQ template: what the calculator sends to fill one, and how the
 * filled lines replace the designer's. A null rate or quantity stays blank — never 0 — so the
 * calculation waits until it is typed; the fill's warnings land on their lines or show once.
 */

const AREA = /^\d+(\.\d{1,3})?$/;

/** The handover's words for each warning, by code. Unknown codes show the backend's message. */
const WARNING_TEXT: Readonly<Record<string, string>> = {
  no_rate: "No rate on the price list. Type it.",
  no_price_list: "No price list in force for this state. Type the rates.",
  provisional_rate: "Provisional rate",
  rate_from_general_list: "Rate from the general list, not the subsidy list",
  mixed_price_lists: "Rates come from more than one price list",
  qty_rounded: "Quantity rounded up to a whole unit",
  template_other_state: "This template is for another state",
  rates_exclude_gst: "This state's scheme uses rates including GST. Check the rates.",
  portal_rates_expected: "This state's scheme uses the portal's rates. Check the rates.",
  head_unit_not_taken: "This scheme's system has no head unit. Remove the head-unit lines.",
  no_scheme: "No subsidy scheme covers this state.",
};

export function warningText(warning: FillWarning): string {
  // A skipped row names its product, so the backend's sentence is the one to show.
  if (warning.code === "row_skipped") return warning.message;
  return WARNING_TEXT[warning.code] ?? warning.message;
}

/** The areas a fill is worked out for: every crop block's, then the group's. */
export interface FillAreas {
  readonly crops: readonly { readonly area: string }[];
  readonly groupTotalArea: string | null;
}

/**
 * The crop blocks' areas and the group area, as the fill takes them; null while any crop's area
 * is missing or not a number (the per-hectare quantities would be wrong).
 */
export function fillAreas(draft: CalculatorDraft, system: SystemConfig): FillAreas | null {
  const crops = draft.crops.slice(0, system.cropCountMax).map((crop) => crop.area.trim());
  if (crops.some((area) => !AREA.test(area) || Number(area) <= 0)) return null;
  const group = draft.groupTotalArea.trim();
  const groupTotalArea =
    system.supportsGroup && AREA.test(group) && Number(group) > 0 ? group : null;
  return { crops: crops.map((area) => ({ area })), groupTotalArea };
}

/** A short fingerprint of the areas, to tell when they changed since the fill. */
export function areasSignature(areas: FillAreas): string {
  return [...areas.crops.map((crop) => crop.area), `group:${areas.groupTotalArea ?? ""}`].join("|");
}

/** True when the areas changed since the lines were filled, so per-hectare quantities are stale. */
export function areasChangedSinceFill(draft: CalculatorDraft, system: SystemConfig): boolean {
  if (draft.filledFrom === null) return false;
  const areas = fillAreas(draft, system);
  return areas === null || areasSignature(areas) !== draft.filledFrom.areas;
}

/** True when the designer has typed any line a fill would replace. */
export function hasTypedLines(draft: CalculatorDraft, system: SystemConfig): boolean {
  const lines = [
    ...(system.hasHeadUnit ? draft.headLines : []),
    ...draft.crops.slice(0, system.cropCountMax).flatMap((crop) => crop.lines),
  ];
  return lines.some((line) => !isBlankLine(line));
}

const HEAD_PATH = /^head_lines\[(\d+)\]\.(rate|qty)$/;
const CROP_PATH = /^crops\[(\d+)\]\.lines\[(\d+)\]\.(rate|qty)$/;

type NoteField = LineNote["field"];

function asField(value: string | undefined): NoteField | null {
  return value === "rate" || value === "qty" ? value : null;
}

/** The fill's line warnings by where they land: `head:<j>` or `crop:<i>:<j>`. */
function notesByLine(warnings: readonly FillWarning[]): ReadonlyMap<string, LineNote[]> {
  const notes = new Map<string, LineNote[]>();
  const add = (at: string, field: NoteField | null, text: string): void => {
    if (field === null) return;
    notes.set(at, [...(notes.get(at) ?? []), { field, text }]);
  };
  for (const warning of warnings) {
    // A blank rate already says to type it (the calculation's own check), so no_rate adds nothing.
    if (warning.path === null || warning.code === "no_rate") continue;
    const head = HEAD_PATH.exec(warning.path);
    if (head !== null) {
      add(`head:${head[1] ?? ""}`, asField(head[2]), warningText(warning));
      continue;
    }
    const crop = CROP_PATH.exec(warning.path);
    if (crop !== null) {
      add(`crop:${crop[1] ?? ""}:${crop[2] ?? ""}`, asField(crop[3]), warningText(warning));
    }
  }
  return notes;
}

/** Warnings shown once, above the lines: every one that isn't about a single line. */
export function fillBanners(fill: FillResult): readonly string[] {
  return fill.warnings
    .filter((warning) => warning.path === null)
    .map(warningText)
    .filter((text, index, all) => all.indexOf(text) === index);
}

/**
 * What a fill came from, for its confirmation: the template, then the price lists its rates
 * were taken from (the response's `price_lists`), a provisional one marked so.
 */
export function fillSourceText(fill: FillResult): string {
  const lists = fill.priceLists.map((list) =>
    list.provisional ? `${list.name} (provisional)` : list.name,
  );
  const from = `From ${fill.template.name}.`;
  return lists.length === 0 ? from : `${from} Rates from ${lists.join(", ")}.`;
}

/** "4850.0000" reads "4850.00", "15.2500" "15.25"; paise per metre ("1.2345") stay. */
export function tidyRate(rate: string): string {
  const match = /^(\d+)\.(\d{2})(\d*?)0*$/.exec(rate);
  return match === null ? rate : `${match[1] ?? ""}.${match[2] ?? ""}${match[3] ?? ""}`;
}

function toDraftLine(line: FillLine, notes: readonly LineNote[] | undefined): DraftLine {
  return {
    key: createRequestId(),
    description: line.description,
    uom: line.uom,
    // Null stays blank: the calculation waits until it is typed. Never 0.
    rate: line.rate === null ? "" : tidyRate(line.rate),
    qty: line.qty ?? "",
    productId: line.productId,
    ...(notes === undefined || notes.length === 0 ? {} : { notes }),
  };
}

function orEmpty(lines: readonly DraftLine[]): readonly DraftLine[] {
  return lines.length === 0 ? [emptyLine()] : lines;
}

/**
 * The draft with the head-unit lines and every crop block's lines replaced by the fill's. The
 * crops themselves (crop, area, spacing) and everything else stay as typed.
 */
export function applyFill(
  draft: CalculatorDraft,
  fill: FillResult,
  areas: FillAreas,
  system: SystemConfig,
): CalculatorDraft {
  const notes = notesByLine(fill.warnings);
  return {
    ...draft,
    headLines: system.hasHeadUnit
      ? orEmpty(
          fill.headLines.map((line, index) =>
            toDraftLine(line, notes.get(`head:${String(index)}`)),
          ),
        )
      : draft.headLines,
    crops: draft.crops.map((crop, cropIndex) => {
      const filled = fill.crops[cropIndex];
      if (filled === undefined) return crop;
      return {
        ...crop,
        lines: orEmpty(
          filled.lines.map((line, index) =>
            toDraftLine(line, notes.get(`crop:${String(cropIndex)}:${String(index)}`)),
          ),
        ),
      };
    }),
    filledFrom: {
      templateId: fill.template.id,
      templateName: fill.template.name,
      areas: areasSignature(areas),
    },
  };
}
