import {
  infiniteQueryOptions,
  keepPreviousData,
  queryOptions,
  skipToken,
} from "@tanstack/react-query";

import type { ApplicationSubsidyNotes } from "@/features/quotations/lib/quotation-labels";

import {
  getGstSlabChoices,
  getPublicQuotation,
  getQuotation,
  getQuotationSubsidyCalculation,
  getQuotationTimeline,
  listPriceListChoices,
  listQuotationVersions,
  listQuotations,
  previewQuoteLines,
  searchProducts,
} from "./quotations.api";
import type {
  PriceListChoicesParams,
  QuoteLinesRequest,
  QuotationListParams,
} from "./quotations.schemas";

/** How often a just-sent quotation is re-read while its PDF renders (a few seconds). */
export const PDF_PENDING_POLL_MS = 3000;
/** How often the customer's page checks whether the PDF is ready. */
export const PUBLIC_PDF_POLL_MS = 4000;
/** How often a draft waiting on a discount approval is re-read: a manager decides in minutes. */
export const APPROVAL_PENDING_POLL_MS = 30_000;

/**
 * Query keys for quotations. Invalidate by prefix:
 *   quotationKeys.all      → everything about quotations
 *   quotationKeys.lists()  → every list, whatever the filters (including a lead's)
 */
export const quotationKeys = {
  all: ["quotations"] as const,
  lists: () => [...quotationKeys.all, "list"] as const,
  list: (params: QuotationListParams) => [...quotationKeys.lists(), params] as const,
  details: () => [...quotationKeys.all, "detail"] as const,
  detail: (quotationId: string) => [...quotationKeys.details(), quotationId] as const,
  timelines: () => [...quotationKeys.all, "timeline"] as const,
  timeline: (quotationId: string) => [...quotationKeys.timelines(), quotationId] as const,
  versionLists: () => [...quotationKeys.all, "versions"] as const,
  versions: (quotationId: string) => [...quotationKeys.versionLists(), quotationId] as const,
  shared: (token: string) => [...quotationKeys.all, "shared", token] as const,
  products: (q: string) => [...quotationKeys.all, "products", q] as const,
  previews: () => [...quotationKeys.all, "preview"] as const,
  preview: (request: QuoteLinesRequest) => [...quotationKeys.previews(), request] as const,
  gstSlabs: () => [...quotationKeys.all, "gst-slabs"] as const,
  priceListChoices: (params: PriceListChoicesParams) =>
    [...quotationKeys.all, "price-list-choices", params] as const,
  subsidyCalculation: (quotationId: string) =>
    [...quotationKeys.detail(quotationId), "subsidy-calculation"] as const,
  applicationNotes: (quotationId: string) =>
    [...quotationKeys.all, "application-notes", quotationId] as const,
};

/**
 * SUBS-023 · What the save from a subsidy application said about the subsidy. Only the save's
 * own answer carries it (BE-055), so it is kept apart from the quotation, which is read again.
 * Never fetched: the save writes it, and saving the subsidy clears it.
 */
export function applicationNotesQueryOptions(quotationId: string) {
  return queryOptions<ApplicationSubsidyNotes | null>({
    queryKey: quotationKeys.applicationNotes(quotationId),
    queryFn: skipToken,
    staleTime: Infinity,
    meta: { dataId: "SUBS-023" },
  });
}

/** QUOT-014 · The full calculation stored with a subsidised quotation, read when asked for. */
export function quotationSubsidyCalculationQueryOptions(quotationId: string) {
  return queryOptions({
    queryKey: quotationKeys.subsidyCalculation(quotationId),
    queryFn: ({ signal }) => getQuotationSubsidyCalculation(quotationId, signal),
    meta: { dataId: "QUOT-014" },
  });
}

/** QUOT-001 · Keeps the previous page on screen while the next one loads. */
export function quotationListQueryOptions(params: QuotationListParams) {
  return queryOptions({
    queryKey: quotationKeys.list(params),
    queryFn: ({ signal }) => listQuotations(params, signal),
    placeholderData: keepPreviousData,
    meta: { dataId: "QUOT-001" },
  });
}

/**
 * QUOT-002 · Re-reads every few seconds while the PDF is being rendered, and now and then
 * while a discount approval is pending (QUOT-007), then stops.
 */
export function quotationDetailQueryOptions(quotationId: string) {
  return queryOptions({
    queryKey: quotationKeys.detail(quotationId),
    queryFn: ({ signal }) => getQuotation(quotationId, signal),
    refetchInterval: (query) => {
      const quotation = query.state.data;
      if (quotation?.pdfState === "pending") return PDF_PENDING_POLL_MS;
      if (quotation?.approval?.status === "pending") return APPROVAL_PENDING_POLL_MS;
      return false;
    },
    // Someone who sends, then switches to WhatsApp, comes back to "Open PDF" (walk F-14).
    refetchIntervalInBackground: true,
    meta: { dataId: "QUOT-002" },
  });
}

/** MSTR-003 · The picker's results; the previous ones stay while the next search loads. */
export function productSearchQueryOptions(q: string) {
  return queryOptions({
    queryKey: quotationKeys.products(q),
    queryFn: ({ signal }) => searchProducts(q, signal),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    meta: { dataId: "MSTR-003" },
  });
}

/** QUOT-015 · The GST slabs on offer; an admin changes them rarely, so one read per screen. */
export function gstSlabChoicesQueryOptions() {
  return queryOptions({
    queryKey: quotationKeys.gstSlabs(),
    queryFn: ({ signal }) => getGstSlabChoices(signal),
    staleTime: 5 * 60_000,
    meta: { dataId: "QUOT-015" },
  });
}

/** QUOT-018 · The price lists a document may choose from; empty for partners (FS-098). */
export function priceListChoicesQueryOptions(params: PriceListChoicesParams) {
  return queryOptions({
    queryKey: quotationKeys.priceListChoices(params),
    queryFn: ({ signal }) => listPriceListChoices(params, signal),
    staleTime: 60_000,
    meta: { dataId: "QUOT-018" },
  });
}

/**
 * QUOT-005 · The priced basket. Keyed by the request, so an unchanged basket is not priced
 * twice; the previous figures stay on screen while the next ones load. Prices move rarely
 * but can, so a preview older than a minute is priced again.
 */
export function quotePreviewQueryOptions(request: QuoteLinesRequest) {
  return queryOptions({
    queryKey: quotationKeys.preview(request),
    queryFn: ({ signal }) => previewQuoteLines(request, signal),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    retry: false,
    meta: { dataId: "QUOT-005" },
  });
}

/** The first timeline page has no cursor. */
const NEWEST_TIMELINE_PAGE: string | null = null;

/** QUOT-009 · Every version of the quotation's number, oldest first. */
export function quotationVersionsQueryOptions(quotationId: string) {
  return queryOptions({
    queryKey: quotationKeys.versions(quotationId),
    queryFn: ({ signal }) => listQuotationVersions(quotationId, signal),
    meta: { dataId: "QUOT-009" },
  });
}

/** QUOT-010 · The quotation's history, newest first, a page at a time. */
export function quotationTimelineQueryOptions(quotationId: string) {
  return infiniteQueryOptions({
    queryKey: quotationKeys.timeline(quotationId),
    queryFn: ({ pageParam, signal }) =>
      getQuotationTimeline({ quotationId, cursor: pageParam }, signal),
    initialPageParam: NEWEST_TIMELINE_PAGE,
    getNextPageParam: (lastPage) => lastPage.nextCursor,
    meta: { dataId: "QUOT-010" },
  });
}

/**
 * QUOT-012 · The customer's page. Checks every few seconds until the PDF is ready. A 404 is
 * an unknown link — retrying cannot help.
 */
export function publicQuotationQueryOptions(token: string) {
  return queryOptions({
    queryKey: quotationKeys.shared(token),
    queryFn: ({ signal }) => getPublicQuotation(token, signal),
    refetchInterval: (query) => (query.state.data?.pdfReady === false ? PUBLIC_PDF_POLL_MS : false),
    refetchIntervalInBackground: true,
    retry: false,
    meta: { dataId: "QUOT-012" },
  });
}
