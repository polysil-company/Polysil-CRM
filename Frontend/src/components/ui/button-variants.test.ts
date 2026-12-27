import { describe, expect, it } from "vitest";

import { buttonVariants } from "./button-variants";

const VARIANTS = ["primary", "secondary", "outline", "ghost", "destructive", "link"] as const;

/** The classes that set the border's colour at rest. */
function borderColours(classes: string): string[] {
  return classes.split(/\s+/).filter((name) => /^border-(?!\d)/.test(name));
}

describe("[DS-001] buttonVariants on a link", () => {
  it.each(VARIANTS)("gives %s one border colour, so nothing has to settle a clash", (variant) => {
    expect(borderColours(buttonVariants({ variant }))).toEqual([
      variant === "outline" ? "border-border" : "border-transparent",
    ]);
  });
});
