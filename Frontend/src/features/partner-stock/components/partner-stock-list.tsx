"use client";

import { PackageIcon } from "@hugeicons/core-free-icons";
import { useInfiniteQuery } from "@tanstack/react-query";
import type * as React from "react";

import { DownloadExcelButton } from "@/components/patterns/download-excel-button";
import { EmptyState } from "@/components/patterns/empty-state";
import { ErrorState } from "@/components/patterns/error-state";
import { RelativeDate } from "@/components/patterns/relative-date";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { exportPartnerStock } from "@/features/partner-stock/api/partner-stock.api";
import { partnerStockQueryOptions } from "@/features/partner-stock/api/partner-stock.queries";
import { isNegative, quantityText } from "@/features/stock/lib/stock-labels";
import { createLogger } from "@/lib/logger";
import { cn } from "@/lib/utils";

const log = createLogger({
  file: "features/partner-stock/components/partner-stock-list.tsx",
  dataId: "CHNL-009",
});

/**
 * CHNL-009 · What a partner holds of each product: what our dispatches brought in, less what
 * it sold or used, with its corrections. `partnerId` null reads the signed-in partner's own.
 */
export function PartnerStockList({ partnerId }: { partnerId: string | null }): React.JSX.Element {
  const params = { partnerId, productId: null };
  const query = useInfiniteQuery(partnerStockQueryOptions(params));
  const rows = query.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <DownloadExcelButton
          download={(format) => exportPartnerStock(params, format)}
          fallbackName="partner-stock.xlsx"
          what="stock rows"
          logger={log}
          dataId="CHNL-009"
        />
      </div>

      {query.status === "pending" ? (
        <div aria-busy="true" aria-label="Loading stock" className="flex flex-col gap-2">
          {[0, 1, 2, 3].map((row) => (
            <Skeleton key={row} className="h-12 w-full rounded-lg" />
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
          icon={PackageIcon}
          title="No stock yet"
          description="Stock comes in by itself when Polysil dispatches an order placed through this partner. Record an opening balance as a correction."
          className="rounded-xl border border-dashed border-border"
        />
      ) : (
        <div className="flex flex-col gap-3">
          <ul
            aria-label="Stock by product"
            className="flex flex-col divide-y divide-border rounded-xl border border-border bg-card"
          >
            {rows.map((row) => (
              <li
                key={row.product.id}
                className="flex items-center justify-between gap-3 p-3 sm:p-4"
              >
                <span className="flex min-w-0 flex-col gap-0.5">
                  <span className="text-sm text-foreground">{row.product.name}</span>
                  <span className="text-xs text-muted-foreground">
                    {row.product.code === null ? null : (
                      <span className="font-mono">{row.product.code} · </span>
                    )}
                    {row.lastMovementAt === null ? (
                      "No movement yet"
                    ) : (
                      <>
                        Last moved <RelativeDate value={row.lastMovementAt} />
                      </>
                    )}
                  </span>
                </span>
                <span
                  className={cn(
                    "shrink-0 text-sm font-semibold whitespace-nowrap tabular-nums",
                    isNegative(row.onHand) ? "text-danger" : "text-foreground",
                  )}
                >
                  {quantityText(row.onHand, row.uom)}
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
