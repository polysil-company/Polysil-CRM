"use client";

import type * as React from "react";

import { Notice } from "@/components/patterns/notice";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { UnitCostDate } from "@/features/subsidy/api/subsidy.schemas";
import { formatFullDate } from "@/lib/format";

const TABLE_NAMES = { regular: "regular", seven_year: "7-year" } as const;

/** "New on this date: the 7-year table (PDMC 04-Dec-2026)." */
function tablesLine({ tables }: UnitCostDate): string {
  const names = tables.map(
    ({ variant, source }) =>
      `the ${TABLE_NAMES[variant]} table${source === null || source === "" ? "" : ` (${source})`}`,
  );
  return names.length === 0 ? "" : `New on this date: ${names.join(" and ")}. `;
}

/**
 * SUBS-027 · Which of the government's unit cost tables the subsidy is worked out on, by the day
 * it started (BE-066). A new design starts on the newest; a saved one on its own date, so saving
 * it again never moves it to a newer table unseen.
 */
export function UnitCostDateField({
  dates,
  value,
  saved,
  problem,
  onChange,
  onRetry,
}: {
  /** Newest first; empty when they couldn't be loaded. */
  dates: readonly UnitCostDate[];
  value: string | null;
  /** The date chosen or saved before, which may no longer be offered. */
  saved: string | null;
  problem?: string | undefined;
  onChange: (date: string) => void;
  onRetry: () => void;
}): React.JSX.Element {
  const chosen = dates.find((item) => item.date === value);
  if (chosen === undefined) {
    return (
      <Notice tone="warning">
        <p>
          The unit cost dates couldn&apos;t be loaded.{" "}
          {saved === null
            ? "The subsidy uses the table in force."
            : `The subsidy stays on the table of ${formatFullDate(saved)}.`}
        </p>
        {problem === undefined ? null : <p className="text-danger">{problem}</p>}
        <Button type="button" variant="outline" size="sm" className="self-start" onClick={onRetry}>
          Try again
        </Button>
      </Notice>
    );
  }
  const items = dates.map((item) => ({
    value: item.date,
    label: `${formatFullDate(item.date)}${item.current ? " · in force now" : ""}`,
  }));
  return (
    <Field data-invalid={problem === undefined ? undefined : true}>
      <FieldLabel htmlFor="unit-cost-date">Unit cost date</FieldLabel>
      <Select
        items={items}
        value={chosen.date}
        onValueChange={(next) => {
          if (typeof next === "string") onChange(next);
        }}
      >
        <SelectTrigger
          id="unit-cost-date"
          className="w-full sm:w-72"
          aria-invalid={problem === undefined ? undefined : true}
          aria-describedby={problem === undefined ? "unit-cost-date-help" : "unit-cost-date-error"}
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {items.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {problem === undefined ? (
        <FieldDescription id="unit-cost-date-help">
          {tablesLine(chosen)}Item rates don&apos;t change with it.
        </FieldDescription>
      ) : null}
      <FieldError id="unit-cost-date-error">{problem}</FieldError>
      {saved === null || saved === chosen.date ? null : (
        <Notice tone="warning">
          <p>
            The table of {formatFullDate(saved)} can&apos;t be chosen any more, so this is on the
            newest one. Check the figures.
          </p>
        </Notice>
      )}
    </Field>
  );
}
