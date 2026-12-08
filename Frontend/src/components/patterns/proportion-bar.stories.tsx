import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import { ProportionBar, SERIES_TONES } from "./proportion-bar";

const meta = {
  title: "Patterns/ProportionBar",
  component: ProportionBar,
  args: { value: 62, max: 100, tone: "primary" },
  argTypes: {
    value: { control: { type: "range", min: 0, max: 100, step: 1 } },
    marker: { control: { type: "range", min: 0, max: 100, step: 1 } },
    tone: {
      control: "select",
      options: ["primary", "success", "warning", "danger", "info", "neutral", ...SERIES_TONES],
    },
  },
  decorators: [
    (Story) => (
      <div className="w-72">
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof ProportionBar>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Playground: Story = {};

/** A target line on the same scale: short of it, and past it. */
export const WithMarker: Story = {
  render: (args) => (
    <ul className="flex flex-col gap-3">
      <li>
        <ProportionBar {...args} value={55} marker={80} />
      </li>
      <li>
        <ProportionBar {...args} value={100} marker={70} />
      </li>
      <li>
        <ProportionBar {...args} value={0} marker={100} />
      </li>
    </ul>
  ),
};

export const Empty: Story = {
  args: { value: 0 },
};

/** RPT-001 · Rows told apart by colour, entering one after another (`chart-stagger`). */
export const SeriesTones: Story = {
  render: (args) => (
    <ul className="flex flex-col gap-3 chart-stagger">
      {SERIES_TONES.map((tone, index) => (
        <li key={tone}>
          <ProportionBar {...args} tone={tone} value={90 - index * 10} />
        </li>
      ))}
    </ul>
  ),
};

/** RPT-001 · A target's standing: met, close, behind, and the month still running. */
export const Standings: Story = {
  render: (args) => (
    <ul className="flex flex-col gap-3 chart-stagger">
      <li>
        <ProportionBar {...args} tone="success" value={100} marker={90} />
      </li>
      <li>
        <ProportionBar {...args} tone="warning" value={72} marker={90} />
      </li>
      <li>
        <ProportionBar {...args} tone="danger" value={40} marker={90} />
      </li>
      <li>
        <ProportionBar {...args} tone="info" value={30} marker={90} />
      </li>
    </ul>
  ),
};

export const Still: Story = {
  args: { animated: false },
};
