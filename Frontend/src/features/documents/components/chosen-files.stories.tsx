import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useState } from "react";
import type * as React from "react";
import { expect, userEvent, within } from "storybook/test";

import { ChosenFiles, type ChosenFile } from "./chosen-files";

function sample(name: string, kb: number, problem: string | null = null): ChosenFile {
  return {
    id: name,
    file: new File([new Uint8Array(kb * 1024)], name),
    problem,
    badFile: problem !== null,
  };
}

function List({
  start,
  disabled,
}: {
  start: readonly ChosenFile[];
  disabled: boolean;
}): React.JSX.Element {
  const [files, setFiles] = useState(start);
  return (
    <ChosenFiles
      files={files}
      disabled={disabled}
      onRemove={(id) => {
        setFiles((current) => current.filter((item) => item.id !== id));
      }}
    />
  );
}

/** DOC-002 · The files about to be attached to a record (BE-065). */
const meta = {
  title: "Features/Documents/ChosenFiles",
  component: List,
  args: {
    start: [sample("PO-5120.xlsx", 84), sample("Drawings.rar", 2400), sample("PO-5120.pdf", 310)],
    disabled: false,
  },
} satisfies Meta<typeof List>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("button", { name: "Leave out Drawings.rar" }));
    await expect(canvas.getAllByRole("listitem")).toHaveLength(2);
  },
};

/** One refused, with what to do; the long name wraps. */
export const WithARefusedFile: Story = {
  args: {
    start: [
      sample("Purchase_order_and_revised_rates_for_the_Lalitpur_project_December_2026.xlsx", 84),
      sample(
        "Rates.xlsm",
        90,
        "Only .docx and .xlsx files without macros. Open it, use Save As, choose .docx or .xlsx, and add it again.",
      ),
    ],
  },
};

/** While they are being sent, none can be left out. */
export const Sending: Story = { args: { disabled: true } };
