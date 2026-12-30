import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useState } from "react";
import type * as React from "react";
import { fn } from "storybook/test";

import {
  FilterPill,
  SingleFilterPill,
  type FilterOption,
  type FilterPillProps,
} from "./filter-pill";

const STAGE_OPTIONS: readonly FilterOption<string>[] = [
  { value: "new", label: "New", count: 42 },
  { value: "contacted", label: "Contacted", count: 31 },
  { value: "qualified", label: "Qualified", count: 18 },
  { value: "won", label: "Won", count: 12 },
  { value: "lost", label: "Lost", count: 9 },
];

const SOURCE_OPTIONS: readonly FilterOption<string>[] = [
  { value: "whatsapp", label: "WhatsApp" },
  { value: "website", label: "Website" },
  { value: "qr_code", label: "QR Code" },
  { value: "employee", label: "Employee" },
];

/** Keeps the selection in local state so the story is interactive; the app keeps it in the URL. */
function FilterPillDemo(props: FilterPillProps<string>): React.JSX.Element {
  const [selected, setSelected] = useState<readonly string[]>(props.selected);

  return (
    <FilterPill
      {...props}
      selected={selected}
      onChange={(next) => {
        setSelected(next);
        props.onChange(next);
      }}
    />
  );
}

function SingleFilterPillDemo({
  initial,
  options,
}: {
  initial: string | null;
  options: readonly FilterOption<string>[];
}): React.JSX.Element {
  const [selected, setSelected] = useState<string | null>(initial);

  return (
    <SingleFilterPill
      label="Source"
      options={options}
      selected={selected}
      onChange={setSelected}
      emptyMessage="Loading sources…"
    />
  );
}

const meta = {
  title: "Patterns/FilterPill",
  component: FilterPill,
  args: { label: "Stage", options: STAGE_OPTIONS, selected: [], onChange: fn() },
  argTypes: { icon: { control: false } },
  render: (args) => <FilterPillDemo {...args} />,
} satisfies Meta<typeof FilterPill>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Dashed while nothing is selected. */
export const Unset: Story = {};

/** One value: the pill names it. */
export const OneSelected: Story = {
  args: { selected: ["qualified"] },
};

/** Several values: the pill counts them. */
export const SeveralSelected: Story = {
  args: { selected: ["new", "contacted", "qualified"] },
};

export const WithoutCounts: Story = {
  args: { label: "Source", options: SOURCE_OPTIONS },
};

/** Each option says what it means, for terms a newcomer may not know: the popover widens. */
export const WithDescriptions: Story = {
  args: {
    options: [
      {
        value: "new",
        label: "New",
        description: "Just came in. Nobody has spoken to the farmer yet.",
      },
      {
        value: "merged",
        label: "Merged",
        description: "A duplicate, folded into another lead that carries its history.",
      },
      {
        value: "dormant",
        label: "Dormant",
        description: "Set by the system after a long time with no activity.",
      },
    ],
  },
};

/** For filters the API takes one value of: radios, so choosing one replaces the last. */
export const SingleChoice: Story = {
  render: () => <SingleFilterPillDemo initial="website" options={SOURCE_OPTIONS} />,
};

/** Options that come from the API show a message until they arrive. */
export const SingleChoiceLoading: Story = {
  render: () => <SingleFilterPillDemo initial={null} options={[]} />,
};

const OFFICES: readonly FilterOption<string>[] = [
  "Ahmedabad Head Office",
  "Rajkot Area Office",
  "Pratapgarh District, UP",
  "Jaipur District, RJ",
  "Nashik Area Office",
  "Indore District, MP",
  "Vadodara Area Office",
  "Surat District, GJ",
].map((name) => ({ value: name.toLowerCase().replaceAll(" ", "-"), label: name }));

/** A long list searched on the server: here the story filters locally, the app asks the API. */
function SearchedPillDemo({ initial }: { initial: string | null }): React.JSX.Element {
  const [selected, setSelected] = useState<string | null>(initial);
  const [q, setQ] = useState("");
  const shown = OFFICES.filter((office) => office.label.toLowerCase().includes(q.toLowerCase()));

  return (
    <SingleFilterPill
      label="Office"
      options={shown}
      selected={selected}
      selectedLabel="1 chosen"
      search={{ label: "Search offices", value: q, onSearch: setQ }}
      emptyMessage={`No offices match “${q}”.`}
      onChange={setSelected}
    />
  );
}

/** A search box above the options, which scroll under it; the pill keeps the chosen name. */
export const SingleChoiceSearched: Story = {
  render: () => <SearchedPillDemo initial="rajkot-area-office" />,
};

/** A value from a shared link the options don't hold: the pill reads `selectedLabel`, not an id. */
export const SingleChoiceFromALink: Story = {
  render: () => <SearchedPillDemo initial="an-office-on-page-two" />,
};
