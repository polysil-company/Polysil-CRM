"use client";

import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";

import {
  createPartnerInvoice,
  recordPartnerMovement,
  voidPartnerInvoice,
  type WriteInput,
} from "./partner-stock.api";
import { partnerStockKeys } from "./partner-stock.queries";
import type {
  CreatePartnerInvoiceRequest,
  PartnerInvoice,
  PartnerRecorded,
  RecordPartnerMovementRequest,
} from "./partner-stock.schemas";

/** CHNL-010 · Record a sale or a correction; the stock and its movements read again. */
export function useRecordPartnerMovement(): UseMutationResult<
  PartnerRecorded,
  Error,
  WriteInput<RecordPartnerMovementRequest>
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...partnerStockKeys.stock, "record"],
    mutationFn: recordPartnerMovement,
    meta: { dataId: "CHNL-010" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: partnerStockKeys.stock });
    },
  });
}

/** CHNL-011 · Add an invoice. The list reads again once its file is attached, by the caller. */
export function useCreatePartnerInvoice(): UseMutationResult<
  PartnerInvoice,
  Error,
  WriteInput<CreatePartnerInvoiceRequest>
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...partnerStockKeys.invoices, "create"],
    mutationFn: createPartnerInvoice,
    meta: { dataId: "CHNL-011" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: partnerStockKeys.invoices });
    },
  });
}

/** CHNL-011 · Void an invoice, with a reason. */
export function useVoidPartnerInvoice(): UseMutationResult<
  PartnerInvoice,
  Error,
  { readonly invoiceId: string } & WriteInput<{ readonly reason: string }>
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...partnerStockKeys.invoices, "void"],
    mutationFn: ({ invoiceId, ...input }) => voidPartnerInvoice(invoiceId, input),
    meta: { dataId: "CHNL-011" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: partnerStockKeys.invoices });
    },
  });
}
