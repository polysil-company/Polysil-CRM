import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { FarmScene } from "./farm-scene";

const meta = {
  title: "Patterns/FarmScene",
  component: FarmScene,
  decorators: [
    (Story) => (
      <div className="relative h-dvh max-h-screen overflow-hidden rounded-2xl bg-primary">
        <Story />
      </div>
    ),
  ],
  args: { className: "absolute inset-0 size-full" },
} satisfies Meta<typeof FarmScene>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The sign-in panel's picture on its teal ground, filling a tall panel as on a desktop. */
export const Panel: Story = {};

/** A phone's band: the full scene at 4:5 across the top of the card. */
export const PhoneBand: Story = {
  args: { className: "absolute inset-x-0 top-0 aspect-4/5 w-full" },
};
