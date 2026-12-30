import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { VisitsKmPerson } from "./visits-km-person";

/**
 * RPT-007 · The person cell of the visits and km report (FS-106): name, role and office, and
 * badges for a deactivated account and days on a fake-location app.
 */
const meta = {
  title: "Reports/VisitsKmPerson",
  component: VisitsKmPerson,
} satisfies Meta<typeof VisitsKmPerson>;

export default meta;

type Story = StoryObj<typeof meta>;

const ROW = {
  user: { id: "staff-1", name: "Aarav Desai", active: true },
  role: "Field Officer",
  office: "Rajkot",
  daysWithMock: 0,
};

export const Default: Story = { args: { row: ROW } };

/** A phone reported a fake location on some days. */
export const FakeLocation: Story = {
  args: { row: { ...ROW, user: { ...ROW.user, name: "Meena Chauhan" }, daysWithMock: 3 } },
};

/** A deactivated account keeps its row for the period. */
export const Deactivated: Story = {
  args: {
    row: {
      ...ROW,
      user: { id: "staff-2", name: "Hetal Shah", active: false },
      role: "District Manager",
    },
  },
};

/** No role or office known: the name alone. */
export const NameOnly: Story = {
  args: { row: { ...ROW, role: null, office: null } },
};
