import { apiDownload, apiRequest, type DownloadedFile, type ExportFormat } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  partnerInvoicePageSchema,
  partnerInvoiceSchema,
  partnerMovementPageSchema,
  partnerRecordedSchema,
  partnerStockPageSchema,
  type CreatePartnerInvoiceRequest,
  type PartnerInvoice,
  type PartnerInvoicePage,
  type PartnerInvoiceParams,
  type PartnerMovementPage,
  type PartnerMovementParams,
  type PartnerRecorded,
  type PartnerStockPage,
  type PartnerStockParams,
  type RecordPartnerMovementRequest,
} from "./partner-stock.schemas";

const log = createLogger({
  file: "features/partner-stock/api/partner-stock.api.ts",
  dataId: "CHNL-009",
});

export interface WriteInput<TBody> {
  readonly body: TBody;
  readonly idempotencyKey: string;
}

const PAGE_SIZE = 50;

/** CHNL-009 · GET /partner-stock — what the partner holds of each product. */
export function listPartnerStock(
  params: PartnerStockParams & { cursor: string | null },
  signal?: AbortSignal,
): Promise<PartnerStockPage> {
  return apiRequest({
    dataId: "CHNL-009",
    logger: log,
    fn: "listPartnerStock",
    path: "/partner-stock",
    query: {
      partner_id: params.partnerId ?? undefined,
      product_id: params.productId ?? undefined,
      limit: PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
    schema: partnerStockPageSchema,
    signal,
  });
}

/** CHNL-009 · GET /partner-stock/movements — every movement, newest first. */
export function listPartnerMovements(
  params: PartnerMovementParams & { cursor: string | null },
  signal?: AbortSignal,
): Promise<PartnerMovementPage> {
  return apiRequest({
    dataId: "CHNL-009",
    logger: log,
    fn: "listPartnerMovements",
    path: "/partner-stock/movements",
    query: {
      partner_id: params.partnerId ?? undefined,
      product_id: params.productId ?? undefined,
      limit: PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
    schema: partnerMovementPageSchema,
    signal,
  });
}

/**
 * CHNL-010 · POST /partner-stock/movements — a sale or a correction, by the partner's own users.
 * 409 negative_stock, product_inactive; 422 qty_precision on `lines.N.qty`.
 */
export function recordPartnerMovement({
  body,
  idempotencyKey,
}: WriteInput<RecordPartnerMovementRequest>): Promise<PartnerRecorded> {
  return apiRequest({
    dataId: "CHNL-010",
    logger: log,
    fn: "recordPartnerMovement",
    method: "POST",
    path: "/partner-stock/movements",
    body,
    idempotencyKey,
    schema: partnerRecordedSchema,
  });
}

/** CHNL-011 · GET /partner-invoices — newest invoice date first. */
export function listPartnerInvoices(
  params: PartnerInvoiceParams & { cursor: string | null },
  signal?: AbortSignal,
): Promise<PartnerInvoicePage> {
  return apiRequest({
    dataId: "CHNL-011",
    logger: log,
    fn: "listPartnerInvoices",
    path: "/partner-invoices",
    query: {
      partner_id: params.partnerId ?? undefined,
      q: params.q.trim() === "" ? undefined : params.q.trim(),
      include_voided: params.includeVoided ? "true" : undefined,
      limit: PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
    schema: partnerInvoicePageSchema,
    signal,
  });
}

/** CHNL-011 · POST /partner-invoices — 409 invoice_no_taken on `invoice_no`. */
export function createPartnerInvoice({
  body,
  idempotencyKey,
}: WriteInput<CreatePartnerInvoiceRequest>): Promise<PartnerInvoice> {
  return apiRequest({
    dataId: "CHNL-011",
    logger: log,
    fn: "createPartnerInvoice",
    method: "POST",
    path: "/partner-invoices",
    body,
    idempotencyKey,
    schema: partnerInvoiceSchema,
  });
}

/** CHNL-011 · POST /partner-invoices/{id}/void — kept on record, marked voided. */
export function voidPartnerInvoice(
  invoiceId: string,
  { body, idempotencyKey }: WriteInput<{ readonly reason: string }>,
): Promise<PartnerInvoice> {
  return apiRequest({
    dataId: "CHNL-011",
    logger: log,
    fn: "voidPartnerInvoice",
    method: "POST",
    path: `/partner-invoices/${encodeURIComponent(invoiceId)}/void`,
    body,
    idempotencyKey,
    schema: partnerInvoiceSchema,
  });
}

/** CHNL-009 · GET /partner-stock/export — the stock list with its filters. */
export function exportPartnerStock(
  params: PartnerStockParams,
  format: ExportFormat = "xlsx",
): Promise<DownloadedFile> {
  return apiDownload({
    dataId: "CHNL-009",
    logger: log,
    fn: "exportPartnerStock",
    path: "/partner-stock/export",
    query: {
      partner_id: params.partnerId ?? undefined,
      product_id: params.productId ?? undefined,
      format,
    },
  });
}

/** CHNL-009 · GET /partner-stock/movements/export — the movements with their filters. */
export function exportPartnerMovements(
  params: PartnerMovementParams,
  format: ExportFormat = "xlsx",
): Promise<DownloadedFile> {
  return apiDownload({
    dataId: "CHNL-009",
    logger: log,
    fn: "exportPartnerMovements",
    path: "/partner-stock/movements/export",
    query: {
      partner_id: params.partnerId ?? undefined,
      product_id: params.productId ?? undefined,
      format,
    },
  });
}

/** CHNL-011 · GET /partner-invoices/export — the invoices with their filters. */
export function exportPartnerInvoices(
  params: PartnerInvoiceParams,
  format: ExportFormat = "xlsx",
): Promise<DownloadedFile> {
  return apiDownload({
    dataId: "CHNL-011",
    logger: log,
    fn: "exportPartnerInvoices",
    path: "/partner-invoices/export",
    query: {
      partner_id: params.partnerId ?? undefined,
      q: params.q.trim() === "" ? undefined : params.q.trim(),
      include_voided: params.includeVoided ? "true" : undefined,
      format,
    },
  });
}
