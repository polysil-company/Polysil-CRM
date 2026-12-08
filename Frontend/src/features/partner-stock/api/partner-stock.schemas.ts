import { z } from "zod";

import { pageMetaSchema } from "@/lib/api/pagination";

/**
 * CHNL-009 … CHNL-011 · A channel partner's own stock and invoices (BE-046, the client's answer to
 * Q51 on 3 Dec): recording only — a count of movements by product, and invoice files with a few
 * details. No valued stock and no GST invoicing; those stay with the ERP.
 *
 * - Stock comes in by itself when Polysil dispatches an order placed through the partner. The
 *   partner types in only what went out (sold or used) and corrections.
 * - The partner's own users record. Its distributor and the staff who see it read only.
 *
 * Quantities are decimal strings in the product's unit; money is rupees as a decimal string.
 */

const id = z.string().min(1);
const quantity = z.string().regex(/^-?\d+(\.\d+)?$/);
const decimal = z.string().regex(/^-?\d+(\.\d+)?$/);
const isoDate = z.iso.date();
const isoDateTime = z.iso.datetime({ offset: true });

const partnerRefSchema = z.object({ id, name: z.string() });
const productRefSchema = z.object({ id, code: z.string().nullable(), name: z.string() });
const personRefSchema = z.object({ id, full_name: z.string() });

export interface ProductRef {
  readonly id: string;
  readonly code: string | null;
  readonly name: string;
}

// ── stock on hand (CHNL-009) ─────────────────────────────────────────────────────

const stockRowWireSchema = z.object({
  partner: partnerRefSchema,
  product: productRefSchema,
  on_hand: quantity,
  uom: z.string(),
  last_movement_at: isoDateTime.nullable(),
});
export type PartnerStockRowWire = z.input<typeof stockRowWireSchema>;

export interface PartnerStockRow {
  readonly partner: { readonly id: string; readonly name: string };
  readonly product: ProductRef;
  readonly onHand: string;
  readonly uom: string;
  readonly lastMovementAt: string | null;
}

export const partnerStockPageSchema = z
  .object({ data: z.array(stockRowWireSchema), meta: pageMetaSchema })
  .transform(({ data, meta }) => ({
    items: data.map((row): PartnerStockRow => ({
      partner: row.partner,
      product: row.product,
      onHand: row.on_hand,
      uom: row.uom,
      lastMovementAt: row.last_movement_at,
    })),
    nextCursor: meta.nextCursor,
  }));
export type PartnerStockPage = z.output<typeof partnerStockPageSchema>;

/** A partner user leaves `partnerId` null for its own; staff always name one. */
export interface PartnerStockParams {
  readonly partnerId: string | null;
  readonly productId: string | null;
}

// ── movements (CHNL-009 ledger, CHNL-010 recording) ──────────────────────────────

export const PARTNER_MOVEMENT_KINDS = ["receipt", "receipt_void", "sale", "adjustment"] as const;
export type PartnerMovementKind = (typeof PARTNER_MOVEMENT_KINDS)[number];

/** What a partner records; our dispatches bring stock in by themselves. */
export const PARTNER_RECORDABLE_KINDS = ["sale", "adjustment"] as const;
export type PartnerRecordableKind = (typeof PARTNER_RECORDABLE_KINDS)[number];

const movementWireSchema = z.object({
  id,
  partner: partnerRefSchema,
  product: productRefSchema,
  /** Signed: a sale and a voided dispatch are negative. */
  qty: quantity,
  /** The product's unit, so a row reads "−250 m" without a second lookup (BE-046). */
  uom: z.string(),
  kind: z.enum(PARTNER_MOVEMENT_KINDS),
  reference: z.string().nullable(),
  note: z.string().nullable(),
  /** Set on `receipt` and `receipt_void`: our dispatch that brought it in. */
  dispatch_no: z.string().nullable(),
  /** The order number, on `receipt` and `receipt_void`. */
  order: z.string().nullable(),
  /** Null for a movement our dispatch wrote. */
  created_by: personRefSchema.nullable(),
  created_at: isoDateTime,
});
export type PartnerMovementWire = z.input<typeof movementWireSchema>;

export interface PartnerMovement {
  readonly id: string;
  readonly product: ProductRef;
  readonly qty: string;
  readonly uom: string;
  readonly kind: PartnerMovementKind;
  readonly reference: string | null;
  readonly note: string | null;
  readonly dispatchNo: string | null;
  readonly orderNo: string | null;
  readonly createdBy: string | null;
  readonly createdAt: string;
}

export const partnerMovementPageSchema = z
  .object({ data: z.array(movementWireSchema), meta: pageMetaSchema })
  .transform(({ data, meta }) => ({
    items: data.map((row): PartnerMovement => ({
      id: row.id,
      product: row.product,
      qty: row.qty,
      uom: row.uom,
      kind: row.kind,
      reference: row.reference,
      note: row.note,
      dispatchNo: row.dispatch_no,
      orderNo: row.order,
      createdBy: row.created_by?.full_name ?? null,
      createdAt: row.created_at,
    })),
    nextCursor: meta.nextCursor,
  }));
export type PartnerMovementPage = z.output<typeof partnerMovementPageSchema>;

export interface PartnerMovementParams {
  readonly partnerId: string | null;
  readonly productId: string | null;
}

/**
 * CHNL-010 · A sale's `qty` is how many went out, more than 0 (stored negative); a correction's
 * is signed and not 0.
 */
export interface RecordPartnerMovementRequest {
  readonly kind: PartnerRecordableKind;
  readonly reference: string | null;
  readonly note: string | null;
  readonly lines: readonly { readonly product_id: string; readonly qty: string }[];
}

export const partnerRecordedSchema = z
  .object({
    data: z.object({
      movements: z.array(z.object({ id, product_id: id, qty: quantity, on_hand_after: quantity })),
    }),
  })
  .transform(({ data }) =>
    data.movements.map((row) => ({
      id: row.id,
      productId: row.product_id,
      qty: row.qty,
      onHandAfter: row.on_hand_after,
    })),
  );
export type PartnerRecorded = z.output<typeof partnerRecordedSchema>;

// ── invoices (CHNL-011) ──────────────────────────────────────────────────────────

export const INVOICE_STATUSES = ["active", "voided"] as const;

const invoiceWireSchema = z.object({
  id,
  partner: partnerRefSchema,
  invoice_no: z.string().min(1),
  invoice_date: isoDate,
  /** Rupees, GST included. */
  amount: decimal,
  buyer_name: z.string(),
  buyer_mobile: z.string().nullable(),
  note: z.string().nullable(),
  status: z.enum(INVOICE_STATUSES),
  void_reason: z.string().nullable(),
  /** The first `invoice` document on it; null until the file is attached. */
  file: z.object({ id, filename: z.string(), content_type: z.string() }).nullable(),
  created_by: personRefSchema.nullable(),
  created_at: isoDateTime,
});
export type PartnerInvoiceWire = z.input<typeof invoiceWireSchema>;

export interface PartnerInvoice {
  readonly id: string;
  readonly partner: { readonly id: string; readonly name: string };
  readonly invoiceNo: string;
  readonly invoiceDate: string;
  readonly amount: string;
  readonly buyerName: string;
  readonly buyerMobile: string | null;
  readonly note: string | null;
  readonly voided: boolean;
  readonly voidReason: string | null;
  readonly file: {
    readonly id: string;
    readonly filename: string;
    readonly contentType: string;
  } | null;
  readonly createdBy: string | null;
  readonly createdAt: string;
}

function toInvoice(wire: z.output<typeof invoiceWireSchema>): PartnerInvoice {
  return {
    id: wire.id,
    partner: wire.partner,
    invoiceNo: wire.invoice_no,
    invoiceDate: wire.invoice_date,
    amount: wire.amount,
    buyerName: wire.buyer_name,
    buyerMobile: wire.buyer_mobile,
    note: wire.note,
    voided: wire.status === "voided",
    voidReason: wire.void_reason,
    file:
      wire.file === null
        ? null
        : { id: wire.file.id, filename: wire.file.filename, contentType: wire.file.content_type },
    createdBy: wire.created_by?.full_name ?? null,
    createdAt: wire.created_at,
  };
}

export const partnerInvoicePageSchema = z
  .object({ data: z.array(invoiceWireSchema), meta: pageMetaSchema })
  .transform(({ data, meta }) => ({
    items: data.map(toInvoice),
    nextCursor: meta.nextCursor,
  }));
export type PartnerInvoicePage = z.output<typeof partnerInvoicePageSchema>;

export const partnerInvoiceSchema = z
  .object({ data: invoiceWireSchema })
  .transform(({ data }) => toInvoice(data));

export interface PartnerInvoiceParams {
  readonly partnerId: string | null;
  /** The number, the buyer's name or mobile. */
  readonly q: string;
  readonly includeVoided: boolean;
}

export interface CreatePartnerInvoiceRequest {
  readonly invoice_no: string;
  readonly invoice_date: string;
  readonly amount: string;
  readonly buyer_name: string;
  readonly buyer_mobile: string | null;
  readonly note: string | null;
}

/** The document type the invoice's file is attached as (`POST /documents`). */
export const INVOICE_DOC_TYPE = "invoice";
