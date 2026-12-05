import { describe, expect, it } from "vitest";

import type { Threshold } from "@/features/approvals/api/approvals.schemas";

import {
  boundsFor,
  boundsHint,
  formatLimit,
  ladderFor,
  mayBeUnlimited,
  outOfBounds,
  overrideTerritories,
} from "./approval-limits";

const RAJKOT = { id: "t-rajkot", name: "Rajkot", level: "district" };

function row(
  docType: Threshold["docType"],
  role: string,
  maxAmount: string | null,
  territory: Threshold["territory"] = null,
): Threshold {
  return { docType, role, territory, maxAmount, unit: docType === "sales_order" ? "inr" : "pct" };
}

const ROWS: Threshold[] = [
  row("sales_order", "district_manager", "100000.00"),
  row("sales_order", "state_manager", "500000.00"),
  row("sales_order", "regional_manager", "2500000.00"),
  row("sales_order", "md_ceo", null),
  row("sales_order", "district_manager", "150000.00", RAJKOT),
  row("quotation", "field_officer", "5.00"),
  row("quotation", "district_manager", "10.00"),
];

describe("[APPR-002] approval limit ladders", () => {
  it("orders each ladder by level, company-wide or a territory's own, with missing rows", () => {
    const orders = ladderFor(ROWS, "sales_order", null);
    expect(orders.map((step) => [step.role, step.row?.maxAmount ?? "none"])).toEqual([
      ["district_manager", "100000.00"],
      ["state_manager", "500000.00"],
      ["regional_manager", "2500000.00"],
      ["md_ceo", "none"],
    ]);
    // A refund keeps the three managers (FS-094 changed only the sales order's ladder).
    expect(ladderFor(ROWS, "complaint", null).map((step) => step.role)).toEqual([
      "district_manager",
      "state_manager",
      "regional_manager",
    ]);
    expect(ladderFor(ROWS, "sales_order", RAJKOT.id)[0]?.row?.maxAmount).toBe("150000.00");
    expect(ladderFor(ROWS, "quotation", null).map((step) => step.row === null)).toEqual([
      false,
      false,
      true,
      true,
      true,
    ]);
    expect(overrideTerritories(ROWS, "sales_order")).toEqual([RAJKOT]);
    expect(overrideTerritories(ROWS, "quotation")).toEqual([]);
  });

  it("keeps each level between its neighbours, and says so in words", () => {
    const orders = ladderFor(ROWS, "sales_order", null);
    const state = boundsFor(orders, "state_manager");
    expect(state).toEqual({ above: 100000, under: 2500000 });
    expect(boundsFor(orders, "district_manager")).toEqual({ above: null, under: 500000 });
    expect(outOfBounds(90000, state, "inr")).toBe("Must be above ₹1,00,000, the level below");
    expect(outOfBounds(600000, boundsFor(orders, "district_manager"), "inr")).toBe(
      "Must be under ₹5,00,000, the level above",
    );
    expect(outOfBounds(200000, state, "inr")).toBeNull();
    expect(boundsHint(state, "inr")).toBe(
      "Above ₹1,00,000 and under ₹25,00,000, to keep each level above the one below.",
    );
    expect(boundsHint({ above: null, under: null }, "pct")).toBeNull();
  });

  it("lets only the top of a ladder go without a limit", () => {
    // FS-094 · A sales order's top is the MD / CEO; a refund's is still the Regional Manager.
    expect(mayBeUnlimited("sales_order", "md_ceo")).toBe(true);
    expect(mayBeUnlimited("sales_order", "regional_manager")).toBe(false);
    expect(mayBeUnlimited("sales_order", "state_manager")).toBe(false);
    expect(mayBeUnlimited("complaint", "regional_manager")).toBe(true);
    expect(mayBeUnlimited("quotation", "admin_sales")).toBe(true);
    expect(mayBeUnlimited("quotation", "regional_manager")).toBe(false);
    expect(formatLimit("100000.00", "inr")).toBe("Up to ₹1,00,000");
    expect(formatLimit("12.50", "pct")).toBe("Up to 12.5%");
    expect(formatLimit(null, "pct")).toBe("No limit");
  });
});

describe("[APPR-003] the industrial order ladder (FS-089)", () => {
  const industrial: Threshold[] = [
    { ...row("industrial_order", "state_manager", "500000.00"), unit: "inr" },
    { ...row("industrial_order", "regional_manager", "2500000.00"), unit: "inr" },
    { ...row("industrial_order", "md_ceo", null), unit: "inr" },
  ];

  it("climbs State Manager, Regional Manager, then the MD / CEO, with no District Manager", () => {
    const ladder = ladderFor([...ROWS, ...industrial], "industrial_order", null);
    expect(ladder.map((step) => [step.role, step.row?.maxAmount ?? "none"])).toEqual([
      ["state_manager", "500000.00"],
      ["regional_manager", "2500000.00"],
      ["md_ceo", "none"],
    ]);
    expect(boundsFor(ladder, "regional_manager")).toEqual({ above: 500_000, under: null });
  });

  it("lets only the MD / CEO have no limit", () => {
    expect(mayBeUnlimited("industrial_order", "md_ceo")).toBe(true);
    expect(mayBeUnlimited("industrial_order", "regional_manager")).toBe(false);
  });
});
