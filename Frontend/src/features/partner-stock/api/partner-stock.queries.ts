import { infiniteQueryOptions, keepPreviousData, queryOptions } from "@tanstack/react-query";

import { listPartnerInvoices, listPartnerMovements, listPartnerStock } from "./partner-stock.api";
import type {
  PartnerInvoiceParams,
  PartnerMovementParams,
  PartnerStockParams,
} from "./partner-stock.schemas";

/**
 * Query keys for a partner's books. Invalidate by prefix:
 *   partnerStockKeys.stock    → the stock list and its movements
 *   partnerStockKeys.invoices → the invoices
 */
export const partnerStockKeys = {
  all: ["partner-stock"] as const,
  stock: ["partner-stock", "stock"] as const,
  list: (params: PartnerStockParams) => [...partnerStockKeys.stock, "list", params] as const,
  onHand: (productId: string) => [...partnerStockKeys.stock, "on-hand", productId] as const,
  movements: (params: PartnerMovementParams) =>
    [...partnerStockKeys.stock, "movements", params] as const,
  invoices: ["partner-stock", "invoices"] as const,
  invoiceList: (params: PartnerInvoiceParams) =>
    [...partnerStockKeys.invoices, "list", params] as const,
};

const FIRST_PAGE: string | null = null;

/** CHNL-009 · The partner's stock, page by page. */
export function partnerStockQueryOptions(params: PartnerStockParams) {
  return infiniteQueryOptions({
    queryKey: partnerStockKeys.list(params),
    queryFn: ({ pageParam, signal }) => listPartnerStock({ ...params, cursor: pageParam }, signal),
    initialPageParam: FIRST_PAGE,
    getNextPageParam: (page) => page.nextCursor,
    placeholderData: keepPreviousData,
    meta: { dataId: "CHNL-009" },
  });
}

/**
 * CHNL-010 · What the signed-in partner holds of one product now, or null when it has never
 * held it: shown beside each line of a record, so an opening balance types only the difference.
 */
export function partnerOnHandQueryOptions(productId: string) {
  return queryOptions({
    queryKey: partnerStockKeys.onHand(productId),
    queryFn: async ({ signal }) => {
      const page = await listPartnerStock(
        { partnerId: null, productId, cursor: FIRST_PAGE },
        signal,
      );
      return page.items[0] ?? null;
    },
    meta: { dataId: "CHNL-010" },
  });
}

/** CHNL-009 · The partner's movements, page by page. */
export function partnerMovementsQueryOptions(params: PartnerMovementParams) {
  return infiniteQueryOptions({
    queryKey: partnerStockKeys.movements(params),
    queryFn: ({ pageParam, signal }) =>
      listPartnerMovements({ ...params, cursor: pageParam }, signal),
    initialPageParam: FIRST_PAGE,
    getNextPageParam: (page) => page.nextCursor,
    placeholderData: keepPreviousData,
    meta: { dataId: "CHNL-009" },
  });
}

/** CHNL-011 · The partner's invoices, page by page. */
export function partnerInvoicesQueryOptions(params: PartnerInvoiceParams) {
  return infiniteQueryOptions({
    queryKey: partnerStockKeys.invoiceList(params),
    queryFn: ({ pageParam, signal }) =>
      listPartnerInvoices({ ...params, cursor: pageParam }, signal),
    initialPageParam: FIRST_PAGE,
    getNextPageParam: (page) => page.nextCursor,
    placeholderData: keepPreviousData,
    meta: { dataId: "CHNL-011" },
  });
}
