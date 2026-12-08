import type * as React from "react";

import { cn } from "@/lib/utils";

/** Splits plain text into paragraphs at blank lines; single line breaks stay inside one. */
export function paragraphsOf(text: string | null): string[] {
  if (text === null) return [];
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.trim())
    .filter((paragraph) => paragraph !== "");
}

/**
 * SITE-004 · An item's detail as the admin typed it: plain text, a blank line between
 * paragraphs. Never HTML, so nothing typed in the admin tab can run on the website.
 */
export function RichText({
  text,
  className,
}: {
  text: string | null;
  className?: string;
}): React.JSX.Element | null {
  const paragraphs = paragraphsOf(text);
  if (paragraphs.length === 0) return null;
  return (
    <div className={cn("flex flex-col gap-3 text-pretty whitespace-pre-line", className)}>
      {paragraphs.map((paragraph, index) => (
        // Paragraphs have no id of their own and never reorder within one render.
        <p key={index}>{paragraph}</p>
      ))}
    </div>
  );
}
