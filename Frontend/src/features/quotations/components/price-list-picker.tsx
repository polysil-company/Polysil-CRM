"use client";

import { useQuery } from "@tanstack/react-query";
import type * as React from "react";

import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { salesTypeOf, scopeOf } from "@/features/products/lib/product-labels";
import { priceListChoicesQueryOptions } from "@/features/quotations/api/quotations.queries";
import type {
  PriceListChoice,
  PriceListChoicesParams,
} from "@/features/quotations/api/quotations.schemas";
import { isApiError } from "@/lib/api/errors";
import { formatCount, formatFullDate } from "@/lib/format";

/** "Automatic": no choice, the lines price as before FS-098. */
const AUTOMATIC = "automatic";
const AUTOMATIC_LABEL = "Automatic";

/** A chosen list, as a document keeps it. */
export interface PriceListPick {
  readonly id: string;
  readonly name: string;
}

/** "GJ commercial · another sale type", "GJ 2026-27 · all sale types": the option's name. */
function choiceLabel(choice: PriceListChoice): string {
  if (choice.matchesSaleType) return choice.name;
  return choice.salesType === null
    ? `${choice.name} · all sale types`
    : `${choice.name} · ${salesTypeOf(choice).toLowerCase()}, another sale type`;
}

/** "Gujarat · Dealers · from 1 Apr 2026 · 120 items · indicative": what the chosen list is. */
function choiceDetail(choice: PriceListChoice): string {
  const dates =
    choice.to === null
      ? `from ${formatFullDate(choice.from)}`
      : `${formatFullDate(choice.from)} to ${formatFullDate(choice.to)}`;
  return [
    scopeOf(choice),
    dates,
    `${formatCount(choice.itemCount)} ${choice.itemCount === 1 ? "item" : "items"}`,
    ...(choice.provisional ? ["indicative rates"] : []),
  ].join(" · ");
}

/**
 * QUOT-018 · "Price list" on a quotation or an order being built (FS-098): Automatic first, then
 * the lists `GET /pricing/price-list-choices` offers for the place, partner, date and type, the
 * document's own sale type first. Asked again whenever any of those change. Only staff choose:
 * an empty list hides the select, unless the document already has a choice to show. A choice
 * no longer offered stays listed, named as such; the backend refuses it on save
 * (`price_list_not_applicable`), and the message lands here.
 */
export function PriceListPicker({
  id,
  params,
  saved,
  value,
  onValueChange,
  error,
  fixedReason,
}: {
  id: string;
  /** Null until the document knows where the goods go. */
  params: PriceListChoicesParams | null;
  /** The choice stored on the document now, if any. */
  saved: PriceListPick | null;
  value: PriceListPick | null;
  onValueChange: (next: PriceListPick | null) => void;
  error: string | null;
  /** An order from quotations takes theirs: shown, not chosen. */
  fixedReason?: string;
}): React.JSX.Element | null {
  const choices = useQuery({
    ...priceListChoicesQueryOptions(
      params ?? {
        placeOfSupplyTerritoryId: "",
        partnerId: null,
        asOf: null,
        salesType: null,
        sellerGstinId: null,
      },
    ),
    enabled: params !== null && fixedReason === undefined,
  });
  const describedBy = error === null ? `${id}-hint` : `${id}-error`;

  if (fixedReason !== undefined) {
    if (value === null) return null;
    return (
      <Field>
        <FieldLabel>Price list</FieldLabel>
        <p className="text-sm text-foreground">{value.name}</p>
        <FieldDescription>{fixedReason}</FieldDescription>
      </Field>
    );
  }

  const offered = choices.data ?? [];
  // A partner is offered nothing (or may not ask), and chooses nothing.
  const offersNothing =
    (choices.isSuccess && offered.length === 0) ||
    (isApiError(choices.error) && choices.error.status === 403);
  if (offersNothing && value === null && saved === null) {
    return null;
  }
  if (params !== null && choices.isPending) {
    return (
      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-foreground">Price list</span>
        <Skeleton className="h-control-md w-full" />
      </div>
    );
  }

  const picked = value === null ? null : offered.find((choice) => choice.id === value.id);
  const notOffered = value !== null && choices.isSuccess && picked === undefined;
  const items = [
    { value: AUTOMATIC, label: AUTOMATIC_LABEL },
    // A choice no longer offered stays listed, so the user sees what was picked.
    ...(value !== null && picked === undefined
      ? [{ value: value.id, label: `${value.name} · not offered here` }]
      : []),
    ...offered.map((choice) => ({ value: choice.id, label: choiceLabel(choice) })),
  ];
  const hint =
    params === null
      ? "Lists are offered once the place of supply is chosen."
      : choices.isError
        ? "The price lists couldn't be loaded, so the lines price automatically."
        : notOffered
          ? "This list isn't offered for this place, date or type. Choose another, or Automatic."
          : picked !== undefined && picked !== null
            ? `Every line prices from this list: ${choiceDetail(picked)}.`
            : "The lines price from the lists that apply, as usual.";

  return (
    <Field data-invalid={error === null ? undefined : true}>
      <FieldLabel htmlFor={id}>Price list</FieldLabel>
      <Select
        items={items}
        value={value?.id ?? AUTOMATIC}
        disabled={params === null}
        onValueChange={(next) => {
          if (next === AUTOMATIC || typeof next !== "string") {
            onValueChange(null);
            return;
          }
          const choice = offered.find((item) => item.id === next);
          if (choice !== undefined) onValueChange({ id: choice.id, name: choice.name });
        }}
      >
        <SelectTrigger
          id={id}
          className="w-full"
          aria-invalid={error === null ? undefined : true}
          aria-describedby={describedBy}
        >
          <SelectValue placeholder={AUTOMATIC_LABEL} />
        </SelectTrigger>
        <SelectContent>
          {items.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {error === null ? (
        <FieldDescription id={`${id}-hint`}>{hint}</FieldDescription>
      ) : (
        <FieldError id={`${id}-error`}>{error}</FieldError>
      )}
    </Field>
  );
}
