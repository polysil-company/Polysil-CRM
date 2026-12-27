import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import type * as React from "react";
import { afterEach, describe, expect, it } from "vitest";
import { z } from "zod";

import { createScheme } from "@/features/subsidy/api/subsidy-schemes.api";
import type { SystemConfig } from "@/features/subsidy/api/subsidy.schemas";
import {
  emptyDraft,
  emptyPipe,
  MAX_PIPES,
  pipesTotal,
  planCalculation,
  startingPipes,
  type CalculationPlan,
  type DraftPipe,
  type DraftProblems,
} from "@/features/subsidy/lib/calculator-draft";
import { buildApiUrl } from "@/lib/api/url";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockStateTerritoryId } from "@/mocks/data/subsidy-schemes";
import { mockDb, resetMockDb } from "@/mocks/db";
import { mockMasters } from "@/mocks/handlers/subsidy-readiness";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { ExistingPvcTable } from "./existing-pvc-table";
import { SubsidyCalculator } from "./subsidy-calculator";

const SETTLE = { timeout: 5000 };

const SYSTEM: SystemConfig = {
  systemType: "drip",
  hasHeadUnit: true,
  supportsGroup: false,
  cropCountMax: 1,
  formulaVersion: "v1",
  sprinklerAreas: null,
  inputs: ["pvc_existing"],
  unknownInputs: [],
  spacingLabels: [],
};

function pipe(sizeMm: string, qty: string, rate: string): DraftPipe {
  return { ...emptyPipe(sizeMm), qty, rate };
}

function plan(existingPvc: readonly DraftPipe[], on = true, system = SYSTEM): CalculationPlan {
  const draft = emptyDraft("drip");
  const crop = draft.crops[0];
  if (crop === undefined) throw new Error("No crop block");
  return planCalculation(
    {
      ...draft,
      crops: [{ ...crop, area: "1", lateralSpacing: "1.2" }],
      scheme: { ...draft.scheme, pvcExisting: on, existingPvc },
    },
    system,
    "RJ",
  );
}

describe("[SUBS-026] The farmer's own PVC in the request", () => {
  it("sends the rows that are filled in, and leaves the others out", () => {
    const { request } = plan([
      pipe("63", "45", "85.50"),
      pipe("75", "", ""),
      pipe("90", " 120 ", "160"),
      pipe("110", "0", "0"),
    ]);
    expect(request).toMatchObject({
      pvc_existing: true,
      existing_pvc: [
        { size_mm: 63, qty: "45", rate: "85.50" },
        { size_mm: 90, qty: "120", rate: "160" },
      ],
    });
    expect(request?.existing_pvc).toHaveLength(2);
  });

  it("sends nothing while the switch is on and no pipe is typed", () => {
    // The switch alone would take the scheme's standard amount off.
    expect(plan(startingPipes())).toMatchObject({ request: null, missing: ["existing_pvc"] });
  });

  it("leaves the table out while the switch is off, or where the scheme doesn't ask", () => {
    const rows = [pipe("63", "45", "85.50"), pipe("", "x", "")];
    const off = plan(rows, false).request;
    expect(off).toHaveProperty("pvc_existing", false);
    expect(off).not.toHaveProperty("existing_pvc");
    expect(plan(rows, true, { ...SYSTEM, inputs: [] }).request).not.toHaveProperty("existing_pvc");
  });

  it("names the cell that is wrong, counting only the rows sent", () => {
    const { request, problems } = plan([
      pipe("63", "", ""),
      pipe("75", "45", ""),
      pipe("90", "", "160"),
      pipe("", "1.255", "0"),
      pipe("600", "5", "abc"),
    ]);
    expect(request).toBeNull();
    expect(problems).toEqual({
      "existing_pvc[0].rate": "Enter the rate per metre.",
      "existing_pvc[1].qty": "Enter the metres.",
      "existing_pvc[2].size_mm": "Enter the pipe size in mm.",
      "existing_pvc[2].qty": "Use at most 2 decimals.",
      "existing_pvc[2].rate": "The rate per metre must be more than 0.",
      "existing_pvc[3].size_mm": "The size is a whole number of mm, from 16 to 500.",
      "existing_pvc[3].rate": "Enter the rate per metre as a number, like 1.25.",
    });
  });

  it("adds the rows up to the paisa", () => {
    expect(pipesTotal([pipe("63", "45", "85.50"), pipe("90", "120", "160")])).toBe(23_047.5);
    expect(pipesTotal([pipe("63", "0.1", "0.05"), pipe("90", "3", "")])).toBe(0.01);
    expect(pipesTotal(startingPipes())).toBe(0);
  });
});

function Table({
  start,
  problems = {},
}: {
  start: readonly DraftPipe[];
  problems?: DraftProblems;
}): React.JSX.Element {
  const [pipes, setPipes] = useState(start);
  return <ExistingPvcTable pipes={pipes} problems={problems} onChange={setPipes} />;
}

describe("[SUBS-026] The existing PVC table", () => {
  it("shows the backend's refusals at their row, in both ways it names one", () => {
    renderWithProviders(
      <Table
        start={[pipe("63", "", ""), pipe("75", "45", "85"), pipe("90", "120", "160")]}
        problems={{
          "existing_pvc[0].rate": "Enter the rate per metre of the 75 mm pipe.",
          "existing_pvc.1.qty": "at most 2 decimals",
          existing_pvc: "Enter the metres and the rate.",
        }}
      />,
    );
    const row = (at: number): HTMLElement =>
      screen.getByRole("listitem", { name: `Existing PVC pipe ${String(at)}` });
    expect(within(row(2)).getByText(/75 mm pipe/)).toBeInTheDocument();
    expect(within(row(2)).getByRole("textbox", { name: /^Rate/ })).toBeInvalid();
    expect(within(row(3)).getByRole("textbox", { name: /^Metres/ })).toBeInvalid();
    expect(within(row(1)).getByRole("textbox", { name: /^Rate/ })).toBeValid();
    expect(screen.getByRole("group", { name: /own PVC pipes/ })).toHaveAccessibleDescription(
      "Enter the metres and the rate.",
    );
  });

  it("adds rows up to the backend's limit, and always keeps one", async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <Table start={Array.from({ length: MAX_PIPES - 1 }, () => pipe("63", "1", "1"))} />,
    );
    const add = screen.getByRole("button", { name: "Add a pipe size" });
    await user.click(add);
    expect(screen.getAllByRole("listitem")).toHaveLength(MAX_PIPES);
    expect(add).toBeDisabled();
  });

  it("clears the last row rather than removing it", async () => {
    const user = userEvent.setup();
    renderWithProviders(<Table start={[pipe("63", "45", "85.50")]} />);
    const remove = screen.getByRole("button", { name: "Remove existing PVC pipe 1" });
    expect(screen.getAllByText("₹3,847.50")).toHaveLength(2);
    await user.click(remove);
    expect(screen.getByRole("textbox", { name: /^Size/ })).toHaveValue("");
    expect(screen.getByRole("button", { name: "Remove existing PVC pipe 1" })).toBeDisabled();
  });
});

const calculateBody = z.looseObject({
  pvc_existing: z.boolean().optional(),
  existing_pvc: z.array(z.unknown()).optional(),
});

describe("[SUBS-026] A Rajasthan design with existing PVC", () => {
  afterEach(() => {
    resetMockDb();
    writeMockRole("admin");
  });

  it("opens the table with the switch, sends the pipes and shows them taken off", async () => {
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
      idempotencyKey: "existing-pvc-rj",
    });
    // The mock calculates a scheme once it has its tables; Gujarat's stand in for Rajasthan's.
    mockDb.subsidyMasters.set("RJ", mockMasters("GGRC"));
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
    await user.click(await screen.findByRole("combobox", { name: "Scheme" }, SETTLE));
    await user.click(await screen.findByRole("option", { name: /^RJ/ }));
    await user.click(await screen.findByRole("combobox", { name: "Spacing" }, SETTLE));
    await user.click(await screen.findByRole("option", { name: "1.2 x 0.6 m" }));
    await user.type(screen.getByRole("textbox", { name: /^Area/ }), "1");
    await user.type(screen.getByRole("textbox", { name: /^Lateral spacing/ }), "1.2");
    expect(screen.queryByRole("group", { name: /own PVC pipes/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: /already has the PVC main line/ }));
    const table = within(screen.getByRole("group", { name: /own PVC pipes/ }));
    expect(
      table.getAllByRole("textbox", { name: /^Size/ }).map((input) => input.getAttribute("value")),
    ).toEqual(["63", "75", "90"]);
    expect(
      await screen.findByText("Fill in the scheme's inputs to see the subsidy.", {}, SETTLE),
    ).toBeInTheDocument();

    await user.type(table.getByRole("textbox", { name: "Metres of pipe 1" }), "45");
    await user.type(table.getByRole("textbox", { name: /^Rate .* of pipe 1/ }), "85.50");
    await user.type(table.getByRole("textbox", { name: "Metres of pipe 3" }), "120");
    await user.type(table.getByRole("textbox", { name: /^Rate .* of pipe 3/ }), "160");
    expect(table.getByText("₹23,047.50")).toBeInTheDocument();
    expect(
      await screen.findByText(/existing equipment taken off ₹23,047.50/, {}, SETTLE),
    ).toBeInTheDocument();
    expect(sent.at(-1)).toMatchObject({
      pvc_existing: true,
      existing_pvc: [
        { size_mm: 63, qty: "45", rate: "85.50" },
        { size_mm: 90, qty: "120", rate: "160" },
      ],
    });
    // Never the switch without its table, at any point while typing.
    expect(sent.some((body) => body.pvc_existing === true && !body.existing_pvc?.length)).toBe(
      false,
    );

    await user.click(screen.getByRole("checkbox", { name: /already has the PVC main line/ }));
    await waitFor(() => {
      expect(sent.at(-1)).not.toHaveProperty("existing_pvc");
    }, SETTLE);
  });
});
