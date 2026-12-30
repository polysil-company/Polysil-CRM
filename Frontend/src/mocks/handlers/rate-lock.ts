import { z } from "zod";

import { MOCK_PRODUCTS, mockLine } from "@/mocks/data/quotations";
import { mockDb } from "@/mocks/db";

import { errorResponse } from "./shared";

/** An item's price-list unit and rate on the price date; null when no list prices it. */
type PriceOf = (productId: string) => { readonly uom: string; readonly rate: string } | null;

/** The general list's price of one unit, as the quote-lines preview prices it. */
export function mockListPrice(productId: string): { uom: string; rate: string } | null {
  const product = MOCK_PRODUCTS.find((item) => item.id === productId);
  if (product === undefined) return null;
  const line = mockLine(1, product, 1, [0, 0, 0], false, mockDb.priceVersion);
  return { uom: line.uom, rate: line.rate };
}

const lineSchema = z.object({
  product_id: z.string().nullish(),
  uom: z.string().default(""),
  rate: z.string().default(""),
  qty: z.string().default("0"),
});

const calculationSchema = z.object({
  head_lines: z.array(lineSchema).default([]),
  crops: z.array(z.object({ lines: z.array(lineSchema).default([]) })).default([]),
});

type CalculationLine = readonly [path: string, line: z.output<typeof lineSchema>];

/** Every line with the path a save names it by (`calculation.…`); null when it can't be read. */
function linesOf(calculation: unknown): readonly CalculationLine[] | null {
  const parsed = calculationSchema.safeParse(calculation);
  if (!parsed.success) return null;
  return [
    ...parsed.data.head_lines.map((line, i): CalculationLine => [
      `calculation.head_lines[${String(i)}]`,
      line,
    ]),
    ...parsed.data.crops.flatMap((crop, c) =>
      crop.lines.map((line, i): CalculationLine => [
        `calculation.crops[${String(c)}].lines[${String(i)}]`,
        line,
      ]),
    ),
  ];
}

/**
 * BE-060 · `rate_lock.check_quantities`: a save refuses 1.19 of an item sold by the piece, on
 * its line, in a quotation's words. Every scheme; a line in another unit is left alone.
 */
export function quantityRefusal(calculation: unknown): Response | null {
  const bad: Record<string, string> = {};
  for (const [path, line] of linesOf(calculation) ?? []) {
    const product = MOCK_PRODUCTS.find((item) => item.id === line.product_id);
    if (product?.uom.toLowerCase() !== line.uom.trim().toLowerCase()) continue;
    const decimals = line.qty.split(".")[1]?.replace(/0+$/, "").length ?? 0;
    if (decimals > product.uomDecimals) {
      bad[`${path}.qty`] =
        `${product.uom} takes ${String(product.uomDecimals)} decimal places; ${line.qty} has more.`;
    }
  }
  return Object.keys(bad).length === 0
    ? null
    : errorResponse(422, "validation_failed", "Check the highlighted fields.", bad);
}

/**
 * FS-110 Part A · `rate_lock.check`: on a GGRC save every material line is a price-list item
 * at the list's rate and unit. Paths are the save's (`calculation.…`). Null when it passes.
 */
export function rateLockRefusal(
  calculation: unknown,
  priceOf: PriceOf = mockListPrice,
): Response | null {
  const lines = linesOf(calculation);
  if (lines === null) return null;
  const missing = Object.fromEntries(
    lines
      .filter(([, line]) => line.product_id == null || line.product_id === "")
      .map(([path]) => [`${path}.product_id`, "Pick the item from the price list."]),
  );
  if (Object.keys(missing).length > 0) {
    return errorResponse(
      422,
      "product_required",
      "On a GGRC quotation every item comes from the price list.",
      missing,
    );
  }
  const today = new Date().toISOString().slice(0, 10);
  const bad: Record<string, string> = {};
  let code = "rate_locked";
  for (const [path, line] of lines) {
    const listed = priceOf(line.product_id ?? "");
    if (listed === null) {
      bad[`${path}.product_id`] = `No price on ${today} in the price list.`;
      code = "product_not_priced";
    } else if (line.uom.trim().toLowerCase() !== listed.uom.toLowerCase()) {
      bad[`${path}.uom`] = `This item is sold per ${listed.uom}.`;
      if (code === "rate_locked") code = "uom_mismatch";
    } else if (Number(line.rate) !== Number(listed.rate)) {
      bad[`${path}.rate`] = `The price list says ${listed.rate} on ${today}.`;
    }
  }
  return Object.keys(bad).length === 0
    ? null
    : errorResponse(422, code, "GGRC rates come from the price list on the price date.", bad);
}
