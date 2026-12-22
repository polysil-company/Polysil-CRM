import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { LeadCommissionPct, type CommissionPctLead } from "./lead-commission-pct";

/**
 * LEAD-010 · The dealer's commission % on a lead (FS-110 Part D). Staff who may edit leads set,
 * change or clear it in a dialog; everyone else reads it. Lost and merged leads can't change.
 */
const meta = {
  title: "Leads/LeadCommissionPct",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

const LEAD: CommissionPctLead = {
  id: "lead-1",
  stage: "won",
  commissionPct: "5.00",
  customerName: "Ramesh Patel",
  channelPartner: { id: "prt-201", name: "Shah Agro Traders", partnerType: "dealer" },
};

function Demo({
  lead,
  canChange,
}: {
  lead: CommissionPctLead;
  canChange: boolean;
}): React.JSX.Element {
  const [client] = useState(() => new QueryClient());
  return (
    <QueryClientProvider client={client}>
      <LeadCommissionPct lead={lead} canChange={canChange} />
    </QueryClientProvider>
  );
}

/** Set, for staff who may change it: the % and a Change button that opens the dialog. */
export const SetAndChangeable: Story = {
  render: () => <Demo lead={LEAD} canChange />,
};

/** Not set yet: the co-ordinator types one when recording, unless someone sets it here. */
export const NotSetYet: Story = {
  render: () => <Demo lead={{ ...LEAD, commissionPct: null }} canChange />,
};

/** Read-only, for staff without leads.edit. */
export const ReadOnly: Story = {
  render: () => <Demo lead={LEAD} canChange={false} />,
};

/** A lost lead keeps its % but can't change it. */
export const LostLead: Story = {
  render: () => <Demo lead={{ ...LEAD, stage: "lost" }} canChange />,
};
