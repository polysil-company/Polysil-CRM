"use client";

import { CheckmarkCircle02Icon, Clock01Icon, RupeeIcon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import type * as React from "react";

import { EmptyState } from "@/components/patterns/empty-state";
import { QueryView } from "@/components/patterns/query-view";
import { StatCard, StatCardSkeleton } from "@/components/patterns/stat-card";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { myCommissionsQueryOptions } from "@/features/commission/api/commission.queries";
import type { MyCommission } from "@/features/commission/api/commission.schemas";
import { formatPct } from "@/features/commission/lib/commission-labels";
import { formatBusinessDay } from "@/features/subsidy/lib/application-labels";
import { formatCount, formatInr, todayInIndia } from "@/lib/format";

type MyStatus = MyCommission["status"];

/** A dealer's words for where its commission stands, not Accounts' to-do list. */
const MY_STATUS_LABELS: Readonly<Record<MyStatus, string>> = {
  calculated: "Being checked",
  returned: "Being corrected",
  approved: "Approved",
  paid: "Paid",
};

const MY_STATUS_BADGE: Readonly<Record<MyStatus, BadgeVariant>> = {
  calculated: "info",
  returned: "warning",
  approved: "primary",
  paid: "success",
};

/** Paise, so totals of many decimal strings add up exactly. */
function paiseOf(value: string): number {
  return Math.round(Number(value) * 100);
}

function sumOf(rows: readonly MyCommission[]): string {
  return (rows.reduce((total, row) => total + paiseOf(row.total), 0) / 100).toFixed(2);
}

/** When the money comes, in the dealer's terms. */
function whenText(row: MyCommission): string {
  if (row.status === "paid") {
    return row.paidOn === null ? "Paid" : `Paid on ${formatBusinessDay(row.paidOn)}`;
  }
  if (row.payableFrom === null) return "Polysil checks it, then pays it";
  return row.payableFrom <= todayInIndia()
    ? "Payable now"
    : `Payable from ${formatBusinessDay(row.payableFrom)}`;
}

/**
 * SUBS-022 · FS-110 Part D: a dealer's or distributor's own subsidy commissions — what is paid,
 * what is on the way and when. No remarks and nothing of its sub-dealers', as the backend sends.
 */
export function MyCommissions(): React.JSX.Element {
  const query = useQuery(myCommissionsQueryOptions());
  return (
    <QueryView
      query={query}
      pending={<MyCommissionsSkeleton />}
      isEmpty={(rows) => rows.length === 0}
      empty={
        <EmptyState
          icon={RupeeIcon}
          title="No commissions yet"
          description="Once every subsidy payment on a farmer you sold to comes in, Polysil records your commission and it appears here."
          className="rounded-xl border border-dashed border-border"
        />
      }
    >
      {(rows) => <MyCommissionsView rows={rows} />}
    </QueryView>
  );
}

function MyCommissionsView({ rows }: { rows: readonly MyCommission[] }): React.JSX.Element {
  const paid = rows.filter((row) => row.status === "paid");
  const coming = rows.filter((row) => row.status !== "paid");
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <StatCard
          label="On the way"
          icon={Clock01Icon}
          value={formatInr(sumOf(coming), { paise: true })}
          footnote={`${formatCount(coming.length)} ${coming.length === 1 ? "commission" : "commissions"} being checked or waiting to be paid`}
        />
        <StatCard
          label="Paid"
          icon={CheckmarkCircle02Icon}
          value={formatInr(sumOf(paid), { paise: true })}
          footnote={`${formatCount(paid.length)} ${paid.length === 1 ? "commission" : "commissions"} paid to you`}
        />
      </div>
      <ul aria-label="My commissions" className="flex flex-col gap-2">
        {rows.map((row) => (
          <MyCommissionRow key={row.id} row={row} />
        ))}
      </ul>
    </div>
  );
}

function MyCommissionRow({ row }: { row: MyCommission }): React.JSX.Element {
  return (
    <li className="flex flex-col gap-2 rounded-xl border border-border bg-card p-3 sm:flex-row sm:items-start sm:justify-between sm:p-4">
      <div className="flex min-w-0 flex-col gap-1">
        <span className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm font-semibold text-foreground">
            {row.applicationNo}
          </span>
          <Badge variant={MY_STATUS_BADGE[row.status]} dot>
            {MY_STATUS_LABELS[row.status]}
          </Badge>
        </span>
        <span className="truncate text-sm text-foreground">{row.farmerName ?? "A farmer"}</span>
        <span className="text-xs text-muted-foreground">{whenText(row)}</span>
      </div>
      <div className="flex flex-col gap-0.5 sm:items-end">
        <span className="text-base font-semibold text-foreground tabular-nums">
          {formatInr(row.total, { paise: true })}
        </span>
        <span className="text-xs text-muted-foreground tabular-nums">
          {formatInr(row.commissionAmount, { paise: true })} at {formatPct(row.commissionPct)} · TOD{" "}
          {formatInr(row.todAmount, { paise: true })}
        </span>
      </div>
    </li>
  );
}

/** Mirrors the loaded layout: two figures, then the rows. */
export function MyCommissionsSkeleton(): React.JSX.Element {
  return (
    <div aria-busy="true" aria-label="Loading your commissions" className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <StatCardSkeleton />
        <StatCardSkeleton />
      </div>
      <div className="flex flex-col gap-2">
        {[0, 1, 2].map((row) => (
          <Skeleton key={row} className="h-20 w-full rounded-xl" />
        ))}
      </div>
    </div>
  );
}
