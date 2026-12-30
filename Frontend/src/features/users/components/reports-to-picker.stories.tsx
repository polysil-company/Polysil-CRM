import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { reportsToChoicesQueryOptions } from "@/features/users/api/users.queries";
import type { ReportsToChoice } from "@/features/users/api/users.schemas";

import { ReportsToPicker, type ReportsToValue } from "./reports-to-picker";

/**
 * ADMN-010 · "Reports to" on the person form (FS-099): leave it on "Worked out from office", or
 * pick a manager from the people the backend offers for this role and office.
 */
const meta = {
  title: "Users/ReportsToPicker",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

const PARAMS = { role: "field_officer", officeId: "office-rajkot", userId: null };

const CHOICES: readonly ReportsToChoice[] = [
  {
    id: "staff-1",
    name: "Hetal Shah",
    role: { code: "district_manager", name: "District Manager" },
    level: 3,
    office: { id: "office-rajkot", name: "Rajkot" },
  },
  {
    id: "staff-2",
    name: "Asha Patel",
    role: { code: "state_manager", name: "State Manager" },
    level: 2,
    office: { id: "office-gj", name: "Gujarat" },
  },
];

/** A query client already holding the choices, so the story needs no backend. */
function seededClient(choices: readonly ReportsToChoice[]): QueryClient {
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(reportsToChoicesQueryOptions(PARAMS).queryKey, [...choices]);
  return queryClient;
}

function Demo({
  roleCode,
  officeId,
  initial,
  choices,
}: {
  roleCode: string | null;
  officeId: string | null;
  initial: ReportsToValue | null;
  choices: readonly ReportsToChoice[];
}): React.JSX.Element {
  const [client] = useState(() => seededClient(choices));
  const [value, setValue] = useState(initial);
  return (
    <QueryClientProvider client={client}>
      <Field className="max-w-sm">
        <FieldLabel htmlFor="story-reports-to">Reports to</FieldLabel>
        <ReportsToPicker
          id="story-reports-to"
          role={roleCode}
          officeId={officeId}
          userId={null}
          saved={initial}
          value={value}
          onValueChange={setValue}
          describedBy="story-reports-to-hint"
        />
        <FieldDescription id="story-reports-to-hint">
          Their approvals and complaint checks go to this person, and up their chain.
        </FieldDescription>
      </Field>
    </QueryClientProvider>
  );
}

/** Role and office chosen: "Worked out from office" first, then the people offered. */
export const Automatic: Story = {
  render: () => (
    <Demo roleCode={PARAMS.role} officeId={PARAMS.officeId} initial={null} choices={CHOICES} />
  ),
};

/** A manager already picked. */
export const Picked: Story = {
  render: () => (
    <Demo
      roleCode={PARAMS.role}
      officeId={PARAMS.officeId}
      initial={{ id: "staff-1", name: "Hetal Shah" }}
      choices={CHOICES}
    />
  ),
};

/** No role or office yet: nothing to ask the backend. */
export const WaitingForRoleAndOffice: Story = {
  render: () => <Demo roleCode={null} officeId={null} initial={null} choices={[]} />,
};
