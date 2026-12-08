import { http, HttpResponse } from "msw";
import { z } from "zod";

import {
  PARTNER_RECORDABLE_KINDS,
  type PartnerInvoiceWire,
  type PartnerMovementWire,
  type PartnerStockRowWire,
} from "@/features/partner-stock/api/partner-stock.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { can } from "@/lib/auth/permissions";
import { isPartnerRole } from "@/lib/auth/roles";
import { readMockRole } from "@/lib/dev/mock-settings";
import { todayInIndia } from "@/lib/format";
import { mockDocumentTypeLabel } from "@/mocks/data/documents";
import { mockSessionPartnerId, partnerRecordInScope } from "@/mocks/data/partner-scope";
import {
  mockPartnerBookId,
  seedPartnerBooks,
  SEEDED_INVOICE_FILE,
  type MockPartnerBooks,
} from "@/mocks/data/partner-stock";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import { MOCK_ID_SPACE, mockUuid } from "@/mocks/data/reference";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb } from "@/mocks/db";

import { applyScenario } from "./scenario";
import { errorResponse, mockWorkbook } from "./shared";

/**
 * CHNL-009 … CHNL-011 · A partner's own stock and invoices, as BE-046 asks for them. Stock comes
 * in from our dispatches on orders through the partner (worked out on read here); the partner's
 * own users record sales, corrections and invoices. Its distributor and staff read only. Served
 * by the backend since BE-046 (#275); this mock follows its handover
 * (`backend/docs/handover/dealer-stock-and-invoices.md`).
 */

type Module = "partner_stock" | "partner_invoices";

function allowed(module: Module, action: "view" | "create"): boolean {
  return can(mockPermissionsFor(readMockRole()), module, action);
}

function forbidden(): Response {
  return errorResponse(403, "forbidden", "Not in your permissions.");
}

function invalid(fields: Record<string, string>): Response {
  return errorResponse(422, "validation_error", "Some fields need correcting.", fields);
}

function fieldsOf(error: z.ZodError): Record<string, string> {
  return Object.fromEntries(
    error.issues.map((issue) => [issue.path.map(String).join("."), issue.message]),
  );
}

/** Quantities in thousandths, so sums of decimals never drift. */
const milli = (value: string): number => Math.round(Number(value) * 1000);
const fromMilli = (value: number): string => {
  const text = (value / 1000).toFixed(3).replace(/\.?0+$/, "");
  return text === "-0" ? "0" : text;
};

/** The books, seeded on first use with the seeded invoice's file as a document. */
function books(): MockPartnerBooks {
  if (mockDb.partnerBooks !== null) return mockDb.partnerBooks;
  const seeded = seedPartnerBooks(mockDb.products);
  mockDb.partnerBooks = seeded;
  const invoice = seeded.invoices.find((item) => item.id === SEEDED_INVOICE_FILE.invoiceId);
  if (invoice !== undefined) {
    mockDb.documents.unshift({
      id: mockUuid(MOCK_ID_SPACE.document, 0x9000 + 1),
      record_type: "partner_invoice",
      record_id: invoice.id,
      record_label: null,
      doc_type: "invoice",
      doc_type_label: mockDocumentTypeLabel("invoice") ?? "Invoice",
      name: null,
      filename: SEEDED_INVOICE_FILE.filename,
      content_type: "application/pdf",
      size_bytes: 184_320,
      preview: true,
      uploaded_by: invoice.created_by,
      uploaded_at: invoice.created_at,
      fingerprint: `${SEEDED_INVOICE_FILE.filename}:184320`,
      removed: false,
    });
  }
  return seeded;
}

/** CHNL-011 · An invoice by id, for the documents mock (its label and whether it is closed). */
export function mockPartnerInvoice(invoiceId: string): PartnerInvoiceWire | undefined {
  return books().invoices.find((item) => item.id === invoiceId);
}

/**
 * The partner a request reads: a partner user's own when none is named, or one in its subtree
 * (a distributor reads its dealers'); staff must name one. Null with the response to send.
 */
function readPartner(url: URL): { partnerId: string } | { refusal: Response } {
  const named = url.searchParams.get("partner_id");
  const own = mockSessionPartnerId();
  if (named === null) {
    if (own !== null) return { partnerId: own };
    return { refusal: invalid({ partner_id: "Name the partner." }) };
  }
  const record = mockDb.partners.find((item) => item.id === named);
  if (record === undefined || !partnerRecordInScope(record, mockDb.partners)) {
    return { refusal: errorResponse(404, "not_found", "No such partner, or not visible to you.") };
  }
  return { partnerId: named };
}

function uomOf(productId: string): string {
  return mockDb.products.find((item) => item.id === productId)?.uom ?? "Nos";
}

function productRef(productId: string): PartnerMovementWire["product"] {
  const product = mockDb.products.find((item) => item.id === productId);
  return {
    id: productId,
    code: product?.item_code ?? null,
    name: product?.description ?? "Product",
  };
}

/**
 * Our dispatches on orders the partner bought for its own stock (commercial or industrial, no
 * lead): a receipt each line, and a void undoing it. A farmer's order, a replacement, a sample
 * and an export never fill the shelf.
 */
function dispatchMovements(partnerId: string): PartnerMovementWire[] {
  const rows: PartnerMovementWire[] = [];
  for (const order of mockDb.orders) {
    if (order.partner?.id !== partnerId || order.lead !== null) continue;
    if (order.order_type !== "commercial" && order.order_type !== "industrial") continue;
    for (const dispatch of order.dispatches) {
      for (const line of dispatch.lines) {
        const orderLine = order.lines.find((item) => item.id === line.order_line_id);
        if (orderLine === undefined) continue;
        const base = {
          partner: { id: partnerId, name: order.partner.name },
          product: productRef(orderLine.product_id),
          uom: uomOf(orderLine.product_id),
          reference: null,
          note: null,
          dispatch_no: dispatch.dispatch_no,
          order: order.order_no,
          created_by: null,
        };
        rows.push({
          ...base,
          id: `${dispatch.id}:${line.order_line_id}`,
          qty: line.qty,
          kind: "receipt",
          created_at: dispatch.dispatched_at,
        });
        if (dispatch.voided_at !== null) {
          rows.push({
            ...base,
            id: `${dispatch.id}:${line.order_line_id}:void`,
            qty: fromMilli(-milli(line.qty)),
            kind: "receipt_void",
            created_at: dispatch.voided_at,
          });
        }
      }
    }
  }
  return rows;
}

function movementsOf(partnerId: string): PartnerMovementWire[] {
  return [
    ...books().movements.filter((row) => row.partner.id === partnerId),
    ...dispatchMovements(partnerId),
  ].sort(
    (left, right) =>
      right.created_at.localeCompare(left.created_at) || right.id.localeCompare(left.id),
  );
}

function onHand(partnerId: string, productId: string): number {
  return movementsOf(partnerId)
    .filter((row) => row.product.id === productId)
    .reduce((sum, row) => sum + milli(row.qty), 0);
}

function stockRows(partnerId: string): PartnerStockRowWire[] {
  const byProduct = new Map<string, PartnerStockRowWire>();
  for (const row of movementsOf(partnerId)) {
    const held = byProduct.get(row.product.id);
    if (held === undefined) {
      byProduct.set(row.product.id, {
        partner: row.partner,
        product: row.product,
        on_hand: row.qty,
        uom: row.uom,
        // Newest first, so the first row seen is the last movement.
        last_movement_at: row.created_at,
      });
    } else {
      held.on_hand = fromMilli(milli(held.on_hand) + milli(row.qty));
    }
  }
  return [...byProduct.values()].sort((left, right) =>
    left.product.name.localeCompare(right.product.name),
  );
}

function paged<T>(
  rows: readonly T[],
  url: URL,
): { data: T[]; meta: { limit: number; next_cursor: string | null } } {
  const limit = Math.min(100, Number(url.searchParams.get("limit") ?? "50") || 50);
  const start = Number(url.searchParams.get("cursor") ?? "0") || 0;
  const end = start + limit;
  return {
    data: rows.slice(start, end),
    meta: { limit, next_cursor: end < rows.length ? String(end) : null },
  };
}

/** The invoice with its file: the first `invoice` document on it, as the backend joins it. */
function withFile(invoice: PartnerInvoiceWire): PartnerInvoiceWire {
  const document = mockDb.documents.find(
    (item) =>
      !item.removed &&
      item.record_type === "partner_invoice" &&
      item.record_id === invoice.id &&
      item.doc_type === "invoice",
  );
  return {
    ...invoice,
    file:
      document === undefined
        ? null
        : { id: document.id, filename: document.filename, content_type: document.content_type },
  };
}

function invoicesOf(partnerId: string, url: URL): PartnerInvoiceWire[] {
  const words = (url.searchParams.get("q") ?? "").trim().toLowerCase();
  const voided = url.searchParams.get("include_voided") === "true";
  return books()
    .invoices.filter((item) => item.partner.id === partnerId)
    .filter((item) => voided || item.status === "active")
    .filter(
      (item) =>
        words === "" ||
        `${item.invoice_no} ${item.buyer_name} ${item.buyer_mobile ?? ""}`
          .toLowerCase()
          .includes(words),
    )
    .sort(
      (left, right) =>
        right.invoice_date.localeCompare(left.invoice_date) ||
        right.created_at.localeCompare(left.created_at),
    )
    .map(withFile);
}

function me(): { id: string; full_name: string } {
  const data = mockMeFor(readMockRole()).data;
  return { id: data.id, full_name: data.full_name };
}

/** Only the partner's own users write its books (BE-046): staff and a distributor read. */
function ownPartner(): string | null {
  return isPartnerRole(readMockRole()) ? mockSessionPartnerId() : null;
}

const qty = z
  .union([z.number(), z.string()])
  .transform(String)
  .pipe(z.string().regex(/^-?\d+(\.\d{1,3})?$/, "A quantity, like 250 or 12.5."));

const movementSchema = z.object({
  kind: z.enum(PARTNER_RECORDABLE_KINDS),
  reference: z.string().trim().max(120).nullish(),
  note: z.string().trim().max(500).nullish(),
  lines: z
    .array(z.object({ product_id: z.string().min(1), qty }))
    .min(1, "Add at least one product.")
    .max(30, "At most 30 products."),
});

const invoiceSchema = z.object({
  invoice_no: z.string().trim().min(1, "Enter the invoice number.").max(40),
  invoice_date: z.iso.date("A date, like 2026-12-01."),
  amount: z
    .union([z.number(), z.string()])
    .transform(String)
    .pipe(z.string().regex(/^\d+(\.\d{1,2})?$/, "Rupees, with up to two decimals.")),
  buyer_name: z.string().trim().min(1, "Enter who bought it.").max(120),
  buyer_mobile: z.string().trim().max(15).nullish(),
  note: z.string().trim().max(500).nullish(),
});

const voidSchema = z.object({ reason: z.string().trim().min(1, "Say why.").max(300) });

export const partnerStockHandlers = [
  http.get(buildApiUrl("/partner-stock/export"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("partner_stock", "view")) return forbidden();
    const read = readPartner(new URL(request.url));
    if ("refusal" in read) return read.refusal;
    return mockWorkbook(
      "partner-stock",
      ["Product", "Item code", "On hand", "Unit", "Last movement"],
      stockRows(read.partnerId).map((row) => [
        row.product.name,
        row.product.code ?? "",
        row.on_hand,
        row.uom,
        row.last_movement_at ?? "",
      ]),
      request,
    );
  }),

  http.get(buildApiUrl("/partner-stock/movements/export"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("partner_stock", "view")) return forbidden();
    const read = readPartner(new URL(request.url));
    if ("refusal" in read) return read.refusal;
    return mockWorkbook(
      "partner-stock-movements",
      ["When", "Kind", "Product", "Quantity", "Reference", "Dispatch", "Order", "By"],
      movementsOf(read.partnerId).map((row) => [
        row.created_at,
        row.kind,
        row.product.name,
        row.qty,
        row.reference ?? "",
        row.dispatch_no ?? "",
        row.order ?? "",
        row.created_by?.full_name ?? "",
      ]),
      request,
    );
  }),

  http.get(buildApiUrl("/partner-stock/movements"), async ({ request }) => {
    const { failure, scenario } = await applyScenario();
    if (failure) return failure;
    if (!allowed("partner_stock", "view")) return forbidden();
    const url = new URL(request.url);
    const read = readPartner(url);
    if ("refusal" in read) return read.refusal;
    const productId = url.searchParams.get("product_id");
    const rows =
      scenario === "empty"
        ? []
        : movementsOf(read.partnerId).filter(
            (row) => productId === null || row.product.id === productId,
          );
    return HttpResponse.json(paged(rows, url));
  }),

  http.post(buildApiUrl("/partner-stock/movements"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const partnerId = ownPartner();
    if (!allowed("partner_stock", "create") || partnerId === null) return forbidden();
    if (request.headers.get("idempotency-key") === null) {
      return errorResponse(400, "idempotency_key_required", "Send an Idempotency-Key.");
    }
    const parsed = movementSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;
    const fields: Record<string, string> = {};
    const seen = new Set<string>();
    body.lines.forEach((line, index) => {
      const at = `lines.${String(index)}.qty`;
      if (seen.has(line.product_id)) fields[`lines.${String(index)}.product_id`] = "Listed twice.";
      seen.add(line.product_id);
      if (body.kind === "sale" && milli(line.qty) <= 0) fields[at] = "More than 0.";
      if (body.kind === "adjustment" && milli(line.qty) === 0) fields[at] = "Not 0.";
      const product = mockDb.products.find((item) => item.id === line.product_id);
      if (product !== undefined && product.uom_decimals === 0 && !Number.isInteger(+line.qty)) {
        fields[at] = "This product is counted in whole units.";
      }
    });
    if (Object.keys(fields).length > 0) {
      const precision = Object.values(fields).some((reason) => reason.includes("whole units"));
      return errorResponse(
        422,
        precision ? "qty_precision" : "validation_error",
        "Some quantities need correcting.",
        fields,
      );
    }
    for (const [index, line] of body.lines.entries()) {
      const product = mockDb.products.find((item) => item.id === line.product_id);
      const change = body.kind === "sale" ? -milli(line.qty) : milli(line.qty);
      if (product === undefined) {
        return invalid({ [`lines.${String(index)}.product_id`]: "No such product." });
      }
      // Stock of a switched-off product can still be sold or corrected down, never added.
      if (!product.is_active && change > 0) {
        return errorResponse(409, "product_inactive", "A product is switched off.", {
          [`lines.${String(index)}.product_id`]: "Switched off: stock can't go in.",
        });
      }
      if (onHand(partnerId, product.id) + change < 0) {
        return errorResponse(409, "negative_stock", "That would take stock below zero.", {
          [`lines.${String(index)}.qty`]: `Only ${fromMilli(onHand(partnerId, product.id))} on hand.`,
        });
      }
    }
    const partnerName = mockMeFor(readMockRole()).data.partner?.name ?? "Channel partner";
    const now = new Date().toISOString();
    const created = body.lines.map((line, index): PartnerMovementWire => {
      const signed = body.kind === "sale" ? fromMilli(-milli(line.qty)) : line.qty;
      return {
        id: mockPartnerBookId(5, books().movements.length + index + 1),
        partner: { id: partnerId, name: partnerName },
        product: productRef(line.product_id),
        qty: signed,
        uom: uomOf(line.product_id),
        kind: body.kind,
        reference: body.reference?.trim() ? body.reference.trim() : null,
        note: body.note?.trim() ? body.note.trim() : null,
        dispatch_no: null,
        order: null,
        created_by: me(),
        created_at: now,
      };
    });
    books().movements.unshift(...created);
    return HttpResponse.json(
      {
        data: {
          movements: created.map((row) => ({
            id: row.id,
            product_id: row.product.id,
            qty: row.qty,
            on_hand_after: fromMilli(onHand(partnerId, row.product.id)),
          })),
        },
      },
      { status: 201 },
    );
  }),

  http.get(buildApiUrl("/partner-stock"), async ({ request }) => {
    const { failure, scenario } = await applyScenario();
    if (failure) return failure;
    if (!allowed("partner_stock", "view")) return forbidden();
    const url = new URL(request.url);
    const read = readPartner(url);
    if ("refusal" in read) return read.refusal;
    const productId = url.searchParams.get("product_id");
    const rows =
      scenario === "empty"
        ? []
        : stockRows(read.partnerId).filter(
            (row) => productId === null || row.product.id === productId,
          );
    return HttpResponse.json(paged(rows, url));
  }),

  http.get(buildApiUrl("/partner-invoices/export"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("partner_invoices", "view")) return forbidden();
    const url = new URL(request.url);
    const read = readPartner(url);
    if ("refusal" in read) return read.refusal;
    return mockWorkbook(
      "partner-invoices",
      ["Invoice no.", "Date", "Amount", "Buyer", "Mobile", "Status", "File"],
      invoicesOf(read.partnerId, url).map((row) => [
        row.invoice_no,
        row.invoice_date,
        row.amount,
        row.buyer_name,
        row.buyer_mobile ?? "",
        row.status,
        row.file?.filename ?? "",
      ]),
      request,
    );
  }),

  http.get(buildApiUrl("/partner-invoices"), async ({ request }) => {
    const { failure, scenario } = await applyScenario();
    if (failure) return failure;
    if (!allowed("partner_invoices", "view")) return forbidden();
    const url = new URL(request.url);
    const read = readPartner(url);
    if ("refusal" in read) return read.refusal;
    const rows = scenario === "empty" ? [] : invoicesOf(read.partnerId, url);
    return HttpResponse.json(paged(rows, url));
  }),

  http.post(buildApiUrl("/partner-invoices"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const partnerId = ownPartner();
    if (!allowed("partner_invoices", "create") || partnerId === null) return forbidden();
    if (request.headers.get("idempotency-key") === null) {
      return errorResponse(400, "idempotency_key_required", "Send an Idempotency-Key.");
    }
    const parsed = invoiceSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;
    if (body.invoice_date > todayInIndia()) {
      return invalid({ invoice_date: "Not after today." });
    }
    if (Number(body.amount) <= 0) return invalid({ amount: "More than 0." });
    const taken = books().invoices.some(
      (item) =>
        item.partner.id === partnerId &&
        item.status === "active" &&
        item.invoice_no.toLowerCase() === body.invoice_no.toLowerCase(),
    );
    if (taken) {
      return errorResponse(409, "invoice_no_taken", "That invoice number is already recorded.", {
        invoice_no: "Already recorded.",
      });
    }
    const invoice: PartnerInvoiceWire = {
      id: mockPartnerBookId(9, 100 + books().invoices.length),
      partner: {
        id: partnerId,
        name: mockMeFor(readMockRole()).data.partner?.name ?? "Channel partner",
      },
      invoice_no: body.invoice_no,
      invoice_date: body.invoice_date,
      amount: Number(body.amount).toFixed(2),
      buyer_name: body.buyer_name,
      buyer_mobile: body.buyer_mobile?.trim() ? body.buyer_mobile.trim() : null,
      note: body.note?.trim() ? body.note.trim() : null,
      status: "active",
      void_reason: null,
      file: null,
      created_by: me(),
      created_at: new Date().toISOString(),
    };
    books().invoices.unshift(invoice);
    return HttpResponse.json({ data: invoice }, { status: 201 });
  }),

  http.post(buildApiUrl("/partner-invoices/:invoiceId/void"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const partnerId = ownPartner();
    if (!allowed("partner_invoices", "create") || partnerId === null) return forbidden();
    const invoice = books().invoices.find(
      (item) => item.id === params.invoiceId && item.partner.id === partnerId,
    );
    if (invoice === undefined) return errorResponse(404, "not_found", "No such invoice.");
    const parsed = voidSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    if (invoice.status === "voided") {
      return errorResponse(409, "already_voided", "That invoice is already voided.");
    }
    invoice.status = "voided";
    invoice.void_reason = parsed.data.reason;
    return HttpResponse.json({ data: withFile(invoice) });
  }),
];
