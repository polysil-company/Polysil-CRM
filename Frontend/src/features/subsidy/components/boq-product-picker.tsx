"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { productListQueryOptions } from "@/features/products/api/products.queries";
import type { Product } from "@/features/products/api/products.schemas";
import { SearchCombobox } from "@/features/schemes/components/record-pickers";
import type {
  BoqTemplateProduct,
  TemplateBlock,
} from "@/features/subsidy/api/boq-templates.schemas";
import { productProblem } from "@/features/subsidy/lib/boq-template-draft";
import { useDebouncedValue } from "@/hooks/use-debounced-value";

const SEARCH_DEBOUNCE_MS = 250;
const MAX_RESULTS = 20;

function toTemplateProduct(product: Product): BoqTemplateProduct {
  return {
    id: product.id,
    description: product.description,
    uom: product.uom,
    decimals: product.uomDecimals,
    quotationCategory: product.quotationCategory,
    active: product.active,
    subsidyEligible: product.subsidyEligible,
  };
}

/**
 * SUBS-020 · Find a product for a template's block: active, subsidy-eligible, and a head-unit
 * (or both) item for the head unit, a field-unit (or both) item for the field unit. The same
 * product may be picked twice.
 */
export function BoqProductPicker({
  id,
  block,
  onPick,
  placeholder,
  ...aria
}: {
  id: string;
  block: TemplateBlock;
  onPick: (product: BoqTemplateProduct) => void;
  /** Defaults to "Add a head-unit product" or "Add a field-unit product". */
  placeholder?: string | undefined;
  "aria-describedby"?: string | undefined;
}): React.JSX.Element {
  const [search, setSearch] = useState("");
  const term = useDebouncedValue(search.trim(), SEARCH_DEBOUNCE_MS);
  const query = useQuery(
    productListQueryOptions({ q: term, category: null, quotationCategory: null, active: true }, 1),
  );
  const usable = (query.data?.items ?? [])
    .map(toTemplateProduct)
    .filter((product) => productProblem(product, block) === null)
    .slice(0, MAX_RESULTS);
  const items = usable.map((product) => ({
    id: product.id,
    name: product.description,
    note: `${product.uom}${product.quotationCategory === "both" ? " · head or field" : ""}`,
  }));
  return (
    <SearchCombobox
      id={id}
      placeholder={
        placeholder ?? (block === "head" ? "Add a head-unit product" : "Add a field-unit product")
      }
      noun="subsidy-eligible product"
      search={search}
      onSearch={setSearch}
      term={term}
      results={{
        items,
        pending: query.isPending,
        failed: query.isError,
        fetching: query.isFetching,
      }}
      onPick={(record) => {
        const product = usable.find((item) => item.id === record.id);
        if (product !== undefined) onPick(product);
      }}
      {...aria}
    />
  );
}
