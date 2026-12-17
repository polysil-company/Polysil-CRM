import type { Lead, WinRequestVia } from "@/features/leads/api/leads.schemas";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError } from "@/lib/api/errors";

/**
 * LEAD-021 · A partner's lead that staff marked won waits for the partner (FS-105). These
 * helpers say what the screens show while it waits, and explain the backend's refusals.
 */

/** How the request came about, as the banner says it. */
export const WIN_REQUEST_VIA_LABELS: Readonly<Record<WinRequestVia, string>> = {
  stage_change: "marked won",
  quotation: "a quotation was accepted",
  subsidy_application: "a subsidy application was started",
};

/** Whether the lead waits for its partner to confirm a win. */
export function isWaitingForPartner(lead: Pick<Lead, "winRequest" | "winPending">): boolean {
  return lead.winRequest !== null || lead.winPending;
}

/**
 * Whether staff marking this lead won asks its partner first: a dealer's or distributor's lead
 * that is not a dealership inquiry. A partner marking its own lead won wins it at once.
 */
export function winNeedsPartner(
  lead: Pick<Lead, "channelPartner" | "type">,
  readerIsStaff: boolean,
): boolean {
  return readerIsStaff && lead.channelPartner !== null && lead.type !== "dealership";
}

export interface WinRefusal {
  readonly title: string;
  readonly description: string;
  /** The request on screen is out of date: the lead refetches and the dialog closes. */
  readonly stale: boolean;
  /** The decline's reason is the problem: shown on the field. */
  readonly remark: boolean;
}

/** The backend's answers to confirm, decline and withdraw, in words people can act on. */
export function winRequestRefusal(error: unknown): WinRefusal {
  if (isApiError(error)) {
    switch (error.code) {
      case "no_win_request":
        return {
          title: "Nothing is waiting",
          description:
            "The win request was already answered or taken back. The lead now shows the latest.",
          stale: true,
          remark: false,
        };
      case "win_request_changed":
        return {
          title: "The request has changed",
          description:
            "It was taken back or asked again since you opened the lead. Check the latest and answer again.",
          stale: true,
          remark: false,
        };
      case "remark_required":
        return {
          title: "Say why it is not won",
          description: "A reason is needed, so the staff who asked know what happened.",
          stale: false,
          remark: true,
        };
      case "win_confirm_partner_only":
        return {
          title: "Only the partner can answer",
          description:
            "The dealer or distributor on the lead confirms the win. Staff can withdraw it.",
          stale: false,
          remark: false,
        };
      default:
        break;
    }
  }
  const view = toUserFacingError(error);
  return { title: view.title, description: view.description, stale: false, remark: false };
}

/** A refusal while the lead waits (delete, inquiry type, merge): null for any other error. */
export function waitingRefusal(error: unknown): { title: string; description: string } | null {
  if (!isApiError(error)) return null;
  if (error.code === "win_request_open" || error.code === "merge_win_pending") {
    return {
      title: "Waiting for the partner",
      description:
        "This lead waits for its partner to confirm the win. Withdraw the request, or wait for their answer, first.",
    };
  }
  return null;
}
