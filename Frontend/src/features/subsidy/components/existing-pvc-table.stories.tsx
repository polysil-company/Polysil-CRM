import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useState } from "react";
import type * as React from "react";
import { expect, userEvent, within } from "storybook/test";

import type { DraftPipe, DraftProblems } from "@/features/subsidy/lib/calculator-draft";

import { ExistingPvcTable } from "./existing-pvc-table";

const EMPTY: readonly DraftPipe[] = ["63", "75", "90"].map((sizeMm) => ({
  key: sizeMm,
  sizeMm,
  qty: "",
  rate: "",
}));

function Table({
  start,
  problems,
}: {
  start: readonly DraftPipe[];
  problems: DraftProblems;
}): React.JSX.Element {
  const [pipes, setPipes] = useState(start);
  return <ExistingPvcTable pipes={pipes} problems={problems} onChange={setPipes} />;
}

const meta = {
  title: "Features/Subsidy/ExistingPvcTable",
  component: Table,
  args: { start: EMPTY, problems: {} },
} satisfies Meta<typeof Table>;

export default meta;

type Story = StoryObj<typeof meta>;

/** As it opens: the usual sizes, nothing typed. */
export const Default: Story = {};

/** Two sizes typed; the total is what comes off the unit cost. */
export const Filled: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByRole("textbox", { name: "Metres of pipe 1" }), "45");
    await userEvent.type(canvas.getByRole("textbox", { name: /^Rate .* of pipe 1/ }), "85.50");
    await userEvent.type(canvas.getByRole("textbox", { name: "Metres of pipe 3" }), "120");
    await userEvent.type(canvas.getByRole("textbox", { name: /^Rate .* of pipe 3/ }), "160");
    await expect(canvas.getByText("₹23,047.50")).toBeVisible();
  },
};

/** A row with metres and no rate. */
export const WithAMistake: Story = {
  args: {
    start: EMPTY.map((pipe) => (pipe.key === "75" ? { ...pipe, qty: "45" } : pipe)),
    problems: { "existing_pvc[0].rate": "Enter the rate per metre." },
  },
};
