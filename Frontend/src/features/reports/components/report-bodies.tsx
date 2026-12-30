"use client";

import { Analytics01Icon, SquareLock02Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import type * as React from "react";

import { EmptyState } from "@/components/patterns/empty-state";
import { ErrorState } from "@/components/patterns/error-state";
import { Notice } from "@/components/patterns/notice";
import { QueryView } from "@/components/patterns/query-view";
import { Badge } from "@/components/ui/badge";
import {
  COMPLAINT_STATUS_LABELS,
  SEVERITY_LABELS,
} from "@/features/complaints/lib/complaint-labels";
import { LEAD_STAGE_LABELS } from "@/features/leads/lib/lead-labels";
import { ORDER_TYPES } from "@/features/orders/api/orders.schemas";
import { ORDER_TYPE_LABELS } from "@/features/orders/lib/order-labels";
import { reportQueryOptions } from "@/features/reports/api/reports.queries";
import {
  FORECAST_LATER,
  REPORT_ROW_CAP,
  type ReportData,
  type ReportName,
  type ReportParams,
  type DispatchRow,
  type TableReportName,
} from "@/features/reports/api/reports.schemas";
import { REPORTS, saleModeLabel } from "@/features/reports/lib/report-catalogue";
import { isApiError } from "@/lib/api/errors";
import {
  formatCalendarDay,
  formatDate,
  formatDateTime,
  formatInr,
  formatInrCompact,
  formatMonth,
  formatNumber,
} from "@/lib/format";

import {
  countCell,
  formatPct,
  moneyCell,
  NotAvailable,
  ReportTable,
  ReportTableSkeleton,
} from "./report-table";
import { VisitsKmPerson } from "./visits-km-person";

/**
 * RPT-002 · One report's figures: the window and sale setting they used, a notice when only
 * the first 1,000 rows came back, then its table. A report the user may not run (403) says so.
 */
function ReportFrame<N extends TableReportName>({
  name,
  params,
  hidden,
  children,
}: {
  name: N;
  params: ReportParams;
  /** True when some figure on a row is null: not available to this user. */
  hidden: (data: ReportData<N>) => boolean;
  children: (data: ReportData<N>) => React.ReactNode;
}): React.JSX.Element {
  const query = useQuery(reportQueryOptions(name, params));
  const entry = REPORTS[name];
  return (
    <QueryView
      query={query}
      pending={<ReportTableSkeleton label={`Loading ${entry.title.toLowerCase()}`} />}
      isEmpty={(data) => data.rows.length === 0}
      empty={
        <EmptyState
          icon={Analytics01Icon}
          title="Nothing to report"
          description={
            entry.dates
              ? "Nothing in this window. Try a longer window, or fewer filters."
              : "No one has an open task that is due."
          }
          className="rounded-xl border border-dashed border-border"
        />
      }
      renderError={(error, retry) =>
        isApiError(error) && error.status === 403 ? (
          <EmptyState
            icon={SquareLock02Icon}
            title="You can't run this report"
            description="It needs access your role doesn't have. Ask an administrator if you need it."
            className="rounded-xl border border-dashed border-border"
          />
        ) : (
          <ErrorState error={error} onRetry={retry} />
        )
      }
    >
      {(data) => (
        <div className="flex flex-col gap-3">
          <p className="text-xs text-muted-foreground">
            {data.filters.asOf !== null
              ? `As of ${formatDateTime(data.filters.asOf)}.`
              : data.filters.from !== null && data.filters.to !== null
                ? `${formatCalendarDay(data.filters.from)} to ${formatCalendarDay(data.filters.to)}.`
                : null}
            {entry.sales && data.filters.saleCountedAt !== null
              ? ` Sales counted at: ${saleModeLabel(data.filters.saleCountedAt)}.`
              : null}
          </p>
          {data.truncated ? (
            <Notice tone="info">
              Only the first {formatNumber(REPORT_ROW_CAP)} rows are shown. The totals count them
              all, and so does the Excel file&apos;s note.
            </Notice>
          ) : null}
          {children(data)}
          {hidden(data) ? (
            <p className="text-xs text-muted-foreground">
              A dash is a figure your role doesn&apos;t see.
            </p>
          ) : null}
        </div>
      )}
    </QueryView>
  );
}

// ── lead conversion ─────────────────────────────────────────────────────────────

const CONVERSION_GROUP: Readonly<Record<string, string>> = {
  source: "Source",
  owner: "Person",
  territory: "Territory",
};

function ConversionReport({ params }: { params: ReportParams }): React.JSX.Element {
  const header = CONVERSION_GROUP[params.groupBy ?? "source"] ?? "Group";
  return (
    <ReportFrame name="lead-conversion" params={params} hidden={() => false}>
      {(data) => (
        <ReportTable
          caption={`Lead conversion by ${header.toLowerCase()}`}
          rows={data.rows}
          rowKey={(row, index) => row.key.id ?? `none-${String(index)}`}
          rowHeader={{ id: "key", header, cell: (row) => row.key.label }}
          columns={[
            {
              id: "leads",
              header: "Leads",
              cell: (row) => formatNumber(row.leads),
              total: formatNumber(data.totals.leads),
            },
            {
              id: "contacted",
              header: "Contacted",
              cell: (row) => formatNumber(row.contacted),
              wide: true,
            },
            {
              id: "qualified",
              header: "Qualified",
              cell: (row) => formatNumber(row.qualified),
              wide: true,
            },
            { id: "quoted", header: "Quoted", cell: (row) => formatNumber(row.quoted), wide: true },
            {
              id: "won",
              header: "Won",
              cell: (row) => formatNumber(row.won),
              total: formatNumber(data.totals.won),
            },
            { id: "lost", header: "Lost", cell: (row) => formatNumber(row.lost), wide: true },
            { id: "open", header: "Open", cell: (row) => formatNumber(row.open), wide: true },
            {
              id: "conversion",
              header: "Converted",
              cell: (row) => formatPct(row.conversionPct),
              total: formatPct(data.totals.conversionPct),
            },
          ]}
        />
      )}
    </ReportFrame>
  );
}

// ── salesperson performance ─────────────────────────────────────────────────────

function SalespersonReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <ReportFrame
      name="salesperson-performance"
      params={params}
      hidden={(data) =>
        data.rows.some(
          (row) =>
            row.quotationsSent === null ||
            row.orders === null ||
            row.visits === null ||
            row.tasksDone === null,
        )
      }
    >
      {(data) => (
        <ReportTable
          caption="Salesperson performance"
          rows={data.rows}
          rowKey={(row, index) => row.user.id ?? `none-${String(index)}`}
          rowHeader={{
            id: "user",
            header: "Person",
            // FS-082 · Each team member's role and office, so a row of zeros still says who.
            cell: (row) => (
              <span className="flex flex-col">
                <span>{row.user.name}</span>
                {row.role === null && row.office === null ? null : (
                  <span className="text-xs font-normal text-muted-foreground">
                    {[row.role, row.office].filter((part) => part !== null).join(" · ")}
                  </span>
                )}
              </span>
            ),
          }}
          columns={[
            {
              id: "created",
              header: "Leads",
              cell: (row) => formatNumber(row.leadsCreated),
              total: formatNumber(data.totals.leadsCreated),
            },
            {
              id: "won",
              header: "Won",
              cell: (row) => formatNumber(row.leadsWon),
              total: formatNumber(data.totals.leadsWon),
            },
            {
              id: "quotations",
              header: "Quotations sent",
              cell: (row) => countCell(row.quotationsSent),
              wide: true,
            },
            { id: "orders", header: "Orders", cell: (row) => countCell(row.orders), wide: true },
            { id: "value", header: "Order value", cell: (row) => moneyCell(row.orderValue) },
            { id: "visits", header: "Visits", cell: (row) => countCell(row.visits), wide: true },
            {
              id: "done",
              header: "Tasks done",
              cell: (row) => countCell(row.tasksDone),
              wide: true,
            },
            {
              id: "overdue",
              header: "Tasks overdue",
              cell: (row) => countCell(row.tasksOverdue),
              wide: true,
            },
          ]}
        />
      )}
    </ReportFrame>
  );
}

// ── lost leads ──────────────────────────────────────────────────────────────────

function stageLabel(stage: string): string {
  if (stage === "unknown") return "Not recorded";
  const labels: Readonly<Record<string, string>> = LEAD_STAGE_LABELS;
  return labels[stage] ?? stage;
}

/** "Quoted 4 · Qualified 2": where they dropped off, most first. */
function droppedOff(byStage: Readonly<Record<string, number>>): string {
  return Object.entries(byStage)
    .sort(([, left], [, right]) => right - left)
    .map(([stage, count]) => `${stageLabel(stage)} ${formatNumber(count)}`)
    .join(" · ");
}

function LostLeadsReport({ params }: { params: ReportParams }): React.JSX.Element {
  const header = params.groupBy === "owner" ? "Person" : "Reason";
  return (
    <ReportFrame name="lost-leads" params={params} hidden={() => false}>
      {(data) => (
        <ReportTable
          caption={`Lost leads by ${header.toLowerCase()}`}
          rows={data.rows}
          rowKey={(row, index) => row.key.id ?? `none-${String(index)}`}
          rowHeader={{ id: "key", header, cell: (row) => row.key.label }}
          columns={[
            {
              id: "count",
              header: "Lost",
              cell: (row) => formatNumber(row.count),
              total: formatNumber(data.totals.lost),
            },
            { id: "share", header: "Share", cell: (row) => formatPct(row.sharePct) },
            {
              id: "days",
              header: "Days to loss",
              cell: (row) =>
                row.avgDaysToLoss === null ? "—" : formatNumber(Number(row.avgDaysToLoss), 1),
              wide: true,
            },
            {
              id: "stage",
              header: "Dropped off at",
              cell: (row) => (
                <span className="text-xs text-muted-foreground">{droppedOff(row.byStage)}</span>
              ),
              wide: true,
            },
          ]}
        />
      )}
    </ReportFrame>
  );
}

// ── follow-ups ──────────────────────────────────────────────────────────────────

function FollowUpsReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <ReportFrame name="follow-ups" params={params} hidden={() => false}>
      {(data) => (
        <ReportTable
          caption="Open follow-ups by person"
          rows={data.rows}
          rowKey={(row, index) => row.user.id ?? `none-${String(index)}`}
          rowHeader={{ id: "user", header: "Person", cell: (row) => row.user.name }}
          columns={[
            {
              id: "today",
              header: "Due today",
              cell: (row) => formatNumber(row.dueToday),
              total: formatNumber(data.totals.dueToday),
            },
            {
              id: "1-2",
              header: "1–2 days late",
              cell: (row) => formatNumber(row.overdue1to2),
              total: formatNumber(data.totals.overdue1to2),
              wide: true,
            },
            {
              id: "3-7",
              header: "3–7 days",
              cell: (row) => formatNumber(row.overdue3to7),
              total: formatNumber(data.totals.overdue3to7),
              wide: true,
            },
            {
              id: "8-30",
              header: "8–30 days",
              cell: (row) => formatNumber(row.overdue8to30),
              total: formatNumber(data.totals.overdue8to30),
              wide: true,
            },
            {
              id: "31",
              header: "Over 30 days",
              cell: (row) => formatNumber(row.overdue31Plus),
              total: formatNumber(data.totals.overdue31Plus),
            },
            {
              id: "oldest",
              header: "Oldest due",
              cell: (row) => (row.oldestDueAt === null ? "—" : formatDate(row.oldestDueAt)),
            },
          ]}
        />
      )}
    </ReportFrame>
  );
}

// ── dealer performance ──────────────────────────────────────────────────────────

/** A decimal string to a fixed number of places, or blank when the backend sends null. */
function blankable(value: string | null, decimals: number): string {
  return value === null ? "" : formatNumber(Number(value), decimals);
}

function DealerReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <ReportFrame
      name="dealer-performance"
      params={params}
      hidden={(data) =>
        data.rows.some(
          (row) => row.leadsAssigned === null || row.received === null || row.complaints === null,
        )
      }
    >
      {(data) => (
        <div className="flex flex-col gap-2">
          <ReportTable
            caption="Dealer performance"
            rows={data.rows}
            rowKey={(row) => row.partner.id}
            rowHeader={{
              id: "partner",
              header: "Dealer",
              cell: (row) => (
                <Link
                  href={`/partners/${row.partner.id}`}
                  className="underline-offset-4 hover:underline"
                >
                  {row.partner.name}
                </Link>
              ),
            }}
            columns={[
              {
                id: "orders",
                header: "Orders",
                cell: (row) => formatNumber(row.orders),
                total: formatNumber(data.totals.orders),
              },
              {
                id: "value",
                header: "Order value",
                cell: (row) => formatInr(row.orderValue),
                total: formatInr(data.totals.orderValue),
              },
              {
                id: "dispatched",
                header: "Shipped",
                cell: (row) => formatInr(row.dispatchedValue),
                wide: true,
              },
              {
                id: "leads",
                header: "Leads given",
                cell: (row) => countCell(row.leadsAssigned),
                wide: true,
              },
              {
                id: "received",
                header: "Received",
                cell: (row) => moneyCell(row.received),
                wide: true,
              },
              { id: "balance", header: "Balance", cell: (row) => moneyCell(row.balance) },
              {
                id: "complaints",
                header: "Complaints",
                cell: (row) => countCell(row.complaints),
                wide: true,
              },
              // RPT-002 · FS-103: blank when null — no rating yet, or not for this reader.
              {
                id: "rating",
                header: "Rating (today)",
                cell: (row) => blankable(row.rating, 1),
              },
              {
                id: "feedback-average",
                header: "Feedback avg",
                cell: (row) => blankable(row.feedbackAverage, 2),
                wide: true,
              },
              {
                id: "feedback-count",
                header: "Feedback count",
                cell: (row) => (row.feedbackCount === null ? "" : formatNumber(row.feedbackCount)),
                wide: true,
              },
            ]}
          />
          <p className="text-xs text-muted-foreground">
            Received and balance are all time, not just this window.
          </p>
          <p className="text-xs text-muted-foreground">
            Rating as of today: commercial and industrial orders in the last 365 days, in all
            territories.
          </p>
        </div>
      )}
    </ReportFrame>
  );
}

// ── campaign performance ────────────────────────────────────────────────────────

function CampaignReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <ReportFrame
      name="campaign-performance"
      params={params}
      hidden={(data) => data.rows.some((row) => row.salesCount === null || row.cost === null)}
    >
      {(data) => (
        <ReportTable
          caption="Campaign performance"
          rows={data.rows}
          rowKey={(row) => row.campaign.id}
          rowHeader={{
            id: "campaign",
            header: "Campaign",
            cell: (row) => (
              <span className="flex flex-col gap-0.5">
                <span className="flex flex-wrap items-center gap-1.5">
                  {row.campaign.name}
                  {row.campaign.isActive ? null : <Badge variant="outline">Ended</Badge>}
                </span>
                <span className="text-xs text-muted-foreground">
                  {formatCalendarDay(row.campaign.startDate)}
                  {row.campaign.endDate === null || row.campaign.endDate === row.campaign.startDate
                    ? ""
                    : ` to ${formatCalendarDay(row.campaign.endDate)}`}
                </span>
              </span>
            ),
          }}
          columns={[
            {
              id: "leads",
              header: "Leads",
              cell: (row) => formatNumber(row.leads),
              total: formatNumber(data.totals.leads),
            },
            {
              id: "won",
              header: "Won",
              cell: (row) => formatNumber(row.won),
              total: formatNumber(data.totals.won),
            },
            {
              id: "conversion",
              header: "Converted",
              cell: (row) => formatPct(row.conversionPct),
              wide: true,
            },
            {
              id: "sales",
              header: "Sales",
              cell: (row) => moneyCell(row.salesValue),
              total: moneyCell(data.totals.salesValue),
            },
            {
              id: "cost",
              header: "Cost",
              cell: (row) => moneyCell(row.cost),
              total: moneyCell(data.totals.cost),
              wide: true,
            },
            {
              id: "per-lead",
              header: "Per lead",
              cell: (row) => (row.cost === null ? <NotAvailable /> : moneyOrDash(row.costPerLead)),
              wide: true,
            },
            {
              id: "per-won",
              header: "Per win",
              cell: (row) => (row.cost === null ? <NotAvailable /> : moneyOrDash(row.costPerWon)),
              wide: true,
            },
          ]}
        />
      )}
    </ReportFrame>
  );
}

/** A cost per lead or win: none when there were no leads or wins to divide by. */
function moneyOrDash(value: string | null): string {
  return value === null ? "—" : formatInr(value);
}

// ── territory performance ───────────────────────────────────────────────────────

function TerritoryReport({ params }: { params: ReportParams }): React.JSX.Element {
  const header = params.groupBy === "taluka" ? "Taluka" : "District";
  return (
    <ReportFrame
      name="territory-performance"
      params={params}
      hidden={(data) => data.rows.some((row) => row.orders === null)}
    >
      {(data) => (
        <ReportTable
          caption={`Performance by ${header.toLowerCase()}`}
          rows={data.rows}
          rowKey={(row, index) => row.territory.id ?? `above-${String(index)}`}
          rowHeader={{ id: "territory", header, cell: (row) => row.territory.name }}
          columns={[
            {
              id: "leads",
              header: "Leads",
              cell: (row) => formatNumber(row.leads),
              total: formatNumber(data.totals.leads),
            },
            {
              id: "won",
              header: "Won",
              cell: (row) => formatNumber(row.won),
              total: formatNumber(data.totals.won),
            },
            { id: "conversion", header: "Converted", cell: (row) => formatPct(row.conversionPct) },
            { id: "orders", header: "Orders", cell: (row) => countCell(row.orders), wide: true },
            { id: "value", header: "Order value", cell: (row) => moneyCell(row.orderValue) },
          ]}
        />
      )}
    </ReportFrame>
  );
}

// ── complaints ──────────────────────────────────────────────────────────────────

/** The backend sends a status or severity's code as its label; these read better. */
function complaintKeyLabel(groupBy: string | null, label: string): string {
  const labels: Readonly<Record<string, string>> =
    groupBy === "status" ? COMPLAINT_STATUS_LABELS : groupBy === "severity" ? SEVERITY_LABELS : {};
  return labels[label] ?? label;
}

const COMPLAINT_GROUP: Readonly<Record<string, string>> = {
  type: "Type",
  status: "Status",
  severity: "Severity",
};

function ComplaintsReport({ params }: { params: ReportParams }): React.JSX.Element {
  const header = COMPLAINT_GROUP[params.groupBy ?? "type"] ?? "Group";
  return (
    <ReportFrame name="complaints" params={params} hidden={() => false}>
      {(data) => (
        <div className="flex flex-col gap-2">
          <ReportTable
            caption={`Complaints by ${header.toLowerCase()}`}
            rows={data.rows}
            rowKey={(row, index) => row.key.id ?? `none-${String(index)}`}
            rowHeader={{
              id: "key",
              header,
              cell: (row) => complaintKeyLabel(params.groupBy, row.key.label),
            }}
            columns={[
              {
                id: "count",
                header: "Complaints",
                cell: (row) => formatNumber(row.count),
                total: formatNumber(data.totals.count),
              },
              {
                id: "resolved",
                header: "Resolved",
                cell: (row) => formatNumber(row.resolved),
                total: formatNumber(data.totals.resolved),
              },
              {
                id: "sla",
                header: "Within target",
                cell: (row) => formatPct(row.resolvedWithinSlaPct),
              },
              {
                id: "breaches",
                header: "Late responses",
                cell: (row) => formatNumber(row.responseBreaches),
                wide: true,
              },
            ]}
          />
          <p className="text-sm text-foreground">
            Refunds paid: {formatNumber(data.totals.refunds.count)},{" "}
            {formatInr(data.totals.refunds.amount)}.
          </p>
        </div>
      )}
    </ReportFrame>
  );
}

/** The body of a report, by name. */
export function ReportBody({
  name,
  params,
}: {
  name: ReportName;
  params: ReportParams;
}): React.JSX.Element {
  switch (name) {
    case "lead-conversion":
      return <ConversionReport params={params} />;
    case "salesperson-performance":
      return <SalespersonReport params={params} />;
    case "lost-leads":
      return <LostLeadsReport params={params} />;
    case "follow-ups":
      return <FollowUpsReport params={params} />;
    case "dealer-performance":
      return <DealerReport params={params} />;
    case "campaign-performance":
      return <CampaignReport params={params} />;
    case "territory-performance":
      return <TerritoryReport params={params} />;
    case "complaints":
      return <ComplaintsReport params={params} />;
    case "sales-forecast":
      return <ForecastReport params={params} />;
    case "insights":
      return <InsightsReport params={params} />;
    case "visits-km":
      return <VisitsKmReport params={params} />;
    case "dispatches":
      return <DispatchesReport params={params} />;
  }
}

// ── dispatches (RPT-008, FS-110 Part E) ───────────────────────────────────────────

const DISPATCH_GROUP_HEADER: Readonly<Record<string, string>> = {
  product: "Product",
  category: "Category",
  dealer: "Dealer",
  district: "District",
  state: "State",
  office: "Office",
  month: "Month",
  order_type: "Order type",
};

type DispatchLineRow = Extract<DispatchRow, { kind: "line" }>;
type DispatchGroupRow = Extract<DispatchRow, { kind: "group" }>;

function isLine(row: DispatchRow): row is DispatchLineRow {
  return row.kind === "line";
}

function isGroup(row: DispatchRow): row is DispatchGroupRow {
  return row.kind === "group";
}

function orderTypeLabel(type: string): string {
  const known = ORDER_TYPES.find((item) => item === type);
  return known === undefined ? type : ORDER_TYPE_LABELS[known];
}

/** A group's label in words: a month as "Nov 2026", an order type by its name. */
function dispatchKeyLabel(groupBy: string | null, row: DispatchGroupRow): string {
  if (row.key.id === null) return row.key.label;
  if (groupBy === "month") return formatMonth(row.key.label);
  if (groupBy === "order_type") return orderTypeLabel(row.key.label);
  return row.key.label;
}

/** "120 MTR, 40 NOS": a quantity per unit, never added across units. */
function unitsCell(byUom: Readonly<Record<string, string>>): string {
  const parts = Object.entries(byUom).map(([uom, qty]) => `${formatNumber(Number(qty))} ${uom}`);
  return parts.length === 0 ? "—" : parts.join(", ");
}

function DispatchesReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <ReportFrame name="dispatches" params={params} hidden={() => false}>
      {(data) => {
        const totalQty = unitsCell(data.totals.qtyByUom);
        const totalValue = formatInr(data.totals.value, { paise: true });
        if (data.groupBy === null) {
          return (
            <ReportTable
              caption="Dispatch lines, oldest first"
              rows={data.rows.filter(isLine)}
              rowKey={(row, index) => `${row.dispatchNo}-${String(index)}`}
              rowHeader={{
                id: "product",
                header: "Product",
                cell: (row) => (
                  <span className="flex flex-col gap-0.5">
                    <span>{row.product}</span>
                    <span className="text-xs text-muted-foreground">
                      {row.dispatchNo} · {formatCalendarDay(row.dispatchedOn)}
                      {row.dealer === null ? "" : ` · ${row.dealer}`}
                    </span>
                  </span>
                ),
              }}
              columns={[
                {
                  id: "qty",
                  header: "Quantity",
                  cell: (row) => `${formatNumber(Number(row.qty))} ${row.uom}`,
                  total: totalQty,
                },
                {
                  id: "type",
                  header: "Order type",
                  cell: (row) => orderTypeLabel(row.orderType),
                  wide: true,
                },
                {
                  id: "value",
                  header: "Value",
                  cell: (row) => formatInr(row.value, { paise: true }),
                  total: totalValue,
                },
              ]}
            />
          );
        }
        const header = DISPATCH_GROUP_HEADER[data.groupBy] ?? "Group";
        return (
          <ReportTable
            caption={`Dispatches by ${header.toLowerCase()}`}
            rows={data.rows.filter(isGroup)}
            rowKey={(row, index) => row.key.id ?? `none-${String(index)}`}
            rowHeader={{
              id: "key",
              header,
              cell: (row) => dispatchKeyLabel(data.groupBy, row),
            }}
            columns={[
              {
                id: "qty",
                header: "Quantity",
                cell: (row) => unitsCell(row.qtyByUom),
                total: totalQty,
              },
              {
                id: "dispatches",
                header: "Dispatches",
                cell: (row) => formatNumber(row.dispatches),
                wide: true,
              },
              {
                id: "value",
                header: "Value",
                cell: (row) => formatInr(row.value, { paise: true }),
                total: totalValue,
              },
            ]}
          />
        );
      }}
    </ReportFrame>
  );
}

// ── visits and km (RPT-007, FS-106) ───────────────────────────────────────────────

/** "1,243.7": km and hours at one decimal. */
function oneDecimal(value: string): string {
  return formatNumber(Number(value), 1);
}

function VisitsKmReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <ReportFrame name="visits-km" params={params} hidden={() => false}>
      {(data) => (
        <div className="flex flex-col gap-2">
          <ReportTable
            caption="Visits and km per person"
            rows={data.rows}
            rowKey={(row) => row.user.id}
            rowHeader={{
              id: "user",
              header: "Person",
              cell: (row) => <VisitsKmPerson row={row} />,
            }}
            columns={[
              {
                id: "days",
                header: "Days on duty",
                cell: (row) => formatNumber(row.daysOnDuty),
                total: formatNumber(data.totals.daysOnDuty),
              },
              {
                id: "hours",
                header: "Duty hours",
                cell: (row) => oneDecimal(row.dutyHours),
                total: oneDecimal(data.totals.dutyHours),
                wide: true,
              },
              {
                id: "visits",
                header: "Visits",
                cell: (row) => formatNumber(row.visits),
                total: formatNumber(data.totals.visits),
              },
              {
                id: "lead",
                header: "To leads",
                cell: (row) => formatNumber(row.visitsLead),
                total:
                  data.totals.visitsLead === null
                    ? undefined
                    : formatNumber(data.totals.visitsLead),
                wide: true,
              },
              {
                id: "partner",
                header: "To partners",
                cell: (row) => formatNumber(row.visitsPartner),
                total:
                  data.totals.visitsPartner === null
                    ? undefined
                    : formatNumber(data.totals.visitsPartner),
                wide: true,
              },
              {
                id: "other",
                header: "Other",
                cell: (row) => formatNumber(row.visitsOther),
                total:
                  data.totals.visitsOther === null
                    ? undefined
                    : formatNumber(data.totals.visitsOther),
                wide: true,
              },
              {
                id: "auto",
                header: "Closed by the system",
                cell: (row) => formatNumber(row.visitsAutoClosed),
                total:
                  data.totals.visitsAutoClosed === null
                    ? undefined
                    : formatNumber(data.totals.visitsAutoClosed),
                wide: true,
              },
              {
                id: "km",
                header: "Km",
                cell: (row) => (
                  <span className="flex flex-col items-end">
                    <span>{oneDecimal(row.km)}</span>
                    {row.kmTodayLive ? (
                      <span className="text-xs text-muted-foreground">today so far</span>
                    ) : null}
                  </span>
                ),
                total: oneDecimal(data.totals.km),
              },
              {
                id: "per-day",
                header: "Km per duty day",
                cell: (row) => (row.kmPerDutyDay === null ? "" : oneDecimal(row.kmPerDutyDay)),
                total:
                  data.totals.kmPerDutyDay === null ? "" : oneDecimal(data.totals.kmPerDutyDay),
                wide: true,
              },
              {
                id: "no-km",
                header: "Days without km",
                cell: (row) => formatNumber(row.daysWithoutKm),
                total:
                  data.totals.daysWithoutKm === null
                    ? undefined
                    : formatNumber(data.totals.daysWithoutKm),
                wide: true,
              },
            ]}
          />
          <p className="text-xs text-muted-foreground">
            Km comes from the phone&apos;s GPS track. Days with no GPS show no km. Today&apos;s km
            is provisional.
          </p>
        </div>
      )}
    </ReportFrame>
  );
}

/** The forecast and insights: their own shapes, the same loading, empty and refusal states. */
function OwnFrame<N extends "sales-forecast" | "insights">({
  name,
  params,
  isEmpty,
  emptyText,
  children,
}: {
  name: N;
  params: ReportParams;
  isEmpty: (data: ReportData<N>) => boolean;
  emptyText: string;
  children: (data: ReportData<N>) => React.ReactNode;
}): React.JSX.Element {
  const query = useQuery(reportQueryOptions(name, params));
  const entry = REPORTS[name];
  return (
    <QueryView
      query={query}
      pending={<ReportTableSkeleton label={`Loading ${entry.title.toLowerCase()}`} />}
      isEmpty={isEmpty}
      empty={
        <EmptyState
          icon={Analytics01Icon}
          title="Nothing to report"
          description={emptyText}
          className="rounded-xl border border-dashed border-border"
        />
      }
      renderError={(error, retry) =>
        isApiError(error) && error.status === 403 ? (
          <EmptyState
            icon={SquareLock02Icon}
            title="You can't run this report"
            description="It needs access your role doesn't have. Ask an administrator if you need it."
            className="rounded-xl border border-dashed border-border"
          />
        ) : (
          <ErrorState error={error} onRetry={retry} />
        )
      }
    >
      {children}
    </QueryView>
  );
}

// ── sales forecast (RPT-004, FS-079) ──────────────────────────────────────────────

const FORECAST_GROUP: Readonly<Record<string, string>> = {
  owner: "Person",
  territory: "Territory",
  source: "Source",
};

function monthLabel(key: string): string {
  return key === FORECAST_LATER ? "Later" : formatMonth(key);
}

/** Null is "not enough history to weigh it", never 0. */
function likelyCell(value: string | null): React.ReactNode {
  return value === null ? <span className="text-muted-foreground">—</span> : formatInr(value);
}

/**
 * RPT-004 · Each open lead's value (its newest live quotation, else its estimate) weighted by
 * the win rate of its stage, by month. The rates are shown, so the figure can be explained.
 */
function ForecastReport({ params }: { params: ReportParams }): React.JSX.Element {
  const header = FORECAST_GROUP[params.groupBy ?? "owner"] ?? "Group";
  return (
    <OwnFrame
      name="sales-forecast"
      params={params}
      isEmpty={(data) => data.rows.length === 0}
      emptyText="No open leads to forecast. Try fewer filters."
    >
      {(data) => (
        <div className="flex flex-col gap-4">
          {data.notEnoughHistory ? (
            <Notice tone="info">
              <p className="font-medium">Not enough won or lost leads to weigh the pipeline yet</p>
              <p>
                The win rates look at leads closed in the last {formatNumber(data.historyDays)}{" "}
                days. Until there are enough, only the open pipeline is shown.
              </p>
            </Notice>
          ) : null}
          <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <ForecastFact label="Likely">
              {data.totals.weighted === null ? "—" : formatInrCompact(data.totals.weighted)}
            </ForecastFact>
            <ForecastFact label="Open pipeline">
              {formatInrCompact(data.totals.pipeline)}
            </ForecastFact>
            <ForecastFact label="Open leads">
              {formatNumber(data.totals.open)}
              <span className="block text-xs font-normal text-muted-foreground">
                {formatNumber(data.totals.withValue)} with a value
              </span>
            </ForecastFact>
            <ForecastFact label="Typical time to win">
              {data.medianDaysToWin === null ? "—" : `${formatNumber(data.medianDaysToWin)} days`}
            </ForecastFact>
          </dl>
          <ReportTable
            caption={`Sales forecast by ${header.toLowerCase()}`}
            rowHeader={{ id: "key", header, cell: (row) => row.key.label }}
            columns={[
              {
                id: "open",
                header: "Open leads",
                cell: (row) => formatNumber(row.open),
                total: formatNumber(data.totals.open),
              },
              {
                id: "pipeline",
                header: "Pipeline",
                cell: (row) => formatInr(row.pipeline),
                total: formatInr(data.totals.pipeline),
                wide: true,
              },
              {
                id: "likely",
                header: "Likely",
                cell: (row) => likelyCell(row.weighted),
                total: likelyCell(data.totals.weighted),
              },
              ...[...data.months, FORECAST_LATER].map((month) => ({
                id: month,
                header: monthLabel(month),
                cell: (row: (typeof data.rows)[number]) => likelyCell(row.byMonth[month] ?? null),
                total: likelyCell(data.totals.byMonth[month] ?? null),
                wide: true,
              })),
            ]}
            rows={data.rows}
            rowKey={(row, index) => row.key.id ?? `none-${String(index)}`}
          />
          {data.rates.length === 0 ? null : (
            <section aria-labelledby="forecast-rates" className="flex flex-col gap-2">
              <h3 id="forecast-rates" className="text-sm font-semibold text-foreground">
                Win rates used
              </h3>
              <ul className="flex flex-wrap gap-2">
                {data.rates.map((rate) => (
                  <li key={rate.stage}>
                    <Badge variant={rate.lowConfidence ? "warning" : "neutral"}>
                      {stageLabel(rate.stage)}: {formatPct(rate.winRatePct)}
                      {rate.lowConfidence ? " (borrowed)" : ""}
                    </Badge>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-muted-foreground">
                From leads won or lost in the last {formatNumber(data.historyDays)} days, across
                everything you may see; the filters choose the rows, not the rates.
                &quot;Borrowed&quot;: too few leads closed from that stage, so an earlier
                stage&apos;s rate stands in.
              </p>
            </section>
          )}
        </div>
      )}
    </OwnFrame>
  );
}

function ForecastFact({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <div className="flex flex-col gap-0.5 rounded-xl border border-border p-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-lg font-semibold text-foreground tabular-nums">{children}</dd>
    </div>
  );
}

// ── insights (RPT-005, FS-079) ────────────────────────────────────────────────────

/** "12.5%", "6 hours": the figure in its unit; an unknown unit is shown as sent. */
function insightFigure(value: string, unit: string): string {
  if (unit === "pct") return formatPct(value);
  const figure = Number(value);
  return `${formatNumber(figure, Number.isInteger(figure) ? 0 : 1)} ${unit}`;
}

/**
 * RPT-005 · Plain sentences about the window against the one before: each with its figure,
 * what it was, and the report behind it. A missing sentence means too little data, not a
 * problem, so an empty answer says that.
 */
function InsightsReport({ params }: { params: ReportParams }): React.JSX.Element {
  return (
    <OwnFrame
      name="insights"
      params={params}
      isEmpty={(data) => data.rows.length === 0}
      emptyText="Too little happened in this window to say anything. Try a longer window."
    >
      {(data) => (
        <div className="flex flex-col gap-3">
          {data.from !== null && data.to !== null ? (
            <p className="text-xs text-muted-foreground">
              {formatCalendarDay(data.from)} to {formatCalendarDay(data.to)}
              {data.previousFrom !== null && data.previousTo !== null
                ? `, against ${formatCalendarDay(data.previousFrom)} to ${formatCalendarDay(data.previousTo)}.`
                : "."}
            </p>
          ) : null}
          <ul aria-label="Insights" className="flex flex-col gap-2">
            {data.rows.map((row) => (
              <li
                key={row.code}
                className="flex flex-col gap-1 rounded-xl border border-border bg-card p-4"
              >
                <p className="text-sm font-medium text-foreground">{row.title}</p>
                <p className="text-xs text-muted-foreground">
                  <span className="font-semibold text-foreground tabular-nums">
                    {insightFigure(row.figure, row.unit)}
                  </span>
                  {row.previous === null
                    ? null
                    : ` · was ${insightFigure(row.previous, row.unit)} before`}
                </p>
                {row.link === null ? null : (
                  <Link
                    href={`/reports/${row.link.report}${row.link.group_by === undefined ? "" : `?by=${row.link.group_by}`}`}
                    className="w-fit text-xs text-primary-text underline underline-offset-4"
                  >
                    See the report
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </OwnFrame>
  );
}
