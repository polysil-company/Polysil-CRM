"use client";

import { ArrowLeft01Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { notFound } from "next/navigation";
import type * as React from "react";

import { AvatarLabel } from "@/components/patterns/avatar-label";
import { Notice } from "@/components/patterns/notice";
import { ProportionBar } from "@/components/patterns/proportion-bar";
import { QueryView } from "@/components/patterns/query-view";
import { RelativeDate } from "@/components/patterns/relative-date";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { Skeleton } from "@/components/ui/skeleton";
import { RelatedComplaints } from "@/features/complaints/components/related-complaints";
import { RecordDocuments } from "@/features/documents/components/record-documents";
import { partnerTypeLabel } from "@/features/leads/lib/lead-labels";
import { orderDetailQueryOptions } from "@/features/orders/api/orders.queries";
import type { Order, OrderLine } from "@/features/orders/api/orders.schemas";
import {
  formatOrderQty,
  ORDER_PDF_LABELS,
  ORDER_TYPE_LABELS,
  orderNumber,
  PAYMENT_TERMS_LABELS,
  stepRoleLabel,
  warehouseShortText,
} from "@/features/orders/lib/order-labels";
import { OrderPaymentsCard } from "@/features/payments/components/order-payments";
import { GstChangeMark } from "@/features/quotations/components/gst-change-mark";
import {
  TAX_TREATMENT_LABELS,
  formatRate,
  chargeTotalRows,
  parseWarnings,
} from "@/features/quotations/lib/quotation-labels";
import { RecordRatingsCard } from "@/features/ratings/components/record-ratings";
import { OrderPoints } from "@/features/rewards/components/order-points";
import { OrderRewardPoints } from "@/features/rewards/components/order-reward-points";
import { useCan } from "@/features/session/hooks/use-session";
import { OrderWarrantyCard } from "@/features/warranty/components/order-warranty";
import { isApiError } from "@/lib/api/errors";
import {
  EMPTY_VALUE,
  formatFullDate,
  formatIndianPhone,
  formatInr,
  formatNumber,
  formatPercent,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import { OrderActions } from "./order-actions";
import { OrderApproval } from "./order-approval";
import { OrderDispatches } from "./order-dispatches";
import { OrderHistory } from "./order-history";
import { OrderSchemesCard } from "./order-schemes";
import { OrderStatusBadge } from "./order-status-badge";
import { isSubsidyWarning, OrderSubsidyCard } from "./order-subsidy";

/** SO-002 · The order as the backend prints it. A 404 renders the route's not-found page. */
export function OrderDetail({ orderId }: { orderId: string }): React.JSX.Element {
  const query = useQuery(orderDetailQueryOptions(orderId));

  if (query.status === "error" && isApiError(query.error) && query.error.status === 404) {
    notFound();
  }

  return (
    <QueryView query={query} pending={<OrderDetailSkeleton />} isEmpty={() => false} empty={null}>
      {(order) => <OrderDetailView order={order} />}
    </QueryView>
  );
}

/** Share of the ordered quantity sent, 0 to 100, from the lines the backend sent. */
function shippedPercent(lines: readonly OrderLine[]): number {
  const ordered = lines.reduce((sum, line) => sum + Number(line.qty), 0);
  const sent = lines.reduce((sum, line) => sum + Number(line.qtyDispatched), 0);
  return ordered === 0 ? 0 : Math.floor((sent / ordered) * 100);
}

function OrderDetailView({ order }: { order: Order }): React.JSX.Element {
  const shipping = order.approvedAt !== null && order.status !== "cancelled";
  // Whoever edits the order adds to it, a dealer on their own (handover documents-…-chain.md).
  const canAddDocuments = useCan("sales_orders", "edit");

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <Link
            href="/sales-orders"
            transitionTypes={["nav-back"]}
            className="-ml-1 inline-flex w-fit items-center gap-1 rounded-sm px-1 text-sm text-muted-foreground focus-ring-inset transition-colors duration-fast hover:text-foreground"
          >
            <Icon icon={ArrowLeft01Icon} size="sm" />
            All orders
          </Link>
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <h2
              className={cn(
                "truncate text-xl font-semibold text-foreground",
                order.orderNo !== null && "font-mono",
              )}
            >
              {orderNumber(order)}
            </h2>
            <OrderStatusBadge status={order.status} />
            <Badge variant="outline">{ORDER_TYPE_LABELS[order.orderType]}</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            For {order.party.name}
            {order.lead === null ? null : (
              <>
                {" · "}
                <Link
                  href={`/leads/${order.lead.id}`}
                  className="font-mono text-primary-text underline-offset-4 hover:underline"
                >
                  {order.lead.code}
                </Link>
              </>
            )}
          </p>
        </div>
        <OrderActions order={order} />
      </div>

      <OrderNotices order={order} />

      {order.approval === null ? null : <OrderApproval order={order} />}

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle level={3}>
            Items{" "}
            <span className="font-normal text-muted-foreground">
              ({formatNumber(order.lines.length)})
            </span>
          </CardTitle>
          {shipping ? <ShippedMeter lines={order.lines} /> : null}
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {order.lines.length === 0 ? (
            <p className="text-sm text-muted-foreground">No items yet. This draft is empty.</p>
          ) : (
            <>
              <LineCards
                lines={order.lines}
                intraState={order.intraState}
                shipping={shipping}
                freeSample={order.samplePricing === "free"}
              />
              <LineTable
                lines={order.lines}
                intraState={order.intraState}
                shipping={shipping}
                freeSample={order.samplePricing === "free"}
              />
            </>
          )}
          <TotalsBlock order={order} />
        </CardContent>
      </Card>

      <OrderSchemesCard order={order} />

      {/* RWD-004 · A dealer pays part of its draft with points. */}
      <OrderPoints order={order} />
      {/* RWD-005 · The points this order is expected to earn, then earned (FS-104). */}
      <OrderRewardPoints order={order} />
      {/* ACCT-004 · Payable, received, instalments and receipts. */}
      <OrderPaymentsCard order={order} />
      <OrderWarrantyCard order={order} />
      <RecordRatingsCard kind="order" order={order} />

      <OrderSubsidyCard order={order} />

      {shipping ? <OrderDispatches order={order} /> : null}

      {order.status === "draft" ? null : <RelatedComplaints about={{ orderId: order.id }} />}

      {/* DOC-001 · The purchase order, payment slips, the invoice and anything else on it. */}
      <RecordDocuments
        scope={{ kind: "record", recordType: "sales_order", recordId: order.id }}
        canAdd={canAddDocuments}
      />

      <div className="grid items-start gap-4 lg:grid-cols-3">
        <div className="flex min-w-0 flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle level={3}>Party</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="flex flex-col gap-3">
                <DetailItem label="Name">{order.party.name}</DetailItem>
                <DetailItem label="Mobile">
                  {order.party.mobile === null
                    ? EMPTY_VALUE
                    : formatIndianPhone(order.party.mobile)}
                </DetailItem>
                <DetailItem label="Address">{order.party.address ?? EMPTY_VALUE}</DetailItem>
                {order.exportCountry === null ? null : (
                  <DetailItem label="Country">{order.exportCountry}</DetailItem>
                )}
                {order.party.gstin === null ? null : (
                  <DetailItem label="GSTIN">
                    <span className="font-mono">{order.party.gstin}</span>
                  </DetailItem>
                )}
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle level={3}>From quotations</CardTitle>
            </CardHeader>
            <CardContent>
              {order.quotations.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Typed in directly, or the quotations are not visible to you.
                </p>
              ) : (
                <ul className="flex flex-col gap-1.5">
                  {order.quotations.map((quotation) => (
                    <li key={quotation.id}>
                      <Link
                        href={`/quotations/${quotation.id}`}
                        className="font-mono text-sm text-primary-text underline-offset-4 hover:underline"
                      >
                        {quotation.quoteNo ?? "Draft"}
                        {quotation.version > 1 ? ` · v${String(quotation.version)}` : ""}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
        <div className="flex min-w-0 flex-col gap-4 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle level={3}>Details</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
                <DetailItem label="Owner">
                  {order.owner === null ? (
                    <span className="text-muted-foreground">
                      Not visible · {order.ownerOrgUnit.name}
                    </span>
                  ) : (
                    <AvatarLabel
                      name={order.owner.name}
                      secondary={order.ownerOrgUnit.name}
                      size="xs"
                    />
                  )}
                </DetailItem>
                <DetailItem label="Channel partner">
                  {order.partner === null
                    ? "Direct sale"
                    : `${order.partner.name}${order.partner.partnerType === null ? "" : ` · ${partnerTypeLabel(order.partner.partnerType)}`}`}
                </DetailItem>
                <DetailItem label="Deliver to">
                  <span className="whitespace-pre-line">
                    {order.deliveryAddress ?? "Not given yet"}
                  </span>
                </DetailItem>
                <DetailItem label="Payment terms">
                  {PAYMENT_TERMS_LABELS[order.paymentTerms]}
                  <span className="block text-xs text-muted-foreground">
                    Recorded, not checked: there is no credit check.
                  </span>
                </DetailItem>
                {order.warehouse === null ? null : (
                  <DetailItem label="Order to">
                    {order.warehouse.name}
                    <span className="block text-xs text-muted-foreground">
                      The warehouse it ships from.
                    </span>
                  </DetailItem>
                )}
                <DetailItem label="Place of supply">
                  {order.placeOfSupply.name}
                  <span className="block text-xs text-muted-foreground">
                    {order.taxTreatment !== "domestic"
                      ? "An export: never within the state"
                      : order.intraState
                        ? "Within the state: CGST and SGST"
                        : "Across states: IGST"}
                  </span>
                </DetailItem>
                {order.taxTreatment === "domestic" ? null : (
                  <DetailItem label="Tax">
                    {TAX_TREATMENT_LABELS[order.taxTreatment]}
                    <span className="block text-xs text-muted-foreground">
                      {order.taxTreatment === "export_igst" ? (
                        "IGST at each line's rate."
                      ) : order.lutArn === null ? (
                        "The LUT is taken when the order is submitted."
                      ) : (
                        <>
                          Under LUT <span className="font-mono">{order.lutArn}</span>
                        </>
                      )}
                    </span>
                  </DetailItem>
                )}
                {order.samplePricing === null ? null : (
                  <DetailItem label="Sample">
                    {order.samplePricing === "free" ? "Free sample" : "Charged sample"}
                    <span className="block text-xs text-muted-foreground">
                      {order.samplePricing === "free"
                        ? "Every line is 100 % off; the approval runs on the list value."
                        : "Priced like a commercial order."}
                    </span>
                  </DetailItem>
                )}
                <DetailItem label="Seller">
                  {order.seller === null ? (
                    "Set when submitted"
                  ) : (
                    <>
                      {order.seller.legalName}
                      <span className="block font-mono text-xs text-muted-foreground">
                        {order.seller.gstin}
                      </span>
                    </>
                  )}
                </DetailItem>
                <DetailItem label="Prices as of">
                  {formatFullDate(order.priceEffectiveDate)}
                </DetailItem>
                {/* QUOT-018 · FS-098: the list chosen for every line. */}
                {order.chosenPriceList === null ? null : (
                  <DetailItem label="Price list">{order.chosenPriceList.name}</DetailItem>
                )}
                <DetailItem label="Submitted">
                  {order.submittedAt === null ? (
                    "Not yet"
                  ) : (
                    <RelativeDate value={order.submittedAt} />
                  )}
                </DetailItem>
                <DetailItem label="Approved">
                  {order.approvedAt === null ? (
                    "Not yet"
                  ) : (
                    <RelativeDate value={order.approvedAt} />
                  )}
                </DetailItem>
                <DetailItem label="Created">{formatFullDate(order.createdAt)}</DetailItem>
                {order.remarks === null ? null : (
                  <DetailItem label="Remarks" className="sm:col-span-2">
                    <span className="whitespace-pre-line">{order.remarks}</span>
                  </DetailItem>
                )}
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle level={3}>History</CardTitle>
            </CardHeader>
            <CardContent>
              <OrderHistory orderId={order.id} />
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

/** SO-010 · Marks a line given free on a sample order. */
function FreeSampleBadge(): React.JSX.Element {
  return (
    <Badge variant="info" size="sm" className="mt-1">
      Free sample
    </Badge>
  );
}

function DetailItem({
  label,
  children,
  className,
}: {
  label: string;
  children: React.ReactNode;
  className?: string;
}): React.JSX.Element {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1", className)}>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-sm wrap-break-word text-foreground">{children}</dd>
    </div>
  );
}

function ShippedMeter({ lines }: { lines: readonly OrderLine[] }): React.JSX.Element {
  const percent = shippedPercent(lines);
  return (
    <div className="flex items-center gap-2 text-sm">
      <ProportionBar
        value={percent}
        max={100}
        tone={percent === 100 ? "success" : "primary"}
        className="h-1.5 w-24"
      />
      <span className="text-muted-foreground tabular-nums">{formatPercent(percent)} sent</span>
    </div>
  );
}

/** Everything the reader must know before trusting the order, most important first. */
function OrderNotices({ order }: { order: Order }): React.JSX.Element | null {
  const notices: React.ReactNode[] = [];

  if (order.status === "draft" && order.lastRejection !== null) {
    notices.push(
      <Notice key="returned" tone="danger">
        <p className="font-medium">
          Returned by {stepRoleLabel(order.lastRejection.role)} ·{" "}
          {formatFullDate(order.lastRejection.at)}
        </p>
        <p className="whitespace-pre-line text-muted-foreground">{order.lastRejection.remark}</p>
        <p className="text-muted-foreground">Make the changes asked for, then submit it again.</p>
      </Notice>,
    );
  }
  // SO-007: amended back to draft, until it is approved again.
  if (order.amendCount > 0 && (order.status === "draft" || order.status === "submitted")) {
    notices.push(
      <Notice key="amended" tone="info">
        <p className="font-medium">
          Amended after approval
          {order.amendCount > 1 ? ` (${String(order.amendCount)} times)` : null}
          {order.amendedFromTotal === null
            ? null
            : ` · it was approved at ${formatInr(order.amendedFromTotal, { paise: true })}`}
        </p>
        {order.amendReason === null ? null : (
          <p className="whitespace-pre-line text-muted-foreground">{order.amendReason}</p>
        )}
        <p className="text-muted-foreground">
          {order.status === "draft"
            ? "Make the changes, then submit it for approval again. The PDF returns once it is approved."
            : "It waits for approval again. The PDF returns once it is approved."}
        </p>
      </Notice>,
    );
  }
  if (order.status === "cancelled") {
    notices.push(
      <Notice key="cancelled" tone="danger">
        <p className="font-medium">
          Cancelled{order.cancelledAt === null ? null : <> · {formatFullDate(order.cancelledAt)}</>}
        </p>
        {order.cancelRemark === null ? null : (
          <p className="whitespace-pre-line text-muted-foreground">{order.cancelRemark}</p>
        )}
      </Notice>,
    );
  }
  if (order.status === "closed_short") {
    notices.push(
      <Notice key="closed" tone="warning">
        <p className="font-medium">
          Closed short{order.closedAt === null ? null : <> · {formatFullDate(order.closedAt)}</>}
        </p>
        <p className="text-muted-foreground">
          What was still open will not ship.
          {order.closeRemark === null ? null : ` ${order.closeRemark}`}
        </p>
      </Notice>,
    );
  }
  if (order.isProvisional) {
    notices.push(
      <Notice key="provisional" tone="warning">
        <p className="font-medium">Indicative pricing</p>
        <p className="text-muted-foreground">
          Some rates or tax slabs are stand-ins until the price list is confirmed. The PDF carries
          the same banner.
        </p>
      </Notice>,
    );
  }
  if (order.confirmation === "no_mobile" && order.approvedAt !== null) {
    notices.push(
      <Notice key="confirmation" tone="info">
        <p>
          The customer has no mobile number on the order, so no confirmation was sent. Share the PDF
          with them by hand.
        </p>
      </Notice>,
    );
  }
  if (order.pdfState === "failed") {
    notices.push(
      <Notice key="pdf" tone="danger">
        <p className="font-medium">{ORDER_PDF_LABELS.failed}</p>
        {order.pdfError === null ? null : <p className="text-muted-foreground">{order.pdfError}</p>}
      </Notice>,
    );
  }
  if (order.pdfState === "pending") {
    notices.push(
      <Notice key="pdf" tone="info">
        <p>
          {ORDER_PDF_LABELS.pending} It is usually ready within a few seconds; this page checks
          again by itself.
        </p>
      </Notice>,
    );
  }
  for (const [index, warning] of parseWarnings(order.warnings)
    .filter((item) => item.code !== "provisional_pricing" && !isSubsidyWarning(item.code))
    .entries()) {
    notices.push(
      <Notice key={`warning-${String(index)}`} tone="warning">
        <p>{warning.message}</p>
      </Notice>,
    );
  }

  return notices.length === 0 ? null : <div className="flex flex-col gap-2">{notices}</div>;
}

function gstAmount(line: OrderLine, intraState: boolean): string {
  return intraState
    ? `${formatInr(line.cgst.amount, { paise: true })} + ${formatInr(line.sgst.amount, { paise: true })}`
    : formatInr(line.igst.amount, { paise: true });
}

/** "−₹185.74" for a discount; "₹0.00" when there is none, without a stray minus. */
function formatDiscount(amount: string): string {
  const text = formatInr(amount, { paise: true });
  return Number(amount) === 0 ? text : `−${text}`;
}

function qty(line: OrderLine, value: string): string {
  return formatOrderQty(value, line.uomDecimals);
}

/** Wider screens: the order's figures, and once approved what has left and what is open. */
function LineTable({
  lines,
  intraState,
  shipping,
  freeSample,
}: {
  lines: readonly OrderLine[];
  intraState: boolean;
  shipping: boolean;
  /** SO-010 · A free sample: every line is 100 % off. */
  freeSample: boolean;
}): React.JSX.Element {
  const headCell = "px-3 py-2 text-left text-xs font-medium text-muted-foreground";
  const numHead = cn(headCell, "text-right");
  const cell = "px-3 py-2.5 align-top text-sm";
  const numCell = cn(cell, "text-right whitespace-nowrap tabular-nums");

  return (
    <div className="hidden overflow-x-auto rounded-lg border border-border md:block">
      <table className="w-full min-w-max border-collapse">
        <caption className="sr-only">
          Order items{shipping ? ", with the quantity sent and still open" : ""}
        </caption>
        <thead className="bg-panel">
          <tr>
            <th scope="col" className={headCell}>
              #
            </th>
            <th scope="col" className={headCell}>
              Item
            </th>
            <th scope="col" className={numHead}>
              Ordered
            </th>
            {shipping ? (
              <>
                <th scope="col" className={numHead}>
                  Sent
                </th>
                <th scope="col" className={numHead}>
                  Open
                </th>
              </>
            ) : null}
            <th scope="col" className={numHead}>
              Rate
            </th>
            <th scope="col" className={numHead}>
              Discount
            </th>
            <th scope="col" className={numHead}>
              Taxable
            </th>
            <th scope="col" className={numHead}>
              GST
            </th>
            <th scope="col" className={numHead}>
              Total
            </th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <tr key={line.id} className="border-t border-border">
              <td className={cn(cell, "text-muted-foreground tabular-nums")}>{line.lineNo}</td>
              <th scope="row" className={cn(cell, "min-w-56 text-left font-normal")}>
                <span className="block font-medium text-foreground">{line.description}</span>
                {freeSample ? <FreeSampleBadge /> : null}
                <span className="block text-xs text-muted-foreground">
                  HSN {line.hsnCode} · {line.uom}
                  {line.provisionalFields.length > 0 ? " · indicative" : ""}
                </span>
                <LineStock line={line} />
              </th>
              <td className={numCell}>{qty(line, line.qty)}</td>
              {shipping ? (
                <>
                  <td className={numCell}>{qty(line, line.qtyDispatched)}</td>
                  <td className={numCell}>
                    <span className={cn(Number(line.qtyOpen) > 0 && "font-medium")}>
                      {qty(line, line.qtyOpen)}
                    </span>
                    {Number(line.qtyShort) > 0 ? (
                      <span className="block text-xs text-muted-foreground">
                        {qty(line, line.qtyShort)} short
                      </span>
                    ) : null}
                  </td>
                </>
              ) : null}
              <td className={numCell}>{formatInr(line.rate, { paise: true })}</td>
              <td className={numCell}>{formatDiscount(line.discount)}</td>
              <td className={numCell}>{formatInr(line.taxable, { paise: true })}</td>
              <td className={numCell}>
                <span className="block">{formatRate(line.gstSlab)}</span>
                <span className="block text-xs text-muted-foreground">
                  {gstAmount(line, intraState)}
                </span>
                <GstChangeMark line={line} />
              </td>
              <td className={cn(numCell, "font-medium")}>
                {formatInr(line.total, { paise: true })}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * DISP-003 · An open line's stock in the order's warehouse: what is available, in amber when
 * the warehouse is over-committed. Nothing once the line has shipped, or without stock access.
 */
function LineStock({ line }: { line: OrderLine }): React.JSX.Element | null {
  if (line.stock === null) return null;
  return (
    <span
      className={cn(
        "block text-xs tabular-nums",
        line.stock.short ? "font-medium text-warning" : "text-muted-foreground",
      )}
    >
      {line.stock.short
        ? warehouseShortText(line.stock.available, line.uom, line.uomDecimals)
        : `${qty(line, line.stock.available)} ${line.uom} available`}
    </span>
  );
}

/** Phones: one card per line, the same figures in reading order. */
function LineCards({
  lines,
  intraState,
  shipping,
  freeSample,
}: {
  lines: readonly OrderLine[];
  intraState: boolean;
  shipping: boolean;
  /** SO-010 · A free sample: every line is 100 % off. */
  freeSample: boolean;
}): React.JSX.Element {
  return (
    <ol aria-label="Order items" className="flex flex-col gap-3 md:hidden">
      {lines.map((line) => (
        <li key={line.id} className="flex flex-col gap-2 rounded-lg border border-border p-3">
          <div className="flex flex-col gap-0.5">
            <span className="text-sm font-medium text-foreground">
              {line.lineNo}. {line.description}
            </span>
            {freeSample ? <FreeSampleBadge /> : null}
            <span className="text-xs text-muted-foreground">
              HSN {line.hsnCode}
              {line.provisionalFields.length > 0 ? " · indicative" : ""}
            </span>
            <LineStock line={line} />
          </div>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-sm">
            <dt className="text-muted-foreground">Qty × rate</dt>
            <dd className="text-right tabular-nums">
              {qty(line, line.qty)} {line.uom} × {formatInr(line.rate, { paise: true })}
            </dd>
            {shipping ? (
              <>
                <dt className="text-muted-foreground">Sent · open</dt>
                <dd className="text-right tabular-nums">
                  {qty(line, line.qtyDispatched)} · {qty(line, line.qtyOpen)}
                  {Number(line.qtyShort) > 0 ? ` (${qty(line, line.qtyShort)} short)` : ""}
                </dd>
              </>
            ) : null}
            <dt className="text-muted-foreground">Discount</dt>
            <dd className="text-right tabular-nums">{formatDiscount(line.discount)}</dd>
            <dt className="text-muted-foreground">Taxable</dt>
            <dd className="text-right tabular-nums">{formatInr(line.taxable, { paise: true })}</dd>
            <dt className="text-muted-foreground">
              GST {formatRate(line.gstSlab)}
              <GstChangeMark line={line} />
            </dt>
            <dd className="text-right tabular-nums">{gstAmount(line, intraState)}</dd>
            <dt className="font-medium">Total</dt>
            <dd className="text-right font-medium tabular-nums">
              {formatInr(line.total, { paise: true })}
            </dd>
          </dl>
        </li>
      ))}
    </ol>
  );
}

function TotalsBlock({ order }: { order: Order }): React.JSX.Element {
  const { totals } = order;
  const rows: { label: string; value: string; note?: string; strong?: boolean }[] = [
    { label: "Gross", value: formatInr(totals.gross, { paise: true }) },
    { label: "Discount", value: formatDiscount(totals.discount) },
    // QUOT-015, QUOT-016 · Charges are taxed inside the taxable value, never in gross or discount.
    ...chargeTotalRows(order, order.orderType === "subsidised").map((charge) => ({
      ...charge,
      value: formatInr(charge.amount, { paise: true }),
    })),
    { label: "Taxable value", value: formatInr(totals.taxable, { paise: true }) },
    ...(order.intraState
      ? [
          { label: "CGST", value: formatInr(totals.cgst, { paise: true }) },
          { label: "SGST", value: formatInr(totals.sgst, { paise: true }) },
        ]
      : [{ label: "IGST", value: formatInr(totals.igst, { paise: true }) }]),
    { label: "Total", value: formatInr(totals.total, { paise: true }), strong: true },
  ];

  return (
    <dl
      aria-label="Totals"
      className="ml-auto grid w-full max-w-sm grid-cols-2 gap-x-4 gap-y-1.5 text-sm"
    >
      {rows.map((row) => (
        <div
          key={row.label}
          className={cn(
            "col-span-2 grid grid-cols-subgrid",
            row.strong && "border-t border-border pt-2",
          )}
        >
          <dt className={row.strong ? "font-semibold text-foreground" : "text-muted-foreground"}>
            {row.label}
            {row.note === undefined ? null : <span className="block text-xs">{row.note}</span>}
          </dt>
          <dd
            className={cn(
              "text-right tabular-nums",
              row.strong ? "text-base font-semibold" : "text-foreground",
            )}
          >
            {row.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Mirrors OrderDetailView block for block. */
export function OrderDetailSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-label="Loading sales order" className="flex flex-col gap-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex flex-col gap-1.5">
          <Skeleton className="h-5 w-24" />
          <div className="flex items-center gap-2">
            <Skeleton className="h-7 w-64" />
            <Skeleton className="h-6 w-28 rounded-full" />
          </div>
          <Skeleton className="h-5 w-56" />
        </div>
        <Skeleton className="h-control-md w-32 rounded-md" />
      </div>
      <Card>
        <CardHeader>
          <Skeleton className="h-6 w-24" />
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-12 w-full rounded-lg" />
          ))}
          <Skeleton className="ml-auto h-32 w-full max-w-sm rounded-lg" />
        </CardContent>
      </Card>
      <div className="grid items-start gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <Skeleton className="h-6 w-20" />
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {[0, 1, 2].map((row) => (
              <div key={row} className="flex flex-col gap-1">
                <Skeleton className="h-4 w-20" />
                <Skeleton className="h-5 w-40" />
              </div>
            ))}
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader>
            <Skeleton className="h-6 w-20" />
          </CardHeader>
          <CardContent className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
            {Array.from({ length: 8 }, (_, index) => (
              <div key={index} className="flex flex-col gap-1">
                <Skeleton className="h-4 w-20" />
                <Skeleton className="h-5 w-40" />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
