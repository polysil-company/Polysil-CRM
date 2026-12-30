import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { z } from "zod";

import { createScheme } from "@/features/subsidy/api/subsidy-schemes.api";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockStateTerritoryId } from "@/mocks/data/subsidy-schemes";
import { resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { SubsidyCalculator } from "./subsidy-calculator";

/**
 * The figures' status line. An idle async button (SUBS-021's "Fill lines") keeps an empty
 * status region of its own for its announcements, so skip the empty ones.
 */
function figuresStatus(): HTMLElement {
  const [status] = screen.getAllByRole("status").filter((region) => region.textContent !== "");
  if (status === undefined) throw new Error("No status line");
  return status;
}

/** The calculation waits for typing to pause; give it room. */
const SETTLE = { timeout: 3000 };

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(<SubsidyCalculator />);
  return user;
}

async function fillCrop(
  user: ReturnType<typeof userEvent.setup>,
  { area, spacing }: { area: string; spacing: string },
): Promise<void> {
  await user.type(await screen.findByRole("textbox", { name: /^Area/ }), area);
  await user.type(screen.getByRole("textbox", { name: /^Lateral spacing/ }), spacing);
}

describe("[SUBS-002] SubsidyCalculator", () => {
  afterEach(() => {
    writeMockRole("admin");
  });

  it("names the categories first, then shows the figures once area and spacing are in", async () => {
    signInAs("employee");
    const user = show();

    const preview = await screen.findByRole("list", { name: "Farmer categories" });
    expect(within(preview).getAllByRole("listitem")).toHaveLength(8);
    expect(figuresStatus()).toHaveTextContent(
      "Enter each crop's area and lateral spacing to see the subsidy.",
    );

    await fillCrop(user, { area: "1.5", spacing: "5" });

    const categories = await screen.findByRole("table", { name: /Farmer categories for/ }, SETTLE);
    // Header and all eight, always — a row that doesn't apply is greyed, not dropped.
    expect(within(categories).getAllByRole("row")).toHaveLength(9);
    expect(figuresStatus()).toHaveTextContent(/Figures from the masters in force/);
    const summary = screen.getByRole("table", { name: "Quotation summary" });
    expect(within(summary).getByRole("rowheader", { name: "Total with GST" })).toBeInTheDocument();
    expect(
      within(summary).getByRole("rowheader", { name: "D · Insurance (0.28%)" }),
    ).toBeInTheDocument();
  });

  it("asks for the head unit before the field unit (client ask, 3 Dec 2026)", async () => {
    signInAs("employee");
    show();

    await screen.findByRole("textbox", { name: /^Area/ });
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    const head = headings.indexOf("Head unit");
    const crop = headings.findIndex((text) => text === "Crop" || text?.startsWith("Crop block"));
    expect(head).toBeGreaterThanOrEqual(0);
    expect(crop).toBeGreaterThan(head);
  });

  it("shows the spacing the subsidy uses when the inter-crop's standard is wider", async () => {
    signInAs("employee");
    const user = show();

    await user.type(await screen.findByRole("combobox", { name: /^Inter-crop/ }), "Pome");
    await user.click(await screen.findByRole("option", { name: /Pomegranate/ }));
    await fillCrop(user, { area: "1", spacing: "1.2" });

    expect(
      await screen.findByText(
        /the subsidy runs at 4.50 m. A tighter design earns no more./,
        {},
        SETTLE,
      ),
    ).toBeInTheDocument();
    // Designed 1.20, standard and used 4.50.
    expect(screen.getByText("1.20 m")).toBeInTheDocument();
    expect(screen.getAllByText("4.50 m")).toHaveLength(2);
  });

  it("marks a mistake on its field, and a refusal from the backend too", async () => {
    signInAs("employee");
    const user = show();

    await user.type(await screen.findByRole("textbox", { name: /^Area/ }), "1.2345");
    expect(await screen.findByText("Use at most 3 decimals.", {}, SETTLE)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /^Area/ })).toHaveAttribute("aria-invalid", "true");

    const area = screen.getByRole("textbox", { name: /^Area/ });
    await user.clear(area);
    await user.type(area, "2");
    await user.type(screen.getByRole("textbox", { name: /^Lateral spacing/ }), "1.2");
    await user.type(screen.getByRole("textbox", { name: /^Group's total area/ }), "1");

    expect(
      await screen.findByText("must be at least the sum of the crop areas", {}, SETTLE),
    ).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /^Group's total area/ })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });

  it("takes a second crop block on Drip and prints a column for each", async () => {
    signInAs("employee");
    const user = show();

    await user.click(await screen.findByRole("button", { name: "Add a crop block" }));
    const areas = screen.getAllByRole("textbox", { name: /^Area/ });
    const spacings = screen.getAllByRole("textbox", { name: /^Lateral spacing/ });
    for (const [index, input] of areas.entries()) await user.type(input, index === 0 ? "1" : "0.5");
    for (const input of spacings) await user.type(input, "2");

    const summary = await screen.findByRole("table", { name: "Quotation summary" }, SETTLE);
    expect(within(summary).getByRole("columnheader", { name: "Block 2" })).toBeInTheDocument();
    expect(within(summary).getByRole("columnheader", { name: "Total" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a crop block" })).not.toBeInTheDocument();
  });

  it("runs Sprinkler from an area and a nozzle, and lists what it derived", async () => {
    signInAs("employee");
    const user = show();

    await user.click(await screen.findByRole("tab", { name: "Sprinkler" }));
    expect(screen.queryByRole("heading", { name: "Head unit" })).not.toBeInTheDocument();
    // SUBS-002 · between the table's 1.2 and 1.4 Ha steps (`subsidy-completion.md` §5)
    await user.type(screen.getByRole("textbox", { name: /^Area/ }), "1.3");
    await user.type(screen.getByRole("textbox", { name: /^Lateral spacing/ }), "12");
    await user.click(screen.getByRole("radio", { name: "Brass" }));

    expect(
      await screen.findByText(/75 mm pipe for this area, brass nozzles/, {}, SETTLE),
    ).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Derived items" })).toBeInTheDocument();
    expect(screen.getByText(/Spacing outside the scheme's table/)).toBeInTheDocument();
    expect(
      screen.getByText("Quantities use the next step; the unit cost is in between."),
    ).toBeInTheDocument();
  });

  it("says a dealer may not see it", async () => {
    signInAs("dealer");
    show();
    expect(await screen.findByText("You don't have access to this")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Drip" })).not.toBeInTheDocument();
  });
});

describe("[SUBS-014] SubsidyCalculator · scheme", () => {
  afterEach(() => {
    resetMockDb();
    writeMockRole("admin");
  });

  it("shows no scheme picker while only one scheme is active", async () => {
    signInAs("employee");
    show();
    expect(await screen.findByRole("tab", { name: "Drip" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Scheme" })).not.toBeInTheDocument();
  });

  it("calculates under another state's scheme, with only its systems", async () => {
    writeMockRole("admin");
    const state = mockStateTerritoryId("UP");
    if (state === null) throw new Error("No Uttar Pradesh in the mock");
    await createScheme({
      body: {
        code: "UPMIS",
        name: "UP Micro Irrigation",
        state_territory_id: state,
        template: "GGRC",
        systems: ["drip", "sprinkler"],
      },
      idempotencyKey: "calc-up",
    });
    signInAs("employee");
    const user = show();
    await user.click(await screen.findByRole("combobox", { name: "Scheme" }));
    await user.click(await screen.findByRole("option", { name: /UPMIS/ }));
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Mini Sprinkler" })).toHaveAttribute(
        "aria-disabled",
        "true",
      );
    });
  });
});

describe("[SUBS-019] No figures left from other inputs", () => {
  afterEach(() => {
    writeMockRole("admin");
  });

  it("drops the figures once a half-filled item stops the calculation", async () => {
    signInAs("employee");
    const user = show();
    await fillCrop(user, { area: "1.61", spacing: "1.37" });
    expect(
      await screen.findByRole("table", { name: /Farmer categories for/ }, SETTLE),
    ).toBeInTheDocument();

    // The client's case (28 Nov): an item named, with no unit, rate or quantity yet.
    await user.type(screen.getByRole("textbox", { name: /^Item of field unit item 1/ }), "pipe");

    await waitFor(() => {
      expect(figuresStatus()).toHaveTextContent("Correct the marked fields to see the subsidy.");
    }, SETTLE);
    // The subsidy and the summary of the inputs before are gone, not dimmed beside the mistake.
    expect(screen.queryByRole("table", { name: /Farmer categories for/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Quotation summary" })).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Farmer categories" })).toBeInTheDocument();

    // Finishing the item brings the figures back, with it.
    const row = screen.getByRole("listitem", { name: "Field unit item 1" });
    await user.type(within(row).getByRole("textbox", { name: /^Unit/ }), "Mtr.");
    await user.type(within(row).getByRole("textbox", { name: /^Rate/ }), "120");
    await user.type(within(row).getByRole("textbox", { name: /^Quantity/ }), "500");
    expect(
      await screen.findByRole("table", { name: /Farmer categories for/ }, SETTLE),
    ).toBeInTheDocument();
  });
});

describe("[SUBS-021] Start from template", () => {
  afterEach(() => {
    resetMockDb();
    writeMockRole("admin");
  });

  it("fills the lines for the areas, keeps blanks blank, and offers to fill again after an area changes", async () => {
    signInAs("employee");
    const user = show();
    const fill = await screen.findByRole("button", { name: "Fill lines" }, SETTLE);
    // Per-hectare quantities follow the areas, so it waits for them.
    expect(fill).toBeDisabled();
    expect(screen.getByText(/Enter every crop block's area first/)).toBeInTheDocument();

    await fillCrop(user, { area: "1.61", spacing: "1.2" });
    await user.click(screen.getByRole("button", { name: "Fill lines" }));

    expect(
      await screen.findByDisplayValue("SCREEN FILTER 2 INCH 20 M3/HR", {}, SETTLE),
    ).toBeInTheDocument();
    expect(
      screen.getByText("BALL VALVE 2 INCH (OLD MODEL) is no longer sold, so it was left out."),
    ).toBeInTheDocument();
    // The elbow has no rate on the list, and its field row is typed each time: never 0.
    expect(screen.getByText(/rates or quantities to type, marked in yellow/)).toBeInTheDocument();
    expect(
      (await screen.findAllByText("No rate on the price list. Type it.", {}, SETTLE)).length,
    ).toBeGreaterThan(0);
    expect(screen.getAllByPlaceholderText("Type it").length).toBeGreaterThanOrEqual(3);

    const area = screen.getByRole("textbox", { name: /^Area/ });
    await user.clear(area);
    await user.type(area, "2");
    expect(
      await screen.findByText(/The areas changed since the lines were filled/),
    ).toBeInTheDocument();

    const [again] = screen.getAllByRole("button", { name: "Fill again" });
    if (again === undefined) throw new Error("No Fill again button");
    await user.click(again);
    const dialog = await screen.findByRole("dialog", { name: "Replace the lines?" });
    await user.click(within(dialog).getByRole("button", { name: "Replace lines" }));
    await waitFor(() => {
      expect(
        screen.queryByText(/The areas changed since the lines were filled/),
      ).not.toBeInTheDocument();
    }, SETTLE);
  });
});

describe("[SUBS-027] The unit cost date on the calculator (BE-066)", () => {
  afterEach(() => {
    writeMockRole("admin");
    resetMockDb();
  });

  /** What each calculation asked for, in order. */
  function sentDates(): (string | undefined)[] {
    const sent: (string | undefined)[] = [];
    server.use(
      http.post(buildApiUrl("/subsidy/calculate"), async ({ request }) => {
        const body = z
          .object({ unit_cost_as_of: z.string().optional() })
          .parse(await request.clone().json());
        sent.push(body.unit_cost_as_of);
        return undefined;
      }),
    );
    return sent;
  }

  it("starts on the newest table, and calculates again on another", async () => {
    signInAs("employee");
    const sent = sentDates();
    const user = show();
    const select = await screen.findByRole("combobox", { name: "Unit cost date" }, SETTLE);
    expect(select).toHaveTextContent("1 Dec 2026 · in force now");
    expect(
      screen.getByText(
        "New on this date: the 7-year table (Revised 7-year table (sample)). Item rates don't change with it.",
      ),
    ).toBeInTheDocument();

    await fillCrop(user, { area: "1.5", spacing: "5" });
    await waitFor(() => {
      expect(figuresStatus()).toHaveTextContent(/unit costs of 1 Dec 2026\./);
    }, SETTLE);
    await user.click(select);
    await user.click(await screen.findByRole("option", { name: "13 Jun 2026" }));
    await waitFor(() => {
      expect(figuresStatus()).toHaveTextContent(/unit costs of 13 Jun 2026\./);
    }, SETTLE);
    expect(sent).toEqual(["2026-12-01", "2026-06-13"]);
  });

  it("is hidden, and sends nothing, where there is only one date", async () => {
    signInAs("employee");
    server.use(
      http.get(buildApiUrl("/subsidy/unit-cost-dates"), () =>
        HttpResponse.json({ data: [{ date: "2026-06-13", current: true, tables: [] }] }),
      ),
    );
    const sent = sentDates();
    const user = show();
    await fillCrop(user, { area: "1.5", spacing: "5" });
    await screen.findByRole("table", { name: /Farmer categories for/ }, SETTLE);
    expect(sent).toEqual([undefined]);
    expect(screen.queryByRole("combobox", { name: "Unit cost date" })).not.toBeInTheDocument();
  });

  it("still calculates when the dates can't be read, and says on what", async () => {
    signInAs("employee");
    server.use(
      http.get(buildApiUrl("/subsidy/unit-cost-dates"), () =>
        HttpResponse.json({ error: { code: "not_found", message: "No" } }, { status: 404 }),
      ),
    );
    const sent = sentDates();
    const user = show();
    expect(await screen.findByText(/The unit cost dates couldn't be loaded\./)).toHaveTextContent(
      "The subsidy uses the table in force.",
    );
    await fillCrop(user, { area: "1.5", spacing: "5" });
    await screen.findByRole("table", { name: /Farmer categories for/ }, SETTLE);
    expect(sent).toEqual([undefined]);
  });

  it("puts the backend's refusal of a date on the select", async () => {
    signInAs("employee");
    server.use(
      http.post(buildApiUrl("/subsidy/calculate"), () =>
        HttpResponse.json(
          {
            error: {
              code: "validation_failed",
              message: "Check the highlighted fields.",
              fields: { unit_cost_as_of: "No drip regular unit cost table is in force." },
            },
          },
          { status: 422 },
        ),
      ),
    );
    const user = show();
    await fillCrop(user, { area: "1.5", spacing: "5" });
    expect(
      await screen.findByText("No drip regular unit cost table is in force.", {}, SETTLE),
    ).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Unit cost date" })).toHaveAccessibleDescription(
      "No drip regular unit cost table is in force.",
    );
  });
});
