import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ProportionBar, seriesTone } from "./proportion-bar";

/** The bar is decorative (aria-hidden), so its parts are found by their slot. */
function slotOf(root: HTMLElement, slot: "fill" | "marker"): Element | null {
  return root.querySelector(`[data-slot="${slot}"]`);
}

function fillOf(root: HTMLElement): Element | null {
  return slotOf(root, "fill");
}

describe("[RPT-001] ProportionBar", () => {
  it("fills in the tone's colour and grows in on load", () => {
    const { container } = render(<ProportionBar value={30} max={60} tone="violet" marker={40} />);
    const fill = fillOf(container);
    expect(fill).toHaveAttribute("width", "50");
    expect(fill).toHaveClass("fill-tag-violet", "chart-grow-x");
    expect(slotOf(container, "marker")).toHaveClass("chart-fade-in");
  });

  it("stays still when asked not to animate", () => {
    const { container } = render(<ProportionBar value={1} max={2} animated={false} />);
    expect(fillOf(container)).not.toHaveClass("chart-grow-x");
    expect(fillOf(container)).toHaveClass("fill-primary");
  });

  it("wraps the series colours round", () => {
    expect(seriesTone(0)).toBe("teal");
    expect(seriesTone(9)).toBe("blue");
  });
});
