import { describe, expect, it } from "vitest";

import type { FillResult } from "@/features/subsidy/api/boq-templates.schemas";
import type { SystemConfig } from "@/features/subsidy/api/subsidy.schemas";

import {
  draftFromTemplate,
  draftProblems,
  draftToRequest,
  mapServerFields,
  moveRow,
  type DraftRow,
} from "./boq-template-draft";
import { emptyDraft, planCalculation, type CalculatorDraft } from "./calculator-draft";
import {
  applyFill,
  areasChangedSinceFill,
  fillAreas,
  fillBanners,
  fillSourceText,
  hasTypedLines,
  tidyRate,
} from "./template-fill";

const DRIP: SystemConfig = {
  systemType: "drip",
  hasHeadUnit: true,
  supportsGroup: true,
  cropCountMax: 3,
  formulaVersion: "v1",
  sprinklerAreas: null,
  inputs: [],
  unknownInputs: [],
  spacingLabels: [],
};

function withAreas(areas: readonly string[], group = ""): CalculatorDraft {
  const base = emptyDraft("drip");
  const [first] = base.crops;
  if (first === undefined) throw new Error("No crop");
  return {
    ...base,
    groupTotalArea: group,
    crops: areas.map((area, index) => ({
      ...first,
      key: `crop-${String(index)}`,
      area,
      lateralSpacing: "1.2",
    })),
  };
}

const PRODUCT = "00009707-0000-4000-8000-000000000067";

const FILL: FillResult = {
  template: { id: "t-1", name: "Drip 16 mm", version: 3 },
  scheme: { code: "GGRC", systemType: "drip" },
  headLines: [
    {
      rowId: "r-1",
      productId: PRODUCT,
      description: "SCREEN FILTER",
      uom: "NOS",
      rate: "4850.0000",
      qty: "1",
      qtyKind: "fixed",
      priceListId: "pl-1",
    },
  ],
  crops: [
    {
      area: "1.610",
      lines: [
        {
          rowId: "r-2",
          productId: PRODUCT,
          description: "PVC ELBOW",
          uom: "NOS",
          rate: null,
          qty: null,
          qtyKind: "typed",
          priceListId: null,
        },
      ],
    },
  ],
  priceLists: [{ id: "pl-1", name: "GJ 2026-27", salesType: null, provisional: true }],
  warnings: [
    {
      code: "no_rate",
      message: "x",
      path: "crops[0].lines[0].rate",
      rowId: "r-2",
      reason: null,
    },
    {
      code: "provisional_rate",
      message: "x",
      path: "head_lines[0].rate",
      rowId: "r-1",
      reason: null,
    },
    {
      code: "row_skipped",
      message: "BALL VALVE is no longer sold, so it was left out.",
      path: null,
      rowId: "r-9",
      reason: "inactive",
    },
    { code: "template_other_state", message: "x", path: null, rowId: null, reason: null },
  ],
};

describe("[SUBS-021] Start from template: filling the calculator", () => {
  it("takes the areas only when every crop has one, with the group area when given", () => {
    expect(fillAreas(withAreas(["1.61", ""]), DRIP)).toBeNull();
    expect(fillAreas(withAreas(["1.61", "1.2"], "4"), DRIP)).toEqual({
      crops: [{ area: "1.61" }, { area: "1.2" }],
      groupTotalArea: "4",
    });
    expect(fillAreas(withAreas(["1.6125"]), DRIP)).toBeNull();
  });

  it("keeps a null rate or quantity blank, never 0, and blocks the calculation until typed", () => {
    const draft = withAreas(["1.61"]);
    const areas = fillAreas(draft, DRIP);
    if (areas === null) throw new Error("No areas");
    const filled = applyFill(draft, FILL, areas, DRIP);
    const line = filled.crops[0]?.lines[0];
    expect(line).toMatchObject({ rate: "", qty: "", productId: PRODUCT });
    // The blank rate's own problem says to type it; no second note.
    expect(line?.notes).toBeUndefined();
    expect(filled.headLines[0]?.notes).toEqual([{ field: "rate", text: "Provisional rate" }]);
    expect(filled.filledFrom).toMatchObject({ templateId: "t-1", templateName: "Drip 16 mm" });

    const plan = planCalculation(filled, DRIP);
    expect(plan.request).toBeNull();
    expect(plan.problems).toMatchObject({
      "crops[0].lines[0].rate": "No rate on the price list. Type it.",
      "crops[0].lines[0].qty": "Type the quantity.",
    });

    const typed: CalculatorDraft = {
      ...filled,
      crops: filled.crops.map((crop) => ({
        ...crop,
        lines: crop.lines.map((item) => ({ ...item, rate: "12.5", qty: "4" })),
      })),
    };
    const ready = planCalculation(typed, DRIP);
    // A four-decimal rate is taken, and the product goes along.
    expect(ready.request?.head_lines?.[0]).toEqual({
      description: "SCREEN FILTER",
      uom: "NOS",
      rate: "4850.00",
      qty: "1",
      product_id: PRODUCT,
    });
  });

  it("tidies a four-decimal rate without losing paise", () => {
    expect(tidyRate("4850.0000")).toBe("4850.00");
    expect(tidyRate("15.2500")).toBe("15.25");
    expect(tidyRate("1.2345")).toBe("1.2345");
    expect(tidyRate("7")).toBe("7");
  });

  it("shows the once-only warnings above the lines, a skipped row by its product", () => {
    expect(fillBanners(FILL)).toEqual([
      "BALL VALVE is no longer sold, so it was left out.",
      "This template is for another state",
    ]);
  });

  it("knows when the areas changed since the fill, and when lines were typed", () => {
    const draft = withAreas(["1.61"]);
    expect(hasTypedLines(draft, DRIP)).toBe(false);
    const areas = fillAreas(draft, DRIP);
    if (areas === null) throw new Error("No areas");
    const filled = applyFill(draft, FILL, areas, DRIP);
    expect(hasTypedLines(filled, DRIP)).toBe(true);
    expect(areasChangedSinceFill(filled, DRIP)).toBe(false);
    const moved = { ...filled, crops: filled.crops.map((crop) => ({ ...crop, area: "2" })) };
    expect(areasChangedSinceFill(moved, DRIP)).toBe(true);
    expect(areasChangedSinceFill({ ...filled, groupTotalArea: "3" }, DRIP)).toBe(true);
  });

  it("names the template and the price lists its rates came from", () => {
    expect(fillSourceText(FILL)).toBe(
      `From ${FILL.template.name}. Rates from GJ 2026-27 (provisional).`,
    );
    const general = { id: "pl-2", name: "General 2026", salesType: "farmer", provisional: false };
    expect(fillSourceText({ ...FILL, priceLists: [...FILL.priceLists, general] })).toBe(
      `From ${FILL.template.name}. Rates from GJ 2026-27 (provisional), General 2026.`,
    );
    expect(fillSourceText({ ...FILL, priceLists: [] })).toBe(`From ${FILL.template.name}.`);
  });
});

function row(key: string, overrides: Partial<DraftRow> = {}): DraftRow {
  return {
    key,
    product: {
      id: PRODUCT,
      description: "INLINE DRIPPER",
      uom: "NOS",
      decimals: 0,
      quotationCategory: "field",
      active: true,
      subsidyEligible: true,
    },
    qtyKind: "fixed",
    qty: "2",
    problem: null,
    ...overrides,
  };
}

describe("[SUBS-020] BOQ template editor draft", () => {
  it("checks the name, the rows and each quantity before saving", () => {
    const problems = draftProblems({
      name: "D",
      systemType: "drip",
      stateId: null,
      notes: "",
      head: [row("h1", { product: { ...row("h1").product, quotationCategory: "field" } })],
      field: [
        row("f1", { qty: "2.5" }),
        row("f2", { qtyKind: "per_ha", qty: "0" }),
        row("f3", { qtyKind: "typed", qty: "" }),
      ],
    });
    expect(problems).toEqual({
      name: "2 to 120 characters.",
      "h1.product": "Now a field-unit item. Remove the row or pick another product.",
      "f1.qty": "Whole NOS only.",
      "f2.qty": "A number above 0.",
    });
    expect(
      draftProblems({
        name: "Empty",
        systemType: "drip",
        stateId: null,
        notes: "",
        head: [],
        field: [],
      }),
    ).toEqual({ rows: "Add at least one product." });
  });

  it("sends head rows then field rows, and maps the backend's rows[i] back to them", () => {
    const draft = {
      name: "Drip",
      systemType: "drip" as const,
      stateId: null,
      notes: " ",
      head: [row("h1")],
      field: [row("f1"), row("f2", { qtyKind: "typed", qty: "9" })],
    };
    const request = draftToRequest(draft);
    expect(request.notes).toBe("");
    expect(request.rows.map((item) => [item.block, item.qty])).toEqual([
      ["head", "2"],
      ["field", "2"],
      ["field", null],
    ]);
    expect(
      mapServerFields(draft, {
        name: "taken",
        "rows[0].product_id": "Not a head-unit item.",
        "rows[2].qty": "At most three decimals.",
      }),
    ).toEqual({
      name: "taken",
      "h1.product": "Not a head-unit item.",
      "f2.qty": "At most three decimals.",
    });
  });

  it("moves a row one place, and leaves the ends", () => {
    const rows = [row("a"), row("b"), row("c")];
    expect(moveRow(rows, 1, -1).map((item) => item.key)).toEqual(["b", "a", "c"]);
    expect(moveRow(rows, 2, 1)).toBe(rows);
  });

  it("starts the editor from a template, keeping each row's problem", () => {
    const draft = draftFromTemplate({
      id: "t",
      name: "T",
      systemType: "mini_sprinkler",
      state: { id: "gj", name: "Gujarat" },
      notes: "",
      active: true,
      version: 2,
      updatedAt: "2026-12-12T05:30:00Z",
      updatedBy: null,
      rows: [
        {
          id: "r1",
          position: 1,
          block: "head",
          product: row("x").product,
          qtyKind: "typed",
          qty: null,
          problem: "wrong_block",
        },
      ],
    });
    expect(draft).toMatchObject({ stateId: "gj", field: [] });
    expect(draft.head[0]).toMatchObject({ key: "r1", qty: "", problem: "wrong_block" });
  });
});
