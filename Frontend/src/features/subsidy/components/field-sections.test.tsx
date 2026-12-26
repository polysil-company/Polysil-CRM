import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { z } from "zod";

import { createScheme } from "@/features/subsidy/api/subsidy-schemes.api";
import type { SystemConfig } from "@/features/subsidy/api/subsidy.schemas";
import {
  emptyDraft,
  emptyLine,
  needsSection,
  planCalculation,
  type CalculatorDraft,
} from "@/features/subsidy/lib/calculator-draft";
import { buildApiUrl } from "@/lib/api/url";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockStateTerritoryId } from "@/mocks/data/subsidy-schemes";
import { resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { SubsidyCalculator } from "./subsidy-calculator";

const SETTLE = { timeout: 5000 };

const SYSTEM: SystemConfig = {
  systemType: "drip",
  hasHeadUnit: true,
  supportsGroup: false,
  cropCountMax: 1,
  formulaVersion: "v1",
  sprinklerAreas: null,
  inputs: [],
  unknownInputs: [],
  spacingLabels: [],
};

const LATERAL = { ...emptyLine(), description: "Lateral", uom: "Mtr.", rate: "14.50", qty: "300" };

function draft(systemType: "drip" | "mini_sprinkler" = "drip"): CalculatorDraft {
  const empty = emptyDraft(systemType);
  const crop = empty.crops[0];
  if (crop === undefined) throw new Error("No crop block");
  return {
    ...empty,
    headLines: [{ ...LATERAL, description: "Filter", section: "other" }],
    crops: [
      {
        ...crop,
        area: "1",
        lateralSpacing: "1.2",
        lines: [{ ...LATERAL, section: "distribution" }, LATERAL],
      },
    ],
  };
}

const calculateBody = z.looseObject({
  crops: z.array(z.looseObject({ lines: z.array(z.looseObject({})) })),
});

describe("[SUBS-025] The section of a Rajasthan field item", () => {
  afterEach(() => {
    resetMockDb();
    writeMockRole("admin");
  });

  it.each(["drip", "mini_sprinkler"] as const)(
    "is sent on RJ's %s field items that have one, never on the head unit",
    (systemType) => {
      const { request } = planCalculation(draft(systemType), { ...SYSTEM, systemType }, "RJ");
      expect(request?.crops[0]?.lines[0]).toHaveProperty("section", "distribution");
      expect(request?.crops[0]?.lines[1]).not.toHaveProperty("section");
      expect(request?.head_lines?.[0]).not.toHaveProperty("section");
    },
  );

  it.each([null, "GGRC", "UP"])("isn't sent under another scheme (%s)", (scheme) => {
    const { request } = planCalculation(draft(), SYSTEM, scheme);
    expect(request?.crops[0]?.lines[0]).not.toHaveProperty("section");
  });

  it("is asked for once an item has a quantity", () => {
    expect(needsSection(emptyLine())).toBe(false);
    expect(needsSection({ ...LATERAL, qty: "0" })).toBe(false);
    expect(needsSection(LATERAL)).toBe(true);
    expect(needsSection({ ...LATERAL, section: "other" })).toBe(false);
  });

  it("is chosen on each field item of an RJ design, and goes with the calculation", async () => {
    writeMockRole("admin");
    const state = mockStateTerritoryId("UP");
    if (state === null) throw new Error("No second state in the mock");
    await createScheme({
      body: {
        code: "RJ",
        name: "Rajasthan Micro Irrigation",
        state_territory_id: state,
        template: "GGRC",
        systems: ["drip", "sprinkler"],
      },
      idempotencyKey: "sections-rj",
    });
    writeMockRole("employee");
    const sent: z.output<typeof calculateBody>[] = [];
    server.use(
      http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor("employee"))),
      http.post(buildApiUrl("/subsidy/calculate"), async ({ request }) => {
        sent.push(calculateBody.parse(await request.clone().json()));
        return undefined;
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<SubsidyCalculator />);

    // Gujarat's design doesn't ask.
    const items = await screen.findByRole("list", { name: "Field unit items" }, SETTLE);
    expect(within(items).queryByRole("combobox")).not.toBeInTheDocument();

    await user.click(await screen.findByRole("combobox", { name: "Scheme" }));
    await user.click(await screen.findByRole("option", { name: /^RJ/ }));
    const section = await screen.findByRole(
      "combobox",
      { name: "Section of field unit item 1" },
      SETTLE,
    );
    expect(
      within(screen.getByRole("list", { name: "Head unit items" })).queryByRole("combobox"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/^Choose a section for every item/)).not.toBeInTheDocument();

    const row = within(screen.getByRole("listitem", { name: "Field unit item 1" }));
    await user.type(row.getByRole("textbox", { name: /^Item/ }), "Lateral");
    await user.type(row.getByRole("textbox", { name: /^Unit/ }), "Mtr.");
    await user.type(row.getByRole("textbox", { name: /^Rate/ }), "14.50");
    await user.type(row.getByRole("textbox", { name: /^Quantity/ }), "300");
    expect(await screen.findByText(/^Choose a section for every item/)).toBeInTheDocument();

    await user.click(section);
    expect((await screen.findAllByRole("option")).map((option) => option.textContent)).toEqual([
      "Water carrier",
      "Water distribution",
      "Other",
    ]);
    await user.click(screen.getByRole("option", { name: "Water distribution" }));
    expect(screen.queryByText(/^Choose a section for every item/)).not.toBeInTheDocument();

    await user.type(screen.getByRole("textbox", { name: /^Area/ }), "1");
    await user.type(screen.getByRole("textbox", { name: /^Lateral spacing/ }), "1.2");
    await user.click(screen.getByRole("combobox", { name: "Spacing" }));
    await user.click(await screen.findByRole("option", { name: "1.2 x 0.6 m" }));
    await waitFor(() => {
      expect(sent.at(-1)?.crops[0]?.lines[0]).toMatchObject({ section: "distribution" });
    }, SETTLE);
  });
});
