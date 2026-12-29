import type { BadgeVariant } from "@/components/ui/badge";
import type { LeadStage } from "@/features/leads/api/leads.schemas";
import type {
  PdfState,
  QuotationStatus,
  SalesType,
  TaxTreatment,
} from "@/features/quotations/api/quotations.schemas";
import { EMPTY_VALUE, formatInr, formatNumber } from "@/lib/format";

export const QUOTATION_STATUS_LABELS: Readonly<Record<QuotationStatus, string>> = {
  draft: "Draft",
  sent: "Sent",
  viewed: "Viewed",
  negotiation: "Negotiation",
  accepted: "Accepted",
  rejected: "Rejected",
  expired: "Expired",
};

/** The label always travels with the colour, so colour is never the only signal. */
export const QUOTATION_STATUS_BADGE: Readonly<Record<QuotationStatus, BadgeVariant>> = {
  draft: "neutral",
  sent: "info",
  viewed: "primary",
  negotiation: "warning",
  accepted: "success",
  rejected: "danger",
  expired: "outline",
};

export const SALES_TYPE_LABELS: Readonly<Record<SalesType, string>> = {
  commercial: "Commercial",
  industrial: "Industrial",
  export: "Export",
  subsidised: "Subsidised",
  marketing: "Marketing",
  sample: "Sample",
};

/** SO-010 · How a document is taxed, in words. */
export const TAX_TREATMENT_LABELS: Readonly<Record<TaxTreatment, string>> = {
  domestic: "Domestic GST",
  export_lut: "Export under a LUT, no IGST",
  export_igst: "Export with IGST",
};

export const PDF_STATE_LABELS: Readonly<Record<PdfState, string>> = {
  pending: "Preparing the PDF…",
  ready: "PDF ready",
  failed: "The PDF couldn't be made",
};

/** "QT/GJ/2026-27/00001", or "Draft" — a draft has no number until it is sent. */
export function quotationNumber(quotation: { quoteNo: string | null }): string {
  return quotation.quoteNo ?? "Draft";
}

/** "QT/GJ/2026-27/00001 · v2": the version shows only once there is more than one. */
export function quotationTitle(quotation: { quoteNo: string | null; version: number }): string {
  const number = quotationNumber(quotation);
  return quotation.version > 1 ? `${number} · v${String(quotation.version)}` : number;
}

/** "2.50" → "2.5", "18" → "18": trailing zeros go only after a decimal point. */
function trimFraction(text: string): string {
  return text.includes(".") ? text.replace(/\.?0+$/, "") : text;
}

/**
 * "10.000" → "10%", "2.500" → "2.5%", "0.000" → "0%". Rates arrive as decimal strings at three
 * places; this is for display only, never for arithmetic.
 */
export function formatRate(rate: string): string {
  const value = Number(rate);
  if (!Number.isFinite(value)) {
    return EMPTY_VALUE;
  }
  return `${trimFraction(formatNumber(value, Number.isInteger(value) ? 0 : 2))}%`;
}

/** "18.000" → "18", "2.500" → "2.5": a quantity without trailing zeros. */
export function formatQuantity(qty: string): string {
  const value = Number(qty);
  return Number.isFinite(value)
    ? trimFraction(formatNumber(value, Number.isInteger(value) ? 0 : 3))
    : EMPTY_VALUE;
}

export interface QuotationWarning {
  readonly code: string;
  readonly message: string;
}

/**
 * Each warning is "code: sentence". Split on the first colon: the code decides nothing on
 * screen yet, the sentence is shown. A warning without a code is shown whole.
 */
export function parseWarnings(warnings: readonly string[]): QuotationWarning[] {
  return warnings.map((warning) => {
    const colon = warning.indexOf(":");
    if (colon <= 0) {
      return { code: "", message: warning.trim() };
    }
    const message = warning.slice(colon + 1).trim();
    return {
      code: warning.slice(0, colon).trim(),
      message:
        message === "" ? warning.trim() : `${message.charAt(0).toUpperCase()}${message.slice(1)}`,
    };
  });
}

/** SUBS-023 · What a save from a subsidy application said about the subsidy, in sentences. */
export interface ApplicationSubsidyNotes {
  /** Why the draft was saved without its subsidy; null when it has one. */
  readonly notFilled: string | null;
  /** The figures aren't the application's; null when they are. */
  readonly differs: string | null;
}

const NOT_FILLED = "subsidy_not_filled";
const DIFFERS = "subsidy_differs_from_application";

/** The warnings `applicationSubsidyNotes` reads, which the screens say in their own places. */
export function isApplicationWarning(code: string): boolean {
  return code === NOT_FILLED || code === DIFFERS;
}

/** SUBS-023 · The two warnings of a save from an application; null when it sent neither. */
export function applicationSubsidyNotes(
  warnings: readonly string[],
): ApplicationSubsidyNotes | null {
  const parsed = parseWarnings(warnings);
  const said = (code: string): string | null =>
    parsed.find((warning) => warning.code === code)?.message ?? null;
  const notes = { notFilled: said(NOT_FILLED), differs: said(DIFFERS) };
  return notes.notFilled === null && notes.differs === null ? null : notes;
}

/**
 * Why a lead cannot get a new quotation, or null when it can. The backend allows qualified,
 * quoted, negotiation and won leads (a second unit on a deal already won) and answers
 * `lead_not_qualified` or `lead_not_open` otherwise; the button says so before anyone tries.
 */
export function quotationBlockedReason(stage: LeadStage): string | null {
  switch (stage) {
    case "qualified":
    case "quoted":
    case "negotiation":
    case "won":
      return null;
    case "new":
    case "contacted":
      return "Qualify the lead first";
    case "lost":
      return "Reopen the lead first";
    case "merged":
      return "Quote the lead it was merged into";
    case "dormant":
      return "The lead is dormant";
  }
}

/**
 * QUOT-015 · "Changed from HSN 12%" on a line whose GST slab was picked over its HSN's, so a
 * reader sees the rate isn't the product's own; null otherwise.
 */
export function gstChangeNote(line: {
  readonly gstSlab: string;
  readonly hsnSlab: string;
  readonly gstSlabChosen: boolean;
}): string | null {
  return line.gstSlabChosen && Number(line.gstSlab) !== Number(line.hsnSlab)
    ? `Changed from HSN ${formatRate(line.hsnSlab)}`
    : null;
}

/**
 * QUOT-015, QUOT-016 · What each charge is called, as the printed quotation and order call it
 * (FS-088), and what its GST is when no slab is picked. Freight prints as "Transportation".
 */
export const CHARGE_LABELS = {
  freight: {
    name: "Transportation",
    defaultSlab: "Highest of the items",
    defaultNote: "highest of the items",
  },
  installation: {
    name: "Installation charges",
    defaultSlab: "18% (a service)",
    defaultNote: "the service rate",
  },
  fittings: {
    name: "Fittings material charges",
    defaultSlab: "Highest of the items",
    defaultNote: "highest of the items",
  },
} as const satisfies Record<
  string,
  { readonly name: string; readonly defaultSlab: string; readonly defaultNote: string }
>;

/** QUOT-015, QUOT-016 · The totals row for a charge: "Installation charges (GST 18%)". */
export function chargeLabel(
  kind: keyof typeof CHARGE_LABELS,
  charge: { readonly gstSlab: string },
): string {
  return `${CHARGE_LABELS[kind].name} (GST ${formatRate(charge.gstSlab)})`;
}

/** QUOT-015, QUOT-016 · A saved charge, as the totals print it. */
interface SavedCharge {
  readonly amount: string;
  readonly gstSlab: string;
}

/**
 * QUOT-015, QUOT-016 · The totals rows for a document's charges, in print order: one per charge
 * it carries, labelled with its GST. Charges are taxed inside the taxable value. QUOT-014 · A
 * subsidised document's charge is its calculation's, never typed (BE-062), so its row says so.
 */
export function chargeTotalRows(
  document: {
    readonly freight: SavedCharge | null;
    readonly installation: SavedCharge | null;
    readonly fittings: SavedCharge | null;
  },
  subsidised: boolean,
): {
  readonly kind: keyof typeof CHARGE_LABELS;
  readonly label: string;
  readonly amount: string;
  readonly note?: string;
}[] {
  return (["freight", "installation", "fittings"] as const).flatMap((kind) => {
    const charge = document[kind];
    return charge === null
      ? []
      : [
          {
            kind,
            label: chargeLabel(kind, charge),
            amount: charge.amount,
            ...(subsidised ? { note: "From the subsidy calculation" } : {}),
          },
        ];
  });
}

/**
 * QUOT-014, SUBS-023 · Why a subsidised document's total looks low while it is being built: the
 * preview never has the installation, which each save takes from the subsidy calculation (BE-062).
 * Null when there is none to add.
 */
export function installationToCome(from: {
  /** The installation already on the saved quotation or order. */
  readonly saved?: SavedCharge | null;
  /** The application's installation, in rupees a hectare; null when it has none. */
  readonly ratePerHa?: string | null;
}): string | null {
  if (from.saved != null) {
    return `This total is without installation: ${formatInr(from.saved.amount, { paise: true })} and its GST, from the subsidy calculation. Saving keeps it.`;
  }
  return Number(from.ratePerHa ?? "0") > 0
    ? "This total is without installation. It is added, with its GST, when the subsidy is saved."
    : null;
}
