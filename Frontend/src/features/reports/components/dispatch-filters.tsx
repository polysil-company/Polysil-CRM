"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import {
  FilterPill,
  type FilterPillSearch,
  SingleFilterPill,
} from "@/components/patterns/filter-pill";
import { ORDER_TYPES, type OrderType } from "@/features/orders/api/orders.schemas";
import { ORDER_TYPE_LABELS } from "@/features/orders/lib/order-labels";
import {
  partnerDetailQueryOptions,
  partnerListQueryOptions,
} from "@/features/partners/api/partners.queries";
import {
  productCategoriesQueryOptions,
  productListQueryOptions,
} from "@/features/products/api/products.queries";
import type { DispatchFilters } from "@/features/reports/api/reports.schemas";
import { officeSearchQueryOptions } from "@/features/users/api/users.queries";

/** The URL keys the dispatch report's own filters live under. */
export interface DispatchFilterChange {
  product?: string | null;
  category?: string | null;
  dealer?: string | null;
  office?: string | null;
  types?: OrderType[] | null;
}

const ORDER_TYPE_OPTIONS = ORDER_TYPES.map((type) => ({
  value: type,
  label: ORDER_TYPE_LABELS[type],
}));

function isOrderType(value: string): value is OrderType {
  return ORDER_TYPES.some((type) => type === value);
}

/** The filters searched on the server. */
type Searched = "product" | "dealer" | "office";

interface Option {
  readonly value: string;
  readonly label: string;
}

/** Shown in a pill whose value came from a shared link and has no name to hand. */
const UNNAMED = "1 chosen";

/** What a searched pill says when it has no options to show. */
function listMessage(
  state: { isPending: boolean; isError: boolean },
  plural: string,
  q: string,
): string {
  if (state.isPending) return `Loading ${plural}…`;
  if (state.isError) return `The ${plural} couldn't be loaded.`;
  return q === "" ? `No ${plural} yet.` : `No ${plural} match “${q}”.`;
}

/** The name of the option picked, kept so the pill still reads it once a search moves on. */
function nameOf(options: readonly Option[], value: string | null): string | null {
  return options.find((option) => option.value === value)?.label ?? null;
}

/**
 * RPT-008 · FS-110 Part E: the dispatch report narrows to one product, category, dealer or
 * office, and to some order types. Products, dealers and offices are searched on the server, so
 * a long catalogue or partner list is never cut at its first page; the area and window filters
 * are the report's usual ones.
 */
export function DispatchFilterPills({
  filters,
  onChange,
}: {
  filters: DispatchFilters;
  onChange: (next: DispatchFilterChange) => void;
}): React.JSX.Element {
  const [search, setSearch] = useState<Record<Searched, string>>({
    product: "",
    dealer: "",
    office: "",
  });
  // Names of what was picked in this visit; a value from a shared link falls back below.
  const [picked, setPicked] = useState<Record<Searched, string | null>>({
    product: null,
    dealer: null,
    office: null,
  });

  const categories = useQuery(productCategoriesQueryOptions());
  const products = useQuery(
    productListQueryOptions(
      { q: search.product, category: null, quotationCategory: null, active: true },
      1,
    ),
  );
  const dealers = useInfiniteQuery(
    partnerListQueryOptions({ q: search.dealer, type: null, parentId: null, active: true }),
  );
  const offices = useQuery(officeSearchQueryOptions(search.office));
  // A dealer from a shared link can be looked up by id; products and offices read "1 chosen".
  const dealerId = filters.partnerId;
  const dealer = useQuery({
    ...partnerDetailQueryOptions(dealerId ?? ""),
    enabled: dealerId !== null && picked.dealer === null,
  });

  const productOptions: Option[] = (products.data?.items ?? []).map((product) => ({
    value: product.id,
    label: product.description,
  }));
  const dealerOptions: Option[] = (dealers.data?.pages.flatMap((page) => page.items) ?? []).map(
    (partner) => ({ value: partner.id, label: partner.name }),
  );
  const officeOptions: Option[] = (offices.data ?? []).map((office) => ({
    value: office.id,
    label: office.name,
  }));

  const searchFor = (key: Searched, label: string): FilterPillSearch => ({
    label,
    value: search[key],
    onSearch: (value) => {
      setSearch((current) => ({ ...current, [key]: value }));
    },
  });

  const remember = (key: Searched, options: readonly Option[], value: string | null): void => {
    setPicked((current) => ({ ...current, [key]: nameOf(options, value) }));
  };

  return (
    <>
      <SingleFilterPill
        label="Product"
        options={productOptions}
        selected={filters.productId}
        selectedLabel={picked.product ?? UNNAMED}
        search={searchFor("product", "Search products")}
        emptyMessage={listMessage(products, "products", search.product)}
        onChange={(product) => {
          remember("product", productOptions, product);
          onChange({ product });
        }}
      />
      <SingleFilterPill
        label="Category"
        options={(categories.data ?? []).map((category) => ({
          value: category.id,
          label: category.name,
        }))}
        selected={filters.categoryId}
        emptyMessage={
          categories.isPending ? "Loading categories…" : "The categories couldn't be loaded."
        }
        onChange={(category) => {
          onChange({ category });
        }}
      />
      <SingleFilterPill
        label="Dealer"
        options={dealerOptions}
        selected={filters.partnerId}
        selectedLabel={picked.dealer ?? dealer.data?.name ?? UNNAMED}
        search={searchFor("dealer", "Search dealers")}
        emptyMessage={listMessage(dealers, "dealers", search.dealer)}
        onChange={(next) => {
          remember("dealer", dealerOptions, next);
          onChange({ dealer: next });
        }}
      />
      <SingleFilterPill
        label="Office"
        options={officeOptions}
        selected={filters.officeId}
        selectedLabel={picked.office ?? UNNAMED}
        search={searchFor("office", "Search offices")}
        emptyMessage={listMessage(offices, "offices", search.office)}
        onChange={(office) => {
          remember("office", officeOptions, office);
          onChange({ office });
        }}
      />
      <FilterPill
        label="Order type"
        options={ORDER_TYPE_OPTIONS}
        selected={filters.orderTypes}
        onChange={(next) => {
          const types = next.filter(isOrderType);
          onChange({ types: types.length === 0 ? null : types });
        }}
      />
    </>
  );
}
