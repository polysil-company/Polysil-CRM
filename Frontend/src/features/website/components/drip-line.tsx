import { useId } from "react";
import type * as React from "react";

import { cn } from "@/lib/utils";

/**
 * SITE-001 · The website's signature: a drip lateral drawn across the page, a pipe with emitters
 * at even spacing, the way a field looks from above. It divides sections where another site would
 * draw a plain rule. Decorative; colour comes from `currentColor` (teal by default).
 */
export function DripLine({ className }: { className?: string }): React.JSX.Element {
  const pattern = useId();
  return (
    <svg
      aria-hidden="true"
      className={cn("h-3 w-full text-primary", className)}
      preserveAspectRatio="none"
    >
      <defs>
        <pattern id={pattern} width={28} height={12} patternUnits="userSpaceOnUse">
          <circle cx={14} cy={6} r={2.5} fill="currentColor" />
        </pattern>
      </defs>
      <line
        x1="0"
        x2="100%"
        y1={6}
        y2={6}
        stroke="currentColor"
        strokeOpacity={0.35}
        strokeWidth={2}
      />
      <rect width="100%" height={12} fill={`url(#${pattern})`} />
    </svg>
  );
}
