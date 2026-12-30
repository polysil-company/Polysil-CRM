import {
  TIMELINE_PAGE_SIZE,
  timelinePageSchema,
  type TimelinePage,
} from "@/features/leads/api/leads.schemas";
import { pdfLinkResponseSchema, type PdfLink } from "@/features/quotations/api/quotations.schemas";
import { apiDownload, apiRequest, type DownloadedFile, type ExportFormat } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  DISPATCH_PAGE_SIZE,
  dispatchPageSchema,
  dispatchResponseSchema,
  noContentSchema,
  orderPageSchema,
  orderResponseSchema,
  orderSchemePreviewSchema,
  orderStatsSchema,
  type CreateDispatchRequest,
  type CreateDirectOrder,
  type CreateOrderFromQuotations,
  type Dispatch,
  type ExpectedStatusRequest,
  type Order,
  type OrderListParams,
  type OrderPage,
  type OrderSchemePreview,
  type OrderStats,
  type PatchOrderRequest,
  type RemarkRequest,
  type OrderSubsidyRequest,
  type ReplaceOrderLinesRequest,
  type DispatchListParams,
  type DispatchPage,
} from "./orders.schemas";

const log = createLogger({ file: "features/orders/api/orders.api.ts", dataId: "SO-001" });

/** A write's body and the key that makes a retry of it safe; a new key after a refusal. */
export interface WriteInput<TBody> {
  readonly body: TBody;
  readonly idempotencyKey: string;
}

/** SO-001 · GET /orders — one page, newest first, with the matching total. */
export async function listOrders(
  params: OrderListParams,
  signal?: AbortSignal,
): Promise<OrderPage> {
  const page = await apiRequest({
    dataId: "SO-001",
    logger: log,
    fn: "listOrders",
    path: "/orders",
    query: {
      limit: params.pageSize,
      cursor: params.cursor,
      include_total: true,
      q: params.q,
      status: params.status.join(","),
      order_type: params.orderType,
      owner: params.mine ? "me" : undefined,
      waiting_on: params.waitingOn ?? undefined,
      lead_id: params.leadId,
      quotation_id: params.quotationId,
      territory_id: params.areas.join(","),
      owner_org_unit_id: params.officeId,
      partner_id: params.partnerId ?? undefined,
    },
    schema: orderPageSchema,
    signal,
  });
  if (page.skipped > 0) {
    // A backend-side issue: the page is still shown, so it would otherwise go unnoticed.
    log.warn(
      "listOrders",
      `left out ${String(page.skipped)} order(s) that did not match the contract`,
      {
        dataId: "SO-001",
        context: { skipped: page.skipped, kept: page.items.length },
      },
    );
  }
  return page;
}

/** SO-002 · GET /orders/{id}. */
export function getOrder(orderId: string, signal?: AbortSignal): Promise<Order> {
  return apiRequest({
    dataId: "SO-002",
    logger: log,
    fn: "getOrder",
    path: `/orders/${encodeURIComponent(orderId)}`,
    schema: orderResponseSchema,
    signal,
  });
}

/**
 * SCHM-005 · GET /orders/{id}/schemes — the scheme panel on a draft: what submit would take off
 * and what delivery would earn. `409 order_not_draft` once submitted: read `benefits` instead.
 */
export function getOrderSchemes(
  orderId: string,
  signal?: AbortSignal,
): Promise<OrderSchemePreview> {
  return apiRequest({
    dataId: "SCHM-005",
    logger: log,
    fn: "getOrderSchemes",
    path: `/orders/${encodeURIComponent(orderId)}/schemes`,
    schema: orderSchemePreviewSchema,
    signal,
  });
}

/** SO-014 · Which copy of the order's PDF: the buyer's, or staff's with the approval trail. */
export type OrderPdfCopy = "customer" | "internal";

/**
 * SO-002, SO-014 · GET /orders/{id}/pdf — a ten-minute link, asked for on the click. A draft or
 * submitted order's PDF is made on the spot, marked "Draft" or "Pending approval" (FS-095);
 * `copy=internal` is staff only (FS-091).
 */
export function getOrderPdf(orderId: string, copy: OrderPdfCopy = "customer"): Promise<PdfLink> {
  return apiRequest({
    dataId: copy === "internal" ? "SO-014" : "SO-002",
    logger: log,
    fn: "getOrderPdf",
    path: `/orders/${encodeURIComponent(orderId)}/pdf`,
    query: { copy: copy === "internal" ? copy : null },
    schema: pdfLinkResponseSchema,
  });
}

/** SO-002 · GET /orders/{id}/timeline — newest first, a page at a time. */
export async function getOrderTimeline(
  { orderId, cursor }: { orderId: string; cursor: string | null },
  signal?: AbortSignal,
): Promise<TimelinePage> {
  const page = await apiRequest({
    dataId: "SO-002",
    logger: log,
    fn: "getOrderTimeline",
    path: `/orders/${encodeURIComponent(orderId)}/timeline`,
    query: { limit: TIMELINE_PAGE_SIZE, cursor },
    schema: timelinePageSchema,
    signal,
  });
  if (page.skipped > 0) {
    log.warn("getOrderTimeline", `left out ${String(page.skipped)} event(s)`, {
      dataId: "SO-002",
      context: { skipped: page.skipped },
    });
  }
  return page;
}

/**
 * SO-003, SO-005 · POST /orders — from accepted quotations, or typed in line by line; 201 with
 * a draft that has no number.
 */
export function createOrder({
  body,
  idempotencyKey,
}: WriteInput<CreateOrderFromQuotations | CreateDirectOrder>): Promise<Order> {
  return apiRequest({
    dataId: "quotation_ids" in body ? "SO-003" : "SO-005",
    logger: log,
    fn: "createOrder",
    method: "POST",
    path: "/orders",
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** SO-003 · PATCH /orders/{id} — a draft's header. */
export function patchOrder(
  orderId: string,
  { body, idempotencyKey }: WriteInput<PatchOrderRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "SO-003",
    logger: log,
    fn: "patchOrder",
    method: "PATCH",
    path: `/orders/${encodeURIComponent(orderId)}`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** SO-005 · PUT /orders/{id}/lines — replace a draft's lines, priced as new. */
export function replaceOrderLines(
  orderId: string,
  { body, idempotencyKey }: WriteInput<ReplaceOrderLinesRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "SO-005",
    logger: log,
    fn: "replaceOrderLines",
    method: "PUT",
    path: `/orders/${encodeURIComponent(orderId)}/lines`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** SO-008 · PUT /orders/{id}/subsidy — a subsidised draft's leads and amounts. */
export function setOrderSubsidy(
  orderId: string,
  { body, idempotencyKey }: WriteInput<OrderSubsidyRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "SO-008",
    logger: log,
    fn: "setOrderSubsidy",
    method: "PUT",
    path: `/orders/${encodeURIComponent(orderId)}/subsidy`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** SO-006 · GET /orders/export — the list as an Excel file, with the list's filters. */
export function exportOrders(
  params: OrderListParams,
  format: ExportFormat = "xlsx",
): Promise<DownloadedFile> {
  return apiDownload({
    dataId: "SO-006",
    logger: log,
    fn: "exportOrders",
    path: "/orders/export",
    query: {
      format,
      q: params.q,
      status: params.status.join(","),
      order_type: params.orderType,
      owner: params.mine ? "me" : undefined,
      waiting_on: params.waitingOn ?? undefined,
      lead_id: params.leadId,
      quotation_id: params.quotationId,
      territory_id: params.areas.join(","),
      owner_org_unit_id: params.officeId,
    },
  });
}

/** SO-003 · DELETE /orders/{id} — a draft never submitted; a numbered one is cancelled instead. */
export async function deleteOrder(orderId: string, idempotencyKey: string): Promise<void> {
  await apiRequest({
    dataId: "SO-003",
    logger: log,
    fn: "deleteOrder",
    method: "DELETE",
    path: `/orders/${encodeURIComponent(orderId)}`,
    idempotencyKey,
    schema: noContentSchema,
  });
}

/** SO-004 · POST /orders/{id}/submit — numbers the order and builds the approval chain. */
export function submitOrder(
  orderId: string,
  { body, idempotencyKey }: WriteInput<ExpectedStatusRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "SO-004",
    logger: log,
    fn: "submitOrder",
    method: "POST",
    path: `/orders/${encodeURIComponent(orderId)}/submit`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/**
 * ACCT-001 · GET /orders/stats — every status's count, and submitted orders by the role whose
 * step is next. Called without `waiting_on`, `waitingOn.account_manager` is the Accounts badge.
 */
export function getOrderStats(signal?: AbortSignal): Promise<OrderStats> {
  return apiRequest({
    dataId: "ACCT-001",
    logger: log,
    fn: "getOrderStats",
    path: "/orders/stats",
    schema: orderStatsSchema,
    signal,
  });
}

/** SO-004 · POST /orders/{id}/cancel — with a reason. */
export function cancelOrder(
  orderId: string,
  { body, idempotencyKey }: WriteInput<RemarkRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "SO-004",
    logger: log,
    fn: "cancelOrder",
    method: "POST",
    path: `/orders/${encodeURIComponent(orderId)}/cancel`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/**
 * SO-007 · POST /orders/{id}/amend — an approved order back to draft under its number, with a
 * reason. Refused once anything ships or is paid (409), and for a replacement order (422).
 */
export function amendOrder(
  orderId: string,
  { body, idempotencyKey }: WriteInput<RemarkRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "SO-007",
    logger: log,
    fn: "amendOrder",
    method: "POST",
    path: `/orders/${encodeURIComponent(orderId)}/amend`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** DISP-002 · POST /orders/{id}/dispatches — 201 with the dispatch. */
export function createDispatch(
  orderId: string,
  { body, idempotencyKey }: WriteInput<CreateDispatchRequest>,
): Promise<Dispatch> {
  return apiRequest({
    dataId: "DISP-002",
    logger: log,
    fn: "createDispatch",
    method: "POST",
    path: `/orders/${encodeURIComponent(orderId)}/dispatches`,
    body,
    idempotencyKey,
    schema: dispatchResponseSchema,
  });
}

/**
 * DISP-002 · POST /dispatches/{id}/void — the dispatch stays on record, marked void; its
 * quantities are open again. Answers with the order.
 */
export function voidDispatch(
  dispatchId: string,
  { body, idempotencyKey }: WriteInput<RemarkRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "DISP-002",
    logger: log,
    fn: "voidDispatch",
    method: "POST",
    path: `/dispatches/${encodeURIComponent(dispatchId)}/void`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** DISP-002 · POST /orders/{id}/close-short — every open quantity becomes short. */
export function closeOrderShort(
  orderId: string,
  { body, idempotencyKey }: WriteInput<RemarkRequest>,
): Promise<Order> {
  return apiRequest({
    dataId: "DISP-002",
    logger: log,
    fn: "closeOrderShort",
    method: "POST",
    path: `/orders/${encodeURIComponent(orderId)}/close-short`,
    body,
    idempotencyKey,
    schema: orderResponseSchema,
  });
}

/** DISP-001 · GET /dispatches — every dispatch on the orders the user can see, newest first. */
export async function listDispatches(
  params: DispatchListParams & { cursor: string | null },
  signal?: AbortSignal,
): Promise<DispatchPage> {
  const page = await apiRequest({
    dataId: "DISP-001",
    logger: log,
    fn: "listDispatches",
    path: "/dispatches",
    query: {
      from: params.from ?? undefined,
      to: params.to ?? undefined,
      cursor: params.cursor,
      limit: DISPATCH_PAGE_SIZE,
    },
    schema: dispatchPageSchema,
    signal,
  });
  if (page.skipped > 0) {
    log.warn(
      "listDispatches",
      `left out ${String(page.skipped)} dispatch(es) that did not match the contract`,
      { dataId: "DISP-001", context: { skipped: page.skipped, kept: page.items.length } },
    );
  }
  return page;
}
