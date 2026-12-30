import { describe, expect, it } from "vitest";

import {
  applicationDesignSchema,
  type ApplicationDesign,
} from "@/features/subsidy/api/subsidy-applications.schemas";

import { designMismatch, draftOfDesign, itemsOfDesign } from "./application-design";

const LATERAL = "a0000000-0000-4000-8000-000000000001";
const FILTER = "a0000000-0000-4000-8000-000000000002";

/** As the backend dumps a stored request: every key present, null where a system has none. */
function application(): ApplicationDesign {
  const line = { description: "Lateral 16 mm", uom: "MTR", rate: "14.5000", product_id: LATERAL };
  return applicationDesignSchema.parse({
    data: {
      application_no: "SA/GJ/2026-27/00001",
      lead_id: "lead-1",
      category_code: "small_farmer",
      calculation: {
        scheme: "GGRC",
        system_type: "drip",
        as_of: null,
        crops: [
          {
            crop: "Cotton",
            inter_crop: null,
            area: "1.200",
            crop_spacing: "1.2 x 0.5",
            lateral_spacing: "1.20",
            lines: [
              { ...line, qty: "300.1" },
              {
                description: "PVC 63 mm",
                uom: "Mtr.",
                rate: "142.00",
                qty: "120",
                product_id: null,
              },
            ],
          },
          {
            crop: null,
            inter_crop: null,
            area: "0.8",
            crop_spacing: "",
            lateral_spacing: "1.5",
            lines: [
              { ...line, qty: "0.2" },
              { ...line, product_id: "a0000000-0000-4000-8000-000000000003", qty: "0" },
            ],
          },
        ],
        head_lines: [
          {
            description: "Screen filter",
            uom: "NOS",
            rate: "4850.0000",
            qty: "1",
            product_id: FILTER,
          },
        ],
        sump: null,
        group_total_area: null,
        installation_rate_per_ha: "0",
        nozzle: null,
        pipe_size_mm: null,
        spacing_label: null,
        hydrocyclone_m3: "20.00",
        gravel_filter_m3: null,
        head_unit_existing: null,
        pvc_existing: true,
        guided_cost: null,
        fittings_amount: null,
      },
    },
  });
}

describe("[SUBS-023] A quotation's items from an application", () => {
  it("adds an item up across crop blocks exactly, and leaves out a zero quantity", () => {
    expect(itemsOfDesign(application()).items).toEqual([
      { productId: FILTER, description: "Screen filter", qty: "1" },
      { productId: LATERAL, description: "Lateral 16 mm", qty: "300.3" },
    ]);
  });

  it("names the lines typed by hand", () => {
    expect(itemsOfDesign(application()).typed.map((line) => line.description)).toEqual([
      "PVC 63 mm",
    ]);
  });
});

describe("[SUBS-023] The calculator from an application", () => {
  it("copies the design as it was where the scheme takes typed rates", () => {
    const draft = draftOfDesign(application(), "drip", null);
    expect(draft).toMatchObject({
      systemType: "drip",
      sumpRate: "",
      installationRate: "",
      groupTotalArea: "",
      scheme: { hydrocycloneM3: "20", gravelFilterM3: "0", pvcExisting: true },
    });
    expect(draft.crops[0]).toMatchObject({ crop: "Cotton", area: "1.200", lateralSpacing: "1.20" });
    expect(draft.crops[0]?.lines).toMatchObject([
      { description: "Lateral 16 mm", rate: "14.50", qty: "300.1", productId: LATERAL },
      { description: "PVC 63 mm", rate: "142.00", qty: "120" },
    ]);
  });

  it("takes the price list's name, unit and rate under GGRC, and keeps the quantity", () => {
    const prices = new Map([
      [LATERAL, { description: "HDPE LATERAL", uom: "MTR", rate: "15.225" }],
    ]);
    const draft = draftOfDesign(application(), "drip", prices);
    expect(draft.crops[0]?.lines[0]).toMatchObject({
      description: "HDPE LATERAL",
      uom: "MTR",
      rate: "15.225",
      qty: "300.1",
      productId: LATERAL,
    });
    // a typed line is named, to be picked; an item no list prices has no rate
    expect(draft.crops[0]?.lines[1]?.notes?.[0]?.text).toContain("PVC 63 mm");
    expect(draft.headLines[0]).toMatchObject({ rate: "", productId: FILTER });
  });

  it("isn't used for another lead, scheme or system", () => {
    const wanted = { leadId: "lead-1", scheme: "ggrc", systemType: "drip" } as const;
    expect(designMismatch(application(), wanted)).toBeNull();
    expect(designMismatch(application(), { ...wanted, leadId: "lead-2" })).toMatch(/another lead/);
    expect(designMismatch(application(), { ...wanted, scheme: "RJ" })).toMatch(/under GGRC/);
    expect(designMismatch(application(), { ...wanted, systemType: "sprinkler" })).toMatch(
      /system has changed/,
    );
  });
});

describe("[SUBS-025] A design's sections", () => {
  it("keeps each field item's section, and leaves out one that has none", () => {
    const design = application();
    const [crop] = design.design.crops;
    if (crop === undefined) throw new Error("No crop");
    const [first, second] = crop.lines;
    if (first === undefined || second === undefined) throw new Error("No lines");
    const draft = draftOfDesign(
      {
        ...design,
        design: {
          ...design.design,
          crops: [{ ...crop, lines: [{ ...first, section: "distribution" }, second] }],
        },
      },
      "drip",
      null,
    );
    expect(draft.crops[0]?.lines[0]?.section).toBe("distribution");
    expect(draft.crops[0]?.lines[1]).not.toHaveProperty("section");
  });
});

describe("[SUBS-026] A design's existing PVC", () => {
  it("keeps the farmer's pipes, so a design saved again doesn't lose them", () => {
    const design = application();
    const draft = draftOfDesign(
      {
        ...design,
        design: { ...design.design, existingPvc: [{ sizeMm: 110, qty: "45.00", rate: "85.50" }] },
      },
      "drip",
      null,
    );
    expect(draft.scheme.existingPvc).toMatchObject([
      { sizeMm: "110", qty: "45.00", rate: "85.50" },
    ]);
  });

  it("opens an empty table on a design saved before there was one", () => {
    const { existingPvc } = draftOfDesign(application(), "drip", null).scheme;
    expect(existingPvc.map((pipe) => pipe.sizeMm)).toEqual(["63", "75", "90"]);
    expect(existingPvc.every((pipe) => pipe.qty === "" && pipe.rate === "")).toBe(true);
  });

  it("is read from the application's stored design", () => {
    const wire = { size_mm: 63, qty: "45", rate: "85.50" };
    const parsed = applicationDesignSchema.parse({
      data: {
        application_no: "SA/RJ/2026-27/00001",
        lead_id: "lead-1",
        category_code: "general",
        calculation: {
          scheme: "RJ",
          system_type: "drip",
          crops: [],
          pvc_existing: true,
          existing_pvc: [wire],
        },
      },
    });
    expect(parsed.design.existingPvc).toEqual([{ sizeMm: 63, qty: "45", rate: "85.50" }]);
  });
});

describe("[SUBS-027] draftOfDesign and the unit cost date (BE-066)", () => {
  it("keeps the application's date, and has none for one that chose none", () => {
    const chosen = application();
    const dated = { ...chosen, design: { ...chosen.design, unitCostAsOf: "2026-06-13" } };
    expect(draftOfDesign(dated, "drip", null).unitCostAsOf).toBe("2026-06-13");
    expect(draftOfDesign(chosen, "drip", null).unitCostAsOf).toBeNull();
  });
});
