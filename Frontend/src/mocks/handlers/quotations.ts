import { http, HttpResponse } from "msw";
import { z } from "zod";

import type {
  LeadWire,
  TimelinePageWire,
  TimelineEventWire,
} from "@/features/leads/api/leads.schemas";
import {
  GST_CHOICE_SALES_TYPES,
  PRICED_SALES_TYPES,
  TAX_TREATMENTS,
  QUOTATION_ANSWERS,
  QUOTATION_STATUSES,
  SALES_TYPES,
  type PublicQuotationWire,
  type QuotationVersionsWire,
  takesGstChoice,
  type FreightWire,
  type SendGate,
  type PdfLinkWire,
  type QuotationLineWire,
  type QuotePreviewWire,
  type QuotationPageWire,
  type QuotationStatus,
  type QuotationWire,
} from "@/features/quotations/api/quotations.schemas";
import type { ApplicationDesignWire } from "@/features/subsidy/api/subsidy-applications.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { readMockRole } from "@/lib/dev/mock-settings";
import { quotationApproverFor } from "@/mocks/data/approvals";
import { mockMayActForDealer, partnerRecordInScope } from "@/mocks/data/partner-scope";
import {
  MOCK_PRODUCTS,
  mockDraft,
  type MockDealerBuyer,
  mockFreight,
  mockLine,
  mockShareUrl,
  priceListItemId,
  toQuotationSummary,
  totalsOf,
  type MockExtraCharges,
  withLines,
} from "@/mocks/data/quotations";
import { MOCK_ID_SPACE, mockUuid } from "@/mocks/data/reference";
import { mockMeFor } from "@/mocks/data/sessions";
import { newestFirst } from "@/mocks/data/timeline";
import { mockDb } from "@/mocks/db";

import { exportTreatment, lutArnOn, withTaxTreatment } from "./export-sample";
import { MOCK_CREATOR, askPartnerToConfirmWin, newMockEvent, recordLeadEvent } from "./lead-events";
import {
  chosenListName,
  chosenListRef,
  chosenListRefusal,
  chosenRate,
  otherSaleTypeWarning,
} from "./price-list-choice";
import { quantityRefusal, rateLockRefusal } from "./rate-lock";
import { applyScenario } from "./scenario";
import { mockSettings } from "./settings";
import { decodeCursor, encodeCursor, errorResponse, mockWorkbook } from "./shared";
import { calculate, checkCalculation } from "./subsidy";
import { mockSubsidyPrint, schemeForLead } from "./subsidy-applications";

/**
 * QUOT-001 … QUOT-003 · The backend's quotation reads (backend/docs/api/quotations.md): the
 * list with its filters, cursor paging and capped total; the document; and the PDF link,
 * with 404 on a draft and 409 while the PDF renders or after it failed.
 * QUOT-004, QUOT-005, MSTR-003 · The builder: product search, the pricing preview, and saving a
 * draft — create, header and lines — with the backend's refusals: lead_not_qualified,
 * sales_type_unsupported, status_changed, quotation_not_draft and rate_changed.
 * QUOT-006 … QUOT-011 · The lifecycle: send (with the discount gate), discount approval,
 * the customer's answer, revise and versions, the history, and deleting a draft — with the
 * lead moving beside the document as on the backend.
 *
 * QUOT-012 · The customer's page: the shared view, and the PDF open that records the view.
 *
 * Only the mock does this, so the flow can be tried end to end: a just-sent PDF is ready a
 * few seconds later. A discount request waits in the approvals inbox (handlers/approvals.ts).
 */

const DEFAULT_LIMIT = 25;
const MAX_LIMIT = 100;
/** The backend stops counting here and says so with `total_capped`. */
const TOTAL_CEILING = 1000;
const PDF_LINK_MINUTES = 10;

function isStatus(value: string): value is QuotationStatus {
  return QUOTATION_STATUSES.some((status) => status === value);
}

/** Number (contains), party name (contains) or the mobile's digits (contains). */
function matchesSearch(quotation: QuotationWire, q: string): boolean {
  const query = q.trim().toLowerCase();
  if (query === "") {
    return true;
  }
  const digits = query.replace(/\D/g, "");
  return (
    (quotation.quote_no ?? "").toLowerCase().includes(query) ||
    quotation.party.name.toLowerCase().includes(query) ||
    (digits.length >= 3 && quotation.party.mobile.includes(digits))
  );
}

/** A lead's quotations include those on leads merged into it, as on the backend. */
function onLead(quotation: QuotationWire, leadId: string): boolean {
  if (quotation.lead?.id === leadId) {
    return true;
  }
  const lead = mockDb.leads.find((item) => item.id === quotation.lead?.id);
  return lead?.merged_into?.id === leadId;
}

/** A lead may carry a quotation from qualified on (backend: `lead_not_qualified` before). */
const QUOTABLE_STAGES = ["qualified", "quoted", "negotiation", "won"];
/** The mock's one stand-in rate, so the indicative-pricing banner can be previewed. */
const PROVISIONAL_PRODUCT_INDEX = 1;

/** QUOT-015 · A slab as sent: a number or a decimal string; null or left out for none. */
const slabInSchema = z
  .union([z.number(), z.string().regex(/^\d+(\.\d+)?$/)])
  .nullish()
  .transform((slab) => (slab === null || slab === undefined ? null : Number(slab)));

export const lineInSchema = z.object({
  product_id: z.string().min(1),
  qty: z.coerce.number(),
  discount_pct: z.coerce.number().default(0),
  discount2_pct: z.coerce.number().default(0),
  discount3_pct: z.coerce.number().default(0),
  price_list_item_id: z.string().nullish(),
  gst_rate_id: z.string().nullish(),
  gst_slab: slabInSchema,
});

export type LineIn = z.infer<typeof lineInSchema>;

/** QUOT-015 · FreightIn: rupees before tax, and a slab only when picked. */
export const freightInSchema = z.object({
  amount: z.union([z.number(), z.string()]),
  gst_slab: slabInSchema,
});

export type FreightIn = z.infer<typeof freightInSchema>;

/** A stored line as the request that made it; `keepChoice` false drops a picked slab. */
export function storedLineIn(
  line: Pick<
    QuotationLineWire,
    | "product_id"
    | "qty"
    | "discount_pct"
    | "discount2_pct"
    | "discount3_pct"
    | "price_list_item_id"
    | "gst_slab"
    | "gst_slab_chosen"
  >,
  keepChoice: boolean,
): LineIn {
  return {
    product_id: line.product_id,
    qty: Number(line.qty),
    discount_pct: Number(line.discount_pct),
    discount2_pct: Number(line.discount2_pct),
    discount3_pct: Number(line.discount3_pct),
    price_list_item_id: line.price_list_item_id,
    gst_slab: keepChoice && line.gst_slab_chosen === true ? Number(line.gst_slab) : null,
  };
}

/** QUOT-015 · A stored freight as the request that made it; its default slab re-resolves. */
export function storedFreightIn(freight: FreightWire | null): FreightIn | null {
  return freight === null
    ? null
    : {
        amount: freight.amount,
        gst_slab: freight.gst_slab_chosen ? Number(freight.gst_slab) : null,
      };
}

/** BE-062 · The GST on a subsidised document's installation, which nobody picks. */
const SUBSIDY_INSTALLATION_SLAB = 5;

/**
 * QUOT-014 · What a subsidised quotation charges for installation: its stored calculation's
 * amount at 5 % (BE-062). Null without a calculation, without installation, or without a line.
 */
function subsidyInstallation(quotation: QuotationWire): FreightWire | null {
  if (quotation.sales_type !== "subsidised" || quotation.lines.length === 0) return null;
  const amount = Number(
    mockDb.quotationSubsidyCalculations.get(quotation.id)?.total.blocks.installation ?? "0",
  );
  return amount > 0
    ? mockFreight(Math.round(amount * 100), SUBSIDY_INSTALLATION_SLAB, false)
    : null;
}

/** BE-062 · The calculation's installation put on the draft, with its totals again. */
function setInstallation(quotation: QuotationWire): void {
  quotation.installation = subsidyInstallation(quotation);
  quotation.totals = totalsOf(quotation.lines, null, { installation: quotation.installation });
}

/** BE-062 · A draft from before its installation was on it is refused until a save adds it. */
function installationNotCurrent(quotation: QuotationWire): Response | null {
  return quotation.sales_type !== "subsidised" ||
    (quotation.installation?.amount ?? null) === (subsidyInstallation(quotation)?.amount ?? null)
    ? null
    : errorResponse(
        422,
        "installation_not_current",
        "Save the quotation again: its installation is not on it yet.",
        { subsidy: "save again" },
      );
}

/**
 * QUOT-015 · A draft whose type no longer takes a GST choice, re-priced without its picked
 * slabs and freight and warning `gst_choice_cleared`; null when there was nothing to clear.
 */
function clearedGstChoice(quotation: QuotationWire): QuotationWire | null {
  const choices = quotation.lines.filter((line) => line.gst_slab_chosen === true).length;
  const freight =
    (quotation.freight !== null && quotation.freight !== undefined) ||
    // BE-062 · a subsidised draft's own installation is its calculation's, and stays
    (quotation.installation != null &&
      quotation.installation.amount !== subsidyInstallation(quotation)?.amount) ||
    (quotation.fittings !== null && quotation.fittings !== undefined);
  if (GST_CHOICE_SALES_TYPES.some((type) => type === quotation.sales_type)) return null;
  if (choices === 0 && !freight) return null;
  const repriced = priceLines(quotation.lines.map((line) => storedLineIn(line, false)));
  if (!repriced.ok) return null;
  const what = [
    ...(choices > 0 ? [`the GST choice on ${String(choices)} lines`] : []),
    ...(freight ? ["the charges"] : []),
  ];
  return withLines(
    quotation,
    repriced.lines,
    [
      `gst_choice_cleared: ${what.join(" and ")} removed; this document type takes the HSN rate and no freight.`,
    ],
    null,
    { installation: null, fittings: null },
  );
}

/** The slabs the admin offers (`gst_slab_choices`), as numbers. */
function offeredSlabs(): number[] {
  const setting = mockSettings().find((item) => item.key === "gst_slab_choices");
  return Array.isArray(setting?.value) ? setting.value.map(Number) : [0, 5, 18, 40];
}

/** A slab differing from the product's HSN slab; the HSN's own is no choice (FS-069 rule 1). */
function chosenSlabOf(line: LineIn): number | null {
  const product = MOCK_PRODUCTS.find((item) => item.id === line.product_id);
  return line.gst_slab === null || product === undefined || line.gst_slab === product.slab
    ? null
    : line.gst_slab;
}

/**
 * QUOT-015 · The GST choices and freight refused as the backend refuses them (FS-069): only
 * commercial and industrial at home take them, freight needs a line, a picked slab must be on
 * the admin's list, and freight is rupees above 0 with at most two decimals.
 */
export function gstChoiceRefusal(
  salesType: string | null,
  domestic: boolean,
  lines: readonly LineIn[],
  freight: FreightIn | null | undefined,
): Response | null {
  const allows = domestic && GST_CHOICE_SALES_TYPES.some((type) => type === salesType);
  if (freight !== null && freight !== undefined) {
    if (!allows) {
      return errorResponse(
        422,
        "freight_not_allowed",
        "Freight is for commercial and industrial documents only.",
        { freight: "Not allowed." },
      );
    }
    if (lines.length === 0) {
      return errorResponse(422, "freight_without_lines", "Freight needs at least one goods line.", {
        freight: "Add a line first.",
      });
    }
  }
  const offered = offeredSlabs();
  const refused: Record<string, string> = {};
  lines.forEach((line, index) => {
    const slab = chosenSlabOf(line);
    if (slab === null) return;
    refused[`lines[${String(index)}].gst_slab`] = !allows
      ? "Not allowed on this document type."
      : offered.includes(slab)
        ? ""
        : `${String(slab)} % is not one of the GST slabs offered.`;
  });
  const freightSlab = freight?.gst_slab ?? null;
  if (freightSlab !== null && !offered.includes(freightSlab)) {
    refused["freight.gst_slab"] = `${String(freightSlab)} % is not one of the GST slabs offered.`;
  }
  const fields = Object.fromEntries(Object.entries(refused).filter(([, reason]) => reason !== ""));
  if (Object.keys(fields).length > 0) {
    return errorResponse(
      422,
      allows ? "gst_slab_not_offered" : "gst_choice_not_allowed",
      "A GST slab may be chosen on commercial and industrial documents only, from the slabs in force.",
      fields,
    );
  }
  if (freight !== null && freight !== undefined) {
    const text = String(freight.amount);
    if (!/^\d+(\.\d{1,2})?$/.test(text) || Number(text) <= 0 || Number(text) > 99_999_999.99) {
      return errorResponse(
        422,
        "freight_amount_invalid",
        "Freight must be above zero, at most 99999999.99, in rupees and paise.",
        { "freight.amount": "Rupees above 0, with at most two decimals." },
      );
    }
  }
  return null;
}

/** QUOT-015 · The freight priced: without a slab, the highest among the priced lines. */
export function pricedFreight(
  freight: FreightIn | null | undefined,
  lines: readonly QuotationLineWire[],
): FreightWire | null {
  if (freight === null || freight === undefined) return null;
  const slab = freight.gst_slab ?? Math.max(...lines.map((line) => Number(line.gst_slab)));
  return mockFreight(Math.round(Number(freight.amount) * 100), slab, freight.gst_slab !== null);
}

/** QUOT-016 · Installation and fittings in a request (FS-088): omit, null, or a charge. */
export const extraChargesInSchema = {
  installation: freightInSchema.nullish(),
  fittings: freightInSchema.nullish(),
};

export interface ExtraChargesIn {
  readonly installation?: FreightIn | null | undefined;
  readonly fittings?: FreightIn | null | undefined;
}

const EXTRA_KINDS = ["installation", "fittings"] as const;

/**
 * QUOT-016 · Installation and fittings refused as the backend refuses them (FS-088): like
 * freight, with its own codes naming the charge.
 */
export function extraChargesRefusal(
  salesType: string | null,
  domestic: boolean,
  lines: readonly LineIn[],
  extras: ExtraChargesIn,
): Response | null {
  const allows = domestic && GST_CHOICE_SALES_TYPES.some((type) => type === salesType);
  const offered = offeredSlabs();
  for (const kind of EXTRA_KINDS) {
    const charge = extras[kind];
    if (charge === null || charge === undefined) continue;
    if (!allows) {
      return errorResponse(
        422,
        "charge_not_allowed",
        `${kind} is for commercial and industrial documents only.`,
        { [kind]: "Not allowed." },
      );
    }
    if (lines.length === 0) {
      return errorResponse(422, "charge_without_lines", `${kind} needs at least one goods line.`, {
        [kind]: "Add a line first.",
      });
    }
    if (charge.gst_slab !== null && !offered.includes(charge.gst_slab)) {
      return errorResponse(
        422,
        "gst_slab_not_offered",
        "A GST slab may be chosen from the slabs in force only.",
        {
          [`${kind}.gst_slab`]: `${String(charge.gst_slab)} % is not one of the GST slabs offered.`,
        },
      );
    }
    const text = String(charge.amount);
    if (!/^\d+(\.\d{1,2})?$/.test(text) || Number(text) <= 0 || Number(text) > 99_999_999.99) {
      return errorResponse(
        422,
        "charge_amount_invalid",
        `${kind} must be above zero, at most 99999999.99, in rupees and paise.`,
        { [`${kind}.amount`]: "Rupees above 0, with at most two decimals." },
      );
    }
  }
  return null;
}

/**
 * QUOT-016 · Installation and fittings priced: installation defaults to 18 % (a service),
 * fittings to the highest among the priced lines, like freight.
 */
export function pricedExtras(
  extras: ExtraChargesIn,
  lines: readonly QuotationLineWire[],
): MockExtraCharges {
  if (lines.length === 0) return { installation: null, fittings: null };
  const highest = Math.max(...lines.map((line) => Number(line.gst_slab)));
  const price = (charge: FreightIn | null | undefined, fallback: number): FreightWire | null =>
    charge === null || charge === undefined
      ? null
      : mockFreight(
          Math.round(Number(charge.amount) * 100),
          charge.gst_slab ?? fallback,
          charge.gst_slab !== null,
        );
  return {
    installation: price(extras.installation, 18),
    fittings: price(extras.fittings, highest),
  };
}

/** QUOT-016 · A document's stored installation and fittings, as the requests that made them. */
export function storedExtrasIn(document: {
  readonly installation?: FreightWire | null | undefined;
  readonly fittings?: FreightWire | null | undefined;
}): ExtraChargesIn {
  return {
    installation: storedFreightIn(document.installation ?? null),
    fittings: storedFreightIn(document.fittings ?? null),
  };
}

/** QUOT-016 · A save's installation and fittings: omitted keeps what was stored, null removes. */
export function extrasAfterSave(sent: ExtraChargesIn, kept: ExtraChargesIn): ExtraChargesIn {
  return {
    installation: sent.installation === undefined ? kept.installation : sent.installation,
    fittings: sent.fittings === undefined ? kept.fittings : sent.fittings,
  };
}

const partySchema = z.object({
  name: z.string().trim().min(1).max(200),
  mobile: z.string().trim().min(10),
  address: z.string().nullish(),
  gstin: z.string().nullish(),
});

/** QUOT-017 · The backend's ceiling on a line and on a document, in rupees (BE-044). */
const MAX_MOCK_TOTAL = 99_999_999.99;

/**
 * Prices lines as the backend's preview does, or names the first field it refuses:
 * an unknown product, a quantity of zero or with more decimals than the unit takes, a
 * discount outside 0–100.
 */
export function priceLines(
  lines: readonly LineIn[],
  /** QUOT-018 · Price every line from this list alone (FS-098). */
  chosenListId: string | null = null,
  /** BE-054 · False on a `rates_only` preview: the pack size isn't checked. */
  checkPacks = true,
):
  | { ok: true; lines: QuotationLineWire[] }
  | { ok: false; fields: Record<string, string>; code?: "product_not_priced" } {
  const fields: Record<string, string> = {};
  const priced: QuotationLineWire[] = [];
  let unpriced = false;
  for (const [index, line] of lines.entries()) {
    const product = MOCK_PRODUCTS.find((item) => item.id === line.product_id);
    if (product === undefined) {
      fields[`lines[${String(index)}].product_id`] = "product_inactive: not an active product";
      continue;
    }
    const listRate = chosenListId === null ? null : chosenRate(chosenListId, product.id);
    if (chosenListId !== null && listRate === null) {
      fields[`lines[${String(index)}].product_id`] =
        `${product.name} has no rate in ${chosenListName(chosenListId)}`;
      unpriced = true;
      continue;
    }
    const decimals = (String(line.qty).split(".")[1] ?? "").length;
    const packMultiple =
      mockDb.products.find((item) => item.id === product.id)?.pack_multiple ?? null;
    if (!(line.qty > 0)) {
      fields[`lines[${String(index)}].qty`] = "must be greater than 0";
    } else if (decimals > product.uomDecimals) {
      fields[`lines[${String(index)}].qty`] =
        // As `_check_quantity` in backend/api/services/pricing.py words it.
        `${product.uom} takes ${String(product.uomDecimals)} decimal places; ${String(line.qty)} has more.`;
    } else if (checkPacks && packMultiple !== null && line.qty % Number(packMultiple) !== 0) {
      fields[`lines[${String(index)}].qty`] =
        `This product is sold in multiples of ${packMultiple} ${product.uom}.`;
    }
    const discounts = [line.discount_pct, line.discount2_pct, line.discount3_pct] as const;
    for (const [tier, pct] of discounts.entries()) {
      if (pct < 0 || pct > 100) {
        fields[
          `lines[${String(index)}].${tier === 0 ? "discount_pct" : `discount${String(tier + 1)}_pct`}`
        ] = "between 0 and 100";
      }
    }
    const pricedLine = mockLine(
      index + 1,
      product,
      line.qty,
      discounts,
      MOCK_PRODUCTS.indexOf(product) === PROVISIONAL_PRODUCT_INDEX,
      mockDb.priceVersion,
      chosenSlabOf(line),
      chosenListId === null || listRate === null ? null : { id: chosenListId, rate: listRate },
    );
    // QUOT-017 · The backend's ceiling on one line (tax.py MAX_LINE_TOTAL), before discount.
    if (Number(pricedLine.gross) > MAX_MOCK_TOTAL) {
      fields[`lines[${String(index)}].qty`] =
        `A line total may not exceed ${MAX_MOCK_TOTAL.toFixed(2)}; this one is ${pricedLine.gross}.`;
    }
    priced.push(pricedLine);
  }
  // QUOT-017 · And on the document's total (MAX_DOCUMENT_TOTAL), named on `lines`.
  const total = priced.reduce((sum, line) => sum + Number(line.total), 0);
  if (Object.keys(fields).length === 0 && total > MAX_MOCK_TOTAL) {
    fields.lines = `A document total may not exceed ${MAX_MOCK_TOTAL.toFixed(2)}.`;
  }
  if (Object.keys(fields).length === 0) return { ok: true, lines: priced };
  return unpriced ? { ok: false, fields, code: "product_not_priced" } : { ok: false, fields };
}

/** A refusal from `priceLines`: a product the chosen list lacks, or a field that failed. */
export function pricingRefusal(result: {
  readonly fields: Record<string, string>;
  readonly code?: "product_not_priced";
}): Response {
  return result.code === "product_not_priced"
    ? errorResponse(
        422,
        "product_not_priced",
        Object.values(result.fields)[0] ?? "A product has no rate in the chosen list.",
        result.fields,
      )
    : errorResponse(422, "validation_error", "Some fields need correcting.", result.fields);
}

/** 409 rate_changed when a line was priced against a list row that is no longer in force. */
export function rateChanges(lines: readonly LineIn[]): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const [index, line] of lines.entries()) {
    const product = MOCK_PRODUCTS.find((item) => item.id === line.product_id);
    if (
      product !== undefined &&
      line.price_list_item_id !== undefined &&
      line.price_list_item_id !== null &&
      line.price_list_item_id !== priceListItemId(product, mockDb.priceVersion)
    ) {
      const now = mockLine(index + 1, product, 1, [0, 0, 0], false, mockDb.priceVersion);
      fields[`lines[${String(index)}].rate`] = `now ${now.rate}`;
    }
  }
  return fields;
}

/** BE-029 · Accepted, current, and on no order but a cancelled one. */
function isOrderable(quotation: QuotationWire): boolean {
  return (
    quotation.status === "accepted" &&
    quotation.superseded_by === null &&
    !mockDb.orders.some(
      (order) =>
        order.status !== "cancelled" && order.quotations.some((item) => item.id === quotation.id),
    )
  );
}

function validation(fields: Record<string, string>): Response {
  return errorResponse(422, "validation_error", "Some fields need correcting.", fields);
}

/** Idempotency-Key for quotation saves: 400 without one, a replay, or 409 for another body. */
function replayWrite(
  request: Request,
  body: unknown,
  status = 200,
): { kind: "fresh"; key: string; serialized: string } | { kind: "respond"; response: Response } {
  const key = request.headers.get("idempotency-key")?.trim() ?? "";
  if (key === "") {
    return {
      kind: "respond",
      response: errorResponse(
        400,
        "idempotency_key_required",
        "An Idempotency-Key header is required.",
      ),
    };
  }
  const serialized = JSON.stringify({
    path: new URL(request.url).pathname,
    method: request.method,
    body,
  });
  const replay = mockDb.quotationWrites.get(key);
  if (replay === undefined) {
    return { kind: "fresh", key, serialized };
  }
  if (replay.body !== serialized) {
    return {
      kind: "respond",
      response: errorResponse(
        409,
        "idempotency_key_reused",
        "This Idempotency-Key was already used.",
      ),
    };
  }
  const quotation = mockDb.quotations.find((item) => item.id === replay.quotationId);
  return {
    kind: "respond",
    response:
      quotation === undefined
        ? errorResponse(404, "not_found", "No such quotation.")
        : HttpResponse.json({ data: quotation }, { status }),
  };
}

/** A draft that can still change, or the refusal: 404, 409 status_changed, 409 quotation_not_draft. */
function editableDraft(
  quotationId: string,
  expectedStatus: unknown,
): { ok: true; quotation: QuotationWire } | { ok: false; response: Response } {
  const quotation = mockDb.quotations.find((item) => item.id === quotationId);
  if (quotation === undefined) {
    return { ok: false, response: errorResponse(404, "not_found", "No such quotation.") };
  }
  if (typeof expectedStatus === "string" && expectedStatus !== quotation.status) {
    return {
      ok: false,
      response: errorResponse(
        409,
        "status_changed",
        "The quotation has moved on since you loaded it.",
        {
          status: quotation.status,
        },
      ),
    };
  }
  if (quotation.status !== "draft") {
    return {
      ok: false,
      response: errorResponse(409, "quotation_not_draft", "Only a draft can be changed."),
    };
  }
  return { ok: true, quotation };
}

// ── the lifecycle (QUOT-006 … QUOT-011) ──────────────────────────────────────

const VALIDITY_DAYS = 45;
const DAY_MS = 24 * 60 * 60 * 1000;
/** How long the mock's PDF "renders" after a send. */
const PDF_RENDER_MS = 2500;
const REMARK_MAX_LENGTH = 1000;
/** Answers are recorded on a quotation the customer has; negotiation → negotiation is not a move. */
const ANSWERABLE_STATUSES: readonly QuotationStatus[] = ["sent", "viewed", "negotiation"];
const REVISABLE_STATUSES: readonly QuotationStatus[] = [
  "sent",
  "viewed",
  "negotiation",
  "rejected",
  "expired",
];

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

export function findQuotation(quotationId: string): QuotationWire | undefined {
  return mockDb.quotations.find((item) => item.id === quotationId);
}

function leadOf(quotation: QuotationWire): LeadWire | undefined {
  return mockDb.leads.find((item) => item.id === quotation.lead?.id);
}

/** What Send will do, from the discount and the latest approval request. */
function sendGateFor(quotation: QuotationWire): SendGate {
  if (quotation.discount?.approval_required !== true) {
    return "none_needed";
  }
  switch (quotation.approval?.status) {
    case "pending":
      return "pending";
    case "approved":
      return "approved";
    case "rejected":
      return "returned";
    case "cancelled":
      return "void";
    default:
      return "required";
  }
}

export function refreshGate(quotation: QuotationWire): void {
  if (quotation.discount !== null && quotation.discount !== undefined) {
    quotation.discount = { ...quotation.discount, send_gate: sendGateFor(quotation) };
  }
}

/** A quotation's history: derived once from what the seed says happened, then written to. */
function quotationEventsOf(quotation: QuotationWire): TimelineEventWire[] {
  const known = mockDb.quotationEvents.get(quotation.id);
  if (known !== undefined) {
    return known;
  }
  const actor = quotation.created_by;
  const at = (
    kind: string,
    occurredAt: string,
    payload: Record<string, unknown>,
  ): TimelineEventWire => ({
    ...newMockEvent(kind, { actor_name: actor?.full_name ?? "", ...payload }),
    occurred_at: occurredAt,
    actor,
  });
  const derived: TimelineEventWire[] = [at("quotation.created", quotation.created_at, {})];
  if (quotation.sent_at !== null) {
    derived.push(at("quotation.sent", quotation.sent_at, { from: "draft", to: "sent" }));
  }
  if (quotation.viewed_at !== null) {
    derived.push(at("quotation.viewed", quotation.viewed_at, { open_count: quotation.open_count }));
  }
  if (quotation.status === "negotiation" && quotation.viewed_at !== null) {
    derived.push(
      at(
        "quotation.negotiation",
        new Date(Date.parse(quotation.viewed_at) + DAY_MS).toISOString(),
        {
          from: "viewed",
          to: "negotiation",
        },
      ),
    );
  }
  const decidedAt = quotation.accepted_at ?? quotation.rejected_at;
  if (decidedAt !== null) {
    derived.push(
      at(`quotation.${quotation.status}`, decidedAt, {
        from: "viewed",
        to: quotation.status,
        remark: quotation.decision_remark,
      }),
    );
  }
  if (quotation.status === "expired" && quotation.valid_until !== null) {
    derived.push(
      at("quotation.expired", `${quotation.valid_until}T18:30:00.000Z`, {
        from: "sent",
        to: "expired",
      }),
    );
  }
  derived.sort(newestFirst);
  mockDb.quotationEvents.set(quotation.id, derived);
  return derived;
}

/** Writes an event on the quotation and, as the backend does, on its lead. */
export function recordQuotationEvent(
  quotation: QuotationWire,
  kind: string,
  payload: Record<string, unknown>,
): void {
  const event = newMockEvent(kind, payload);
  mockDb.quotationEvents.set(quotation.id, [event, ...quotationEventsOf(quotation)]);
  const lead = leadOf(quotation);
  if (lead !== undefined) {
    recordLeadEvent(lead, kind, {
      quotation_id: quotation.id,
      quote_no: quotation.quote_no,
      version: quotation.version,
      ...payload,
    });
  }
}

/** Moves the lead as the backend does beside the document, and says so on its history. */
function moveLead(quotation: QuotationWire, to: LeadWire["stage"]): void {
  const lead = leadOf(quotation);
  if (lead === undefined || lead.stage === to) {
    return;
  }
  const from = lead.stage;
  lead.stage = to;
  recordLeadEvent(lead, "lead.stage_changed", { from, to, quotation_id: quotation.id });
  for (const item of mockDb.quotations) {
    if (item.lead?.id === lead.id) {
      item.lead = { ...item.lead, stage: to };
    }
  }
}

/** 422 lead_not_open for a lost or merged lead, naming the stage. */
function leadNotOpen(quotation: QuotationWire): Response | null {
  const lead = leadOf(quotation);
  if (lead === undefined || (lead.stage !== "lost" && lead.stage !== "merged")) {
    return null;
  }
  return errorResponse(
    422,
    "lead_not_open",
    lead.stage === "lost" ? "The lead is lost; reopen it first." : "The lead was merged.",
    { stage: lead.stage },
  );
}

/** What time has done since the last read: a sent PDF finished rendering. */
export function settle(quotation: QuotationWire): QuotationWire {
  const readyAt = mockDb.pdfReadyAt.get(quotation.id);
  if (readyAt !== undefined && Date.now() >= readyAt && quotation.pdf_state === "pending") {
    quotation.pdf_state = "ready";
    mockDb.pdfReadyAt.delete(quotation.id);
  }
  return quotation;
}

/**
 * An edit or a delete cancels a pending or granted approval: it was for other figures. A
 * waiting request leaves the approver's inbox.
 */
function voidApproval(quotation: QuotationWire, reason: "edited" | "deleted"): void {
  const approval = quotation.approval;
  if (approval !== null && approval !== undefined && approval.status !== "rejected") {
    if (approval.status === "pending" || approval.status === "approved") {
      quotation.approval = { ...approval, status: "cancelled" };
      for (const step of mockDb.approvalSteps) {
        if (step.requestId === approval.request_id && step.decision === null) {
          step.closed = reason;
        }
      }
      recordQuotationEvent(quotation, "quotation.approval_cancelled", {});
    }
  }
  refreshGate(quotation);
}

function nextQuoteNo(): string {
  const highest = mockDb.quotations.reduce((max, item) => {
    const serial = Number(item.quote_no?.split("/").at(-1) ?? "0");
    return Number.isFinite(serial) ? Math.max(max, serial) : max;
  }, 0);
  return `QT/GJ/2026-27/${String(highest + 1).padStart(5, "0")}`;
}

/** Every version of the quotation's number, oldest first: the chain through `supersedes`. */
function versionsOf(quotation: QuotationWire): QuotationWire[] {
  let root = quotation;
  for (;;) {
    const previous = root.supersedes === null ? undefined : findQuotation(root.supersedes.id);
    if (previous === undefined) break;
    root = previous;
  }
  const chain: QuotationWire[] = [root];
  for (;;) {
    const current = chain.at(-1);
    const next = mockDb.quotations.find((item) => item.supersedes?.id === current?.id);
    if (next === undefined) break;
    chain.push(next);
  }
  return chain;
}

const remarkSchema = z.string().trim().max(REMARK_MAX_LENGTH).nullish();

/** The sent quotation a customer link points at. Drafts have no link. */
function sharedQuotation(token: string): QuotationWire | undefined {
  return mockDb.quotations.find((item) => item.share_url?.endsWith(`/q/${token}`) === true);
}

/**
 * SO-010 · An export's header: it needs the buyer's country, takes no GSTIN, and no other type
 * takes a country.
 */
function exportHeaderRefusal(
  salesType: string,
  country: string | null | undefined,
  gstin: string | null | undefined,
): Response | null {
  const named = country !== null && country !== undefined && country.trim() !== "";
  if (salesType === "export" && !named) {
    return errorResponse(422, "export_country_required", "An export needs the buyer's country.", {
      export_country: "Enter the buyer's country.",
    });
  }
  if (salesType !== "export" && named) {
    return errorResponse(422, "export_country_not_export", "Only an export takes a country.", {
      export_country: "Only an export takes a country.",
    });
  }
  if (salesType === "export" && gstin !== null && gstin !== undefined && gstin !== "") {
    return errorResponse(422, "export_party_gstin", "An export buyer has no GSTIN.", {
      "party.gstin": "An export buyer has no GSTIN.",
    });
  }
  return null;
}

/** POST /quotations, as the backend reads it: a lead's, or (QUOT-019) a dealer's with no lead. */
const createQuotationSchema = z.object({
  lead_id: z.string().min(1).nullish(),
  partner_id: z.string().min(1).nullish(),
  sales_type: z.enum(SALES_TYPES).optional(),
  export_country: z.string().trim().max(100).nullish(),
  party: partySchema.optional(),
  terms: z.string().max(2000).nullish(),
  lines: z.array(lineInSchema).max(200).default([]),
  freight: freightInSchema.nullish(),
  ...extraChargesInSchema,
  chosen_price_list_id: z.string().nullish(),
  subsidy_application_id: z.string().nullish(),
});

type CreateQuotationBody = z.output<typeof createQuotationSchema>;

/** QUOT-019 · The dealer a quotation with no lead is for, as the next draft takes it. */
function dealerBuyerOf(quotation: QuotationWire): MockDealerBuyer | null {
  const partner = quotation.partner;
  const owner = quotation.owner;
  return partner === null || owner === null
    ? null
    : { partner, territory: quotation.territory, owner, ownerOrgUnit: quotation.owner_org_unit };
}

/**
 * FS-110 · 403 not_dealer_employee when a dealer with named staff is quoted or ordered for by
 * someone else: the lead's dealer or the dealer buying (`partner_employee_can_act`).
 */
export function notDealerEmployee(
  partnerIds: readonly (string | null | undefined)[],
  module: "quotations" | "sales_orders",
): Response | null {
  return partnerIds.every((partnerId) => mockMayActForDealer(partnerId, mockDb.partners, module))
    ? null
    : errorResponse(403, "not_dealer_employee", "Only the dealer's named employees can do this.");
}

/** The dealers a quotation belongs to: its lead's dealer and its partner. */
function dealersOf(quotation: QuotationWire): (string | null | undefined)[] {
  const lead = mockDb.leads.find((item) => item.id === quotation.lead?.id);
  return [lead?.assigned_partner?.id, quotation.partner?.id];
}

/** QUOT-019 · 422 partner_closed once a dealer's own quotation's dealer was closed (FS-109). */
export function partnerClosedRefusal(quotation: QuotationWire): Response | null {
  if (quotation.buyer !== "partner") return null;
  const partner = mockDb.partners.find((item) => item.id === quotation.partner?.id);
  return partner === undefined || partner.is_active
    ? null
    : errorResponse(422, "partner_closed", `${partner.name} was closed. Reopen it first.`, {
        partner_id: "closed",
      });
}

/**
 * QUOT-019 · POST /quotations with no lead (FS-109): the dealer is the buyer, priced at its tier;
 * the party and the place of supply default from its record; commercial or industrial only.
 */
function createDealerQuotation(
  body: CreateQuotationBody,
  replay: { readonly key: string; readonly serialized: string },
): Response {
  if (body.partner_id == null) {
    return errorResponse(422, "lead_or_partner_required", "Choose the lead or the dealer.", {
      lead_id: "a lead, or the dealer who buys",
    });
  }
  const role = readMockRole();
  const partner = mockDb.partners.find((item) => item.id === body.partner_id);
  if (
    partner === undefined ||
    !partner.is_active ||
    !partnerRecordInScope(partner, mockDb.partners)
  ) {
    return errorResponse(
      422,
      "partner_not_readable",
      "That dealer is outside your area, or closed.",
      { partner_id: "outside your area, or closed" },
    );
  }
  const salesType = body.sales_type ?? "commercial";
  if (salesType !== "commercial" && salesType !== "industrial") {
    return errorResponse(
      422,
      "sales_type_needs_lead",
      "A quotation without a lead is commercial or industrial.",
      { sales_type: "commercial or industrial without a lead" },
    );
  }
  if (partner.territory === null) {
    return errorResponse(422, "no_office", "No office covers this dealer's territory.", {
      partner_id: "no office covers its territory",
    });
  }
  const notNamed = notDealerEmployee([partner.id], "quotations");
  if (notNamed !== null) return notNamed;
  const party = body.party ?? {
    name: partner.name,
    mobile: partner.mobile ?? "",
    address: partner.address,
    gstin: partner.gstin,
  };
  if (party.mobile.trim() === "") {
    return errorResponse(422, "validation_error", "Fix the dealer record or type the party.", {
      "party.mobile": "The dealer has no mobile: fix the dealer record or type the party.",
    });
  }
  const changed = rateChanges(body.lines);
  if (Object.keys(changed).length > 0) {
    return errorResponse(
      409,
      "rate_changed",
      "Prices or tax changed since the preview. Review the new figures and save again.",
      changed,
    );
  }
  const chosenId = body.chosen_price_list_id ?? null;
  const listRefusal = chosenListRefusal(chosenId, {
    placeId: partner.territory.id,
    partnerId: partner.id,
    asOf: new Date().toISOString().slice(0, 10),
    salesType,
  });
  if (listRefusal !== null) return listRefusal;
  const priced = priceLines(body.lines, chosenId);
  if (!priced.ok) return pricingRefusal(priced);
  const choiceRefusal = gstChoiceRefusal(salesType, true, body.lines, body.freight);
  if (choiceRefusal !== null) return choiceRefusal;
  const extrasRefusal = extraChargesRefusal(salesType, true, body.lines, body);
  if (extrasRefusal !== null) return extrasRefusal;
  const me = mockMeFor(role).data;
  const quotation = mockDraft({
    id: mockUuid(MOCK_ID_SPACE.quotation, 50_000 + mockDb.quotations.length),
    lead: null,
    dealer: {
      partner: { id: partner.id, name: partner.name, partner_type: partner.partner_type },
      territory: partner.territory,
      owner: { id: me.id, full_name: me.full_name },
      ownerOrgUnit: me.org_unit ?? { id: "ou-head-office", name: "Head Office" },
    },
    salesType,
    party: {
      name: party.name,
      mobile: party.mobile,
      address: party.address ?? null,
      gstin: party.gstin ?? null,
    },
    terms: body.terms ?? null,
    lines: priced.lines,
    freight: pricedFreight(body.freight, priced.lines),
    ...pricedExtras(body, priced.lines),
    createdAt: new Date().toISOString(),
  });
  quotation.chosen_price_list = chosenListRef(chosenId);
  quotation.warnings = [...quotation.warnings, ...otherSaleTypeWarning(chosenId, salesType)];
  mockDb.quotations.unshift(quotation);
  mockDb.quotationEvents.set(quotation.id, []);
  recordQuotationEvent(quotation, "quotation.created", {});
  mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: quotation.id });
  return HttpResponse.json({ data: quotation }, { status: 201 });
}

/** FS-110 · One unit of an item on the quotation's own price list; null when none prices it. */
function listedFor(quotation: QuotationWire, productId: string): QuotationLineWire | null {
  const priced = priceLines(
    [
      {
        product_id: productId,
        qty: 1,
        discount_pct: 0,
        discount2_pct: 0,
        discount3_pct: 0,
        gst_slab: null,
      },
    ],
    quotation.chosen_price_list?.id ?? null,
    false,
  );
  return priced.ok ? (priced.lines[0] ?? null) : null;
}

/** QUOT-014 · Calculates and stores a draft's subsidy; the refusal when it can't be (`set_block`). */
function storeSubsidy(
  quotation: QuotationWire,
  body: { readonly category_code: string; readonly calculation: Record<string, unknown> },
): Response | null {
  const lead = mockDb.leads.find((item) => item.id === quotation.lead?.id);
  if (lead === undefined) return errorResponse(404, "not_found", "No such lead.");
  const scheme = schemeForLead(lead.territory.id);
  if (scheme instanceof Response) return scheme;
  if ("scheme" in body.calculation && body.calculation.scheme !== scheme.code) {
    return validation({ "calculation.scheme": `This lead's scheme is ${scheme.code}.` });
  }
  // FS-110 Part A · a GGRC subsidy's lines are the price list's
  if (scheme.code.toUpperCase() === "GGRC") {
    const locked = rateLockRefusal(body.calculation, (id) => listedFor(quotation, id));
    if (locked !== null) return locked;
  }
  const badQuantity = quantityRefusal(body.calculation);
  if (badQuantity !== null) return badQuantity;
  const checked = checkCalculation({ ...body.calculation, scheme: scheme.code });
  if ("fields" in checked) {
    return validation(
      Object.fromEntries(
        Object.entries(checked.fields).map(([path, message]) => [`calculation.${path}`, message]),
      ),
    );
  }
  const calc = calculate(checked.body);
  const everywhere = (code: string): boolean =>
    calc.crops.every(
      (crop) => crop.categories.find((row) => row.code === code)?.applicable === true,
    );
  const category = calc.crops[0]?.categories.find((row) => row.code === body.category_code);
  if (category === undefined || !everywhere(category.code)) {
    return validation({ category_code: "does not apply on every crop" });
  }
  const subsidy = calc.crops.reduce(
    (sum, crop) =>
      sum + Number(crop.categories.find((row) => row.code === category.code)?.subsidy ?? "0"),
    0,
  );
  const total = Number(calc.total.blocks.total_incl_gst);
  const flat = Number(calc.total.blocks.flat_inspection ?? "0");
  const stateGst = Number(calc.total.blocks.gst_paid_by_state ?? "0");
  quotation.subsidy = {
    scheme: scheme.code,
    system_type: checked.body.system_type,
    category: { code: category.code, name: category.name, pct: category.pct },
    total_cost: (total + flat).toFixed(2),
    flat_charge: flat.toFixed(2),
    subsidy: subsidy.toFixed(2),
    farmer_share: Math.max(0, total + flat - subsidy - stateGst).toFixed(2),
    gst_paid_by_state: stateGst.toFixed(2),
    as_of: calc.masters.as_of,
    unit_cost_as_of: calc.masters.unit_cost_as_of ?? null,
    formula_version: calc.masters.formula_version,
  };
  mockDb.quotationSubsidyCalculations.set(quotation.id, calc);
  setInstallation(quotation);
  // the lines are what is sold; the calculation is what the scheme pays on (rule 4)
  const lines = Number(quotation.totals.total);
  quotation.warnings = [
    ...quotation.warnings.filter((warning) => !warning.startsWith("calculation_total_differs")),
    ...(lines <= 0 || Math.abs(total + flat - lines) > lines * 0.01
      ? [
          `calculation_total_differs: the calculation's total ${(total + flat).toFixed(2)} differs from the quotation's ${lines.toFixed(2)}`,
        ]
      : []),
  ];
  quotation.updated_at = new Date().toISOString();
  recordQuotationEvent(quotation, "quotation.subsidy_set", { category: category.name });
  return null;
}

/** BE-055 · 422 on `subsidy_application_id`: nothing is saved. Null when the lead may use it. */
function applicationRefusal(
  applicationId: string,
  leadId: string,
  salesType: string,
): Response | null {
  const refuse = (code: string, message: string): Response =>
    errorResponse(422, code, message, { subsidy_application_id: message });
  if (salesType !== "subsidised") {
    return refuse("not_subsidised", "Only a subsidised quotation takes a subsidy application.");
  }
  const application = mockDb.subsidyApplications?.find((item) => item.id === applicationId);
  if (application === undefined) {
    return refuse("application_not_readable", "No such subsidy application.");
  }
  if (application.lead.id !== leadId) {
    return refuse("application_of_another_lead", "The subsidy application is on another lead.");
  }
  if (application.status === "cancelled") {
    return refuse("application_cancelled", "The subsidy application was cancelled.");
  }
  return null;
}

type DesignLines = ApplicationDesignWire["data"]["calculation"]["head_lines"];

/**
 * BE-055 · The application's design at the quotation's own prices, stored as its subsidy. A
 * design that can't be calculated never costs the draft: the answer's warnings say why.
 */
async function fillFromApplication(
  quotation: QuotationWire,
  applicationId: string,
): Promise<string[]> {
  const application = mockDb.subsidyApplications?.find((item) => item.id === applicationId);
  const design = mockDb.subsidyDesigns.get(applicationId);
  if (application === undefined || design === undefined) {
    return ["subsidy_not_filled: The application's design was saved in an older format."];
  }
  const locked = (design.scheme ?? "GGRC").toUpperCase() === "GGRC";
  const faults: string[] = [];
  const atList = (lines: DesignLines): DesignLines =>
    lines?.map((line) => {
      if (!locked) return line;
      if (line.product_id == null) {
        faults.push(`${line.description}: Pick the item from the price list.`);
        return line;
      }
      const listed = listedFor(quotation, line.product_id);
      if (listed === null) {
        faults.push(
          `${line.description}: No price on ${quotation.price_effective_date} in the price list.`,
        );
        return line;
      }
      return { ...line, rate: listed.rate };
    });
  const calculation = {
    ...design,
    head_lines: atList(design.head_lines),
    crops: design.crops.map((crop) => ({ ...crop, lines: atList(crop.lines) })),
  };
  const [first] = faults;
  if (first !== undefined) {
    const more = faults.length - 1;
    return [
      `subsidy_not_filled: ${more === 0 ? first : `${first.replace(/\.$/, "")}, and ${String(more)} more.`}`,
    ];
  }
  const refused = storeSubsidy(quotation, {
    category_code: application.category.code,
    calculation,
  });
  if (refused !== null) {
    const answer = z
      .object({ error: z.object({ message: z.string() }) })
      .safeParse(await refused.json());
    return [`subsidy_not_filled: ${answer.data?.error.message ?? "It can't be calculated."}`];
  }
  return quotation.subsidy?.subsidy === application.figures.subsidy &&
    quotation.subsidy.farmer_share === application.figures.farmer_share
    ? []
    : [
        "subsidy_differs_from_application: The subsidy or the farmer's share is not the application's. Check it before sending.",
      ];
}

export const quotationHandlers = [
  http.get(buildApiUrl("/quotations"), async ({ request }) => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;

    mockDb.quotations.forEach(settle);
    const url = new URL(request.url);
    const limit = Math.min(
      MAX_LIMIT,
      Math.max(1, Number(url.searchParams.get("limit") ?? DEFAULT_LIMIT) || DEFAULT_LIMIT),
    );
    const cursorParam = url.searchParams.get("cursor");
    const offset = cursorParam === null ? 0 : decodeCursor(cursorParam);
    if (offset === null) {
      return errorResponse(422, "validation_error", "Some fields need correcting.", {
        cursor: "malformed cursor",
      });
    }
    if (scenario === "contract") {
      // Deliberately wrong shape: exercises CONTRACT_VIOLATION handling end to end.
      return HttpResponse.json({ data: [{ id: 7, status: "lost" }], meta: { limit: "25" } });
    }

    const statuses = (url.searchParams.get("status") ?? "")
      .split(",")
      .map((status) => status.trim())
      .filter(isStatus);
    const salesType = url.searchParams.get("sales_type");
    const leadId = url.searchParams.get("lead_id");
    const partnerId = url.searchParams.get("partner_id");
    // QUOT-019 · farmer (on a lead) or partner (a dealer's own)
    const buyer = url.searchParams.get("buyer");
    const q = url.searchParams.get("q") ?? "";
    const currentOnly = url.searchParams.get("current_only") !== "false";
    // BE-029 · accepted, current and on no live order
    const orderable = url.searchParams.get("orderable") === "true";

    const matches =
      scenario === "empty"
        ? []
        : mockDb.quotations.filter(
            (quotation) =>
              (statuses.length === 0 || statuses.includes(quotation.status)) &&
              (salesType === null || salesType === "" || quotation.sales_type === salesType) &&
              (leadId === null || leadId === "" || onLead(quotation, leadId)) &&
              (partnerId === null || partnerId === "" || quotation.partner?.id === partnerId) &&
              (buyer === null || buyer === "" || (quotation.buyer ?? "farmer") === buyer) &&
              (!currentOnly || quotation.superseded_by === null) &&
              (!orderable || isOrderable(quotation)) &&
              matchesSearch(quotation, q),
          );
    const counted = url.searchParams.get("include_total") === "true";
    const hasMore = offset + limit < matches.length;

    const body: QuotationPageWire = {
      data: matches.slice(offset, offset + limit).map(toQuotationSummary),
      meta: {
        limit,
        next_cursor: hasMore ? encodeCursor(offset + limit) : null,
        total: counted ? Math.min(matches.length, TOTAL_CEILING) : null,
        total_capped: counted && matches.length > TOTAL_CEILING,
      },
    };
    return HttpResponse.json(body);
  }),

  /** QUOT-015 · The slabs a line's dropdown and freight offer (`gst_slab_choices`). */
  http.get(buildApiUrl("/pricing/gst-slabs"), async () => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    return HttpResponse.json({
      data: { choices: offeredSlabs().map((slab) => String(slab)) },
    });
  }),

  http.post(buildApiUrl("/pricing/quote-lines"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const parsed = z
      .object({
        place_of_supply_territory_id: z.string().min(1),
        lines: z.array(lineInSchema).min(1),
        tax_treatment: z.enum(TAX_TREATMENTS).default("domestic"),
        sales_type: z.string().nullish(),
        freight: freightInSchema.nullish(),
        ...extraChargesInSchema,
        partner_id: z.string().nullish(),
        as_of: z.string().nullish(),
        chosen_price_list_id: z.string().nullish(),
        rates_only: z.boolean().default(false),
      })
      .safeParse(await request.json());
    if (!parsed.success) {
      return validation({ lines: "at least one line with a product and a quantity" });
    }
    // QUOT-018 · a chosen list prices every line, as the save will
    const chosenId = parsed.data.chosen_price_list_id ?? null;
    const listRefusal = chosenListRefusal(chosenId, {
      placeId: parsed.data.place_of_supply_territory_id,
      partnerId: parsed.data.partner_id ?? null,
      asOf: parsed.data.as_of ?? new Date().toISOString().slice(0, 10),
      salesType: parsed.data.sales_type ?? null,
    });
    if (listRefusal !== null) return listRefusal;
    const domestic = priceLines(parsed.data.lines, chosenId, !parsed.data.rates_only);
    if (!domestic.ok) {
      return pricingRefusal(domestic);
    }
    // QUOT-015 · a GST choice and freight: commercial and industrial at home only
    const choiceRefusal = gstChoiceRefusal(
      parsed.data.sales_type ?? null,
      parsed.data.tax_treatment === "domestic",
      parsed.data.lines,
      parsed.data.freight,
    );
    if (choiceRefusal !== null) return choiceRefusal;
    const extrasRefusal = extraChargesRefusal(
      parsed.data.sales_type ?? null,
      parsed.data.tax_treatment === "domestic",
      parsed.data.lines,
      parsed.data,
    );
    if (extrasRefusal !== null) return extrasRefusal;
    const freight = pricedFreight(parsed.data.freight, domestic.lines);
    const extras = pricedExtras(parsed.data, domestic.lines);
    // SO-010 · the preview shows the tax an export will store
    const treatment = parsed.data.tax_treatment;
    const priced = {
      lines: domestic.lines.map((line) => withTaxTreatment(line, treatment)),
    };
    const provisional = priced.lines.filter((line) => line.provisional_fields.length > 0).length;
    const body: QuotePreviewWire = {
      data: {
        as_of: new Date().toISOString().slice(0, 10),
        intra_state: treatment === "domestic",
        price_list_ids: [priced.lines[0]?.price_list_id ?? ""],
        lines: priced.lines.map(({ line_no: _lineNo, ...line }) => line),
        freight,
        installation: extras.installation ?? null,
        fittings: extras.fittings ?? null,
        totals: totalsOf(priced.lines, freight, extras),
        warnings: [
          ...(provisional > 0
            ? [
                `provisional_pricing: ${String(provisional)} of ${String(priced.lines.length)} lines use stand-in rates or tax slabs`,
              ]
            : []),
          ...otherSaleTypeWarning(chosenId, parsed.data.sales_type ?? null),
        ],
      },
    };
    return HttpResponse.json(body);
  }),

  http.post(buildApiUrl("/quotations"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw, 201);
    if (replay.kind === "respond") return replay.response;

    const parsed = createQuotationSchema.safeParse(raw);
    if (!parsed.success) {
      return validation({ lead_id: "required" });
    }
    const body = parsed.data;
    // QUOT-019 · no lead: the dealer is the buyer (FS-109)
    if (body.lead_id == null) {
      return createDealerQuotation(body, replay);
    }
    const lead = mockDb.leads.find((item) => item.id === body.lead_id);
    if (lead === undefined) {
      return validation({ lead_id: "no such lead" });
    }
    if (!QUOTABLE_STAGES.includes(lead.stage)) {
      return errorResponse(422, "lead_not_qualified", "Qualify the lead before quoting it.", {
        lead_id: `the lead is ${lead.stage}`,
      });
    }
    const notNamed = notDealerEmployee([lead.assigned_partner?.id], "quotations");
    if (notNamed !== null) return notNamed;
    const salesType = body.sales_type ?? "commercial";
    if (!PRICED_SALES_TYPES.some((type) => type === salesType)) {
      return errorResponse(
        422,
        "sales_type_unsupported",
        `${salesType} quotations wait on the client's rules; choose commercial or industrial.`,
        { sales_type: "not priced yet" },
      );
    }
    // SUBS-023 · an application that can't be used refuses the whole save (BE-055)
    const applicationId = body.subsidy_application_id ?? null;
    const applicationRefused =
      applicationId === null ? null : applicationRefusal(applicationId, lead.id, salesType);
    if (applicationRefused !== null) return applicationRefused;
    // SO-010 · an export names the buyer's country, and its buyer has no GSTIN
    const exportRefusal = exportHeaderRefusal(salesType, body.export_country, body.party?.gstin);
    if (exportRefusal !== null) return exportRefusal;
    const changed = rateChanges(body.lines);
    if (Object.keys(changed).length > 0) {
      return errorResponse(
        409,
        "rate_changed",
        "Prices or tax changed since the preview. Review the new figures and save again.",
        changed,
      );
    }
    // QUOT-018 · staff may price every line from one list
    const chosenId = body.chosen_price_list_id ?? null;
    const listRefusal = chosenListRefusal(chosenId, {
      placeId: lead.territory.id,
      partnerId: lead.assigned_partner?.id ?? null,
      asOf: new Date().toISOString().slice(0, 10),
      salesType,
    });
    if (listRefusal !== null) return listRefusal;
    const domestic = priceLines(body.lines, chosenId);
    if (!domestic.ok) {
      return pricingRefusal(domestic);
    }
    const treatment = salesType === "export" ? exportTreatment() : "domestic";
    const choiceRefusal = gstChoiceRefusal(
      salesType,
      treatment === "domestic",
      body.lines,
      body.freight,
    );
    if (choiceRefusal !== null) return choiceRefusal;
    const extrasRefusal = extraChargesRefusal(
      salesType,
      treatment === "domestic",
      body.lines,
      body,
    );
    if (extrasRefusal !== null) return extrasRefusal;
    const priced = { lines: domestic.lines.map((line) => withTaxTreatment(line, treatment)) };

    const quotation = mockDraft({
      id: mockUuid(MOCK_ID_SPACE.quotation, 50_000 + mockDb.quotations.length),
      lead,
      salesType,
      party: body.party
        ? {
            name: body.party.name,
            mobile: body.party.mobile,
            address: body.party.address ?? null,
            gstin: body.party.gstin ?? null,
          }
        : { name: lead.farmer_name, mobile: lead.mobile, address: lead.village, gstin: null },
      terms: body.terms ?? null,
      lines: priced.lines,
      freight: pricedFreight(body.freight, priced.lines),
      ...pricedExtras(body, priced.lines),
      createdAt: new Date().toISOString(),
    });
    quotation.chosen_price_list = chosenListRef(chosenId);
    quotation.warnings = [...quotation.warnings, ...otherSaleTypeWarning(chosenId, salesType)];
    if (treatment !== "domestic") {
      quotation.tax_treatment = treatment;
      quotation.export_country = body.export_country ?? null;
      quotation.intra_state = false;
      quotation.lut_arn =
        treatment === "export_lut" ? lutArnOn(quotation.price_effective_date) : null;
    }
    mockDb.quotations.unshift(quotation);
    // A new quotation has no seeded history to derive; this event starts it.
    mockDb.quotationEvents.set(quotation.id, []);
    recordQuotationEvent(quotation, "quotation.created", {});
    const filled =
      applicationId === null ? [] : await fillFromApplication(quotation, applicationId);
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: quotation.id });
    // on this answer only: a later read of the quotation doesn't repeat them
    return HttpResponse.json(
      { data: { ...quotation, warnings: [...quotation.warnings, ...filled] } },
      { status: 201 },
    );
  }),

  http.patch(buildApiUrl("/quotations/:quotationId"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw);
    if (replay.kind === "respond") return replay.response;

    const parsed = z
      .object({
        sales_type: z.enum(SALES_TYPES).optional(),
        export_country: z.string().trim().max(100).nullish(),
        party: partySchema.optional(),
        terms: z.string().max(2000).nullish(),
        chosen_price_list_id: z.string().nullish(),
        expected_status: z.string().optional(),
      })
      .safeParse(raw);
    if (!parsed.success) {
      return validation({ party: "check the party's name and mobile" });
    }
    const draft = editableDraft(String(params.quotationId), parsed.data.expected_status);
    if (!draft.ok) return draft.response;

    const { quotation } = draft;
    const body = parsed.data;
    // SO-010 · the tax treatment is fixed at create: an export stays one, a domestic one can't become one
    const nextType = body.sales_type ?? quotation.sales_type;
    if ((nextType === "export") !== (quotation.sales_type === "export")) {
      return errorResponse(
        422,
        "type_mismatch",
        "An export quotation stays an export, and a domestic one domestic.",
      );
    }
    const exportRefusal = exportHeaderRefusal(
      nextType,
      body.export_country === undefined ? quotation.export_country : body.export_country,
      body.party === undefined ? quotation.party.gstin : body.party.gstin,
    );
    if (exportRefusal !== null) return exportRefusal;
    // QUOT-018 · omitted keeps the choice, null is Automatic; a new type is checked against it
    const storedChoice = quotation.chosen_price_list?.id ?? null;
    const nextChoice =
      body.chosen_price_list_id === undefined ? storedChoice : body.chosen_price_list_id;
    const listRefusal = chosenListRefusal(
      nextChoice,
      {
        placeId: quotation.place_of_supply.territory.id,
        partnerId: quotation.partner?.id ?? null,
        asOf: quotation.price_effective_date,
        salesType: nextType,
      },
      body.chosen_price_list_id === undefined
        ? { sentByUser: false, changedField: "sales_type" }
        : { sentByUser: true },
    );
    if (listRefusal !== null) return listRefusal;
    if (nextChoice !== storedChoice || nextType !== quotation.sales_type) {
      const repriced = priceLines(
        quotation.lines.map((line) => storedLineIn(line, true)),
        nextChoice,
      );
      if (!repriced.ok) return pricingRefusal(repriced);
      const treatment = quotation.tax_treatment ?? "domestic";
      Object.assign(
        quotation,
        withLines(
          quotation,
          repriced.lines.map((line) => withTaxTreatment(line, treatment)),
          otherSaleTypeWarning(nextChoice, nextType),
        ),
      );
      quotation.chosen_price_list = chosenListRef(nextChoice);
    }
    if (body.export_country !== undefined) quotation.export_country = body.export_country ?? null;
    if (body.sales_type !== undefined) {
      if (!PRICED_SALES_TYPES.some((type) => type === body.sales_type)) {
        return errorResponse(422, "sales_type_unsupported", "Not priced yet.", {
          sales_type: "not priced yet",
        });
      }
      quotation.sales_type = body.sales_type;
    }
    // QUOT-015 · a type without a GST choice clears the freight and every picked slab
    const cleared = clearedGstChoice(quotation);
    if (cleared !== null) Object.assign(quotation, cleared);
    if (quotation.sales_type === "subsidised") setInstallation(quotation);
    if (body.party !== undefined) {
      quotation.party = {
        name: body.party.name,
        mobile: body.party.mobile,
        address: body.party.address ?? null,
        gstin: body.party.gstin ?? null,
      };
    }
    if (body.terms !== undefined) {
      quotation.terms = body.terms ?? null;
    }
    quotation.updated_at = new Date().toISOString();
    voidApproval(quotation, "edited");
    recordQuotationEvent(quotation, "quotation.updated", {});
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: quotation.id });
    return HttpResponse.json({ data: quotation });
  }),

  http.put(buildApiUrl("/quotations/:quotationId/lines"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw);
    if (replay.kind === "respond") return replay.response;

    const parsed = z
      .object({
        lines: z.array(lineInSchema).max(200),
        /** QUOT-015 · omit to keep, null to remove */
        freight: freightInSchema.nullish(),
        /** QUOT-016 · the same for installation and fittings */
        ...extraChargesInSchema,
        expected_status: z.string().optional(),
      })
      .safeParse(raw);
    if (!parsed.success) {
      return validation({ lines: "check every line" });
    }
    const draft = editableDraft(String(params.quotationId), parsed.data.expected_status);
    if (!draft.ok) return draft.response;

    const changed = rateChanges(parsed.data.lines);
    if (Object.keys(changed).length > 0) {
      return errorResponse(
        409,
        "rate_changed",
        "Prices or tax changed since the preview. Review the new figures and save again.",
        changed,
      );
    }
    // QUOT-018 · the stored choice prices the lines; a list that stopped applying is refused
    const storedChoice = draft.quotation.chosen_price_list?.id ?? null;
    const listRefusal = chosenListRefusal(
      storedChoice,
      {
        placeId: draft.quotation.place_of_supply.territory.id,
        partnerId: draft.quotation.partner?.id ?? null,
        asOf: draft.quotation.price_effective_date,
        salesType: draft.quotation.sales_type,
      },
      { sentByUser: false },
    );
    if (listRefusal !== null) return listRefusal;
    const priced = priceLines(parsed.data.lines, storedChoice);
    if (!priced.ok) {
      return pricingRefusal(priced);
    }
    const treatment = draft.quotation.tax_treatment ?? "domestic";
    const choiceRefusal = gstChoiceRefusal(
      draft.quotation.sales_type,
      treatment === "domestic",
      parsed.data.lines,
      parsed.data.freight,
    );
    if (choiceRefusal !== null) return choiceRefusal;
    const extrasRefusal = extraChargesRefusal(
      draft.quotation.sales_type,
      treatment === "domestic",
      parsed.data.lines,
      parsed.data,
    );
    if (extrasRefusal !== null) return extrasRefusal;
    const takesCharges = takesGstChoice(draft.quotation.sales_type);
    const kept = takesCharges ? storedFreightIn(draft.quotation.freight ?? null) : null;
    const freightIn = parsed.data.freight === undefined ? kept : parsed.data.freight;
    const extrasIn = extrasAfterSave(
      parsed.data,
      takesCharges ? storedExtrasIn(draft.quotation) : {},
    );
    const updated = withLines(
      draft.quotation,
      priced.lines.map((line) => withTaxTreatment(line, treatment)),
      otherSaleTypeWarning(storedChoice, draft.quotation.sales_type),
      priced.lines.length === 0 ? null : pricedFreight(freightIn, priced.lines),
      pricedExtras(extrasIn, priced.lines),
    );
    if (updated.sales_type === "subsidised") setInstallation(updated);
    mockDb.quotations = mockDb.quotations.map((item) => (item.id === updated.id ? updated : item));
    voidApproval(updated, "edited");
    recordQuotationEvent(updated, "quotation.lines_replaced", { line_count: updated.lines.length });
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: updated.id });
    return HttpResponse.json({ data: updated });
  }),

  http.post(buildApiUrl("/quotations/:quotationId/send"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw);
    if (replay.kind === "respond") return replay.response;

    const parsed = z
      .object({
        channel: z.enum(["whatsapp", "none"]).default("whatsapp"),
        expected_status: z.string().optional(),
      })
      .safeParse(raw);
    if (!parsed.success) {
      return validation({ channel: "whatsapp or none" });
    }
    const draft = editableDraft(String(params.quotationId), parsed.data.expected_status);
    if (!draft.ok) return draft.response;
    const quotation = settle(draft.quotation);

    if (quotation.lines.length === 0) {
      return errorResponse(422, "no_lines", "Add at least one item before sending.");
    }
    if (quotation.sales_type === "subsidised" && quotation.subsidy == null) {
      return errorResponse(422, "subsidy_missing", "Calculate the subsidy before sending.", {
        subsidy: "required",
      });
    }
    const notCurrent = installationNotCurrent(quotation);
    if (notCurrent !== null) return notCurrent;
    const closed =
      leadNotOpen(quotation) ??
      partnerClosedRefusal(quotation) ??
      notDealerEmployee(dealersOf(quotation), "quotations");
    if (closed !== null) return closed;
    const gate = sendGateFor(quotation);
    if (gate === "pending") {
      return errorResponse(409, "approval_pending", "The discount is waiting for approval.");
    }
    if (gate === "required" || gate === "void" || gate === "returned") {
      return errorResponse(
        409,
        "discount_approval_required",
        "The discount is above your limit; ask for approval first.",
        { send_gate: gate },
      );
    }
    const changed = rateChanges(quotation.lines.map((line) => storedLineIn(line, true)));
    if (Object.keys(changed).length > 0) {
      return errorResponse(
        409,
        "rate_changed",
        "Prices or tax changed since the draft was saved. Save it again, then send.",
        changed,
      );
    }
    const predecessor =
      quotation.supersedes === null ? undefined : findQuotation(quotation.supersedes.id);
    if (predecessor?.status === "accepted") {
      return errorResponse(
        409,
        "predecessor_accepted",
        `Version ${String(predecessor.version)} was accepted meanwhile.`,
      );
    }

    const now = Date.now();
    const token = `mock-sent-${quotation.id.slice(-8)}`;
    quotation.quote_no = predecessor?.quote_no ?? nextQuoteNo();
    quotation.status = "sent";
    quotation.sent_at = new Date(now).toISOString();
    quotation.valid_until = new Date(now + VALIDITY_DAYS * DAY_MS).toISOString().slice(0, 10);
    quotation.share_url = mockShareUrl(token);
    quotation.pdf_state = "pending";
    quotation.pdf_error = null;
    quotation.discount = null;
    quotation.updated_at = quotation.sent_at;
    mockDb.pdfReadyAt.set(quotation.id, now + PDF_RENDER_MS);
    if (predecessor !== undefined) {
      predecessor.superseded_by = { id: quotation.id, version: quotation.version };
    }
    recordQuotationEvent(quotation, "quotation.sent", {
      from: "draft",
      to: "sent",
      channel: parsed.data.channel,
    });
    if (leadOf(quotation)?.stage === "qualified") {
      moveLead(quotation, "quoted");
    }
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: quotation.id });
    return HttpResponse.json({ data: quotation });
  }),

  http.post(
    buildApiUrl("/quotations/:quotationId/request-approval"),
    async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;

      const raw: unknown = await request.json();
      const replay = replayWrite(request, raw);
      if (replay.kind === "respond") return replay.response;

      const parsed = z.object({ remark: remarkSchema }).safeParse(raw);
      if (!parsed.success) {
        return validation({ remark: `at most ${String(REMARK_MAX_LENGTH)} characters` });
      }
      const draft = editableDraft(String(params.quotationId), undefined);
      if (!draft.ok) return draft.response;
      const quotation = settle(draft.quotation);

      const gate = sendGateFor(quotation);
      if (gate === "none_needed" || gate === "approved") {
        return errorResponse(
          409,
          "approval_not_required",
          "The discount is within your limit; send it.",
        );
      }
      if (gate === "pending") {
        return errorResponse(409, "approval_pending", "A request is already waiting.");
      }
      const notCurrent = installationNotCurrent(quotation);
      if (notCurrent !== null) return notCurrent;
      const effective = Number(quotation.discount?.effective_pct ?? "0");
      const approverRole = quotationApproverFor(effective, mockDb.thresholds);
      if (approverRole === null) {
        return errorResponse(
          422,
          "no_approver",
          "No manager's limit covers this discount. Lower it, or ask an administrator.",
        );
      }
      const requestId = mockUuid(MOCK_ID_SPACE.approval, 70_000 + mockDb.writtenEvents);
      const stepId = mockUuid(MOCK_ID_SPACE.approval, 80_000 + mockDb.writtenEvents);
      quotation.approval = {
        request_id: requestId,
        status: "pending",
        steps: [
          {
            id: stepId,
            seq: 1,
            role: approverRole,
            decided_role: null,
            decision: null,
            by: null,
            remark: null,
            decided_at: null,
          },
        ],
        request_remark: parsed.data.remark ?? null,
      };
      refreshGate(quotation);
      // Waits in the approver's inbox (APPR-001) until a manager decides it.
      mockDb.approvalSteps.push({
        stepId,
        requestId,
        seq: 1,
        role: approverRole,
        stalled: false,
        docType: "quotation",
        docId: quotation.id,
        number: null,
        partyName: quotation.party.name,
        total: quotation.totals.total,
        isProvisional: quotation.is_provisional,
        discountPct: quotation.discount?.effective_pct ?? null,
        requestRemark: parsed.data.remark ?? null,
        raisedBy: MOCK_CREATOR ?? null,
        raisedAt: new Date().toISOString(),
        decision: null,
        remark: null,
        decidedAt: null,
        closed: null,
      });
      recordQuotationEvent(quotation, "quotation.approval_requested", {
        role: approverRole,
        remark: parsed.data.remark ?? null,
      });
      mockDb.quotationWrites.set(replay.key, {
        body: replay.serialized,
        quotationId: quotation.id,
      });
      return HttpResponse.json({ data: quotation });
    },
  ),

  /**
   * QUOT-014 · A subsidised draft's subsidy for one category, calculated on the lead's scheme
   * and stored with it (FS-057). The calculation's total is compared with the lines.
   */
  http.put(buildApiUrl("/quotations/:quotationId/subsidy"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw);
    if (replay.kind === "respond") return replay.response;
    const parsed = z
      .object({ category_code: z.string().min(1), calculation: z.record(z.string(), z.unknown()) })
      .safeParse(raw);
    if (!parsed.success) return validation({ category_code: "required", calculation: "required" });
    const draft = editableDraft(String(params.quotationId), undefined);
    if (!draft.ok) return draft.response;
    const quotation = draft.quotation;
    if (quotation.sales_type !== "subsidised") {
      return errorResponse(422, "not_subsidised", "Only a subsidised quotation takes a subsidy.", {
        sales_type: quotation.sales_type,
      });
    }
    const before = { total: quotation.totals.total, gate: sendGateFor(quotation) };
    const refused = storeSubsidy(quotation, parsed.data);
    if (refused !== null) return refused;
    // BE-062 · an approval is never for other figures
    const cancelled =
      quotation.totals.total !== before.total &&
      (before.gate === "pending" || before.gate === "approved");
    if (cancelled) voidApproval(quotation, "edited");
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: quotation.id });
    // on this answer only: a later read of the quotation doesn't repeat it
    return HttpResponse.json({
      data: cancelled
        ? {
            ...quotation,
            warnings: [
              ...quotation.warnings,
              "discount_approval_cancelled: The total changed, so ask for the discount approval again.",
            ],
          }
        : quotation,
    });
  }),

  /** QUOT-014 · The full calculation stored with a subsidised quotation. */
  http.get(buildApiUrl("/quotations/:quotationId/subsidy/calculation"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const calc = mockDb.quotationSubsidyCalculations.get(String(params.quotationId));
    if (calc === undefined) {
      return errorResponse(404, "not_found", "This quotation has no subsidy calculation.");
    }
    return HttpResponse.json({ data: calc });
  }),

  http.post(buildApiUrl("/quotations/:quotationId/transition"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw);
    if (replay.kind === "respond") return replay.response;

    const parsed = z
      .object({
        to: z.enum(QUOTATION_ANSWERS),
        remark: remarkSchema,
        expected_status: z.string().optional(),
      })
      .safeParse(raw);
    if (!parsed.success) {
      return validation({ to: "accepted, rejected or negotiation" });
    }
    const found = findQuotation(String(params.quotationId));
    if (found === undefined) {
      return errorResponse(404, "not_found", "No such quotation.");
    }
    const quotation = settle(found);
    const { to, remark, expected_status: expected } = parsed.data;
    if (expected !== undefined && expected !== quotation.status) {
      return errorResponse(409, "status_changed", "The quotation has moved on.", {
        status: quotation.status,
      });
    }
    if (quotation.superseded_by !== null) {
      return errorResponse(
        409,
        "quotation_superseded",
        `Version ${String(quotation.superseded_by.version)} replaced this one.`,
      );
    }
    if (
      !ANSWERABLE_STATUSES.includes(quotation.status) ||
      (to === "negotiation" && quotation.status === "negotiation")
    ) {
      return errorResponse(
        409,
        "invalid_transition",
        `A ${quotation.status} quotation can't be marked ${to}.`,
      );
    }
    if (quotation.valid_until !== null && quotation.valid_until < today()) {
      return errorResponse(422, "quotation_expired", "The quotation is past its validity.");
    }
    // QUOT-019 · a closed dealer's quotation can still be rejected, not accepted or negotiated
    const closed =
      leadNotOpen(quotation) ??
      (to === "rejected" ? null : partnerClosedRefusal(quotation)) ??
      (to === "accepted" ? notDealerEmployee(dealersOf(quotation), "quotations") : null);
    if (closed !== null) return closed;

    const from = quotation.status;
    const now = new Date().toISOString();
    quotation.status = to;
    quotation.updated_at = now;
    if (to === "accepted" || to === "rejected") {
      quotation.accepted_at = to === "accepted" ? now : null;
      quotation.rejected_at = to === "rejected" ? now : null;
      quotation.decided_by = MOCK_CREATOR ?? null;
      quotation.decision_remark = remark ?? null;
    }
    recordQuotationEvent(quotation, `quotation.${to}`, { from, to, remark: remark ?? null });
    if (to === "accepted") {
      // LEAD-021 · A partner's lead waits for the partner to confirm (FS-105).
      const lead = leadOf(quotation);
      if (lead === undefined || !askPartnerToConfirmWin(lead, "quotation")) {
        moveLead(quotation, "won");
      }
    } else if (to === "negotiation" && leadOf(quotation)?.stage === "quoted") {
      moveLead(quotation, "negotiation");
    }
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: quotation.id });
    return HttpResponse.json({ data: quotation });
  }),

  http.post(buildApiUrl("/quotations/:quotationId/revise"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const raw: unknown = await request.json();
    const replay = replayWrite(request, raw, 201);
    if (replay.kind === "respond") return replay.response;

    const parsed = z
      .object({
        price_effective_date: z.string().nullish(),
        chosen_price_list_id: z.string().nullish(),
        expected_status: z.string().optional(),
      })
      .safeParse(raw);
    if (!parsed.success) {
      return validation({ price_effective_date: "a date" });
    }
    const found = findQuotation(String(params.quotationId));
    if (found === undefined) {
      return errorResponse(404, "not_found", "No such quotation.");
    }
    const quotation = settle(found);
    const expected = parsed.data.expected_status;
    if (expected !== undefined && expected !== quotation.status) {
      return errorResponse(409, "status_changed", "The quotation has moved on.", {
        status: quotation.status,
      });
    }
    if (quotation.superseded_by !== null) {
      return errorResponse(409, "quotation_superseded", "Revise the current version.");
    }
    if (!REVISABLE_STATUSES.includes(quotation.status)) {
      return errorResponse(
        409,
        "invalid_transition",
        quotation.status === "draft"
          ? "A draft is edited, not revised."
          : "An accepted quotation is not revised.",
      );
    }
    const open = mockDb.quotations.find(
      (item) => item.supersedes?.id === quotation.id && item.status === "draft",
    );
    if (open !== undefined) {
      return errorResponse(
        409,
        "revision_exists",
        `Version ${String(open.version)} is already being drafted; open it instead.`,
      );
    }
    const lead = leadOf(quotation);
    // QUOT-019 · a dealer's own has no lead; its dealer must still be open
    const dealer = quotation.buyer === "partner" ? dealerBuyerOf(quotation) : null;
    if (lead === undefined && dealer === null) {
      return errorResponse(404, "not_found", "The quotation's lead is out of sight.");
    }
    const closed = partnerClosedRefusal(quotation);
    if (closed !== null) return closed;

    // QUOT-018 · omitted keeps the choice, checked again at the new date; null is Automatic
    const revisedOn = parsed.data.price_effective_date ?? today();
    const choice =
      parsed.data.chosen_price_list_id === undefined
        ? (quotation.chosen_price_list?.id ?? null)
        : parsed.data.chosen_price_list_id;
    const listRefusal = chosenListRefusal(
      choice,
      {
        placeId: quotation.place_of_supply.territory.id,
        partnerId: quotation.partner?.id ?? null,
        asOf: revisedOn,
        salesType: quotation.sales_type,
      },
      parsed.data.chosen_price_list_id === undefined
        ? { sentByUser: false, changedField: "price_effective_date" }
        : { sentByUser: true },
    );
    if (listRefusal !== null) return listRefusal;
    if (choice !== null) {
      const check = priceLines(
        quotation.lines.map((line) => storedLineIn(line, false)),
        choice,
      );
      if (!check.ok) return pricingRefusal(check);
    }
    let repriced = 0;
    const lines = quotation.lines.flatMap((line) => {
      const product = MOCK_PRODUCTS.find((item) => item.id === line.product_id);
      if (product === undefined) return [];
      const listRate = choice === null ? null : chosenRate(choice, product.id);
      const priced = mockLine(
        line.line_no,
        product,
        Number(line.qty),
        [Number(line.discount_pct), Number(line.discount2_pct), Number(line.discount3_pct)],
        line.provisional_fields.length > 0,
        mockDb.priceVersion,
        null,
        choice === null || listRate === null ? null : { id: choice, rate: listRate },
      );
      if (priced.rate !== line.rate || priced.gst_slab !== line.gst_slab) repriced += 1;
      return [priced];
    });
    const createdAt = new Date().toISOString();
    const draftBase = {
      id: mockUuid(MOCK_ID_SPACE.quotation, 60_000 + mockDb.quotations.length),
      salesType: quotation.sales_type,
      party: quotation.party,
      terms: quotation.terms,
      lines,
      createdAt,
    };
    const base =
      lead !== undefined
        ? mockDraft({ ...draftBase, lead })
        : dealer !== null
          ? mockDraft({ ...draftBase, lead: null, dealer })
          : null;
    if (base === null) {
      return errorResponse(404, "not_found", "The quotation's lead is out of sight.");
    }
    const revision = withLines(
      {
        ...base,
        version: quotation.version + 1,
        supersedes: { id: quotation.id, version: quotation.version },
        price_effective_date: revisedOn,
        chosen_price_list: chosenListRef(choice),
      },
      lines,
      [
        ...(repriced > 0
          ? [
              `repriced: ${String(repriced)} of ${String(lines.length)} lines have a new rate or tax slab`,
            ]
          : []),
        ...otherSaleTypeWarning(choice, quotation.sales_type),
        // FS-110 EC-6 · a GGRC subsidy is priced on one date; a new date drops it
        ...(quotation.subsidy?.scheme.toUpperCase() === "GGRC" &&
        revisedOn !== quotation.price_effective_date
          ? ["subsidy_not_carried: the price date changed"]
          : []),
      ],
    );
    mockDb.quotations.unshift(revision);
    recordQuotationEvent(quotation, "quotation.revised", {
      revision_id: revision.id,
      version: revision.version,
    });
    mockDb.quotationEvents.set(revision.id, [
      newMockEvent("quotation.created", { revises: quotation.version }),
    ]);
    mockDb.quotationWrites.set(replay.key, { body: replay.serialized, quotationId: revision.id });
    return HttpResponse.json({ data: revision }, { status: 201 });
  }),

  http.get(buildApiUrl("/quotations/:quotationId/versions"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const quotation = findQuotation(String(params.quotationId));
    if (quotation === undefined) {
      return errorResponse(404, "not_found", "No such quotation.");
    }
    const body: QuotationVersionsWire = {
      data: versionsOf(quotation).map((item) => toQuotationSummary(settle(item))),
    };
    return HttpResponse.json(body);
  }),

  http.get(buildApiUrl("/quotations/:quotationId/timeline"), async ({ params, request }) => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;

    const found = findQuotation(String(params.quotationId));
    if (found === undefined) {
      return errorResponse(404, "not_found", "No such quotation.");
    }
    const quotation = settle(found);
    const url = new URL(request.url);
    const limit = Math.min(
      MAX_LIMIT,
      Math.max(1, Number(url.searchParams.get("limit") ?? DEFAULT_LIMIT) || DEFAULT_LIMIT),
    );
    const cursorParam = url.searchParams.get("cursor");
    const offset = cursorParam === null ? 0 : decodeCursor(cursorParam);
    if (offset === null) {
      return validation({ cursor: "malformed cursor" });
    }
    const events = scenario === "empty" ? [] : [...quotationEventsOf(quotation)].sort(newestFirst);
    const hasMore = offset + limit < events.length;
    const body: TimelinePageWire = {
      data: events.slice(offset, offset + limit),
      meta: { limit, next_cursor: hasMore ? encodeCursor(offset + limit) : null },
    };
    return HttpResponse.json(body);
  }),

  http.delete(buildApiUrl("/quotations/:quotationId"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const key = request.headers.get("idempotency-key")?.trim() ?? "";
    if (key === "") {
      return errorResponse(
        400,
        "idempotency_key_required",
        "An Idempotency-Key header is required.",
      );
    }
    const raw: unknown = await request.json().catch(() => ({}));
    const serialized = JSON.stringify({ id: params.quotationId, body: raw });
    const replayed = mockDb.quotationDeletes.get(key);
    if (replayed !== undefined) {
      return replayed === serialized
        ? new HttpResponse(null, { status: 204 })
        : errorResponse(409, "idempotency_key_reused", "This Idempotency-Key was already used.");
    }
    const expected = z.object({ expected_status: z.string().optional() }).safeParse(raw).data;
    const draft = editableDraft(String(params.quotationId), expected?.expected_status);
    if (!draft.ok) return draft.response;

    const { quotation } = draft;
    voidApproval(quotation, "deleted");
    mockDb.quotations = mockDb.quotations.filter((item) => item.id !== quotation.id);
    const lead = leadOf(quotation);
    if (lead !== undefined) {
      recordLeadEvent(lead, "quotation.deleted", {
        quotation_id: quotation.id,
        version: quotation.version,
      });
    }
    mockDb.quotationDeletes.set(key, serialized);
    return new HttpResponse(null, { status: 204 });
  }),

  http.get(buildApiUrl("/public/q/:token"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const found = sharedQuotation(String(params.token));
    if (found === undefined) {
      return errorResponse(404, "not_found", "Unknown link.");
    }
    const quotation = settle(found);
    const body: PublicQuotationWire = {
      data: {
        quote_no: quotation.quote_no ?? "",
        version: quotation.version,
        status: quotation.status,
        sales_type: quotation.sales_type,
        seller: {
          legal_name: quotation.seller_gstin.legal_name,
          gstin: quotation.seller_gstin.gstin,
        },
        sent_at: quotation.sent_at,
        valid_until: quotation.valid_until,
        expired:
          quotation.status === "expired" ||
          (quotation.valid_until !== null && quotation.valid_until < today()),
        superseded: quotation.superseded_by !== null,
        totals: quotation.totals,
        line_count: quotation.lines.length,
        pdf_ready: quotation.pdf_state === "ready",
        // As the backend sends it since its PR 40: with its own mount prefix.
        pdf_url: `/api/v1/public/q/${String(params.token)}/pdf`,
        subsidy:
          quotation.subsidy == null
            ? null
            : {
                scheme: quotation.subsidy.scheme,
                subsidy: quotation.subsidy.subsidy,
                farmer_share: quotation.subsidy.farmer_share,
              },
      },
    };
    return HttpResponse.json(body);
  }),

  http.get(buildApiUrl("/public/q/:token/pdf"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const found = sharedQuotation(String(params.token));
    if (found === undefined) {
      return errorResponse(404, "not_found", "Unknown link.");
    }
    const quotation = settle(found);
    if (quotation.pdf_state !== "ready") {
      return errorResponse(409, "pdf_pending", "The PDF is not ready yet.");
    }
    // The customer's tap is the view: the first open moves a sent quotation to viewed.
    const now = new Date().toISOString();
    quotation.open_count += 1;
    quotation.viewed_at ??= now;
    if (quotation.status === "sent") {
      quotation.status = "viewed";
    }
    recordQuotationEvent(quotation, "quotation.viewed", { open_count: quotation.open_count });
    const filename = `${(quotation.quote_no ?? "quotation").replace(/\//g, "-")}-v${String(quotation.version)}.pdf`;
    // TODO(QUOT-012): the mock has no PDFs; the backend redirects to a signed storage URL.
    return new HttpResponse(null, {
      status: 302,
      headers: { Location: `https://files.polysil.example/quotations/${filename}` },
    });
  }),

  /** QUOT-013 · The list as a file. Before /quotations/:quotationId. */
  http.get(buildApiUrl("/quotations/export"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    return mockWorkbook(
      "quotations",
      ["Number", "Version", "Status", "Party", "Total"],
      mockDb.quotations.map((quotation) => [
        quotation.quote_no ?? "Draft",
        String(quotation.version),
        quotation.status,
        quotation.party.name,
        quotation.totals.total,
      ]),
      request,
    );
  }),

  http.get(buildApiUrl("/quotations/:quotationId"), async ({ params }) => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;

    const found = findQuotation(String(params.quotationId));
    if (found === undefined) {
      return errorResponse(404, "not_found", "No such quotation.");
    }
    const quotation = settle(found);
    if (scenario === "contract") {
      return HttpResponse.json({ data: { ...quotation, totals: null } });
    }
    return HttpResponse.json({ data: quotation });
  }),

  /** SUBS-024 · Staff only; a draft prints too (BE-057). */
  http.get(
    buildApiUrl("/quotations/:quotationId/subsidy-quotation.pdf"),
    async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      if (mockMeFor(readMockRole()).data.user_type !== "staff") {
        return errorResponse(403, "insufficient_permission", "The office prints this sheet.");
      }
      const quotation = mockDb.quotations.find((item) => item.id === params.quotationId);
      if (quotation === undefined) return errorResponse(404, "not_found", "No such quotation.");
      const scheme = quotation.subsidy?.scheme;
      if (scheme === undefined) {
        return errorResponse(422, "subsidy_missing", "This quotation has no subsidy saved.", {
          subsidy: "required",
        });
      }
      return mockSubsidyPrint(
        request,
        scheme,
        `${quotation.quote_no ?? "draft"}-v${String(quotation.version)}`,
      );
    },
  ),

  http.get(buildApiUrl("/quotations/:quotationId/pdf"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;

    const quotation = mockDb.quotations.find((item) => item.id === params.quotationId);
    if (quotation === undefined || quotation.status === "draft") {
      return errorResponse(404, "not_found", "A draft has no PDF.");
    }
    if (quotation.pdf_state === "pending") {
      return errorResponse(409, "pdf_pending", "The PDF is still being prepared.");
    }
    if (quotation.pdf_state === "failed") {
      return errorResponse(409, "pdf_failed", quotation.pdf_error ?? "The PDF could not be made.");
    }
    const filename = `${(quotation.quote_no ?? "quotation").replace(/\//g, "-")}-v${String(quotation.version)}.pdf`;
    const body: PdfLinkWire = {
      data: {
        // TODO(QUOT-003): the mock has no PDFs; the real link is a signed storage URL.
        url: `https://files.polysil.example/quotations/${filename}`,
        expires_at: new Date(Date.now() + PDF_LINK_MINUTES * 60 * 1000).toISOString(),
        filename,
      },
    };
    return HttpResponse.json(body);
  }),
];
