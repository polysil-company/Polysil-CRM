import { apiDownload, type DownloadedFile } from "@/lib/api/client";
import type { ApiPath } from "@/lib/api/url";
import { createLogger } from "@/lib/logger";

const log = createLogger({ file: "features/subsidy/api/subsidy-print.api.ts", dataId: "SUBS-024" });

/** The states with printed sheets: Gujarat, Uttar Pradesh and Rajasthan (BE-057). */
export const PRINTED_SCHEMES: ReadonlySet<string> = new Set(["GGRC", "UP", "RJ"]);

/** Both sheets in one PDF, or one of them. */
export type SubsidyPrintPart = "all" | "summary" | "quotation-a";

/** What the sheets are printed from: its stored calculation, never worked out again. */
export interface SubsidyPrintSource {
  readonly kind: "application" | "quotation";
  readonly id: string;
}

/**
 * SUBS-024 · GET /subsidy-applications/{id}/subsidy-quotation.pdf and
 * GET /quotations/{id}/subsidy-quotation.pdf — the printed Quotation Summary and Quotation A
 * (BE-057), in the form of the record's own scheme. The answer is the PDF itself, not a link.
 * Staff only; 422 with the reason when the record can't be printed, 503 `busy` while two others
 * are being made.
 */
export function downloadSubsidyPrint(
  source: SubsidyPrintSource,
  part: SubsidyPrintPart,
): Promise<DownloadedFile> {
  const id = encodeURIComponent(source.id);
  const path: ApiPath =
    source.kind === "application"
      ? `/subsidy-applications/${id}/subsidy-quotation.pdf`
      : `/quotations/${id}/subsidy-quotation.pdf`;
  return apiDownload({
    dataId: "SUBS-024",
    logger: log,
    fn: "downloadSubsidyPrint",
    path,
    query: { part: part === "all" ? undefined : part },
  });
}
