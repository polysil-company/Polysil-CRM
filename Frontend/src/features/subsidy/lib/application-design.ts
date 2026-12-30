import type {
  ApplicationDesign,
  DesignLine,
} from "@/features/subsidy/api/subsidy-applications.schemas";
import type { Nozzle, SystemType } from "@/features/subsidy/api/subsidy.schemas";
import { createRequestId } from "@/lib/api/request-id";

import { emptyLine, startingPipes, type CalculatorDraft, type DraftLine } from "./calculator-draft";
import { tidyRate } from "./template-fill";

/**
 * SUBS-023 · What a quotation takes from a subsidy application: its items for the builder, and
 * its design for the subsidy step. Quantities stay decimal strings, as the application has them.
 */

/** One catalogue item with its quantity across the head unit and every crop block. */
export interface DesignItem {
  readonly productId: string;
  readonly description: string;
  readonly qty: string;
}

export interface DesignItems {
  readonly items: readonly DesignItem[];
  /** Lines typed by hand: no catalogue item to put on a quotation. */
  readonly typed: readonly DesignLine[];
}

/** Quantities carry at most three decimals, so they add up exactly in thousandths. */
function thousandths(qty: string): number {
  return Math.round(Number(qty) * 1000);
}

function linesOf({ design }: ApplicationDesign): readonly DesignLine[] {
  return [...design.headLines, ...design.crops.flatMap((crop) => crop.lines)];
}

/** The application's items in its own order; one used in several places is added up. */
export function itemsOfDesign(application: ApplicationDesign): DesignItems {
  const totals = new Map<string, { description: string; qty: number }>();
  const typed: DesignLine[] = [];
  for (const line of linesOf(application)) {
    const qty = thousandths(line.qty);
    if (qty === 0) continue;
    if (line.productId === null) {
      typed.push(line);
      continue;
    }
    const seen = totals.get(line.productId);
    totals.set(line.productId, {
      description: seen?.description ?? line.description,
      qty: (seen?.qty ?? 0) + qty,
    });
  }
  return {
    items: [...totals].map(([productId, { description, qty }]) => ({
      productId,
      description,
      qty: String(qty / 1000),
    })),
    typed,
  };
}

/** The catalogue items a design names, each once: what the price list is asked for. */
export function productIdsOf(application: ApplicationDesign): string[] {
  return [
    ...new Set(
      linesOf(application).flatMap((line) => (line.productId === null ? [] : [line.productId])),
    ),
  ];
}

/** An item on the price list: its name, unit and rate there. */
export interface ListPrice {
  readonly description: string;
  readonly uom: string;
  readonly rate: string;
}

/** The items' prices by product id; an item no list prices is absent. */
export type ListPrices = ReadonlyMap<string, ListPrice>;

/**
 * A line as the calculator takes it. With `prices` (GGRC, FS-110) the name, unit and rate are
 * the price list's today, not the application's; an unpriced item keeps a blank rate, and a
 * typed one names what to pick. Without, the line is copied as it was.
 */
function toDraftLine(line: DesignLine, prices: ListPrices | null): DraftLine {
  const base = {
    key: createRequestId(),
    description: line.description,
    uom: line.uom,
    rate: tidyRate(line.rate),
    qty: line.qty,
    ...(line.section === null ? {} : { section: line.section }),
  };
  if (line.productId === null) {
    return prices === null
      ? base
      : {
          ...base,
          notes: [{ field: "qty", text: `for “${line.description}” in the application` }],
        };
  }
  const listed = prices === null ? {} : (prices.get(line.productId) ?? { rate: "" });
  return { ...base, ...listed, productId: line.productId };
}

function toDraftLines(
  lines: readonly DesignLine[],
  prices: ListPrices | null,
): readonly DraftLine[] {
  return lines.length === 0 ? [emptyLine()] : lines.map((line) => toDraftLine(line, prices));
}

/** "0" and "0.00" are how the backend stores a cost nobody typed. */
function orBlank(value: string | null): string {
  return value === null || Number(value) === 0 ? "" : value;
}

/** "20.00" → "20", as the size choices are written. */
function sizeOf(value: string | number | null): string {
  return String(Number(value ?? 0));
}

/** The calculator as the application's designer left it. */
export function draftOfDesign(
  { design }: ApplicationDesign,
  systemType: SystemType,
  prices: ListPrices | null,
): CalculatorDraft {
  const nozzle: Nozzle = design.nozzle ?? "plastic";
  return {
    systemType,
    crops: design.crops.map((crop) => ({
      key: createRequestId(),
      crop: crop.crop,
      interCrop: crop.interCrop,
      area: crop.area,
      cropSpacing: crop.cropSpacing,
      lateralSpacing: crop.lateralSpacing,
      lines: toDraftLines(crop.lines, prices),
    })),
    headLines: toDraftLines(design.headLines, prices),
    sumpRate: orBlank(design.sumpRate),
    groupTotalArea: design.groupTotalArea ?? "",
    installationRate: orBlank(design.installationRate),
    nozzle,
    scheme: {
      pipeSizeMm: design.pipeSizeMm === null ? "" : String(design.pipeSizeMm),
      spacingLabel: design.spacingLabel ?? "",
      hydrocycloneM3: sizeOf(design.hydrocycloneM3),
      gravelFilterM3: sizeOf(design.gravelFilterM3),
      headUnitExisting: design.headUnitExisting,
      pvcExisting: design.pvcExisting,
      existingPvc:
        design.existingPvc.length === 0
          ? startingPipes()
          : design.existingPvc.map((pipe) => ({
              key: createRequestId(),
              sizeMm: String(pipe.sizeMm),
              qty: pipe.qty,
              rate: pipe.rate,
            })),
      guidedCost: design.guidedCost ?? "",
      fittingsAmount: design.fittingsAmount ?? "",
    },
    filledFrom: null,
    unitCostAsOf: design.unitCostAsOf,
  };
}

/** Why an application's design can't fill this quotation's subsidy, in words; null when it can. */
export function designMismatch(
  application: ApplicationDesign,
  wanted: { readonly leadId: string; readonly scheme: string; readonly systemType: SystemType },
): string | null {
  if (application.leadId !== wanted.leadId) return "it belongs to another lead";
  if (application.design.scheme.toUpperCase() !== wanted.scheme.toUpperCase()) {
    return `it was made under ${application.design.scheme}, and the lead is now under ${wanted.scheme}`;
  }
  if (application.design.systemType !== wanted.systemType) {
    return "the lead's irrigation system has changed since";
  }
  return null;
}
