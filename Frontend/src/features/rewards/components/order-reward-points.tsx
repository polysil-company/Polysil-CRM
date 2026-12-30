import type * as React from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { Order } from "@/features/orders/api/orders.schemas";
import { pointsText } from "@/features/rewards/lib/reward-labels";
import { formatCalendarDay } from "@/lib/format";

const TITLE_ID = "order-reward-points-title";

/** What the box reads from an order. */
export type OrderPointsSource = Pick<Order, "points" | "partner">;

/** Who a holder is: the order's dealer (or distributor), or the staff member who owns it. */
function holderLabel(holder: "partner" | "staff", order: OrderPointsSource): string {
  if (holder === "staff") return "Salesperson";
  return order.partner?.partnerType === "distributor" ? "Distributor" : "Dealer";
}

/**
 * RWD-005 · The reward points an order earns (FS-104), commercial and industrial only. Before the
 * order is fully dispatched or closed short they are "Expected points" — what today's rules would
 * give — and after, "Points earned". The backend sends only the holders this reader may see, and
 * null where no points apply (a draft, a cancelled order, another type, no rewards access), so the
 * box hides then, and when no holder is left.
 */
export function OrderRewardPoints({
  order,
}: {
  order: OrderPointsSource;
}): React.JSX.Element | null {
  const points = order.points;
  if (points === null || points.holders.length === 0) return null;
  const expected = points.kind === "expected";
  return (
    <section aria-labelledby={TITLE_ID}>
      <Card>
        <CardHeader>
          <div className="flex min-w-0 flex-col gap-1">
            <CardTitle level={3} id={TITLE_ID}>
              {expected ? "Expected points" : "Points earned"}
            </CardTitle>
            <CardDescription>
              {expected
                ? "Final points are set when the order is fully dispatched or closed, on what was sent."
                : points.asOf === null
                  ? "Credited for what was sent."
                  : `Credited for what was sent, as of ${formatCalendarDay(points.asOf)}.`}
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <ul className="flex flex-col divide-y divide-border">
            {points.holders.map((holder) => (
              <li
                key={`${holder.holder}-${holder.name}`}
                className="flex items-baseline justify-between gap-4 py-2 first:pt-0 last:pb-0"
              >
                <span className="flex min-w-0 flex-col">
                  <span className="truncate text-sm font-medium">{holder.name}</span>
                  <span className="text-xs text-muted-foreground">
                    {holderLabel(holder.holder, order)}
                  </span>
                </span>
                <span className="shrink-0 text-sm font-semibold tabular-nums">
                  {pointsText(holder.points)}
                </span>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </section>
  );
}
