import type * as React from "react";

import { ProportionBar } from "@/components/patterns/proportion-bar";
import type { Measure, TargetMetric } from "@/features/targets/api/targets.schemas";
import { formatMeasure, formatShare, METRIC_LABELS } from "@/features/targets/lib/target-labels";
import { cn } from "@/lib/utils";

/* TGT-002, TGT-003 · How a target and what was achieved read, on a card or in a row. */

/** Achieved, read out as "not available" when withheld. */
export function Achieved({
  metric,
  measure,
}: {
  metric: TargetMetric;
  measure: Measure;
}): React.ReactNode {
  return measure.achieved === null ? (
    <>
      <span aria-hidden className="text-muted-foreground">
        —
      </span>
      <span className="sr-only">Not available to you</span>
    </>
  ) : (
    formatMeasure(metric, measure.achieved)
  );
}

export function progressOf(measure: Measure): { value: number; done: boolean } | null {
  if (measure.pct === null) return null;
  const pct = Number(measure.pct);
  return { value: pct, done: pct >= 100 };
}

export function CompactMeasure({
  metric,
  measure,
}: {
  metric: TargetMetric;
  measure: Measure;
}): React.JSX.Element {
  const progress = progressOf(measure);
  const target = measure.target === null || Number(measure.target) === 0 ? null : measure.target;
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{METRIC_LABELS[metric]}</dt>
      <dd className="text-sm text-foreground tabular-nums">
        <Achieved metric={metric} measure={measure} />
        <span className="text-muted-foreground">
          {target === null ? " · no target" : ` of ${formatMeasure(metric, target)}`}
        </span>
      </dd>
      {progress === null ? null : (
        <dd
          className={cn(
            "flex items-center gap-2 text-xs tabular-nums",
            progress.done ? "text-success" : "text-muted-foreground",
          )}
        >
          <ProportionBar
            value={progress.value}
            max={100}
            tone={progress.done ? "success" : "primary"}
            className="h-1.5"
          />
          {formatShare(measure.pct ?? "0")}
        </dd>
      )}
    </div>
  );
}
