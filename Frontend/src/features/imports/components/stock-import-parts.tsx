"use client";

import { CheckmarkCircle02Icon, Book02Icon } from "@hugeicons/core-free-icons";
import Link from "next/link";
import type * as React from "react";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button-variants";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  STOCK_IMPORT_MODES,
  type ImportCheck,
  type ImportCommitResult,
  type StockImportMode,
  type StockImportSummary,
} from "@/features/imports/api/imports.schemas";
import { WarehouseSelect } from "@/features/stock/components/warehouse-select";
import { isNegative, quantityText, signedQuantity } from "@/features/stock/lib/stock-labels";
import { formatCount, formatDate, todayInIndia } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * MSTR-020 · The parts of the Excel import that only a stock import has (FS-093, handover
 * `stock-import.md`): its four options, what the check says saving will do, the rows that change,
 * and where the movements went.
 */

/** What the person has chosen so far. Null: not chosen yet; a warehouse falls back to the default. */
export interface StockChoices {
  readonly warehouseId: string | null;
  /** No default: the person says what the sheet lists. */
  readonly mode: StockImportMode | null;
  readonly reference: string;
  /** "YYYY-MM-DD", or "" for now. Count mode only. */
  readonly asOf: string;
}

export const emptyStockChoices: StockChoices = {
  warehouseId: null,
  mode: null,
  reference: "",
  asOf: "",
};

const MODE_TEXT: Readonly<Record<StockImportMode, { label: string; help: string }>> = {
  add: {
    label: "Add to stock",
    help: "The sheet lists what came in. Each row is a receipt.",
  },
  count: {
    label: "Set to the count",
    help: "The sheet lists what the warehouse holds. Each product that differs is corrected.",
  },
};

/** "1 change" / "412 changes". */
function plural(count: number, one: string, many: string): string {
  return `${formatCount(count)} ${count === 1 ? one : many}`;
}

// ── step 2 · the options ─────────────────────────────────────────────────────

export function StockOptionsFields({
  choices,
  warehouseId,
  problems,
  fileName,
  disabled,
  onChange,
}: {
  choices: StockChoices;
  /** The warehouse the import goes to: the one chosen, else the default. */
  warehouseId: string | null;
  /** By option key, from the backend or the screen's own check. */
  problems: Readonly<Record<string, string>>;
  fileName: string;
  disabled: boolean;
  onChange: (next: StockChoices) => void;
}): React.JSX.Element {
  const today = todayInIndia();
  return (
    <fieldset className="flex flex-col gap-4 rounded-lg border border-border p-3 sm:p-4">
      <legend className="px-1 text-sm font-semibold text-foreground">The stock it changes</legend>

      <Field data-invalid={problems.warehouse_id === undefined ? undefined : true}>
        <FieldLabel htmlFor="stock-import-warehouse">Warehouse</FieldLabel>
        <WarehouseSelect
          id="stock-import-warehouse"
          className="w-full sm:w-72"
          value={warehouseId}
          aria-invalid={problems.warehouse_id === undefined ? undefined : true}
          aria-describedby="stock-import-warehouse-error"
          onValueChange={(next) => {
            onChange({ ...choices, warehouseId: next });
          }}
        />
        <FieldError id="stock-import-warehouse-error">{problems.warehouse_id}</FieldError>
      </Field>

      <Field data-invalid={problems.stock_mode === undefined ? undefined : true}>
        <FieldLabel id="stock-import-mode-label">The sheet lists</FieldLabel>
        <RadioGroup
          aria-labelledby="stock-import-mode-label"
          aria-describedby="stock-import-mode-error"
          value={choices.mode}
          disabled={disabled}
          onValueChange={(value) => {
            const chosen = STOCK_IMPORT_MODES.find((item) => item === value);
            if (chosen !== undefined) onChange({ ...choices, mode: chosen });
          }}
          className="grid gap-2 sm:grid-cols-2"
        >
          {STOCK_IMPORT_MODES.map((item) => (
            <label
              key={item}
              htmlFor={`stock-import-mode-${item}`}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors duration-fast",
                choices.mode === item
                  ? "border-highlight-border bg-highlight-soft"
                  : "border-border hover:bg-muted",
              )}
            >
              <RadioGroupItem
                id={`stock-import-mode-${item}`}
                value={item}
                className="mt-0.5"
                aria-invalid={problems.stock_mode === undefined ? undefined : true}
              />
              <span className="flex flex-col gap-0.5">
                <span className="text-sm font-medium text-foreground">{MODE_TEXT[item].label}</span>
                <span className="text-xs text-muted-foreground">{MODE_TEXT[item].help}</span>
              </span>
            </label>
          ))}
        </RadioGroup>
        <FieldError id="stock-import-mode-error">{problems.stock_mode}</FieldError>
      </Field>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field data-invalid={problems.reference === undefined ? undefined : true}>
          <FieldLabel htmlFor="stock-import-reference">Reference</FieldLabel>
          <Input
            id="stock-import-reference"
            value={choices.reference}
            maxLength={200}
            placeholder={`Import ${fileName}`}
            disabled={disabled}
            aria-invalid={problems.reference === undefined ? undefined : true}
            aria-describedby="stock-import-reference-help stock-import-reference-error"
            onChange={(event) => {
              onChange({ ...choices, reference: event.target.value });
            }}
          />
          <FieldDescription id="stock-import-reference-help">
            Written on every movement, such as a GRN or a statement. Optional.
          </FieldDescription>
          <FieldError id="stock-import-reference-error">{problems.reference}</FieldError>
        </Field>
        {choices.mode === "count" ? (
          <Field data-invalid={problems.as_of === undefined ? undefined : true}>
            <FieldLabel htmlFor="stock-import-as-of">Count date</FieldLabel>
            <Input
              id="stock-import-as-of"
              type="date"
              max={today}
              value={choices.asOf}
              disabled={disabled}
              aria-invalid={problems.as_of === undefined ? undefined : true}
              aria-describedby="stock-import-as-of-help stock-import-as-of-error"
              onChange={(event) => {
                onChange({ ...choices, asOf: event.target.value });
              }}
            />
            <FieldDescription id="stock-import-as-of-help">
              The day the count was taken. Later dispatches and receipts stay. Blank: today.
            </FieldDescription>
            <FieldError id="stock-import-as-of-error">{problems.as_of}</FieldError>
          </Field>
        ) : null}
      </div>
    </fieldset>
  );
}

// ── step 3 · what saving does ────────────────────────────────────────────────

/** "412 changes, 37 unchanged, 51 go down": the counts under the rows' badges. */
export function StockSummaryLine({ stock }: { stock: StockImportSummary }): React.JSX.Element {
  const parts = [
    plural(stock.changes, "change", "changes"),
    ...(stock.mode === "count" ? [`${formatCount(stock.unchanged)} unchanged`] : []),
    `${formatCount(stock.decreases)} ${stock.decreases === 1 ? "goes" : "go"} down`,
  ];
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-foreground">
      <Badge variant="neutral">{stock.warehouse.code}</Badge>
      <span>{parts.join(", ")}</span>
    </p>
  );
}

/** The question the save button answers: "Set 449 products in MAIN to the count of 30 Nov?" */
export function stockConfirmText(stock: StockImportSummary): string {
  const where = stock.warehouse.code;
  if (stock.mode === "add") {
    return `Add ${plural(stock.changes, "receipt", "receipts")} to ${where}?`;
  }
  const products = plural(stock.changes + stock.unchanged, "product", "products");
  return stock.asOf === null
    ? `Set ${products} in ${where} to the count?`
    : `Set ${products} in ${where} to the count of ${formatDate(stock.asOf)}?`;
}

/** The first rows that write a movement, decreases first; a fall shows in red. */
export function StockPreview({
  check,
  stock,
}: {
  check: ImportCheck;
  stock: StockImportSummary;
}): React.JSX.Element {
  const headCell = "px-3 py-2 text-left text-xs font-medium text-muted-foreground";
  const numberHead = cn(headCell, "text-right");
  const cell = "px-3 py-2 align-top text-sm";
  const numberCell = cn(cell, "text-right whitespace-nowrap tabular-nums");
  return (
    <>
      {check.preview.length > 0 ? (
        <section className="flex flex-col gap-2">
          <h3 id="stock-preview-title" className="text-sm font-semibold text-foreground">
            {stock.changes > check.preview.length
              ? `The first ${formatCount(check.preview.length)} changes, falls first`
              : "The changes, falls first"}
          </h3>
          <div
            role="region"
            aria-labelledby="stock-preview-title"
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must be reachable by keyboard (WCAG 2.1.1)
            tabIndex={0}
            className="max-h-72 overflow-auto rounded-lg border border-border focus-ring-inset"
          >
            <table className="w-full min-w-max border-collapse">
              <caption className="sr-only">
                Each product the import changes: the sheet&apos;s figure, the stock now, the change
                and the stock after
              </caption>
              <thead className="sticky top-0 bg-panel">
                <tr>
                  <th scope="col" className={headCell}>
                    Row
                  </th>
                  <th scope="col" className={headCell}>
                    Product
                  </th>
                  <th scope="col" className={numberHead}>
                    In the sheet
                  </th>
                  <th scope="col" className={numberHead}>
                    Now
                  </th>
                  <th scope="col" className={numberHead}>
                    Change
                  </th>
                  <th scope="col" className={numberHead}>
                    After
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {check.preview.map(({ row, values }) => {
                  const uom = values.uom ?? null;
                  const change = values.change ?? "0";
                  const after = values.after ?? "0";
                  return (
                    <tr key={row}>
                      <td className={cn(cell, "text-muted-foreground tabular-nums")}>{row}</td>
                      <td className={cell}>
                        <span className="block text-foreground">{values.product}</span>
                        {values.item_code === undefined || values.item_code === "" ? null : (
                          <span className="font-mono text-xs text-muted-foreground">
                            {values.item_code}
                          </span>
                        )}
                      </td>
                      <td className={numberCell}>{quantityText(values.qty ?? "0", uom)}</td>
                      <td className={cn(numberCell, "text-muted-foreground")}>
                        {quantityText(values.on_hand ?? "0", uom)}
                      </td>
                      <td
                        className={cn(
                          numberCell,
                          isNegative(change) ? "font-semibold text-danger" : "text-success",
                        )}
                      >
                        {signedQuantity(change)}
                        <span className="sr-only">{isNegative(change) ? " (down)" : " (up)"}</span>
                      </td>
                      <td
                        className={cn(
                          numberCell,
                          isNegative(after) ? "font-semibold text-danger" : "text-foreground",
                        )}
                      >
                        {quantityText(after, uom)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : check.ok > 0 ? (
        <p className="text-sm text-muted-foreground">
          Every product in the sheet already matches the stock. Nothing to write.
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          No row is ready yet. Fix the file, or go back and match the columns again.
        </p>
      )}
      {stock.changes > 0 ? (
        <p
          role="note"
          className="rounded-md border border-highlight-border bg-highlight-soft p-3 text-sm font-medium text-foreground"
        >
          {stockConfirmText(stock)}{" "}
          <span className="font-normal text-muted-foreground">
            Reference: {stock.reference}
            {check.errors > 0 ? `. Rows with errors keep their stock.` : "."}
          </span>
        </p>
      ) : null}
    </>
  );
}

// ── done ────────────────────────────────────────────────────────────────────

/** "412 movements written to MAIN.", what was skipped, and the ledger it lands in. */
export function StockDone({
  result,
  stock,
  onLedger,
}: {
  result: ImportCommitResult;
  stock: StockImportSummary;
  /** Closes the dialog as the ledger opens. */
  onLedger: () => void;
}): React.JSX.Element {
  return (
    <div role="status" className="flex flex-col items-center gap-2 py-6 text-center">
      <span className="flex size-10 items-center justify-center rounded-full bg-success-soft text-success">
        <Icon icon={CheckmarkCircle02Icon} />
      </span>
      <p className="text-base font-semibold text-foreground">
        {plural(result.created, "movement", "movements")} written to {stock.warehouse.code}.
      </p>
      {result.skipped > 0 ? (
        <p className="text-sm text-muted-foreground">
          {plural(result.skipped, "row", "rows")} skipped; those products keep their stock.
        </p>
      ) : null}
      <Link
        href={`/stock?tab=ledger&warehouse=${encodeURIComponent(stock.warehouse.id)}`}
        className={cn(buttonVariants({ variant: "outline", size: "sm" }), "mt-2")}
        onClick={onLedger}
      >
        <Icon icon={Book02Icon} />
        See them in the ledger
      </Link>
    </div>
  );
}
