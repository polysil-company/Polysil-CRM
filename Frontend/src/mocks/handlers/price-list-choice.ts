import { http, HttpResponse } from "msw";

import type { PriceListChoiceWire } from "@/features/quotations/api/quotations.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { isPartnerRole } from "@/lib/auth/roles";
import { readMockRole } from "@/lib/dev/mock-settings";
import { todayInIndia } from "@/lib/format";
import type { MockPriceList } from "@/mocks/data/products";
import { mockTerritoryLineage } from "@/mocks/data/territories";
import { mockDb } from "@/mocks/db";

import { applyScenario } from "./scenario";
import { errorResponse } from "./shared";

/**
 * QUOT-018 · FS-098: a price list chosen on a quotation or order, as the backend checks it. The
 * mock keeps it simple: a list applies when it is published, switched on, in force on the date,
 * for the delivery state (or every state), and for the partner's tier (or every tier).
 */

/** The list's own sale type: commercial for a sample or a replacement, as the backend reads it. */
function saleTypeOf(salesType: string | null): string | null {
  if (salesType === "sample" || salesType === "replacement") return "commercial";
  return salesType;
}

function stateIdOf(placeId: string): string | null {
  return mockTerritoryLineage(placeId).find((territory) => territory.level === "state")?.id ?? null;
}

function tierOf(partnerId: string | null): string | null {
  if (partnerId === null) return null;
  return mockDb.partners.find((partner) => partner.id === partnerId)?.partner_type ?? null;
}

/** Whether a list may price this document. */
function applies(
  list: MockPriceList,
  scope: {
    readonly placeId: string;
    readonly partnerId: string | null;
    readonly asOf: string;
    readonly salesType: string | null;
  },
): boolean {
  if (list.status !== "published" || !list.is_active) return false;
  if (list.effective_from > scope.asOf) return false;
  if (list.effective_to !== null && list.effective_to <= scope.asOf) return false;
  if (list.state_territory !== null && list.state_territory.id !== stateIdOf(scope.placeId)) {
    return false;
  }
  const tier = tierOf(scope.partnerId);
  if (list.channel_tier !== null && list.channel_tier !== tier) return false;
  // A subsidised document is offered subsidy and general lists only.
  if (scope.salesType === "subsidised") {
    return list.sales_type == null || list.sales_type === "subsidised";
  }
  return true;
}

function matchesSaleType(list: MockPriceList, salesType: string | null): boolean {
  return list.sales_type != null && list.sales_type === saleTypeOf(salesType);
}

/** The list stored as `chosen_price_list`, or null. */
export function chosenListRef(listId: string | null): { id: string; name: string } | null {
  if (listId === null) return null;
  const list = mockDb.priceLists.find((item) => item.id === listId);
  return list === undefined ? null : { id: list.id, name: list.name };
}

/** The rate a chosen list gives a product, in paise as the mock prices; null when it lacks one. */
export function chosenRate(listId: string, productId: string): number | null {
  const rate = mockDb.priceLists.find((item) => item.id === listId)?.rates.get(productId);
  return rate === undefined ? null : Math.round(Number(rate) * 100);
}

export function chosenListName(listId: string): string {
  return mockDb.priceLists.find((item) => item.id === listId)?.name ?? "the chosen list";
}

/**
 * Refuses a choice: a partner may not choose (403 price_list_staff_only), and a list that does
 * not apply is 422 price_list_not_applicable on `chosen_price_list_id`, plus `changedField` (the
 * field the user just changed) when one is given. Null when the choice stands.
 */
export function chosenListRefusal(
  listId: string | null | undefined,
  scope: {
    readonly placeId: string;
    readonly partnerId: string | null;
    readonly asOf: string;
    readonly salesType: string | null;
  },
  options: { readonly sentByUser: boolean; readonly changedField?: string } = {
    sentByUser: true,
  },
): Response | null {
  if (listId === undefined || listId === null) return null;
  if (options.sentByUser && isPartnerRole(readMockRole())) {
    return errorResponse(403, "price_list_staff_only", "Only staff choose a price list.", {
      chosen_price_list_id: "staff only",
    });
  }
  const list = mockDb.priceLists.find((item) => item.id === listId);
  if (list !== undefined && applies(list, scope)) return null;
  const message = `${list?.name ?? "This list"} does not apply to this place, partner, date or type`;
  return errorResponse(422, "price_list_not_applicable", `${message}.`, {
    chosen_price_list_id: message,
    ...(options.changedField === undefined ? {} : { [options.changedField]: message }),
  });
}

/** The warning a document carries when its chosen list is of another sale type. */
export function otherSaleTypeWarning(listId: string | null, salesType: string | null): string[] {
  if (listId === null) return [];
  const list = mockDb.priceLists.find((item) => item.id === listId);
  if (list === undefined || list.sales_type == null || matchesSaleType(list, salesType)) return [];
  return [
    `price_list_other_sale_type: ${list.name} prices ${list.sales_type} sales; this one is ${salesType ?? "general"}`,
  ];
}

export const priceListChoiceHandlers = [
  http.get(buildApiUrl("/pricing/price-list-choices"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const url = new URL(request.url);
    const placeId = url.searchParams.get("place_of_supply_territory_id") ?? "";
    if (placeId === "") {
      return errorResponse(422, "validation_error", "Name the place of supply.", {
        place_of_supply_territory_id: "required",
      });
    }
    // Dealers, distributors and farmers always get an empty list.
    if (isPartnerRole(readMockRole())) return HttpResponse.json({ data: [] });
    const scope = {
      placeId,
      partnerId: url.searchParams.get("partner_id"),
      asOf: url.searchParams.get("as_of") ?? todayInIndia(),
      salesType: url.searchParams.get("sales_type"),
    };
    const rank = (list: MockPriceList): number =>
      matchesSaleType(list, scope.salesType) ? 0 : list.sales_type == null ? 1 : 2;
    const data: PriceListChoiceWire[] = mockDb.priceLists
      .filter((list) => applies(list, scope))
      .sort((left, right) => rank(left) - rank(right) || left.name.localeCompare(right.name))
      .map((list) => ({
        id: list.id,
        name: list.name,
        sales_type: list.sales_type ?? null,
        state_territory: list.state_territory,
        channel_tier: list.channel_tier,
        effective_from: list.effective_from,
        effective_to: list.effective_to,
        item_count: list.rates.size,
        is_provisional: list.is_provisional,
        matches_sale_type: matchesSaleType(list, scope.salesType),
      }));
    return HttpResponse.json({ data });
  }),
];
