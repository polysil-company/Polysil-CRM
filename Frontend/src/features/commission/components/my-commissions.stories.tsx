import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { myCommissionsQueryOptions } from "@/features/commission/api/commission.queries";
import type { MyCommission } from "@/features/commission/api/commission.schemas";
import { shiftCalendarDay, todayInIndia } from "@/lib/format";

import { MyCommissions } from "./my-commissions";

/**
 * SUBS-022 · My commissions (FS-110 Part D): a dealer's own subsidy commissions — on the way and
 * paid, with when each is payable. No remarks and nothing of its sub-dealers'.
 */
const meta = {
  title: "Commission/MyCommissions",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

const today = todayInIndia();

function row(
  index: number,
  status: MyCommission["status"],
  days: { payable: number | null; paid?: number },
): MyCommission {
  return {
    id: `c-${String(index)}`,
    applicationNo: `SUB-2026-00${String(40 + index)}`,
    farmerName: ["Ramesh Patel", "Kanta Ben Rathod", "Jignesh Chaudhary", null][index] ?? null,
    status,
    commissionBase: "96400.00",
    commissionPct: "5.00",
    commissionAmount: "4820.00",
    todAmount: "1928.00",
    total: "6748.00",
    payableFrom: days.payable === null ? null : shiftCalendarDay(today, days.payable),
    paidOn: days.paid === undefined ? null : shiftCalendarDay(today, days.paid),
    recordedAt: `${shiftCalendarDay(today, -40)}T06:00:00.000Z`,
  };
}

const ROWS: readonly MyCommission[] = [
  row(0, "calculated", { payable: 12 }),
  row(1, "approved", { payable: -3 }),
  row(2, "returned", { payable: null }),
  row(3, "paid", { payable: -40, paid: -38 }),
];

/** A query client already holding the answer, so the story needs no backend. */
function seededClient(rows: readonly MyCommission[]): QueryClient {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false } },
  });
  queryClient.setQueryData(myCommissionsQueryOptions().queryKey, [...rows]);
  return queryClient;
}

function Demo({ rows }: { rows: readonly MyCommission[] }): React.JSX.Element {
  const [client] = useState(() => seededClient(rows));
  return (
    <QueryClientProvider client={client}>
      <div className="max-w-3xl">
        <MyCommissions />
      </div>
    </QueryClientProvider>
  );
}

/** Each state in the dealer's words: being checked, payable now, being corrected, paid. */
export const EveryState: Story = {
  render: () => <Demo rows={ROWS} />,
};

/** Nothing recorded yet: what happens before the first commission appears. */
export const Empty: Story = {
  render: () => <Demo rows={[]} />,
};
