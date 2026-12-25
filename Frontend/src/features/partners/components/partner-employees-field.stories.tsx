import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import type { Person } from "@/features/messages/api/messages.schemas";
import { staffSearchQueryOptions } from "@/features/partners/api/partners.queries";
import {
  PARTNER_EMPLOYEES_MAX,
  type PartnerEmployee,
} from "@/features/partners/api/partners.schemas";

import { PartnerEmployeesField } from "./partner-employees-field";

/**
 * CHNL-012 · "Looked after by" on the partner form (FS-109): the staff a partner calls first, at
 * most ten. Search the staff directory, or "Add me"; someone who has left stays, marked.
 */
const meta = {
  title: "Partners/PartnerEmployeesField",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

const ME = { id: "staff-0", name: "Aarav Desai" };

const DIRECTORY: readonly Person[] = [
  {
    id: "staff-1",
    name: "Priya Nair",
    roleName: "Field officer",
    orgUnitName: "Rajkot",
    isActive: true,
  },
  {
    id: "staff-2",
    name: "Rohan Mehta",
    roleName: "District manager",
    orgUnitName: "Rajkot",
    isActive: true,
  },
  {
    id: "staff-3",
    name: "Hetal Shah",
    roleName: "Field officer",
    orgUnitName: "Amreli",
    isActive: true,
  },
];

/** A query client already holding the directory, so the story needs no backend. */
function seededClient(): QueryClient {
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(staffSearchQueryOptions("").queryKey, [...DIRECTORY]);
  return queryClient;
}

function Demo({
  initial,
  error,
}: {
  initial: readonly PartnerEmployee[];
  error?: string;
}): React.JSX.Element {
  const [client] = useState(seededClient);
  const [value, setValue] = useState(initial);
  return (
    <QueryClientProvider client={client}>
      <div className="max-w-xl">
        <PartnerEmployeesField
          id="story-employees"
          value={value}
          onChange={setValue}
          me={ME}
          error={error}
        />
      </div>
    </QueryClientProvider>
  );
}

/** Nobody yet: the search, and "Add me". */
export const Empty: Story = { render: () => <Demo initial={[]} /> };

/** Two people, one of whom has left: still listed, marked, until taken off. */
export const WithSomeoneWhoLeft: Story = {
  render: () => (
    <Demo
      initial={[
        { id: "staff-1", name: "Priya Nair", active: true },
        { id: "staff-9", name: "Meera Iyer", active: false },
      ]}
    />
  ),
};

/** Ten already: the search is off until someone is taken off. */
export const Full: Story = {
  render: () => (
    <Demo
      initial={Array.from({ length: PARTNER_EMPLOYEES_MAX }, (_, index) => ({
        id: `staff-${String(index + 10)}`,
        name: `Colleague ${String(index + 1)}`,
        active: true,
      }))}
    />
  ),
};

/** The backend's refusal, on the field. */
export const Refused: Story = {
  render: () => (
    <Demo
      initial={[{ id: "staff-1", name: "Priya Nair", active: true }]}
      error="Not an active staff user: staff-1."
    />
  ),
};
