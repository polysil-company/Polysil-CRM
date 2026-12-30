import type { z } from "zod";

import { apiDownload, apiRequest, type DownloadedFile, type ExportFormat } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  lead360Schema,
  REPORT_SCHEMAS,
  type Lead360,
  type ReportData,
  type ReportName,
  type ReportParams,
} from "./reports.schemas";

const log = createLogger({ file: "features/reports/api/reports.api.ts", dataId: "RPT-002" });

/** The query a report takes: the window, areas, a person and its grouping, when set. */
function reportQuery(name: ReportName, params: ReportParams): Record<string, string | undefined> {
  return {
    from: params.from ?? undefined,
    to: params.to ?? undefined,
    territory_id: params.territories.length === 0 ? undefined : params.territories.join(","),
    owner_id: params.owner ?? undefined,
    team_of: params.teamOf ?? undefined,
    roles: params.roles.length === 0 ? undefined : params.roles.join(","),
    [name === "territory-performance" ? "level" : "group_by"]: params.groupBy ?? undefined,
    // RPT-008 · The dispatch report's own filters (FS-110 Part E).
    product_id: params.dispatch?.productId ?? undefined,
    category_id: params.dispatch?.categoryId ?? undefined,
    partner_id: params.dispatch?.partnerId ?? undefined,
    org_unit_id: params.dispatch?.officeId ?? undefined,
    order_type:
      params.dispatch === undefined || params.dispatch.orderTypes.length === 0
        ? undefined
        : params.dispatch.orderTypes.join(","),
  };
}

/**
 * RPT-007 · The visits and km report has its own Data ID (FS-106), and so does RPT-008, the
 * dispatch report (FS-110); the rest are RPT-002.
 */
export function reportDataId(name: ReportName): "RPT-002" | "RPT-007" | "RPT-008" {
  if (name === "visits-km") return "RPT-007";
  return name === "dispatches" ? "RPT-008" : "RPT-002";
}

function fetchReport<TSchema extends z.ZodType>(
  name: ReportName,
  schema: TSchema,
  params: ReportParams,
  signal?: AbortSignal,
): Promise<z.output<TSchema>> {
  return apiRequest({
    dataId: reportDataId(name),
    logger: log,
    fn: "getReport",
    path: `/reports/${name}`,
    query: reportQuery(name, params),
    schema,
    signal,
  });
}

type ReportFetcher<N extends ReportName> = (
  params: ReportParams,
  signal?: AbortSignal,
) => Promise<ReportData<N>>;

const FETCHERS: { readonly [N in ReportName]: ReportFetcher<N> } = {
  "lead-conversion": (params, signal) =>
    fetchReport("lead-conversion", REPORT_SCHEMAS["lead-conversion"], params, signal).then(
      ({ data }) => data,
    ),
  "salesperson-performance": (params, signal) =>
    fetchReport(
      "salesperson-performance",
      REPORT_SCHEMAS["salesperson-performance"],
      params,
      signal,
    ).then(({ data }) => data),
  "lost-leads": (params, signal) =>
    fetchReport("lost-leads", REPORT_SCHEMAS["lost-leads"], params, signal).then(
      ({ data }) => data,
    ),
  "follow-ups": (params, signal) =>
    fetchReport("follow-ups", REPORT_SCHEMAS["follow-ups"], params, signal).then(
      ({ data }) => data,
    ),
  "dealer-performance": (params, signal) =>
    fetchReport("dealer-performance", REPORT_SCHEMAS["dealer-performance"], params, signal).then(
      ({ data }) => data,
    ),
  "campaign-performance": (params, signal) =>
    fetchReport(
      "campaign-performance",
      REPORT_SCHEMAS["campaign-performance"],
      params,
      signal,
    ).then(({ data }) => data),
  "territory-performance": (params, signal) =>
    fetchReport(
      "territory-performance",
      REPORT_SCHEMAS["territory-performance"],
      params,
      signal,
    ).then(({ data }) => data),
  complaints: (params, signal) =>
    fetchReport("complaints", REPORT_SCHEMAS.complaints, params, signal).then(({ data }) => data),
  "sales-forecast": (params, signal) =>
    fetchReport("sales-forecast", REPORT_SCHEMAS["sales-forecast"], params, signal).then(
      ({ data }) => data,
    ),
  insights: (params, signal) =>
    fetchReport("insights", REPORT_SCHEMAS.insights, params, signal).then(({ data }) => data),
  "visits-km": (params, signal) =>
    fetchReport("visits-km", REPORT_SCHEMAS["visits-km"], params, signal).then(({ data }) => data),
  dispatches: (params, signal) =>
    fetchReport("dispatches", REPORT_SCHEMAS.dispatches, params, signal).then(({ data }) => data),
};

/** RPT-002 · GET /reports/{name}: its rows, totals and the filters the figures used. */
export function getReport<N extends ReportName>(
  name: N,
  params: ReportParams,
  signal?: AbortSignal,
): Promise<ReportData<N>> {
  const fetcher: ReportFetcher<N> = FETCHERS[name];
  return fetcher(params, signal);
}

/** RPT-002 · The same report as Excel (`format=xlsx`), with the same filters. */
export function downloadReport(
  name: ReportName,
  params: ReportParams,
  format: ExportFormat = "xlsx",
): Promise<DownloadedFile> {
  return apiDownload({
    dataId: reportDataId(name),
    logger: log,
    fn: "downloadReport",
    path: `/reports/${name}`,
    query: { ...reportQuery(name, params), format },
  });
}

/** RPT-003 · GET /leads/{id}/360: the lead's tiles and the leads on its mobile. */
export function getLead360(leadId: string, signal?: AbortSignal): Promise<Lead360> {
  return apiRequest({
    dataId: "RPT-003",
    logger: log,
    fn: "getLead360",
    path: `/leads/${leadId}/360`,
    schema: lead360Schema,
    signal,
  });
}
