import { apiDownload, type DownloadedFile } from "@/lib/api/client";
import type { ApiPath } from "@/lib/api/url";
import { createLogger } from "@/lib/logger";

const log = createLogger({ file: "features/subsidy/api/ggrc-print.api.ts", dataId: "SUBS-024" });

/** Gujarat's scheme: the only one with these printed sheets and a PIMS sheet. */
export const GGRC_SCHEME = "GGRC";

/** Both sheets in one PDF, or one of them. */
export type GgrcPrintPart = "all" | "summary" | "quotation-a";

/** What the sheets are printed from: its stored calculation, never worked out again. */
export interface GgrcPrintSource {
  readonly kind: "application" | "quotation";
  readonly id: string;
}

/**
 * SUBS-024 · GET /subsidy-applications/{id}/ggrc-quotation.pdf and
 * GET /quotations/{id}/ggrc-quotation.pdf — the printed Quotation Summary and Quotation A
 * (BE-057). The answer is the PDF itself, not a link. Staff only; 422 with the reason when the
 * record can't be printed, 503 `busy` while two others are being made.
 */
export function downloadGgrcPrint(
  source: GgrcPrintSource,
  part: GgrcPrintPart,
): Promise<DownloadedFile> {
  const id = encodeURIComponent(source.id);
  const path: ApiPath =
    source.kind === "application"
      ? `/subsidy-applications/${id}/ggrc-quotation.pdf`
      : `/quotations/${id}/ggrc-quotation.pdf`;
  return apiDownload({
    dataId: "SUBS-024",
    logger: log,
    fn: "downloadGgrcPrint",
    path,
    query: { part: part === "all" ? undefined : part },
  });
}
