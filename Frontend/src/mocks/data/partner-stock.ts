import type {
  PartnerInvoiceWire,
  PartnerMovementWire,
} from "@/features/partner-stock/api/partner-stock.schemas";
import { PARTNER_ROLES } from "@/lib/auth/roles";
import { shiftCalendarDay, todayInIndia } from "@/lib/format";

import type { MockProductRecord } from "./products";
import { mockUuid } from "./reference";
import { mockMeFor } from "./sessions";

/**
 * CHNL-009 … CHNL-011 · The demo partner users' own books (BE-046): what each typed in, and the
 * stock our dispatches brought in before the mock's own orders. Dispatches recorded in the mock
 * on an order through the partner are added on read, by the handler.
 */
export interface MockPartnerBooks {
  /** Typed-in sales and corrections, and the seeded receipts, newest first. */
  movements: PartnerMovementWire[];
  /** Newest first. */
  invoices: PartnerInvoiceWire[];
}

const BOOKS_SPACE = 0xb00c;

export function mockPartnerBookId(kind: number, index: number): string {
  return mockUuid(BOOKS_SPACE, kind * 10_000 + index);
}

/** The products a partner's book starts with: the first few active ones in the catalogue. */
const BOOK_PRODUCTS = 4;

/**
 * Each demo partner: an opening balance a month ago, a receipt from one of our dispatches, and a
 * sale last week. The dealer also has two invoices; the newer one gets its file on first use.
 */
export function seedPartnerBooks(products: readonly MockProductRecord[]): MockPartnerBooks {
  const today = todayInIndia();
  const at = (days: number): string => `${shiftCalendarDay(today, -days)}T05:30:00.000Z`;
  const picked = products.filter((product) => product.is_active).slice(0, BOOK_PRODUCTS);
  const movements: PartnerMovementWire[] = [];
  const invoices: PartnerInvoiceWire[] = [];
  for (const [index, role] of PARTNER_ROLES.entries()) {
    const me = mockMeFor(role).data;
    const partner = me.partner;
    if (partner === null || partner === undefined) continue;
    const partnerRef = { id: partner.id, name: partner.name ?? "Channel partner" };
    const by = { id: me.id, full_name: me.full_name };
    const scale = 10 ** (PARTNER_ROLES.length - index - 1);
    picked.forEach((product, position) => {
      const ref = { id: product.id, code: product.item_code ?? null, name: product.description };
      const uom = product.uom;
      const base = (position + 1) * 50 * scale;
      movements.push(
        {
          id: mockPartnerBookId(index + 1, position * 3 + 1),
          partner: partnerRef,
          product: ref,
          qty: String(-Math.round(base / 5)),
          uom,
          kind: "sale",
          reference: position === 0 ? `INV-${String(100 + index)}` : null,
          note: position === 0 ? "Sold to Ramesh Patel, Gondal" : null,
          dispatch_no: null,
          order: null,
          created_by: by,
          created_at: at(6 - position),
        },
        {
          id: mockPartnerBookId(index + 1, position * 3 + 2),
          partner: partnerRef,
          product: ref,
          qty: String(base),
          uom,
          kind: "receipt",
          reference: null,
          note: null,
          dispatch_no: `D/SO/GJ/2026-27/${String(40 + index).padStart(5, "0")}`,
          order: `SO/GJ/2026-27/${String(30 + index).padStart(5, "0")}`,
          created_by: null,
          created_at: at(14),
        },
        {
          id: mockPartnerBookId(index + 1, position * 3 + 3),
          partner: partnerRef,
          product: ref,
          qty: String(Math.round(base / 2)),
          uom,
          kind: "adjustment",
          reference: "Opening",
          note: null,
          dispatch_no: null,
          order: null,
          created_by: by,
          created_at: at(30),
        },
      );
    });
    if (role === "dealer") {
      invoices.push(
        {
          id: mockPartnerBookId(9, 2),
          partner: partnerRef,
          invoice_no: "SAT/2026-27/118",
          invoice_date: shiftCalendarDay(today, -3),
          amount: "48600.00",
          buyer_name: "Ramesh Patel",
          buyer_mobile: "919824012345",
          note: "Drip set for 2 acres, cotton",
          status: "active",
          void_reason: null,
          // Its file is a document the handler adds on first use (`SEEDED_INVOICE_FILE`).
          file: null,
          created_by: by,
          created_at: at(3),
        },
        {
          id: mockPartnerBookId(9, 1),
          partner: partnerRef,
          invoice_no: "SAT/2026-27/104",
          invoice_date: shiftCalendarDay(today, -12),
          amount: "12750.00",
          buyer_name: "Kanji Bhai Vaghasiya",
          buyer_mobile: null,
          note: null,
          status: "active",
          void_reason: null,
          file: null,
          created_by: by,
          created_at: at(12),
        },
      );
    }
  }
  movements.sort((left, right) => right.created_at.localeCompare(left.created_at));
  return { movements, invoices };
}

/** The seeded invoice that has its file, and the file's name. */
export const SEEDED_INVOICE_FILE = {
  invoiceId: mockPartnerBookId(9, 2),
  filename: "SAT-118.pdf",
} as const;
