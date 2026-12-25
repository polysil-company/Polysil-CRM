import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import type * as React from "react";

import { OrderRewardPoints, type OrderPointsSource } from "./order-reward-points";

/**
 * RWD-005 · The points an order earns (FS-104): "Expected points" until it is fully dispatched
 * or closed, then "Points earned". Only the holders the reader may see are listed.
 */
const meta = {
  title: "Rewards/OrderRewardPoints",
  component: OrderRewardPoints,
  parameters: { layout: "padded" },
  decorators: [
    (Story): React.JSX.Element => (
      <div className="max-w-md">
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof OrderRewardPoints>;

export default meta;

type Story = StoryObj<typeof meta>;

const DEALER: OrderPointsSource["partner"] = {
  id: "partner-1",
  name: "Babra Farm Supplies",
  partnerType: "dealer",
};

/** Before the order is fully sent: what today's rules would give, to the dealer and staff. */
export const Expected: Story = {
  args: {
    order: {
      partner: DEALER,
      points: {
        kind: "expected",
        asOf: null,
        holders: [
          { holder: "partner", name: "Babra Farm Supplies", points: 19 },
          { holder: "staff", name: "Kajal Solanki", points: 3 },
        ],
      },
    },
  },
};

/** After: credited for what was sent, with the day. */
export const Earned: Story = {
  args: {
    order: {
      partner: { ...DEALER, name: "Khodiyar Irrigation", partnerType: "distributor" },
      points: {
        kind: "earned",
        asOf: "2026-12-04",
        holders: [{ holder: "partner", name: "Khodiyar Irrigation", points: 1240 }],
      },
    },
  },
};

/** No points apply (a draft, another type, no rewards access): nothing renders. */
export const None: Story = {
  args: { order: { partner: DEALER, points: null } },
};
