import type * as React from "react";

import { cn } from "@/lib/utils";

/**
 * What the fill means. The status tones say how something stands (on target, close, behind);
 * the series tones tell rows apart where none is better than another (irrigation systems,
 * lead sources). Identity never rests on colour alone: the row's label and figure say it.
 */
export type ProportionTone =
  "primary" | "success" | "warning" | "danger" | "info" | "neutral" | ProportionSeriesTone;

export type ProportionSeriesTone =
  "teal" | "blue" | "violet" | "amber" | "rose" | "orange" | "lime" | "slate";

const fillClasses: Readonly<Record<ProportionTone, string>> = {
  primary: "fill-primary",
  success: "fill-success",
  warning: "fill-warning",
  danger: "fill-danger",
  info: "fill-info",
  neutral: "fill-tag-slate",
  teal: "fill-tag-teal",
  blue: "fill-tag-blue",
  violet: "fill-tag-violet",
  amber: "fill-tag-amber",
  rose: "fill-tag-rose",
  orange: "fill-tag-orange",
  lime: "fill-tag-lime",
  slate: "fill-tag-slate",
};

/** The series colours in the order rows take them: distinct neighbours first. */
export const SERIES_TONES: readonly ProportionSeriesTone[] = [
  "teal",
  "blue",
  "violet",
  "amber",
  "rose",
  "orange",
  "lime",
  "slate",
];

/** The series colour for the row at `index`, wrapping round. */
export function seriesTone(index: number): ProportionSeriesTone {
  return SERIES_TONES[index % SERIES_TONES.length] ?? "teal";
}

export interface ProportionBarProps {
  value: number;
  max: number;
  tone?: ProportionTone;
  /** A mark on the same scale as `value`, such as a target: a thin line across the bar. */
  marker?: number;
  /**
   * The fill grows in from zero when the bar first shows (RPT-001). Put `chart-stagger` on the
   * list of rows to let them enter one after another. Off under reduced motion.
   */
  animated?: boolean;
  className?: string;
}

/** Percent of the track, kept between 0 and 100. */
function share(value: number, max: number): number {
  return max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
}

/**
 * A thin horizontal share bar. Decorative — always show the number it
 * represents (and the marker's) as text next to it.
 */
export function ProportionBar({
  value,
  max,
  tone = "primary",
  marker,
  animated = true,
  className,
}: ProportionBarProps): React.JSX.Element {
  const percent = share(value, max);
  // Kept off the very ends, where the rounded track would clip half the line.
  const markerAt = marker === undefined ? null : Math.min(99, Math.max(1, share(marker, max)));

  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 100 8"
      preserveAspectRatio="none"
      className={cn("h-2 w-full overflow-hidden rounded-full", className)}
    >
      <rect width="100" height="8" className="fill-accent-strong" />
      <rect
        data-slot="fill"
        width={percent}
        height="8"
        className={cn(fillClasses[tone], animated && "chart-grow-x")}
      />
      {markerAt === null ? null : (
        <g data-slot="marker" className={animated ? "chart-fade-in" : undefined}>
          {/* A ring of the card's colour keeps the line apart from the fill it crosses. */}
          <line
            x1={markerAt}
            x2={markerAt}
            y1="0"
            y2="8"
            strokeWidth={4}
            vectorEffect="non-scaling-stroke"
            className="stroke-card"
          />
          <line
            x1={markerAt}
            x2={markerAt}
            y1="0"
            y2="8"
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
            className="stroke-foreground"
          />
        </g>
      )}
    </svg>
  );
}
