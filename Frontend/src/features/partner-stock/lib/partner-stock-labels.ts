import type { BadgeVariant } from "@/components/ui/badge";
import type {
  PartnerMovementKind,
  PartnerRecordableKind,
} from "@/features/partner-stock/api/partner-stock.schemas";

/** CHNL-009 · What each movement on a partner's books is, in words. */
export const PARTNER_MOVEMENT_LABELS: Readonly<Record<PartnerMovementKind, string>> = {
  receipt: "Received from Polysil",
  receipt_void: "Dispatch undone",
  sale: "Sold or used",
  adjustment: "Correction",
};

export const PARTNER_MOVEMENT_BADGE: Readonly<Record<PartnerMovementKind, BadgeVariant>> = {
  receipt: "success",
  receipt_void: "neutral",
  sale: "info",
  adjustment: "warning",
};

/** CHNL-010 · The two things a partner records by hand. */
export const PARTNER_RECORDABLE_LABELS: Readonly<Record<PartnerRecordableKind, string>> = {
  sale: "Sold or used",
  adjustment: "Correction",
};
