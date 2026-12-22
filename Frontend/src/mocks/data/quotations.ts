import type { LeadWire } from "@/features/leads/api/leads.schemas";
import type {
  FreightWire,
  QuotationLineWire,
  QuotationStatus,
  QuotationSummaryWire,
  QuotationWire,
} from "@/features/quotations/api/quotations.schemas";

import { createRandom, type Random } from "./random";
import { MOCK_ID_SPACE, mockUuid } from "./reference";

const DAY = 24 * 60 * 60 * 1000;
const VALIDITY_DAYS = 45;

const PRODUCT_SEEDS = [
  {
    name: "UPVC PIPE 90 MM 4 KG/CM2 CLASS - 2 IS: 4985",
    hsn: "3917",
    uom: "MTR",
    rate: 10319,
    slab: 18,
  },
  { name: "HDPE LATERAL 16 MM 2.5 KG/CM2", hsn: "3917", uom: "MTR", rate: 1450, slab: 12 },
  { name: "INLINE DRIPPER 4 LPH", hsn: "8424", uom: "NOS", rate: 380, slab: 12 },
  { name: "SCREEN FILTER 2 INCH 20 M3/HR", hsn: "8421", uom: "NOS", rate: 485000, slab: 18 },
  { name: "VENTURI INJECTOR 1.5 INCH", hsn: "8424", uom: "NOS", rate: 129000, slab: 12 },
  { name: "SPRINKLER SET 1 INCH WITH RISER", hsn: "8424", uom: "SET", rate: 86000, slab: 12 },
] as const;

export interface MockProduct {
  readonly id: string;
  readonly code: string;
  readonly name: string;
  readonly hsn: string;
  readonly uom: string;
  /** Metres take two decimals; pieces and sets none. */
  readonly uomDecimals: number;
  /** Paise, on the mock's one price list. */
  readonly rate: number;
  readonly slab: number;
}

/** A handful of the client's products, with the HSN and slab the price list carries. */
export const MOCK_PRODUCTS: readonly MockProduct[] = PRODUCT_SEEDS.map((seed, index) => ({
  ...seed,
  id: mockUuid(MOCK_ID_SPACE.quotation, 100 + index),
  code: `PL-${String(1001 + index)}`,
  uomDecimals: seed.uom === "MTR" ? 2 : 0,
}));

export const MOCK_SELLER = {
  id: mockUuid(MOCK_ID_SPACE.quotation, 1),
  gstin: "24AAACP1234A1Z5",
  legal_name: "Polysil Irrigation Systems Pvt Ltd",
  address: "GIDC Estate, Vadodara, Gujarat",
  state: "GJ",
} as const;

const PRICE_LIST = { id: mockUuid(MOCK_ID_SPACE.quotation, 2), name: "GJ 2026-27" } as const;

// ── money in whole paise, as the backend works it out ────────────────────────

function paise(value: number): string {
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);
  return `${sign}${String(Math.trunc(abs / 100))}.${String(abs % 100).padStart(2, "0")}`;
}

/** A rate or percentage at three places, as the backend sends it: 9 → "9.000", 2.5 → "2.500". */
function rate3(value: number): string {
  return value.toFixed(3);
}

/** `part` percent of `amount` paise, rounded half up to the paisa. */
function percentOf(amount: number, percent: number): number {
  return Math.round((amount * percent) / 100);
}

/**
 * One priced line: gross, three discount tiers each on the running balance and each
 * rounded before the next, then GST split into CGST and SGST within the state.
 */
export function mockLine(
  lineNo: number,
  product: MockProduct,
  qty: number,
  discounts: readonly [number, number, number],
  provisional: boolean,
  priceVersion = 0,
  /** QUOT-015 · A slab picked over the product's HSN slab; null follows the HSN. */
  chosenSlab: number | null = null,
  /** QUOT-018 · A chosen list's rate for the product, in paise; null resolves as usual. */
  chosenList: { readonly id: string; readonly rate: number } | null = null,
): QuotationLineWire {
  const slab = chosenSlab ?? product.slab;
  // A later price version moves the rate 5% a step, as a newly published list would.
  const rate = chosenList?.rate ?? Math.round(product.rate * (1 + 0.05 * priceVersion));
  const gross = Math.round(rate * qty);
  const d1 = percentOf(gross, discounts[0]);
  const after1 = gross - d1;
  const d2 = percentOf(after1, discounts[1]);
  const after2 = after1 - d2;
  const d3 = percentOf(after2, discounts[2]);
  const taxable = after2 - d3;
  const cgst = percentOf(taxable, slab / 2);
  const sgst = percentOf(taxable, slab / 2);

  return {
    line_no: lineNo,
    product_id: product.id,
    description: product.name,
    hsn_code: product.hsn,
    uom: product.uom,
    qty: qty.toFixed(3),
    rate: paise(rate),
    gross: paise(gross),
    discount_pct: rate3(discounts[0]),
    discount1_amt: paise(d1),
    after_discount1: paise(after1),
    discount2_pct: rate3(discounts[1]),
    discount2_amt: paise(d2),
    after_discount2: paise(after2),
    discount3_pct: rate3(discounts[2]),
    discount3_amt: paise(d3),
    discount: paise(d1 + d2 + d3),
    taxable: paise(taxable),
    gst_slab: rate3(slab),
    hsn_slab: rate3(product.slab),
    gst_slab_chosen: chosenSlab !== null,
    cgst_rate: rate3(slab / 2),
    sgst_rate: rate3(slab / 2),
    igst_rate: "0.000",
    cgst: paise(cgst),
    sgst: paise(sgst),
    igst: "0.00",
    total: paise(taxable + cgst + sgst),
    price_list_id: chosenList?.id ?? PRICE_LIST.id,
    price_list_item_id: priceListItemId(product, priceVersion),
    gst_rate_id: mockUuid(MOCK_ID_SPACE.quotation, 300 + product.slab),
    provisional_fields: provisional ? ["rate"] : [],
  };
}

/** The price list row that priced a product; a new price version is a new row. */
export function priceListItemId(product: MockProduct, priceVersion: number): string {
  return mockUuid(
    MOCK_ID_SPACE.quotation,
    200 + MOCK_PRODUCTS.indexOf(product) + 1000 * priceVersion,
  );
}

function sumField(lines: readonly QuotationLineWire[], field: keyof QuotationLineWire): string {
  const total = lines.reduce((sum, line) => {
    const value = line[field];
    return typeof value === "string" ? sum + Math.round(Number(value) * 100) : sum;
  }, 0);
  return paise(total);
}

/**
 * QUOT-015 · Freight priced like a line of one with no discount, within the state: CGST and
 * SGST each at half the slab, rounded on their own.
 */
export function mockFreight(amount: number, slab: number, chosen: boolean): FreightWire {
  const cgst = percentOf(amount, slab / 2);
  const sgst = percentOf(amount, slab / 2);
  return {
    amount: paise(amount),
    gst_slab: rate3(slab),
    gst_slab_chosen: chosen,
    cgst_rate: rate3(slab / 2),
    sgst_rate: rate3(slab / 2),
    igst_rate: "0.000",
    cgst: paise(cgst),
    sgst: paise(sgst),
    igst: "0.00",
    total: paise(amount + cgst + sgst),
  };
}

/** QUOT-015 · Lines whose GST slab was picked. */
export function gstChangedLines(
  lines: readonly { readonly gst_slab_chosen?: boolean | undefined }[],
): number {
  return lines.filter((line) => line.gst_slab_chosen === true).length;
}

/** QUOT-016 · Installation and fittings charges as priced (FS-088); none when left out. */
export interface MockExtraCharges {
  readonly installation?: FreightWire | null;
  readonly fittings?: FreightWire | null;
}

/** QUOT-015, QUOT-016 · Each part of every charge summed, in rupees and paise. */
export function chargeSum(
  charges: readonly (FreightWire | null | undefined)[],
  field: "amount" | "cgst" | "sgst" | "igst" | "total",
): string {
  return paise(
    charges.reduce((sum, charge) => sum + Math.round(Number(charge?.[field] ?? "0") * 100), 0),
  );
}

/**
 * The sums of the lines; every charge joins taxable, the taxes and the total, never gross.
 * Each charge has its own total too (QUOT-016).
 */
export function totalsOf(
  lines: readonly QuotationLineWire[],
  freight: FreightWire | null = null,
  extras: MockExtraCharges = {},
): QuotationWire["totals"] {
  const charges = [freight, extras.installation, extras.fittings];
  const add = (sum: string, part: string): string =>
    paise(Math.round(Number(sum) * 100) + Math.round(Number(part) * 100));
  return {
    gross: sumField(lines, "gross"),
    discount: sumField(lines, "discount"),
    freight: freight?.amount ?? "0.00",
    installation: extras.installation?.amount ?? "0.00",
    fittings: extras.fittings?.amount ?? "0.00",
    taxable: add(sumField(lines, "taxable"), chargeSum(charges, "amount")),
    cgst: add(sumField(lines, "cgst"), chargeSum(charges, "cgst")),
    sgst: add(sumField(lines, "sgst"), chargeSum(charges, "sgst")),
    igst: add(sumField(lines, "igst"), chargeSum(charges, "igst")),
    total: add(sumField(lines, "total"), chargeSum(charges, "total")),
  };
}

/**
 * The customer link for a token, on the app's own origin so the mock's links open this app's
 * `/q/{token}` page (the backend builds it from `PUBLIC_WEB_URL`, BE-015).
 */
export function mockShareUrl(token: string): string {
  const origin = typeof window === "undefined" ? "http://localhost:3000" : window.location.origin;
  return `${origin}/q/${token}`;
}

function isoDate(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

function pickLines(random: Random, provisional: boolean): QuotationLineWire[] {
  const count = random.int(1, 4);
  const start = random.int(0, MOCK_PRODUCTS.length - count);
  const chosen = MOCK_PRODUCTS.slice(start, start + count);
  return chosen.map((product, index) =>
    mockLine(
      index + 1,
      product,
      product.uom === "MTR" ? random.int(50, 900) : random.int(1, 40),
      [random.pick([0, 5, 10]), random.pick([0, 0, 2, 5]), random.pick([0, 0, 0, 1])],
      provisional && index === 0,
    ),
  );
}

interface QuotationSeed {
  readonly lead: LeadWire;
  readonly status: QuotationStatus;
  readonly version: number;
  readonly number: number | null;
  readonly createdAt: number;
  readonly pdfState: "pending" | "ready" | "failed";
}

function buildQuotation(seed: QuotationSeed, index: number, random: Random): QuotationWire {
  const { lead, status } = seed;
  const provisional = random.chance(0.3);
  const lines = pickLines(random, provisional);
  const sent = status !== "draft";
  const sentAt = sent ? seed.createdAt + DAY : null;
  const viewed = ["viewed", "negotiation", "accepted", "rejected"].includes(status);
  const quoteNo =
    seed.number === null ? null : `QT/GJ/2026-27/${String(seed.number).padStart(5, "0")}`;

  return {
    id: mockUuid(MOCK_ID_SPACE.quotation, 10_000 + index),
    quote_no: sent ? quoteNo : null,
    version: seed.version,
    status,
    sales_type: lead.inquiry_type === "industrial" ? "industrial" : "commercial",
    source: "internal",
    lead: { id: lead.id, inquiry_no: lead.inquiry_no, stage: lead.stage },
    party: {
      name: lead.farmer_name,
      mobile: lead.mobile,
      address: [lead.village, lead.territory.name, "Gujarat"].filter(Boolean).join(", "),
      gstin: null,
    },
    partner: lead.assigned_partner,
    owner: lead.owner,
    owner_org_unit: lead.owner_org_unit,
    territory: lead.territory,
    seller_gstin: MOCK_SELLER,
    place_of_supply: { territory: lead.territory, state: "GJ" },
    intra_state: true,
    price_effective_date: isoDate(seed.createdAt),
    price_list: PRICE_LIST,
    price_list_ids: [PRICE_LIST.id],
    lines,
    totals: totalsOf(lines),
    is_provisional: provisional,
    warnings: provisional
      ? [`provisional_pricing: 1 of ${String(lines.length)} lines use stand-in rates or tax slabs`]
      : [],
    terms: "Prices ex-works Vadodara. Delivery within 7 days of order. Installation extra.",
    valid_until: sentAt === null ? null : isoDate(sentAt + VALIDITY_DAYS * DAY),
    sent_at: sentAt === null ? null : new Date(sentAt).toISOString(),
    viewed_at: viewed && sentAt !== null ? new Date(sentAt + DAY / 3).toISOString() : null,
    open_count: viewed ? random.int(1, 5) : 0,
    accepted_at:
      status === "accepted" && sentAt !== null ? new Date(sentAt + 3 * DAY).toISOString() : null,
    rejected_at:
      status === "rejected" && sentAt !== null ? new Date(sentAt + 2 * DAY).toISOString() : null,
    decided_by: status === "accepted" || status === "rejected" ? lead.owner : null,
    decision_remark:
      status === "accepted"
        ? "Confirmed on the phone; wants delivery next week."
        : status === "rejected"
          ? "Found the lateral price high; asked for a revised offer."
          : null,
    supersedes: null,
    superseded_by: null,
    share_url: sent ? mockShareUrl(`mock-${String(index)}`) : null,
    pdf_state: sent ? seed.pdfState : null,
    pdf_error: sent && seed.pdfState === "failed" ? "The PDF renderer timed out." : null,
    discount: sent ? null : discountInfo(lines),
    approval: null,
    created_at: new Date(seed.createdAt).toISOString(),
    created_by: lead.owner,
    updated_at: new Date(sentAt ?? seed.createdAt).toISOString(),
  };
}

/** The quotation status that matches a lead's stage, as sending and deciding move the lead. */
function statusFor(lead: LeadWire, random: Random): QuotationStatus | null {
  switch (lead.stage) {
    case "qualified":
      return random.chance(0.5) ? "draft" : null;
    case "quoted":
      return random.pick(["sent", "viewed", "viewed", "expired"] as const);
    case "negotiation":
      return "negotiation";
    case "won":
      return "accepted";
    default:
      return null;
  }
}

/**
 * QUOT-001, QUOT-002 · Quotations for the seeded leads, newest first: a draft on some qualified
 * leads, a sent or viewed one on quoted leads, one in negotiation — some revised, so version 1
 * is superseded by version 2 — and an accepted one on won leads. A few PDFs are still rendering
 * or failed, so those states can be previewed.
 */
export function generateQuotations(leads: readonly LeadWire[], seed = 20_260_927): QuotationWire[] {
  const random = createRandom(seed);
  const quotations: QuotationWire[] = [];
  let number = 0;

  for (const lead of leads) {
    const status = statusFor(lead, random);
    if (status === null) {
      continue;
    }
    const createdAt = Date.parse(lead.created_at) + 2 * DAY;
    const pdfState = random.chance(0.06) ? "failed" : random.chance(0.06) ? "pending" : "ready";
    const numbered = status === "draft" ? null : (number += 1);
    const revised = status === "negotiation" && random.chance(0.5);

    if (revised) {
      const first = buildQuotation(
        { lead, status: "rejected", version: 1, number: numbered, createdAt, pdfState: "ready" },
        quotations.length,
        random,
      );
      const second = buildQuotation(
        { lead, status, version: 2, number: numbered, createdAt: createdAt + 3 * DAY, pdfState },
        quotations.length + 1,
        random,
      );
      first.superseded_by = { id: second.id, version: 2 };
      second.supersedes = { id: first.id, version: 1 };
      quotations.push(first, second);
    } else {
      quotations.push(
        buildQuotation(
          { lead, status, version: 1, number: numbered, createdAt, pdfState },
          quotations.length,
          random,
        ),
      );
    }
  }

  return quotations.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
}

/** The list row: the header without lines. */
export function toQuotationSummary(quotation: QuotationWire): QuotationSummaryWire {
  return {
    id: quotation.id,
    quote_no: quotation.quote_no,
    version: quotation.version,
    status: quotation.status,
    sales_type: quotation.sales_type,
    lead: quotation.lead,
    buyer: quotation.buyer ?? "farmer",
    party_name: quotation.party.name,
    party_mobile: quotation.party.mobile,
    partner: quotation.partner,
    owner: quotation.owner,
    totals: quotation.totals,
    is_provisional: quotation.is_provisional,
    valid_until: quotation.valid_until,
    sent_at: quotation.sent_at,
    viewed_at: quotation.viewed_at,
    pdf_state: quotation.pdf_state,
    superseded_by: quotation.superseded_by,
    created_at: quotation.created_at,
    awaiting_approval: quotation.status === "draft" && quotation.approval?.status === "pending",
  };
}

/** The stand-in limit the backend seeds for a field officer's discount (5 %). */
const MOCK_OWNER_LIMIT_PCT = 5;

/** What the customer saves off the list price, across every tier, as the backend reports it. */
export function discountInfo(lines: readonly QuotationLineWire[]): QuotationWire["discount"] {
  const gross = lines.reduce((sum, line) => sum + Math.round(Number(line.gross) * 100), 0);
  const discount = lines.reduce((sum, line) => sum + Math.round(Number(line.discount) * 100), 0);
  const effective = gross === 0 ? 0 : (discount / gross) * 100;
  const required = effective > MOCK_OWNER_LIMIT_PCT;
  return {
    effective_pct: effective.toFixed(2),
    owner_limit_pct: MOCK_OWNER_LIMIT_PCT.toFixed(2),
    approval_required: required,
    send_gate: required ? "required" : "none_needed",
  };
}

/**
 * QUOT-019 · Who a draft is for: a lead, or a dealer buying stock with no lead (FS-109), whose
 * owner is whoever made it.
 */
export interface MockDealerBuyer {
  readonly partner: NonNullable<QuotationWire["partner"]>;
  readonly territory: QuotationWire["territory"];
  readonly owner: NonNullable<QuotationWire["owner"]>;
  readonly ownerOrgUnit: QuotationWire["owner_org_unit"];
}

export type MockDraftInput = MockDraftBase &
  (
    | { readonly lead: LeadWire; readonly dealer?: undefined }
    | { readonly lead: null; readonly dealer: MockDealerBuyer }
  );

interface MockDraftBase {
  readonly id: string;
  readonly salesType: QuotationWire["sales_type"];
  readonly party: QuotationWire["party"];
  readonly terms: string | null;
  readonly lines: readonly QuotationLineWire[];
  /** QUOT-015 · The freight as priced; none when left out. */
  readonly freight?: FreightWire | null;
  /** QUOT-016 · Installation and fittings charges as priced; none when left out. */
  readonly installation?: FreightWire | null;
  readonly fittings?: FreightWire | null;
  readonly createdAt: string;
}

/** "provisional_pricing: 1 of 3 lines …" when any line carries a stand-in, as the backend warns. */
function provisionalWarnings(lines: readonly QuotationLineWire[]): string[] {
  const provisional = lines.filter((line) => line.provisional_fields.length > 0).length;
  return provisional > 0
    ? [
        `provisional_pricing: ${String(provisional)} of ${String(lines.length)} lines use stand-in rates or tax slabs`,
      ]
    : [];
}

/**
 * QUOT-004 · A draft with a new basket: the backend re-prices, re-totals and re-checks the
 * discount, and keeps everything else — its version, what it revises, the approval request.
 */
export function withLines(
  draft: QuotationWire,
  lines: readonly QuotationLineWire[],
  extraWarnings: readonly string[] = [],
  freight: FreightWire | null = draft.freight ?? null,
  extras: MockExtraCharges = {
    installation: draft.installation ?? null,
    fittings: draft.fittings ?? null,
  },
): QuotationWire {
  return {
    ...draft,
    lines: [...lines],
    freight,
    installation: extras.installation ?? null,
    fittings: extras.fittings ?? null,
    gst_changed_lines: gstChangedLines(lines),
    totals: totalsOf(lines, freight, extras),
    is_provisional: lines.some((line) => line.provisional_fields.length > 0),
    warnings: [...provisionalWarnings(lines), ...extraWarnings],
    discount: discountInfo(lines),
    updated_at: new Date().toISOString(),
  };
}

/** QUOT-004 · A draft as the backend saves it: no number, no link, priced lines and totals. */
export function mockDraft(input: MockDraftInput): QuotationWire {
  const lines = [...input.lines];
  const who =
    input.lead === null
      ? {
          buyer: "partner" as const,
          lead: null,
          partner: input.dealer.partner,
          owner: input.dealer.owner,
          owner_org_unit: input.dealer.ownerOrgUnit,
          territory: input.dealer.territory,
        }
      : {
          buyer: "farmer" as const,
          lead: { id: input.lead.id, inquiry_no: input.lead.inquiry_no, stage: input.lead.stage },
          partner: input.lead.assigned_partner,
          owner: input.lead.owner,
          owner_org_unit: input.lead.owner_org_unit,
          territory: input.lead.territory,
        };
  const provisional = lines.some((line) => line.provisional_fields.length > 0);
  return {
    id: input.id,
    quote_no: null,
    version: 1,
    status: "draft",
    sales_type: input.salesType,
    source: "internal",
    lead: who.lead,
    buyer: who.buyer,
    party: input.party,
    partner: who.partner,
    owner: who.owner,
    owner_org_unit: who.owner_org_unit,
    territory: who.territory,
    seller_gstin: MOCK_SELLER,
    place_of_supply: { territory: who.territory, state: "GJ" },
    intra_state: true,
    price_effective_date: input.createdAt.slice(0, 10),
    price_list: PRICE_LIST,
    price_list_ids: [PRICE_LIST.id],
    lines,
    freight: input.freight ?? null,
    installation: input.installation ?? null,
    fittings: input.fittings ?? null,
    gst_changed_lines: gstChangedLines(lines),
    totals: totalsOf(lines, input.freight ?? null, input),
    is_provisional: provisional,
    warnings: provisionalWarnings(lines),
    terms: input.terms,
    valid_until: null,
    sent_at: null,
    viewed_at: null,
    open_count: 0,
    accepted_at: null,
    rejected_at: null,
    decided_by: null,
    decision_remark: null,
    supersedes: null,
    superseded_by: null,
    share_url: null,
    pdf_state: null,
    pdf_error: null,
    discount: discountInfo(lines),
    approval: null,
    created_at: input.createdAt,
    created_by: who.owner,
    updated_at: new Date().toISOString(),
  };
}
