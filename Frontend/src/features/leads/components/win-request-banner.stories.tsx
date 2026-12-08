import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type * as React from "react";

import type { Lead } from "@/features/leads/api/leads.schemas";

import { WinRequestBanner } from "./win-request-banner";

/**
 * LEAD-021 · A partner's lead waiting for the partner to confirm a win (FS-105). Staff see who
 * asked and may withdraw; the dealer confirms, or says it is not won and why.
 */
const meta = {
  title: "Leads/WinRequestBanner",
  component: WinRequestBanner,
  parameters: { layout: "padded" },
  decorators: [
    (Story): React.JSX.Element => (
      <QueryClientProvider client={new QueryClient()}>
        <div className="max-w-3xl">
          <Story />
        </div>
      </QueryClientProvider>
    ),
  ],
} satisfies Meta<typeof WinRequestBanner>;

export default meta;

type Story = StoryObj<typeof meta>;

const THREE_HOURS_AGO = new Date(Date.now() - 3 * 60 * 60 * 1000).toISOString();

const REQUEST: NonNullable<Lead["winRequest"]> = {
  requestedAt: THREE_HOURS_AGO,
  requestedBy: { id: "staff-1", name: "Asha Patel" },
  via: "subsidy_application",
};

const LEAD: Pick<Lead, "id" | "customerName" | "channelPartner" | "winRequest"> = {
  id: "lead-1",
  customerName: "Anil Vasava",
  channelPartner: { id: "partner-1", name: "Shah Agro Traders", partnerType: "dealer" },
  winRequest: REQUEST,
};

/** Staff who may edit the lead: who it waits for, and Withdraw. */
export const StaffCanWithdraw: Story = {
  args: { lead: LEAD, staff: true, canEdit: true },
};

/** Staff who may only read the lead: the notice, without Withdraw. */
export const StaffReadOnly: Story = {
  args: {
    lead: { ...LEAD, winRequest: { ...REQUEST, via: "quotation" } },
    staff: true,
    canEdit: false,
  },
};

/** The dealer: Confirm the win, or Not won with a reason. A partner never sees who asked. */
export const Partner: Story = {
  args: {
    lead: {
      ...LEAD,
      winRequest: { requestedAt: THREE_HOURS_AGO, requestedBy: null, via: "stage_change" },
    },
    staff: false,
    canEdit: false,
  },
};

/** Nothing waits: the banner renders nothing. */
export const NothingWaiting: Story = {
  args: { lead: { ...LEAD, winRequest: null }, staff: true, canEdit: true },
};
