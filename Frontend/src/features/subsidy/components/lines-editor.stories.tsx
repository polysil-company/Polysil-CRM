import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import type { DraftLine } from "@/features/subsidy/lib/calculator-draft";

import { LinesEditor } from "./calculator-inputs";

const LINES: readonly DraftLine[] = [
  {
    key: "pipe",
    description: "PVC pipe 63 mm",
    uom: "Mtr.",
    rate: "142.00",
    qty: "120",
    section: "carrier",
  },
  { key: "lateral", description: "Inline lateral", uom: "Mtr.", rate: "14.50", qty: "6500" },
];

/** The rows price a picked item through it; these stories pick none. */
const client = new QueryClient();

function Editor({ sectioned }: { sectioned: boolean }): React.JSX.Element {
  const [lines, setLines] = useState(LINES);
  return (
    <QueryClientProvider client={client}>
      <LinesEditor
        idPrefix="story-lines"
        basePath="crops[0].lines"
        rowName="Field unit item"
        lines={lines}
        problems={{}}
        onChange={setLines}
        sectioned={sectioned}
      />
    </QueryClientProvider>
  );
}

const meta = {
  title: "Features/Subsidy/LinesEditor",
  component: Editor,
  args: { sectioned: false },
} satisfies Meta<typeof Editor>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A state whose sheet has no sections. */
export const Default: Story = {};

/** Rajasthan's field items: each takes a section, and one without is asked for. */
export const WithSections: Story = { args: { sectioned: true } };
