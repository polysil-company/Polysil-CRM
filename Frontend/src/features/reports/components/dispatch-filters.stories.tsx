import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { partnerListQueryOptions } from "@/features/partners/api/partners.queries";
import type { Partner } from "@/features/partners/api/partners.schemas";
import {
  productCategoriesQueryOptions,
  productListQueryOptions,
} from "@/features/products/api/products.queries";
import type { Product } from "@/features/products/api/products.schemas";
import type { DispatchFilters } from "@/features/reports/api/reports.schemas";
import { officeSearchQueryOptions } from "@/features/users/api/users.queries";

import { DispatchFilterPills, type DispatchFilterChange } from "./dispatch-filters";

/**
 * RPT-008 · The dispatch report's own filters (FS-110 Part E): one product, category, dealer or
 * office, and order types. Products, dealers and offices are searched on the server; here the
 * first lists are seeded, so typing a search shows the "couldn't be loaded" message (no API).
 */
const meta = {
  title: "Reports/DispatchFilterPills",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

function product(id: string, description: string, category: string): Product {
  return {
    id,
    itemCode: null,
    description,
    category,
    quotationCategory: "field",
    uom: "MTR",
    uomDecimals: 2,
    hsnCode: null,
    gstSlab: null,
    mrp: null,
    packMultiple: null,
    subsidyEligible: true,
    active: true,
    provisional: [],
  };
}

function dealer(id: string, name: string): Partner {
  return {
    id,
    code: id.toUpperCase(),
    name,
    type: "dealer",
    parent: null,
    territory: null,
    contactName: null,
    mobile: null,
    email: null,
    address: null,
    gstin: null,
    pan: null,
    gstRegistered: false,
    creditLimit: null,
    paymentTermsDays: null,
    active: true,
    users: 1,
    employees: [],
    youLookAfter: false,
    createdAt: "2026-04-01T06:00:00.000Z",
  };
}

const PRODUCTS = [
  product("p-1", "EMITTING PIPE 16 MM 40 CM SPACING 2 LPH", "drip"),
  product("p-2", "PVC ELBOW 90 MM", "pvc"),
  product("p-3", "SCREEN FILTER 2 INCH", "filters"),
];

const DEALERS = [
  dealer("prt-201", "Shah Agro Traders"),
  dealer("prt-202", "Babra Farm Supplies"),
  dealer("prt-203", "Kisan Irrigation Centre"),
];

/** A query client holding each list's first page, so the story needs no backend. */
function seededClient(): QueryClient {
  const client = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false } },
  });
  client.setQueryData(productCategoriesQueryOptions().queryKey, [
    { id: "c-1", code: "drip", name: "Drip", isActive: true },
    { id: "c-2", code: "pvc", name: "PVC fittings", isActive: true },
  ]);
  client.setQueryData(
    productListQueryOptions({ q: "", category: null, quotationCategory: null, active: true }, 1)
      .queryKey,
    { items: PRODUCTS, page: 1, limit: 50, total: PRODUCTS.length },
  );
  client.setQueryData(
    partnerListQueryOptions({ q: "", type: null, parentId: null, active: true }).queryKey,
    {
      pages: [{ items: DEALERS, nextCursor: null, total: null, totalCapped: false, skipped: 0 }],
      pageParams: [null],
    },
  );
  client.setQueryData(officeSearchQueryOptions("").queryKey, [
    { id: "ou-1", name: "Rajkot Area Office", parentName: null, territoryName: "Rajkot" },
    { id: "ou-2", name: "Pratapgarh District, UP", parentName: null, territoryName: null },
  ]);
  return client;
}

const NONE: DispatchFilters = {
  productId: null,
  categoryId: null,
  partnerId: null,
  officeId: null,
  orderTypes: [],
};

/** Keeps the filters in local state; the report keeps them in the URL. */
function Demo({ initial }: { initial: DispatchFilters }): React.JSX.Element {
  const [client] = useState(seededClient);
  const [filters, setFilters] = useState(initial);
  const apply = (next: DispatchFilterChange): void => {
    setFilters((current) => ({
      productId: next.product === undefined ? current.productId : next.product,
      categoryId: next.category === undefined ? current.categoryId : next.category,
      partnerId: next.dealer === undefined ? current.partnerId : next.dealer,
      officeId: next.office === undefined ? current.officeId : next.office,
      orderTypes: next.types === undefined ? current.orderTypes : (next.types ?? []),
    }));
  };
  return (
    <QueryClientProvider client={client}>
      <div className="flex flex-wrap gap-2">
        <DispatchFilterPills filters={filters} onChange={apply} />
      </div>
    </QueryClientProvider>
  );
}

/** Nothing chosen: every pill dashed. */
export const Unset: Story = {
  render: () => <Demo initial={NONE} />,
};

/** A product, a dealer and two order types chosen: the pills name them. */
export const Chosen: Story = {
  render: () => (
    <Demo
      initial={{
        ...NONE,
        productId: "p-2",
        partnerId: "prt-201",
        orderTypes: ["commercial", "export"],
      }}
    />
  ),
};

/** An office from a shared link that the first page doesn't hold: the pill says "1 chosen". */
export const FromALink: Story = {
  render: () => <Demo initial={{ ...NONE, officeId: "ou-on-page-two" }} />,
};
