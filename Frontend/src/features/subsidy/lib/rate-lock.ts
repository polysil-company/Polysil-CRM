import type { Quotation, QuoteLinesRequest } from "@/features/quotations/api/quotations.schemas";
import { DEFAULT_SUBSIDY_SCHEME } from "@/features/subsidy/api/subsidy.schemas";

import type { DraftProblems } from "./calculator-draft";

/**
 * SUBS-002 · FS-110 Part A: on a GGRC subsidy every material line is a price-list item, at the
 * list's rate and unit on the price date. The designer picks the item; nothing is typed. It is
 * checked where a calculation is saved (a subsidised quotation's subsidy, a new application);
 * the standalone calculator is a preview and still takes typed lines.
 */

/** The schemes whose saved lines come from the price list (backend `rate_lock.LOCKED_SCHEMES`). */
const LOCKED_SCHEMES: ReadonlySet<string> = new Set(["GGRC"]);

/** Whether a saved calculation under this scheme takes only price-list lines; null is GGRC. */
export function isRateLocked(scheme: string | null): boolean {
  return LOCKED_SCHEMES.has((scheme ?? DEFAULT_SUBSIDY_SCHEME).toUpperCase());
}

/** Where the rates come from: priced as the backend's save prices them. */
export interface PriceSource {
  readonly placeOfSupplyTerritoryId: string;
  readonly partnerId: string | null;
  readonly chosenPriceListId: string | null;
  /** The price date; null is today. */
  readonly asOf: string | null;
}

/** A subsidised quotation's subsidy is priced on its own price date, place and list (EC-6). */
export function priceSourceOfQuotation(quotation: Quotation): PriceSource {
  return {
    placeOfSupplyTerritoryId: quotation.placeOfSupply.territory.id,
    partnerId: quotation.partner?.id ?? null,
    chosenPriceListId: quotation.chosenPriceList?.id ?? null,
    asOf: quotation.priceEffectiveDate,
  };
}

/**
 * One unit of each item, priced on the subsidised list, to read their rates and units. One is a
 * stand-in, not a quantity to sell, so an item sold in packs isn't refused for it (BE-054).
 */
export function priceRequestOf(
  source: PriceSource,
  ...productIds: readonly string[]
): QuoteLinesRequest {
  return {
    place_of_supply_territory_id: source.placeOfSupplyTerritoryId,
    lines: productIds.map((productId) => ({
      product_id: productId,
      qty: "1",
      discount_pct: "0",
      discount2_pct: "0",
      discount3_pct: "0",
    })),
    sales_type: "subsidised",
    rates_only: true,
    ...(source.asOf === null ? {} : { as_of: source.asOf }),
    ...(source.partnerId === null ? {} : { partner_id: source.partnerId }),
    ...(source.chosenPriceListId === null
      ? {}
      : { chosen_price_list_id: source.chosenPriceListId }),
  };
}

/**
 * A save's field errors, keyed as the calculator's inputs are: the save nests the calculation
 * under `calculation.`, which the calculator's own paths leave out.
 */
export function calculationProblemsOf(fields: Readonly<Record<string, string>>): {
  readonly placed: DraftProblems;
  readonly other: readonly [string, string][];
} {
  const placed: Record<string, string> = {};
  const other: [string, string][] = [];
  for (const [path, message] of Object.entries(fields)) {
    if (path.startsWith("calculation.")) placed[path.slice("calculation.".length)] = message;
    else other.push([path, message]);
  }
  return { placed, other };
}

/**
 * The lines a save's 422 shows under its button: the calculation's own refusals go on their
 * inputs (`placed`), so the list says only to correct them, then names the rest.
 */
export function saveRefusalLines(
  placed: DraftProblems,
  other: readonly (readonly [string, string])[],
): string[] {
  return [
    ...(Object.keys(placed).length > 0 ? ["Correct the marked items above, then save again."] : []),
    ...other.map(([path, message]) =>
      path === "category_code" ? `Category: ${message}` : `${path}: ${message}`,
    ),
  ];
}
