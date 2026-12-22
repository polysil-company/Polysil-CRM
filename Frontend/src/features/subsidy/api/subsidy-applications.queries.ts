import { infiniteQueryOptions, queryOptions } from "@tanstack/react-query";

import { previewQuoteLines } from "@/features/quotations/api/quotations.api";
import { productIdsOf, type ListPrices } from "@/features/subsidy/lib/application-design";
import { priceRequestOf, type PriceSource } from "@/features/subsidy/lib/rate-lock";
import { isApiError, readFieldErrors } from "@/lib/api/errors";

import {
  getApplication,
  getApplicationDesign,
  getDocumentLink,
  getLeadScheme,
  getStoredCalculation,
  listApplications,
  listChecklist,
  listDocumentTypes,
  listStageDefs,
  listStageEntries,
} from "./subsidy-applications.api";
import type { ApplicationDesign, ApplicationListParams } from "./subsidy-applications.schemas";

export const applicationKeys = {
  all: ["subsidy-applications"] as const,
  lists: () => [...applicationKeys.all, "list"] as const,
  list: (params: ApplicationListParams) => [...applicationKeys.lists(), params] as const,
  detail: (applicationId: string) => [...applicationKeys.all, "detail", applicationId] as const,
  calculation: (applicationId: string) =>
    [...applicationKeys.detail(applicationId), "calculation"] as const,
  stages: (applicationId: string) => [...applicationKeys.detail(applicationId), "stages"] as const,
  checklist: (applicationId: string) =>
    [...applicationKeys.detail(applicationId), "documents"] as const,
  document: (applicationId: string, documentId: string) =>
    [...applicationKeys.checklist(applicationId), documentId] as const,
  stageDefs: (scheme: string | null) => [...applicationKeys.all, "stage-defs", scheme] as const,
  leadScheme: (leadId: string) => [...applicationKeys.all, "lead-scheme", leadId] as const,
  design: (applicationId: string) => [...applicationKeys.all, "design", applicationId] as const,
  pricedDesign: (applicationId: string, source: PriceSource | null) =>
    [...applicationKeys.design(applicationId), "priced", source] as const,
  documentTypes: () => [...applicationKeys.all, "document-types"] as const,
};

/** The first page has no cursor. */
const FIRST_PAGE: string | null = null;

/** SUBS-005 · A page of applications at a time, newest first. */
export function applicationListQueryOptions(params: ApplicationListParams) {
  return infiniteQueryOptions({
    queryKey: applicationKeys.list(params),
    queryFn: ({ pageParam, signal }) => listApplications({ ...params, cursor: pageParam }, signal),
    initialPageParam: FIRST_PAGE,
    getNextPageParam: (lastPage) => lastPage.nextCursor,
    meta: { dataId: "SUBS-005" },
  });
}

/** SUBS-006 · One application. */
export function applicationDetailQueryOptions(applicationId: string) {
  return queryOptions({
    queryKey: applicationKeys.detail(applicationId),
    queryFn: ({ signal }) => getApplication(applicationId, signal),
    meta: { dataId: "SUBS-006" },
  });
}

/** SUBS-006 · The calculation as stored at create; it never changes. */
export function storedCalculationQueryOptions(applicationId: string) {
  return queryOptions({
    queryKey: applicationKeys.calculation(applicationId),
    queryFn: ({ signal }) => getStoredCalculation(applicationId, signal),
    staleTime: Infinity,
    meta: { dataId: "SUBS-006" },
  });
}

/** Null when the backend has none to give: not visible, or a release before BE-053. */
async function readDesign(
  applicationId: string,
  signal: AbortSignal,
): Promise<ApplicationDesign | null> {
  try {
    return await getApplicationDesign(applicationId, signal);
  } catch (error) {
    if (isApiError(error) && error.status === 404) return null;
    throw error;
  }
}

/** SUBS-023 · The design an application was made from; it never changes. Null when not served. */
export function applicationDesignQueryOptions(applicationId: string) {
  return queryOptions({
    queryKey: applicationKeys.design(applicationId),
    queryFn: ({ signal }) => readDesign(applicationId, signal),
    staleTime: Infinity,
    meta: { dataId: "SUBS-023" },
  });
}

/**
 * The price list's name, unit and rate for each item. The backend refuses the whole request over
 * items it can't price, naming them, so those are left out and the rest asked for again.
 */
async function readListPrices(
  source: PriceSource,
  productIds: readonly string[],
  signal: AbortSignal,
): Promise<ListPrices> {
  let asked = productIds;
  while (asked.length > 0) {
    try {
      const { lines } = await previewQuoteLines(priceRequestOf(source, ...asked), signal);
      return new Map(
        lines.map(({ productId, description, uom, rate }) => [
          productId,
          { description, uom, rate },
        ]),
      );
    } catch (error) {
      const refused = readFieldErrors(error) ?? {};
      const kept = asked.filter(
        (_, index) => refused[`lines[${String(index)}].product_id`] === undefined,
      );
      if (kept.length === asked.length) throw error;
      asked = kept;
    }
  }
  return new Map();
}

/**
 * SUBS-023 · A design with today's price-list rates for its items, where the scheme takes only
 * those (GGRC, FS-110); `prices` is null elsewhere. Read afresh each time the step opens, and
 * not again while the designer works on it.
 */
export function pricedDesignQueryOptions(applicationId: string, source: PriceSource | null) {
  return queryOptions({
    queryKey: applicationKeys.pricedDesign(applicationId, source),
    queryFn: async ({ signal }) => {
      const application = await readDesign(applicationId, signal);
      if (application === null) return null;
      const prices =
        source === null ? null : await readListPrices(source, productIdsOf(application), signal);
      return { application, prices };
    },
    staleTime: Infinity,
    gcTime: 0,
    meta: { dataId: "SUBS-023" },
  });
}

/** SUBS-006 · The stage history, oldest first. */
export function stageEntriesQueryOptions(applicationId: string) {
  return queryOptions({
    queryKey: applicationKeys.stages(applicationId),
    queryFn: ({ signal }) => listStageEntries(applicationId, signal),
    meta: { dataId: "SUBS-006" },
  });
}

/** SUBS-006 · A scheme's stages and their fields (null: the default scheme, GGRC). */
export function stageDefsQueryOptions(scheme: string | null = null) {
  return queryOptions({
    queryKey: applicationKeys.stageDefs(scheme),
    queryFn: ({ signal }) => listStageDefs(scheme, signal),
    staleTime: 10 * 60_000,
    meta: { dataId: "SUBS-006" },
  });
}

/** SUBS-007 · The document checklist every application is given. */
export function documentTypesQueryOptions() {
  return queryOptions({
    queryKey: applicationKeys.documentTypes(),
    queryFn: ({ signal }) => listDocumentTypes(signal),
    staleTime: 10 * 60_000,
    meta: { dataId: "SUBS-007" },
  });
}

/** SUBS-004 · The scheme a lead's application uses. A refusal (no scheme) isn't retried. */
export function leadSchemeQueryOptions(leadId: string) {
  return queryOptions({
    queryKey: applicationKeys.leadScheme(leadId),
    queryFn: ({ signal }) => getLeadScheme(leadId, signal),
    retry: false,
    meta: { dataId: "SUBS-004" },
  });
}

/** SUBS-007 · The document checklist with its files. */
export function checklistQueryOptions(applicationId: string) {
  return queryOptions({
    queryKey: applicationKeys.checklist(applicationId),
    queryFn: ({ signal }) => listChecklist(applicationId, signal),
    meta: { dataId: "SUBS-007" },
  });
}

/** SUBS-007 · A file's ten-minute link, read again before it expires. */
export function documentLinkQueryOptions(applicationId: string, documentId: string) {
  return queryOptions({
    queryKey: applicationKeys.document(applicationId, documentId),
    queryFn: ({ signal }) => getDocumentLink(applicationId, documentId, signal),
    staleTime: 9 * 60_000,
    refetchInterval: 9 * 60_000,
    retry: false,
    meta: { dataId: "SUBS-007" },
  });
}
