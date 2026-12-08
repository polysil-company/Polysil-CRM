import type * as React from "react";

import { cn } from "@/lib/utils";

/**
 * SITE-001 · A numbered overline, like a callout on an engineering drawing: `01 — Vision`.
 * The number is in the mono face; the label in small capitals.
 */
export function Overline({
  index,
  label,
  className,
}: {
  /** 1-based; shown as two digits. Null leaves the number out. */
  index: number | null;
  label: string;
  className?: string;
}): React.JSX.Element {
  return (
    <p
      className={cn(
        "flex items-center gap-2 text-2xs font-medium tracking-wider text-primary-text uppercase",
        className,
      )}
    >
      {index === null ? null : (
        <>
          <span className="font-mono tabular-nums">{String(index).padStart(2, "0")}</span>
          <span aria-hidden="true" className="h-px w-6 bg-current" />
        </>
      )}
      <span>{label}</span>
    </p>
  );
}

export interface SectionHeadingProps {
  index: number | null;
  overline: string;
  title: string;
  /** One or two sentences under the title. */
  intro?: string | null | undefined;
  /** The heading's level: 1 on a page of its own, 2 for a section within one. */
  level?: 1 | 2;
  /** The heading's id, for a section's `aria-labelledby`. */
  id?: string;
  className?: string;
}

/** SITE-001 · A section's heading: the numbered overline, the display title and a short intro. */
export function SectionHeading({
  index,
  overline,
  title,
  intro,
  level = 2,
  id,
  className,
}: SectionHeadingProps): React.JSX.Element {
  const Heading = level === 1 ? "h1" : "h2";
  return (
    <div className={cn("flex max-w-2xl flex-col gap-3", className)}>
      <Overline index={index} label={overline} />
      <Heading
        id={id}
        className={cn(
          "font-display font-semibold text-balance text-foreground font-stretch-semi-expanded",
          level === 1 ? "text-3xl md:text-4xl" : "text-2xl md:text-3xl",
        )}
      >
        {title}
      </Heading>
      {intro === undefined || intro === null || intro === "" ? null : (
        <p className="text-md text-pretty text-muted-foreground">{intro}</p>
      )}
    </div>
  );
}
