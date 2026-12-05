"use client";

import { Cancel01Icon } from "@hugeicons/core-free-icons";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DialogBody,
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useRecordPartnerMovement } from "@/features/partner-stock/api/partner-stock.mutations";
import { partnerStockQueryOptions } from "@/features/partner-stock/api/partner-stock.queries";
import {
  PARTNER_RECORDABLE_KINDS,
  type PartnerRecordableKind,
} from "@/features/partner-stock/api/partner-stock.schemas";
import { PARTNER_RECORDABLE_LABELS } from "@/features/partner-stock/lib/partner-stock-labels";
import { ProductSearchPicker } from "@/features/schemes/components/record-pickers";
import { quantityText } from "@/features/stock/lib/stock-labels";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useCloseAfterSuccess } from "@/hooks/use-close-after-success";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/partner-stock/components/record-partner-movement-form.tsx",
  dataId: "CHNL-010",
});

/** Lines on one record, as the backend allows (BE-046). */
const MAX_LINES = 30;
const QUANTITY = /^-?\d+(\.\d{1,3})?$/;

interface Line {
  readonly productId: string;
  readonly name: string;
  readonly qty: string;
}

function lineProblem(line: Line, kind: PartnerRecordableKind): string | null {
  const qty = line.qty.trim();
  if (qty === "") return "Enter how many.";
  if (!QUANTITY.test(qty)) return "A number, like 25 or 12.5.";
  if (kind === "sale" && Number(qty) <= 0) return "More than 0.";
  if (kind === "adjustment" && Number(qty) === 0) return "Not 0: a minus takes stock off.";
  return null;
}

/** The backend's refusals, in words. */
function refusalText(error: unknown): string {
  if (isApiError(error)) {
    if (error.code === "negative_stock") return "That is more than you hold of a product.";
    if (error.code === "product_inactive")
      return "A product is switched off. Remove it and try again.";
  }
  return toUserFacingError(error).title;
}

/**
 * CHNL-010 · A partner records what it sold or used, or a correction after a count (a minus
 * takes stock off; an opening balance is a correction referenced "Opening"). Stock received
 * from Polysil comes in by itself from our dispatches.
 */
export function RecordPartnerMovementForm({ onClose }: { onClose: () => void }): React.JSX.Element {
  const record = useRecordPartnerMovement();
  const idempotency = useIdempotencyKey();
  const closeSoon = useCloseAfterSuccess(onClose);
  const [kind, setKind] = useState<PartnerRecordableKind>("sale");
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<readonly Line[]>([]);
  const [shown, setShown] = useState(false);
  const [serverLines, setServerLines] = useState<Readonly<Record<number, string>>>({});
  const [refusal, setRefusal] = useState<string | null>(null);

  const linesProblem = lines.length === 0 ? "Add at least one product." : null;
  const lineProblems = lines.map(
    (line, index) => serverLines[index] ?? (shown ? lineProblem(line, kind) : null),
  );
  const invalid = linesProblem !== null || lines.some((line) => lineProblem(line, kind) !== null);

  const submit = useAsyncAction({
    action: () => {
      const body = {
        kind,
        reference: reference.trim() === "" ? null : reference.trim(),
        note: note.trim() === "" ? null : note.trim(),
        lines: lines.map((line) => ({ product_id: line.productId, qty: line.qty.trim() })),
      };
      return record.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
    },
    logger: log,
    fn: "handleRecordPartnerMovement",
    dataId: "CHNL-010",
    onSuccess: (saved) => {
      idempotency.reset();
      toast.success(kind === "sale" ? "Sale recorded" : "Correction recorded", {
        description: `${String(saved.length)} ${saved.length === 1 ? "product" : "products"} updated.`,
      });
      closeSoon();
    },
    onError: (error) => {
      // BE-046 · The backend stores a refusal against its Idempotency-Key and replays it for the
      // same key, so a retry after one (say, once a dispatch has arrived) needs a fresh key. A
      // lost reply (offline, timeout) keeps its key, so the retry is replayed, not done twice.
      if (isApiError(error) && (error.status === 409 || error.status === 422)) {
        idempotency.reset();
      }
      const fields = readFieldErrors(error) ?? {};
      const byLine: Record<number, string> = {};
      for (const [path, reason] of Object.entries(fields)) {
        // A line's quantity, or its product (switched off, or given twice), 0-based.
        const match = /^lines\.(\d+)\.(qty|product_id)$/.exec(path);
        if (match?.[1] !== undefined) byLine[Number(match[1])] = reason;
      }
      if (Object.keys(byLine).length > 0) {
        setServerLines(byLine);
        return;
      }
      setRefusal(refusalText(error));
    },
  });

  const setLine = (index: number, qty: string): void => {
    setLines(lines.map((line, position) => (position === index ? { ...line, qty } : line)));
    setServerLines({});
  };

  return (
    <form
      noValidate
      aria-label="Record a sale or correction"
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        setShown(true);
        setRefusal(null);
        if (invalid) return;
        void submit.run();
      }}
    >
      <DialogHeader>
        <DialogTitle>Record a sale or correction</DialogTitle>
        <DialogDescription>
          What you sold or used, or a correction after a count. Stock from Polysil comes in by
          itself when we dispatch.
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-4">
        <Field>
          <FieldLabel id="partner-record-kind-label">What</FieldLabel>
          <ToggleGroup
            aria-labelledby="partner-record-kind-label"
            value={[kind]}
            onValueChange={(next) => {
              const chosen = PARTNER_RECORDABLE_KINDS.find((value) => value === next[0]);
              if (chosen !== undefined) setKind(chosen);
            }}
            className="w-full"
          >
            {PARTNER_RECORDABLE_KINDS.map((value) => (
              <ToggleGroupItem key={value} value={value} className="flex-1">
                {PARTNER_RECORDABLE_LABELS[value]}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="partner-record-reference">
              Reference
              <span className="font-normal text-subtle-foreground">(optional)</span>
            </FieldLabel>
            <Input
              id="partner-record-reference"
              autoComplete="off"
              maxLength={120}
              placeholder={kind === "sale" ? "Your invoice number" : "Opening, or Count on 3 Dec"}
              value={reference}
              onChange={(event) => {
                setReference(event.target.value);
              }}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="partner-record-note">
              Note
              <span className="font-normal text-subtle-foreground">(optional)</span>
            </FieldLabel>
            <Textarea
              id="partner-record-note"
              rows={2}
              maxLength={500}
              placeholder={kind === "sale" ? "Sold to Ramesh Patel, Gondal" : undefined}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </Field>
        </div>

        <section aria-labelledby="partner-record-lines-title" className="flex flex-col gap-2">
          <h3 id="partner-record-lines-title" className="text-sm font-medium text-foreground">
            Products
          </h3>
          {lines.length === 0 ? null : (
            <ul aria-label="Products to record" className="flex flex-col divide-y divide-border">
              {lines.map((line, index) => {
                const id = `partner-record-qty-${String(index)}`;
                const problem = lineProblems[index] ?? null;
                return (
                  <li
                    key={line.productId}
                    className="flex flex-col gap-1 py-2 sm:flex-row sm:items-start sm:justify-between"
                  >
                    <div className="flex flex-col gap-0.5 pt-2">
                      <label htmlFor={id} className="text-sm text-foreground">
                        {line.name}
                      </label>
                      <OnHand productId={line.productId} />
                    </div>
                    <div className="flex items-start gap-2">
                      <div className="flex flex-col gap-1">
                        <Input
                          id={id}
                          inputMode="decimal"
                          autoComplete="off"
                          className="w-32 text-right tabular-nums"
                          placeholder={kind === "sale" ? "25" : "−5"}
                          value={line.qty}
                          aria-invalid={problem === null ? undefined : true}
                          aria-describedby={problem === null ? undefined : `${id}-error`}
                          onChange={(event) => {
                            setLine(index, event.target.value.replace("−", "-"));
                          }}
                        />
                        {problem === null ? null : (
                          <span id={`${id}-error`} className="text-xs text-danger">
                            {problem}
                          </span>
                        )}
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Remove ${line.name}`}
                        onClick={() => {
                          setLines(lines.filter((_, position) => position !== index));
                          setServerLines({});
                        }}
                      >
                        <Icon icon={Cancel01Icon} />
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
          {lines.length < MAX_LINES ? (
            <Field data-invalid={shown && linesProblem !== null ? true : undefined}>
              <FieldLabel htmlFor="partner-record-add-product" className="sr-only">
                Add a product
              </FieldLabel>
              <ProductSearchPicker
                id="partner-record-add-product"
                aria-describedby={
                  shown && linesProblem !== null ? "partner-record-lines-error" : undefined
                }
                onPick={(picked) => {
                  if (lines.some((line) => line.productId === picked.id)) return;
                  setLines([...lines, { productId: picked.id, name: picked.name, qty: "" }]);
                }}
              />
              {shown && linesProblem !== null ? (
                <FieldError id="partner-record-lines-error">{linesProblem}</FieldError>
              ) : null}
            </Field>
          ) : null}
          <p className="text-xs text-muted-foreground">
            {kind === "sale"
              ? "Stock never goes below zero: you can't sell more than you hold."
              : "A minus takes stock off, for breakage or a recount. For an opening balance, type only the difference from what you hold now: our dispatches are already counted."}
          </p>
        </section>

        {refusal === null ? null : (
          <p role="alert" className="rounded-md bg-danger-soft p-3 text-sm text-danger">
            {refusal}
          </p>
        )}
      </DialogBody>
      <DialogFooter>
        <DialogClose render={<Button type="button" variant="outline" disabled={submit.isBusy} />}>
          Cancel
        </DialogClose>
        <Button
          type="submit"
          state={submit.state}
          loadingLabel="Recording…"
          successLabel="Recorded"
          errorLabel="Not recorded"
        >
          Record
        </Button>
      </DialogFooter>
    </form>
  );
}

/**
 * BE-046 · What the partner holds of a product now, beside its line: stock from our dispatches
 * is already counted, so an opening balance types only the difference, and a sale can't go
 * past it. Says nothing while it can't be read; the backend still checks.
 */
function OnHand({ productId }: { productId: string }): React.JSX.Element | null {
  const stock = useInfiniteQuery(partnerStockQueryOptions({ partnerId: null, productId }));
  if (stock.isPending) return <Skeleton className="h-4 w-24" />;
  if (stock.isError) return null;
  const row = stock.data.pages[0]?.items.find((item) => item.product.id === productId);
  return (
    <span className="text-xs text-muted-foreground tabular-nums">
      {row === undefined
        ? "You hold none now"
        : `You hold ${quantityText(row.onHand, row.uom)} now`}
    </span>
  );
}
