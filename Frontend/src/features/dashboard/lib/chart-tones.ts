import {
  SERIES_TONES,
  seriesTone,
  type ProportionSeriesTone,
  type ProportionTone,
} from "@/components/patterns/proportion-bar";
import type { LeadStage } from "@/features/leads/api/leads.schemas";

/**
 * RPT-001 · The dashboard's colours by meaning (the client's request of 3 Dec): a target's bar
 * says how the month stands, a pipeline stage how far a lead has come, and each system and
 * source has its own colour.
 */

/** Early stages cool, later ones warm, the outcomes in their status colours. */
export const STAGE_TONES: Readonly<Record<LeadStage, ProportionTone>> = {
  new: "blue",
  contacted: "teal",
  qualified: "violet",
  quoted: "amber",
  negotiation: "orange",
  won: "success",
  lost: "danger",
  merged: "neutral",
  dormant: "neutral",
};

/**
 * At or above this share of its target, a finished month counts as close, not behind. It picks
 * the colour only. The client kept 75% "for now" on 3 Dec 2026; change it here if they move it.
 */
export const CLOSE_TO_TARGET = 0.75;

export type TargetStanding = "met" | "close" | "behind" | "in_progress" | "no_target";

/** How a month stands against its target. The month still running is in progress, not behind. */
export function targetStanding(achieved: number, target: number, running: boolean): TargetStanding {
  if (target <= 0) return "no_target";
  if (achieved >= target) return "met";
  if (running) return "in_progress";
  return achieved / target >= CLOSE_TO_TARGET ? "close" : "behind";
}

export const STANDING_TONES: Readonly<Record<TargetStanding, ProportionTone>> = {
  met: "success",
  close: "warning",
  behind: "danger",
  in_progress: "info",
  no_target: "primary",
};

export const STANDING_LABELS: Readonly<Record<TargetStanding, string>> = {
  met: "Target met",
  close: `${String(CLOSE_TO_TARGET * 100)}% or more`,
  behind: "Behind",
  in_progress: "This month so far",
  no_target: "No target",
};

/** The well-known systems keep their colours; one an administrator adds takes a stable one. */
const KNOWN_SYSTEMS: Readonly<Record<string, ProportionSeriesTone>> = {
  drip: "teal",
  sprinkler: "blue",
  mini_sprinkler: "violet",
  automation: "amber",
  other: "slate",
};

/** The same code always lands on the same colour, whatever order the list comes in. */
function stableTone(code: string): ProportionSeriesTone {
  let hash = 0;
  for (const char of code) hash = (hash * 31 + char.charCodeAt(0)) % 997;
  return SERIES_TONES[hash % SERIES_TONES.length] ?? "teal";
}

export function systemTone(code: string): ProportionSeriesTone {
  return KNOWN_SYSTEMS[code] ?? stableTone(code);
}

/** Sources take the series colours in list order, so no two neighbours match. */
export function sourceTone(index: number): ProportionSeriesTone {
  return seriesTone(index);
}
