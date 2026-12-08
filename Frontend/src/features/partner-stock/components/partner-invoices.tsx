"use client";

import { Add01Icon, Invoice01Icon } from "@hugeicons/core-free-icons";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { DownloadExcelButton } from "@/components/patterns/download-excel-button";
import { EmptyState } from "@/components/patterns/empty-state";
import { ErrorState } from "@/components/patterns/error-state";
import { SearchField } from "@/components/patterns/search-field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { RecordDocuments } from "@/features/documents/components/record-documents";
import { exportPartnerInvoices } from "@/features/partner-stock/api/partner-stock.api";
import { useVoidPartnerInvoice } from "@/features/partner-stock/api/partner-stock.mutations";
import {
  partnerInvoicesQueryOptions,
  partnerStockKeys,
} from "@/features/partner-stock/api/partner-stock.queries";
import type { PartnerInvoice } from "@/features/partner-stock/api/partner-stock.schemas";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useCloseAfterSuccess } from "@/hooks/use-close-after-success";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError } from "@/lib/api/errors";
import { formatCalendarDay, formatIndianPhone, formatInr } from "@/lib/format";
import { createLogger } from "@/lib/logger";

import { AddPartnerInvoiceForm } from "./add-partner-invoice-form";

const log = createLogger({
  file: "features/partner-stock/components/partner-invoices.tsx",
  dataId: "CHNL-011",
});

/**
 * CHNL-011 · A partner's invoices to its buyers, newest first, searchable by number, buyer or
 * mobile, each with its file. `canWrite` (the partner's own users) adds and voids; staff and a
 * distributor read. `partnerId` null reads the signed-in partner's own.
 */
export function PartnerInvoices({
  partnerId,
  canWrite,
}: {
  partnerId: string | null;
  canWrite: boolean;
}): React.JSX.Element {
  const [q, setQ] = useState("");
  const [includeVoided, setIncludeVoided] = useState(false);
  const [adding, setAdding] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const params = { partnerId, q, includeVoided };
  const query = useInfiniteQuery(partnerInvoicesQueryOptions(params));
  const rows = query.data?.pages.flatMap((page) => page.items) ?? [];
  const open = rows.find((row) => row.id === openId) ?? null;
  const queryClient = useQueryClient();
  // A file attached or removed inside the invoice changes its "No file yet" mark in the list.
  const closeInvoice = (): void => {
    setOpenId(null);
    void queryClient.invalidateQueries({ queryKey: partnerStockKeys.invoices });
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 md:flex-row md:flex-wrap md:items-end">
        <SearchField
          label="Search invoices"
          value={q}
          placeholder="Invoice number, buyer or mobile"
          onSearch={setQ}
          className="md:w-80"
        />
        <div className="flex items-center gap-2 md:pb-2">
          <Checkbox
            id="invoices-include-voided"
            checked={includeVoided}
            onCheckedChange={(checked) => {
              setIncludeVoided(checked);
            }}
          />
          <Label htmlFor="invoices-include-voided">Show voided</Label>
        </div>
        <div className="flex flex-wrap gap-2 md:ml-auto">
          <DownloadExcelButton
            download={(format) => exportPartnerInvoices(params, format)}
            fallbackName="partner-invoices.xlsx"
            what="invoices"
            logger={log}
            dataId="CHNL-011"
          />
          {canWrite ? (
            <Button
              onClick={() => {
                setAdding(true);
              }}
            >
              <Icon icon={Add01Icon} />
              Add invoice
            </Button>
          ) : null}
        </div>
      </div>

      {query.status === "pending" ? (
        <div aria-busy="true" aria-label="Loading invoices" className="flex flex-col gap-2">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : query.status === "error" ? (
        <ErrorState
          error={query.error}
          onRetry={() => {
            void query.refetch();
          }}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          icon={Invoice01Icon}
          title={q.trim() === "" ? "No invoices yet" : "No invoice matches"}
          description={
            q.trim() === ""
              ? canWrite
                ? "Add each invoice you raise to a buyer, with its PDF or a photo."
                : "Invoices this partner adds show here."
              : "Try another number, name or mobile."
          }
          className="rounded-xl border border-dashed border-border"
        />
      ) : (
        <div className="flex flex-col gap-3">
          <ul
            aria-label="Invoices"
            className="flex flex-col divide-y divide-border rounded-xl border border-border bg-card"
          >
            {rows.map((row) => (
              <li key={row.id}>
                <button
                  type="button"
                  className="flex w-full flex-col gap-1 p-3 text-left hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:flex-row sm:items-center sm:justify-between sm:p-4"
                  aria-label={`Invoice ${row.invoiceNo}, ${row.buyerName}`}
                  onClick={() => {
                    setOpenId(row.id);
                  }}
                >
                  <span className="flex min-w-0 flex-col gap-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm text-foreground">{row.invoiceNo}</span>
                      {row.voided ? (
                        <Badge variant="neutral" size="sm">
                          Voided
                        </Badge>
                      ) : null}
                      {row.file === null ? (
                        <Badge variant="warning" size="sm">
                          No file yet
                        </Badge>
                      ) : null}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {formatCalendarDay(row.invoiceDate)} · {row.buyerName}
                      {row.buyerMobile === null ? "" : ` · ${formatIndianPhone(row.buyerMobile)}`}
                    </span>
                  </span>
                  <span className="text-sm font-semibold text-foreground tabular-nums">
                    {formatInr(row.amount, { paise: true })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {query.hasNextPage ? (
            <Button
              variant="outline"
              className="self-center"
              disabled={query.isFetchingNextPage}
              onClick={() => {
                void query.fetchNextPage();
              }}
            >
              {query.isFetchingNextPage ? "Loading…" : "Show more"}
            </Button>
          ) : null}
        </div>
      )}

      <Dialog open={adding} onOpenChange={setAdding}>
        <DialogContent size="lg">
          {adding ? (
            <AddPartnerInvoiceForm
              onClose={() => {
                setAdding(false);
              }}
            />
          ) : null}
        </DialogContent>
      </Dialog>
      <Dialog
        open={open !== null}
        onOpenChange={(next) => {
          if (!next) closeInvoice();
        }}
      >
        <DialogContent size="lg">
          {open === null ? null : (
            <InvoiceDetail invoice={open} canWrite={canWrite} onClose={closeInvoice} />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

/** One invoice: its details, its file (attach again while it is active) and, for its own users, void. */
function InvoiceDetail({
  invoice,
  canWrite,
  onClose,
}: {
  invoice: PartnerInvoice;
  canWrite: boolean;
  onClose: () => void;
}): React.JSX.Element {
  const [voiding, setVoiding] = useState(false);
  if (voiding) {
    return <VoidInvoiceForm invoice={invoice} onClose={onClose} />;
  }
  return (
    <>
      <DialogHeader>
        <DialogTitle>Invoice {invoice.invoiceNo}</DialogTitle>
        <DialogDescription>
          {formatCalendarDay(invoice.invoiceDate)} · {formatInr(invoice.amount, { paise: true })}
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-4">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-muted-foreground">Buyer</dt>
            <dd className="text-foreground">{invoice.buyerName}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Mobile</dt>
            <dd className="text-foreground">{formatIndianPhone(invoice.buyerMobile)}</dd>
          </div>
          {invoice.note === null ? null : (
            <div className="sm:col-span-2">
              <dt className="text-xs text-muted-foreground">Note</dt>
              <dd className="text-foreground">{invoice.note}</dd>
            </div>
          )}
          {invoice.voided ? (
            <div className="sm:col-span-2">
              <dt className="text-xs text-muted-foreground">Voided</dt>
              <dd className="text-foreground">{invoice.voidReason ?? "No reason given"}</dd>
            </div>
          ) : null}
        </dl>
        <RecordDocuments
          scope={{ kind: "record", recordType: "partner_invoice", recordId: invoice.id }}
          canAdd={canWrite ? !invoice.voided : false}
          closed={invoice.voided}
          variant="section"
          recordName={invoice.invoiceNo}
          emptyHint="Attach the invoice's PDF or a photo of it."
        />
      </DialogBody>
      <DialogFooter>
        {canWrite && !invoice.voided ? (
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setVoiding(true);
            }}
          >
            Void invoice
          </Button>
        ) : null}
        <DialogClose render={<Button type="button" />}>Done</DialogClose>
      </DialogFooter>
    </>
  );
}

function VoidInvoiceForm({
  invoice,
  onClose,
}: {
  invoice: PartnerInvoice;
  onClose: () => void;
}): React.JSX.Element {
  const voidInvoice = useVoidPartnerInvoice();
  const idempotency = useIdempotencyKey();
  const closeSoon = useCloseAfterSuccess(onClose);
  const [reason, setReason] = useState("");
  const [shown, setShown] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const problem = shown && reason.trim() === "" ? "Say why it is voided." : null;

  const submit = useAsyncAction({
    action: () => {
      const body = { reason: reason.trim() };
      return voidInvoice.mutateAsync({
        invoiceId: invoice.id,
        body,
        idempotencyKey: idempotency.keyFor(body),
      });
    },
    logger: log,
    fn: "handleVoidInvoice",
    dataId: "CHNL-011",
    onSuccess: () => {
      idempotency.reset();
      toast.success(`Invoice ${invoice.invoiceNo} voided`);
      closeSoon();
    },
    onError: (error) => {
      // BE-046: the server keeps a refusal against its key, so a retry needs a new one.
      if (isApiError(error) && error.status === 409) idempotency.reset();
      setRefusal(toUserFacingError(error).title);
    },
  });

  return (
    <form
      noValidate
      aria-label={`Void invoice ${invoice.invoiceNo}`}
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        setShown(true);
        setRefusal(null);
        if (reason.trim() === "") return;
        void submit.run();
      }}
    >
      <DialogHeader>
        <DialogTitle>Void invoice {invoice.invoiceNo}?</DialogTitle>
        <DialogDescription>
          It stays on record, marked voided, and its number can be used again.
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-4">
        <Field data-invalid={problem === null ? undefined : true}>
          <FieldLabel htmlFor="void-invoice-reason">Reason</FieldLabel>
          <Textarea
            id="void-invoice-reason"
            rows={2}
            maxLength={300}
            value={reason}
            aria-invalid={problem === null ? undefined : true}
            aria-describedby={problem === null ? undefined : "void-invoice-reason-error"}
            onChange={(event) => {
              setReason(event.target.value);
            }}
          />
          {problem === null ? null : (
            <FieldError id="void-invoice-reason-error">{problem}</FieldError>
          )}
        </Field>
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
          variant="destructive"
          state={submit.state}
          loadingLabel="Voiding…"
          successLabel="Voided"
          errorLabel="Not voided"
        >
          Void invoice
        </Button>
      </DialogFooter>
    </form>
  );
}
