"use client";

import { Book02Icon } from "@hugeicons/core-free-icons";
import { useInfiniteQuery } from "@tanstack/react-query";
import type * as React from "react";

import { DownloadExcelButton } from "@/components/patterns/download-excel-button";
import { EmptyState } from "@/components/patterns/empty-state";
import { ErrorState } from "@/components/patterns/error-state";
import { RelativeDate } from "@/components/patterns/relative-date";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { exportPartnerMovements } from "@/features/partner-stock/api/partner-stock.api";
import { partnerMovementsQueryOptions } from "@/features/partner-stock/api/partner-stock.queries";
import {
  PARTNER_MOVEMENT_BADGE,
  PARTNER_MOVEMENT_LABELS,
} from "@/features/partner-stock/lib/partner-stock-labels";
import { isNegative, signedQuantity } from "@/features/stock/lib/stock-labels";
import { createLogger } from "@/lib/logger";
import { cn } from "@/lib/utils";

const log = createLogger({
  file: "features/partner-stock/components/partner-movements.tsx",
  dataId: "CHNL-009",
});

/**
 * CHNL-009 · Every movement on a partner's books, newest first: stock in from our dispatches
 * (with the dispatch and order), and the sales and corrections it typed in, with who did.
 */
export function PartnerMovements({ partnerId }: { partnerId: string | null }): React.JSX.Element {
  const params = { partnerId, productId: null };
  const query = useInfiniteQuery(partnerMovementsQueryOptions(params));
  const rows = query.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <DownloadExcelButton
          download={(format) => exportPartnerMovements(params, format)}
          fallbackName="partner-stock-movements.xlsx"
          what="movements"
          logger={log}
          dataId="CHNL-009"
        />
      </div>

      {query.status === "pending" ? (
        <div aria-busy="true" aria-label="Loading movements" className="flex flex-col gap-2">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : query.status === "error" ? (
        <ErrorState
          error={query.error}
          onRetry={() => {
            void query.refetch();
          }}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          icon={Book02Icon}
          title="No movements yet"
          description="Stock received from Polysil, sales and corrections show here as they happen."
          className="rounded-xl border border-dashed border-border"
        />
      ) : (
        <div className="flex flex-col gap-3">
          <ul
            aria-label="Stock movements"
            className="flex flex-col divide-y divide-border rounded-xl border border-border bg-card"
          >
            {rows.map((row) => (
              <li
                key={row.id}
                className="flex flex-col gap-1 p-3 sm:flex-row sm:items-center sm:justify-between sm:p-4"
              >
                <span className="flex min-w-0 flex-col gap-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <Badge variant={PARTNER_MOVEMENT_BADGE[row.kind]} size="sm">
                      {PARTNER_MOVEMENT_LABELS[row.kind]}
                    </Badge>
                    <span className="text-sm text-foreground">{row.product.name}</span>
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {row.reference === null ? "" : `${row.reference} · `}
                    {row.dispatchNo === null ? "" : `${row.dispatchNo} · `}
                    {row.orderNo === null ? "" : `order ${row.orderNo} · `}
                    {row.createdBy ?? "Polysil"} <RelativeDate value={row.createdAt} />
                  </span>
                  {row.note === null ? null : (
                    <span className="text-xs text-muted-foreground">{row.note}</span>
                  )}
                </span>
                <span
                  className={cn(
                    "text-sm font-semibold tabular-nums",
                    isNegative(row.qty) ? "text-danger" : "text-foreground",
                  )}
                >
                  {signedQuantity(row.qty)} {row.uom}
                </span>
              </li>
            ))}
          </ul>
          {query.hasNextPage ? (
            <Button
              variant="outline"
              className="self-center"
              disabled={query.isFetchingNextPage}
              onClick={() => {
                void query.fetchNextPage();
              }}
            >
              {query.isFetchingNextPage ? "Loading…" : "Show more"}
            </Button>
          ) : null}
        </div>
      )}
    </div>
  );
}
