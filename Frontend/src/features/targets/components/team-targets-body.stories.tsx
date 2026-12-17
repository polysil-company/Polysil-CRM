import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import type * as React from "react";
import { fn } from "storybook/test";

import {
  teamAchievementSchema,
  type TeamAchievement,
  type TeamAchievementWire,
} from "@/features/targets/api/targets.schemas";

import { TeamTargetsBody } from "./team-targets-body";

/**
 * TGT-003 · Targets by team (FS-107): your own row, a row per direct report's team with
 * "By person", the others, and everyone together counted once.
 */
const meta = {
  title: "Targets/TeamTargetsBody",
  component: TeamTargetsBody,
  parameters: { layout: "padded" },
  args: { onOpenTeam: fn(), picked: false },
  decorators: [
    (Story): React.JSX.Element => (
      <div className="max-w-4xl">
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof TeamTargetsBody>;

export default meta;

type Story = StoryObj<typeof meta>;

function measures(
  orderValue: [string, string],
  orders: [number, number],
  won: [number, number],
  visits: number,
): TeamAchievementWire["totals"]["metrics"] {
  const pct = (achieved: number, target: number): string =>
    target === 0 ? "0" : ((achieved / target) * 100).toFixed(1);
  return {
    order_value: {
      achieved: orderValue[0],
      target: orderValue[1],
      pct: pct(Number(orderValue[0]), Number(orderValue[1])),
    },
    orders: { achieved: orders[0], target: orders[1], pct: pct(orders[0], orders[1]) },
    leads_won: { achieved: won[0], target: won[1], pct: pct(won[0], won[1]) },
    visits: { achieved: visits, target: null, pct: null },
  };
}

function achievement(data: Partial<TeamAchievementWire>): TeamAchievement {
  return teamAchievementSchema.parse({
    data: {
      month: "2026-12",
      as_of: "2026-12-08T13:29:00+00:00",
      group_by: "team",
      subject: null,
      rows: [
        {
          kind: "team",
          lead: {
            id: "staff-1",
            full_name: "Asha Patel",
            role: { code: "state_manager", name: "State Manager" },
          },
          people: 3,
          metrics: measures(["247761", "1400000"], [2, 17], [4, 11], 66),
        },
        {
          kind: "team",
          lead: {
            id: "staff-2",
            full_name: "Nirav Shah",
            role: { code: "district_manager", name: "District Manager" },
          },
          people: 2,
          metrics: measures(["21672", "600000"], [1, 7], [3, 3], 44),
        },
        {
          kind: "others",
          lead: null,
          people: 1,
          metrics: measures(["0", "400000"], [0, 5], [0, 4], 22),
        },
      ],
      totals: { people: 5, metrics: measures(["247761", "1800000"], [2, 22], [5, 15], 110) },
      ...data,
    },
  });
}

/** Each direct report's team, the others, and everyone together. */
export const ByTeam: Story = { args: { data: achievement({}) } };

/** A team picked: the subject's own row first. */
export const TeamPicked: Story = {
  args: {
    picked: true,
    data: achievement({
      subject: { id: "staff-1", full_name: "Asha Patel" },
      rows: [
        {
          kind: "self",
          lead: null,
          people: 1,
          metrics: measures(["120000", "500000"], [1, 6], [2, 4], 18),
        },
      ],
    }),
  },
};

/** No direct reports carry targets: everyone is under Others, with a hint to pick a team. */
export const OnlyOthers: Story = {
  args: {
    data: achievement({
      rows: [
        {
          kind: "others",
          lead: null,
          people: 5,
          metrics: measures(["247761", "1800000"], [2, 22], [5, 15], 110),
        },
      ],
    }),
  },
};

/** More people than the backend counts at once. */
export const Truncated: Story = { args: { data: achievement({ truncated: true }) } };
