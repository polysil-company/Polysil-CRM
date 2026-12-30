import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { priceListChoicesQueryOptions } from "@/features/quotations/api/quotations.queries";
import type {
  PriceListChoice,
  PriceListChoicesParams,
} from "@/features/quotations/api/quotations.schemas";

import { PriceListPicker, type PriceListPick } from "./price-list-picker";

/**
 * QUOT-018 · "Price list" on a quotation or order being built (FS-098): Automatic, or one of the
 * lists the backend offers for where the goods go. An order from a quotation shows its list.
 */
const meta = {
  title: "Quotations/PriceListPicker",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

const PARAMS: PriceListChoicesParams = {
  placeOfSupplyTerritoryId: "state-gj",
  partnerId: null,
  asOf: null,
  salesType: "commercial",
  sellerGstinId: null,
};

const CHOICES: readonly PriceListChoice[] = [
  {
    id: "list-1",
    name: "Gujarat commercial 2026-27",
    salesType: "commercial",
    state: { id: "state-gj", name: "Gujarat" },
    tier: null,
    from: "2026-04-01",
    to: null,
    itemCount: 412,
    provisional: false,
    matchesSaleType: true,
  },
  {
    id: "list-2",
    name: "Dealer list, December",
    salesType: null,
    state: null,
    tier: "dealer",
    from: "2026-12-01",
    to: "2026-12-31",
    itemCount: 96,
    provisional: true,
    matchesSaleType: false,
  },
];

/** A query client already holding the choices, so the story needs no backend. */
function seededClient(): QueryClient {
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(priceListChoicesQueryOptions(PARAMS).queryKey, [...CHOICES]);
  return queryClient;
}

function Demo({
  initial,
  error = null,
  fixedReason,
}: {
  initial: PriceListPick | null;
  error?: string | null;
  fixedReason?: string;
}): React.JSX.Element {
  const [client] = useState(seededClient);
  const [value, setValue] = useState(initial);
  return (
    <QueryClientProvider client={client}>
      <div className="max-w-md">
        <PriceListPicker
          id="story-price-list"
          params={PARAMS}
          saved={initial}
          value={value}
          onValueChange={setValue}
          error={error}
          {...(fixedReason === undefined ? {} : { fixedReason })}
        />
      </div>
    </QueryClientProvider>
  );
}

/** Automatic: the lines price from the lists that apply, as usual. */
export const Automatic: Story = { render: () => <Demo initial={null} /> };

/** A list chosen. */
export const Chosen: Story = {
  render: () => <Demo initial={{ id: "list-1", name: "Gujarat commercial 2026-27" }} />,
};

/** The backend refused the choice on save. */
export const Refused: Story = {
  render: () => (
    <Demo
      initial={{ id: "list-2", name: "Dealer list, December" }}
      error="This price list doesn't apply to this quotation any more. Choose another, or Automatic."
    />
  ),
};

/** An order made from a quotation takes its list: shown, not chosen. */
export const FromQuotation: Story = {
  render: () => (
    <Demo
      initial={{ id: "list-1", name: "Gujarat commercial 2026-27" }}
      fixedReason="From the quotation."
    />
  ),
};
