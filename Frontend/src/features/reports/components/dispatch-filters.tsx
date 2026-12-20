"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import type * as React from "react";

import { FilterPill, SingleFilterPill } from "@/components/patterns/filter-pill";
import { ORDER_TYPES, type OrderType } from "@/features/orders/api/orders.schemas";
import { ORDER_TYPE_LABELS } from "@/features/orders/lib/order-labels";
import { partnerListQueryOptions } from "@/features/partners/api/partners.queries";
import {
  productCategoriesQueryOptions,
  productListQueryOptions,
} from "@/features/products/api/products.queries";
import type { DispatchFilters } from "@/features/reports/api/reports.schemas";

/** The URL keys the dispatch report's own filters live under. */
export interface DispatchFilterChange {
  product?: string | null;
  category?: string | null;
  dealer?: string | null;
  types?: OrderType[] | null;
}

const ORDER_TYPE_OPTIONS = ORDER_TYPES.map((type) => ({
  value: type,
  label: ORDER_TYPE_LABELS[type],
}));

function isOrderType(value: string): value is OrderType {
  return ORDER_TYPES.some((type) => type === value);
}

/**
 * RPT-008 · FS-110 Part E: the dispatch report narrows to one product, category or dealer, and to
 * some order types. Products and dealers come from their first page of the catalogue and list;
 * the area and window filters are the report's usual ones.
 */
export function DispatchFilterPills({
  filters,
  onChange,
}: {
  filters: DispatchFilters;
  onChange: (next: DispatchFilterChange) => void;
}): React.JSX.Element {
  const categories = useQuery(productCategoriesQueryOptions());
  const products = useQuery(
    productListQueryOptions({ q: "", category: null, quotationCategory: null, active: true }, 1),
  );
  const dealers = useInfiniteQuery(
    partnerListQueryOptions({ q: "", type: null, parentId: null, active: true }),
  );
  const dealerOptions = (dealers.data?.pages.flatMap((page) => page.items) ?? []).map(
    (partner) => ({ value: partner.id, label: partner.name }),
  );

  return (
    <>
      <SingleFilterPill
        label="Product"
        options={(products.data?.items ?? []).map((product) => ({
          value: product.id,
          label: product.description,
        }))}
        selected={filters.productId}
        emptyMessage={products.isPending ? "Loading products…" : "The products couldn't be loaded."}
        onChange={(product) => {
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
        emptyMessage={dealers.isPending ? "Loading dealers…" : "The dealers couldn't be loaded."}
        onChange={(dealer) => {
          onChange({ dealer });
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
