"use client";

import { useQueryClient } from "@tanstack/react-query";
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
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useUploadDocument } from "@/features/documents/api/documents.mutations";
import {
  DOCUMENT_CONTENT_TYPES,
  DOCUMENT_MAX_BYTES,
} from "@/features/documents/api/documents.schemas";
import { useCreatePartnerInvoice } from "@/features/partner-stock/api/partner-stock.mutations";
import { partnerStockKeys } from "@/features/partner-stock/api/partner-stock.queries";
import { INVOICE_DOC_TYPE } from "@/features/partner-stock/api/partner-stock.schemas";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useCloseAfterSuccess } from "@/hooks/use-close-after-success";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { formatFileSize, normalizeIndianMobile, todayInIndia } from "@/lib/format";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/partner-stock/components/add-partner-invoice-form.tsx",
  dataId: "CHNL-011",
});

const ACCEPT = DOCUMENT_CONTENT_TYPES.join(",");
const AMOUNT = /^\d+(\.\d{1,2})?$/;

type FieldName =
  "invoice_no" | "invoice_date" | "amount" | "buyer_name" | "buyer_mobile" | "note" | "file";

function acceptedFile(file: File): boolean {
  if (DOCUMENT_CONTENT_TYPES.some((type) => type === file.type)) return true;
  return file.type === "" && /\.(heic|heif)$/i.test(file.name);
}

/**
 * CHNL-011 · A partner adds an invoice it raised: its number, date, amount and buyer, with the
 * PDF or a photo. The invoice is saved first, then its file goes up as a document on it; if the
 * file fails, the invoice stays and says "No file yet", so it can be attached from the list.
 */
export function AddPartnerInvoiceForm({ onClose }: { onClose: () => void }): React.JSX.Element {
  const create = useCreatePartnerInvoice();
  const upload = useUploadDocument();
  const queryClient = useQueryClient();
  const createKey = useIdempotencyKey();
  const uploadKey = useIdempotencyKey();
  const closeSoon = useCloseAfterSuccess(onClose);
  const today = todayInIndia();
  const [invoiceNo, setInvoiceNo] = useState("");
  const [invoiceDate, setInvoiceDate] = useState(today);
  const [amount, setAmount] = useState("");
  const [buyerName, setBuyerName] = useState("");
  const [buyerMobile, setBuyerMobile] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [shown, setShown] = useState(false);
  const [server, setServer] = useState<Partial<Record<FieldName, string>>>({});
  const [refusal, setRefusal] = useState<string | null>(null);

  const mobile = buyerMobile.trim() === "" ? null : normalizeIndianMobile(buyerMobile);
  const local: Partial<Record<FieldName, string>> = {
    ...(invoiceNo.trim() === "" ? { invoice_no: "Enter the invoice number." } : {}),
    ...(invoiceDate === ""
      ? { invoice_date: "Pick the invoice date." }
      : invoiceDate > today
        ? { invoice_date: "Not after today." }
        : {}),
    ...(!AMOUNT.test(amount.trim())
      ? { amount: "Rupees, like 48600 or 1250.50." }
      : Number(amount) <= 0
        ? { amount: "More than 0." }
        : {}),
    ...(buyerName.trim() === "" ? { buyer_name: "Enter who bought it." } : {}),
    ...(buyerMobile.trim() !== "" && mobile === null
      ? { buyer_mobile: "A 10-digit Indian mobile number." }
      : {}),
    ...(file === null
      ? { file: "Attach the invoice: a PDF or a photo." }
      : !acceptedFile(file)
        ? { file: "A PDF, JPEG, PNG, WebP or HEIC file." }
        : file.size > DOCUMENT_MAX_BYTES
          ? { file: `At most ${formatFileSize(DOCUMENT_MAX_BYTES)}.` }
          : {}),
  };
  const problem = (name: FieldName): string | undefined =>
    server[name] ?? (shown ? local[name] : undefined);

  const submit = useAsyncAction({
    action: async () => {
      const body = {
        invoice_no: invoiceNo.trim(),
        invoice_date: invoiceDate,
        amount: amount.trim(),
        buyer_name: buyerName.trim(),
        buyer_mobile: mobile,
        note: note.trim() === "" ? null : note.trim(),
      };
      const invoice = await create.mutateAsync({ body, idempotencyKey: createKey.keyFor(body) });
      if (file === null) return { invoice, uploaded: false };
      try {
        await upload.mutateAsync({
          recordType: "partner_invoice",
          recordId: invoice.id,
          docType: INVOICE_DOC_TYPE,
          name: null,
          file,
          idempotencyKey: uploadKey.keyFor({ invoice: invoice.id, file: file.name }),
        });
        // The list read again on create, before the file was on it.
        void queryClient.invalidateQueries({ queryKey: partnerStockKeys.invoices });
        return { invoice, uploaded: true };
      } catch (error) {
        log.warn("handleAddInvoice", "The invoice was saved; its file did not upload", {
          error: toUserFacingError(error).title,
        });
        return { invoice, uploaded: false };
      }
    },
    logger: log,
    fn: "handleAddInvoice",
    dataId: "CHNL-011",
    onSuccess: ({ invoice, uploaded }) => {
      createKey.reset();
      uploadKey.reset();
      if (uploaded) {
        toast.success(`Invoice ${invoice.invoiceNo} added`);
      } else {
        toast.warning(`Invoice ${invoice.invoiceNo} added, without its file`, {
          description: "Open it from the list and attach the file again.",
        });
      }
      closeSoon();
    },
    onError: (error) => {
      // BE-046: the server keeps a refusal against its key, so a retry needs a new one.
      if (isApiError(error) && error.status === 409) createKey.reset();
      if (isApiError(error) && error.code === "invoice_no_taken") {
        setServer({ invoice_no: "You have already recorded this invoice number." });
        return;
      }
      const fields = readFieldErrors(error) ?? {};
      const known: Partial<Record<FieldName, string>> = {};
      for (const name of [
        "invoice_no",
        "invoice_date",
        "amount",
        "buyer_name",
        "buyer_mobile",
        "note",
      ] as const) {
        const reason = fields[name];
        if (reason !== undefined) known[name] = reason;
      }
      if (Object.keys(known).length > 0) {
        setServer(known);
        return;
      }
      setRefusal(toUserFacingError(error).title);
    },
  });

  const clear = (name: FieldName): void => {
    setServer(({ [name]: _gone, ...rest }) => rest);
  };

  const text = (
    name: FieldName,
    id: string,
    label: string,
    value: string,
    onChange: (next: string) => void,
    extra: React.ComponentProps<typeof Input> = {},
  ): React.JSX.Element => {
    const reason = problem(name);
    return (
      <Field data-invalid={reason === undefined ? undefined : true}>
        <FieldLabel htmlFor={id}>{label}</FieldLabel>
        <Input
          id={id}
          autoComplete="off"
          value={value}
          aria-invalid={reason === undefined ? undefined : true}
          aria-describedby={reason === undefined ? undefined : `${id}-error`}
          onChange={(event) => {
            onChange(event.target.value);
            clear(name);
          }}
          {...extra}
        />
        {reason === undefined ? null : <FieldError id={`${id}-error`}>{reason}</FieldError>}
      </Field>
    );
  };

  const fileProblem = problem("file");

  return (
    <form
      noValidate
      aria-label="Add an invoice"
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        setShown(true);
        setRefusal(null);
        if (Object.keys(local).length > 0) return;
        void submit.run();
      }}
    >
      <DialogHeader>
        <DialogTitle>Add an invoice</DialogTitle>
        <DialogDescription>
          An invoice you raised to your buyer, with its PDF or a photo of it.
        </DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          {text("invoice_no", "invoice-no", "Invoice number", invoiceNo, setInvoiceNo, {
            maxLength: 40,
            placeholder: "SAT/2026-27/118",
          })}
          {text("invoice_date", "invoice-date", "Invoice date", invoiceDate, setInvoiceDate, {
            type: "date",
            max: today,
          })}
          {text("amount", "invoice-amount", "Amount (₹)", amount, setAmount, {
            inputMode: "decimal",
            placeholder: "48600",
          })}
          {text("buyer_name", "invoice-buyer", "Buyer", buyerName, setBuyerName, {
            maxLength: 120,
            placeholder: "Ramesh Patel",
          })}
          {text(
            "buyer_mobile",
            "invoice-mobile",
            "Buyer's mobile (optional)",
            buyerMobile,
            setBuyerMobile,
            { type: "tel", inputMode: "tel", placeholder: "98240 12345" },
          )}
          <Field>
            <FieldLabel htmlFor="invoice-note">
              Note
              <span className="font-normal text-subtle-foreground">(optional)</span>
            </FieldLabel>
            <Textarea
              id="invoice-note"
              rows={2}
              maxLength={500}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </Field>
        </div>
        <Field data-invalid={fileProblem === undefined ? undefined : true}>
          <FieldLabel htmlFor="invoice-file">Invoice file</FieldLabel>
          <Input
            id="invoice-file"
            type="file"
            accept={ACCEPT}
            aria-invalid={fileProblem === undefined ? undefined : true}
            aria-describedby={
              fileProblem === undefined ? "invoice-file-hint" : "invoice-file-error"
            }
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              clear("file");
            }}
          />
          {fileProblem === undefined ? (
            <FieldDescription id="invoice-file-hint">
              A PDF or a photo, up to {formatFileSize(DOCUMENT_MAX_BYTES)}.
            </FieldDescription>
          ) : (
            <FieldError id="invoice-file-error">{fileProblem}</FieldError>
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
          state={submit.state}
          loadingLabel="Adding…"
          successLabel="Added"
          errorLabel="Not added"
        >
          Add invoice
        </Button>
      </DialogFooter>
    </form>
  );
}
