import { afterEach, describe, expect, it } from "vitest";

import { isApiError } from "@/lib/api/errors";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { MOCK_PRODUCTS } from "@/mocks/data/quotations";
import { mockDb, resetMockDb } from "@/mocks/db";

import { createQuotation, listQuotations, sendQuotation } from "./quotations.api";
import type { Quotation, QuotationBuyer, QuotationListParams } from "./quotations.schemas";

function listParams(buyer: QuotationBuyer): QuotationListParams {
  return {
    cursor: null,
    pageSize: 100,
    q: "",
    status: [],
    salesType: null,
    currentOnly: true,
    leadId: null,
    buyer,
  };
}

let keys = 0;
/** A fresh Idempotency-Key per call. */
function key(): string {
  keys += 1;
  return `dealer-key-${String(keys)}`;
}

function partnerNamed(name: string): string {
  const partner = mockDb.partners.find((item) => item.name === name);
  if (partner === undefined) throw new Error(`No ${name} in the mock database`);
  return partner.id;
}

/** What the call was refused with, or a failure when it wasn't refused. */
async function refusal(call: Promise<unknown>): Promise<{ status: number; code: string | null }> {
  try {
    await call;
  } catch (error) {
    if (isApiError(error)) return { status: error.status ?? 0, code: error.code ?? null };
    throw error;
  }
  throw new Error("Expected the call to be refused");
}

/** A dealer's own draft with one pipe (FS-109): no lead, the partner as the buyer. */
function dealerDraft(partnerId: string, salesType: "commercial" | "industrial" = "commercial") {
  const product = MOCK_PRODUCTS[0];
  if (product === undefined) throw new Error("No products in the mock catalogue");
  return createQuotation({
    body: {
      partner_id: partnerId,
      sales_type: salesType,
      party: {
        name: "Shree Ganesh Agro Agency",
        mobile: "+919812345670",
        address: null,
        gstin: null,
      },
      terms: null,
      lines: [
        {
          product_id: product.id,
          qty: "10",
          discount_pct: "0",
          discount2_pct: "0",
          discount3_pct: "0",
        },
      ],
    },
    idempotencyKey: key(),
  });
}

describe("[QUOT-019] A dealer's own quotation", () => {
  afterEach(() => {
    resetMockDb();
  });

  it("makes a draft with no lead, the dealer as buyer and its territory as the place of supply", async () => {
    const partnerId = partnerNamed("Shree Ganesh Agro Agency");

    const draft: Quotation = await dealerDraft(partnerId, "industrial");

    expect(draft).toMatchObject({
      buyer: "partner",
      lead: null,
      salesType: "industrial",
      status: "draft",
    });
    expect(draft.partner?.id).toBe(partnerId);
    expect(draft.placeOfSupply.territory.name).toBe("Rajkot");
    expect(draft.lines).toHaveLength(1);
  });

  it("lists dealers' quotations apart with ?buyer=", async () => {
    const draft = await dealerDraft(partnerNamed("Shree Ganesh Agro Agency"));

    const dealers = await listQuotations(listParams("partner"));
    const farmers = await listQuotations(listParams("farmer"));

    expect(dealers.items.map((item) => item.id)).toEqual([draft.id]);
    expect(dealers.items[0]?.buyer).toBe("partner");
    expect(farmers.items.some((item) => item.id === draft.id)).toBe(false);
    expect(farmers.items.every((item) => item.buyer === "farmer")).toBe(true);
  });

  it("refuses a closed dealer, and a quotation with neither a lead nor a dealer", async () => {
    // A new draft can't name a closed dealer at all; partner_closed is for drafts it already has.
    await expect(refusal(dealerDraft(partnerNamed("Balagam Krishi Seva")))).resolves.toEqual({
      status: 422,
      code: "partner_not_readable",
    });
    await expect(refusal(dealerDraft(""))).resolves.toMatchObject({ status: 422 });
  });

  it("stops sending once the dealer is closed", async () => {
    const partnerId = partnerNamed("Shree Ganesh Agro Agency");
    const draft = await dealerDraft(partnerId);
    const record = mockDb.partners.find((item) => item.id === partnerId);
    if (record === undefined) throw new Error("The dealer went missing");
    record.is_active = false;

    await expect(
      refusal(
        sendQuotation(draft.id, {
          body: { channel: "whatsapp", expected_status: "draft" },
          idempotencyKey: key(),
        }),
      ),
    ).resolves.toEqual({ status: 422, code: "partner_closed" });
  });
});

describe("[QUOT-019] Only a dealer's named staff quote for it (FS-110)", () => {
  afterEach(() => {
    resetMockDb();
    writeMockRole("admin");
  });

  it("refuses an officer who isn't named on a dealer that has named staff", async () => {
    writeMockRole("employee");

    await expect(refusal(dealerDraft(partnerNamed("Patel Agro Traders")))).resolves.toEqual({
      status: 403,
      code: "not_dealer_employee",
    });
  });

  it("lets a named officer quote, and anyone quote a dealer nobody is named on", async () => {
    writeMockRole("employee");

    await expect(dealerDraft(partnerNamed("Shree Ganesh Agro Agency"))).resolves.toMatchObject({
      buyer: "partner",
    });
    await expect(dealerDraft(partnerNamed("Ambika Krishi Kendra"))).resolves.toMatchObject({
      buyer: "partner",
    });
  });

  it("lets an administrator quote any dealer", async () => {
    writeMockRole("admin");

    await expect(dealerDraft(partnerNamed("Patel Agro Traders"))).resolves.toMatchObject({
      buyer: "partner",
    });
  });
});
