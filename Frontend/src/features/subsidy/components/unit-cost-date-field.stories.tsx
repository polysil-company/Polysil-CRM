import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useState } from "react";
import type * as React from "react";
import { expect, fn, userEvent, within } from "storybook/test";

import type { UnitCostDate } from "@/features/subsidy/api/subsidy.schemas";

import { UnitCostDateField } from "./unit-cost-date-field";

const DATES: readonly UnitCostDate[] = [
  {
    date: "2026-12-29",
    current: true,
    tables: [{ variant: "seven_year", source: "Revised 7-year table (sample)" }],
  },
  {
    date: "2026-06-13",
    current: false,
    tables: [
      { variant: "regular", source: null },
      { variant: "seven_year", source: null },
    ],
  },
];

function Choice({
  dates,
  saved,
  problem,
  onRetry,
}: {
  dates: readonly UnitCostDate[];
  /** The date a saved subsidy has. */
  saved: string | null;
  problem?: string | undefined;
  onRetry: () => void;
}): React.JSX.Element {
  const [chosen, setChosen] = useState(saved);
  const shown = dates.find((item) => item.date === chosen) ?? dates[0];
  return (
    <UnitCostDateField
      dates={dates}
      value={shown?.date ?? null}
      saved={chosen}
      problem={problem}
      onChange={setChosen}
      onRetry={onRetry}
    />
  );
}

/** SUBS-027 · Which of the government's unit cost tables a subsidy uses. */
const meta = {
  title: "Features/Subsidy/UnitCostDateField",
  component: Choice,
  args: { dates: DATES, saved: null, onRetry: fn() },
} satisfies Meta<typeof Choice>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A new design: the newest table. */
export const Default: Story = {};

/** A saved subsidy opens on its own date. */
export const SavedOnAnOlderTable: Story = {
  args: { saved: "2026-06-13" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("combobox", { name: "Unit cost date" })).toHaveTextContent(
      "13 Jun 2026",
    );
  },
};

/** The table it was saved on was taken away since. */
export const NoLongerOffered: Story = { args: { saved: "2026-02-01" } };

export const Refused: Story = {
  args: { problem: "No drip seven_year unit cost table is in force on 2026-06-13." },
};

/** The dates didn't load: the subsidy still works, and says on what. */
export const NotLoaded: Story = {
  args: { dates: [], saved: "2026-06-13" },
  play: async ({ canvasElement, args }) => {
    await userEvent.click(within(canvasElement).getByRole("button", { name: "Try again" }));
    await expect(args.onRetry).toHaveBeenCalled();
  },
};
