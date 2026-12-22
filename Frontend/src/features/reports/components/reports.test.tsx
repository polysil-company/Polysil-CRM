import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as React from "react";
import { afterEach, describe, expect, it } from "vitest";

import { downloadReport, getLead360, getReport } from "@/features/reports/api/reports.api";
import type { ReportParams } from "@/features/reports/api/reports.schemas";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { shiftCalendarDay, todayInIndia } from "@/lib/format";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { Lead360Card } from "./lead-360";
import { ReportView } from "./report-view";
import { ReportsHome } from "./reports-home";

const DEFAULTS: ReportParams = {
  from: null,
  to: null,
  territories: [],
  owner: null,
  teamOf: null,
  roles: [],
  groupBy: null,
};

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(ui: React.JSX.Element, searchParams = ""): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(ui, { searchParams });
  return user;
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
}

describe("[RPT-002] Reports, through the API", () => {
  afterEach(reset);

  it("counts leads created in the window, grouped as asked", async () => {
    signInAs("state_manager");
    const bySource = await getReport("lead-conversion", DEFAULTS);
    expect(bySource.rows.length).toBeGreaterThan(0);
    expect(bySource.totals.leads).toBe(bySource.rows.reduce((sum, row) => sum + row.leads, 0));
    expect(bySource.filters).toMatchObject({ from: shiftCalendarDay(todayInIndia(), -29) });

    const byOwner = await getReport("lead-conversion", { ...DEFAULTS, groupBy: "owner" });
    expect(byOwner.totals.leads).toBe(bySource.totals.leads);

    await expect(
      getReport("lead-conversion", { ...DEFAULTS, groupBy: "colour" }),
    ).rejects.toMatchObject({ status: 422 });
    await expect(
      getReport("lead-conversion", { ...DEFAULTS, from: "2026-10-10", to: "2026-10-01" }),
    ).rejects.toMatchObject({ status: 422 });
  });

  it("sends null for a figure the role may not see, never 0", async () => {
    signInAs("state_manager");
    const people = await getReport("salesperson-performance", DEFAULTS);
    expect(people.rows[0]?.visits).toBeNull();
    expect(people.rows[0]?.leadsCreated).toEqual(expect.any(Number));

    signInAs("admin");
    const seen = await getReport("salesperson-performance", DEFAULTS);
    expect(seen.rows[0]?.visits).toEqual(expect.any(Number));
  });

  it("refuses a report the role may not run, and downloads one it may", async () => {
    signInAs("employee");
    await expect(getReport("complaints", DEFAULTS)).rejects.toMatchObject({ status: 403 });

    signInAs("qa_manager");
    await expect(getReport("lead-conversion", DEFAULTS)).rejects.toMatchObject({ status: 403 });

    signInAs("district_manager");
    const file = await downloadReport("lost-leads", { ...DEFAULTS, groupBy: "owner" });
    expect(file.filename).toMatch(/^report-lost-leads-\d{4}-\d{2}-\d{2}\.xlsx$/);
  });

  it("[RPT-003] gives a lead's tiles and the leads on its mobile", async () => {
    signInAs("admin");
    const lead = mockDb.leads[0];
    if (lead === undefined) throw new Error("no seeded lead");
    const twin = mockDb.leads[1];
    if (twin === undefined) throw new Error("no second lead");
    twin.mobile = lead.mobile;

    const view = await getLead360(lead.id);
    expect(view.relatedLeads.map((item) => item.id)).toContain(twin.id);
    expect(view.summary.quotations).toEqual(expect.any(Number));

    signInAs("employee");
    await expect(getLead360(lead.id)).rejects.toMatchObject({ status: 403 });
  });
});

describe("[RPT-002] ReportsHome", () => {
  afterEach(reset);

  it("shows a card per report the role may open, with its figure", async () => {
    signInAs("district_manager");
    show(<ReportsHome />);

    expect(await screen.findByRole("link", { name: "Lead conversion" })).toHaveAttribute(
      "href",
      "/reports/lead-conversion",
    );
    expect(await screen.findByText(/% converted$/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Complaints" })).toBeInTheDocument();
  });

  it("hides the reports a role may not run", async () => {
    signInAs("employee");
    show(<ReportsHome />);
    expect(await screen.findByText("No reports for your role")).toBeInTheDocument();
  });
});

describe("[RPT-002] ReportView", () => {
  afterEach(reset);

  it("shows a report's table and totals, regrouped from the By filter", async () => {
    signInAs("admin");
    const user = show(<ReportView name="lead-conversion" />);

    const table = await screen.findByRole("table", { name: "Lead conversion by source" });
    expect(within(table).getByRole("rowheader", { name: "Total" })).toBeInTheDocument();
    expect(screen.getByText(/to .*\.$/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /By/ }));
    await user.click(await screen.findByRole("radio", { name: "Person" }));
    expect(
      await screen.findByRole("table", { name: "Lead conversion by person" }),
    ).toBeInTheDocument();
  });

  it("marks figures the role doesn't see, and the sale setting they used", async () => {
    signInAs("state_manager");
    show(<ReportView name="salesperson-performance" />);

    expect(
      await screen.findByRole("table", { name: "Salesperson performance" }),
    ).toBeInTheDocument();
    expect(screen.getByText("A dash is a figure your role doesn't see.")).toBeInTheDocument();
    expect(screen.getAllByText("Not available to you").length).toBeGreaterThan(0);
    expect(screen.getByText(/Sales counted at: approval\./)).toBeInTheDocument();
  });

  it("refuses a window over a year before asking", async () => {
    signInAs("admin");
    show(<ReportView name="lost-leads" />, "?from=2024-01-01&to=2026-10-01");
    expect(
      await screen.findByText("A report covers a year at most. Shorten the window."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("says when the role may not run the report", async () => {
    signInAs("employee");
    show(<ReportView name="follow-ups" />);
    expect(await screen.findByText("You can't run this report")).toBeInTheDocument();
  });
  it("shows each dealer's rating today, with the window it uses (FS-103)", async () => {
    signInAs("admin");
    server.use(
      http.get(buildApiUrl("/reports/dealer-performance"), () =>
        HttpResponse.json({
          data: {
            rows: [
              {
                partner: { id: "p-1", name: "Shah Irrigation" },
                orders: 4,
                order_value: "120000.00",
                dispatched_value: "60000.00",
                leads_assigned: 3,
                received: "50000.00",
                balance: "70000.00",
                complaints: 0,
                rating: "4.5",
                feedback_average: "4.33",
                feedback_count: 0,
              },
              {
                partner: { id: "p-2", name: "Patel Agro" },
                orders: 1,
                order_value: "10000.00",
                dispatched_value: "0.00",
                leads_assigned: 0,
                received: "0.00",
                balance: "10000.00",
                complaints: 0,
                rating: null,
                feedback_average: null,
                feedback_count: null,
              },
            ],
            truncated: false,
            totals: { orders: 5, order_value: "130000.00" },
            filters: { from: "2026-11-09", to: "2026-12-08" },
          },
        }),
      ),
    );
    show(<ReportView name="dealer-performance" />);

    const table = await screen.findByRole("table", { name: "Dealer performance" });
    expect(within(table).getByRole("columnheader", { name: "Rating (today)" })).toBeVisible();
    const shah = within(table).getByRole("row", { name: /Shah Irrigation/ });
    expect(within(shah).getByText("4.5")).toBeInTheDocument();
    expect(within(shah).getByText("4.33")).toBeInTheDocument();
    const patel = within(table).getByRole("row", { name: /Patel Agro/ });
    expect(within(patel).queryByText("Not available to you")).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Rating as of today: commercial and industrial orders in the last 365 days, in all territories.",
      ),
    ).toBeInTheDocument();
  });

  it("gives the dealer card's rating to those who see payments, and null to others", async () => {
    signInAs("admin");
    const seen = await getReport("dealer-performance", DEFAULTS);
    expect(seen.rows[0]?.feedbackCount).toEqual(expect.any(Number));

    signInAs("state_manager");
    const hidden = await getReport("dealer-performance", DEFAULTS);
    expect(hidden.rows[0]?.rating).toBeNull();
    expect(hidden.rows[0]?.feedbackCount).toBeNull();
  });
});

describe("[RPT-003] Lead360Card", () => {
  afterEach(reset);

  it("shows the tiles and the leads on the same mobile", async () => {
    signInAs("state_manager");
    const lead = mockDb.leads[0];
    const twin = mockDb.leads[1];
    if (lead === undefined || twin === undefined) throw new Error("no seeded leads");
    twin.mobile = lead.mobile;
    show(<Lead360Card leadId={lead.id} />);

    expect(await screen.findByText("Same mobile (1)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: twin.inquiry_no })).toHaveAttribute(
      "href",
      `/leads/${twin.id}`,
    );
    expect(screen.getByText("Quotations")).toBeInTheDocument();
    // Payments are not the State Manager's in the mock: the figure is withheld.
    await waitFor(() => {
      expect(screen.getAllByText("Not available to you").length).toBeGreaterThan(0);
    });
  });

  it("shows nothing to a role without reports", async () => {
    signInAs("employee");
    const lead = mockDb.leads[0];
    if (lead === undefined) throw new Error("no seeded lead");
    const { container } = renderWithProviders(<Lead360Card leadId={lead.id} />);
    await waitFor(() => {
      expect(container).toBeEmptyDOMElement();
    });
  });
});

describe("[RPT-008] The dispatch report (FS-110)", () => {
  afterEach(reset);

  /** A wide window, so the seeded dispatches fall inside whatever day the test runs. */
  const WIDE: ReportParams = {
    ...DEFAULTS,
    from: shiftCalendarDay(todayInIndia(), -365),
    to: todayInIndia(),
  };

  it("lists each line, and groups them with the same totals", async () => {
    signInAs("admin");
    const lines = await getReport("dispatches", WIDE);
    expect(lines.groupBy).toBeNull();
    expect(lines.rows.length).toBeGreaterThan(0);
    expect(lines.rows.every((row) => row.kind === "line")).toBe(true);

    const byProduct = await getReport("dispatches", { ...WIDE, groupBy: "product" });
    expect(byProduct.rows.every((row) => row.kind === "group")).toBe(true);
    expect(byProduct.totals).toEqual(lines.totals);

    const byDealer = await getReport("dispatches", { ...WIDE, groupBy: "dealer" });
    expect(byDealer.totals.value).toBe(lines.totals.value);

    await expect(getReport("dispatches", { ...WIDE, groupBy: "colour" })).rejects.toMatchObject({
      status: 422,
    });
  });

  it("narrows to an order type, and is for staff with dispatch and orders", async () => {
    signInAs("admin");
    const exports = await getReport("dispatches", {
      ...WIDE,
      dispatch: {
        productId: null,
        categoryId: null,
        partnerId: null,
        officeId: null,
        orderTypes: ["export"],
      },
    });
    expect(exports.rows.every((row) => row.kind !== "line" || row.orderType === "export")).toBe(
      true,
    );

    signInAs("dealer");
    await expect(getReport("dispatches", WIDE)).rejects.toMatchObject({ status: 403 });
  });

  it("shows the lines, then regroups by product from the By filter", async () => {
    signInAs("admin");
    const user = show(
      <ReportView name="dispatches" />,
      `?from=${WIDE.from ?? ""}&to=${WIDE.to ?? ""}`,
    );

    const table = await screen.findByRole("table", { name: "Dispatch lines, oldest first" });
    expect(within(table).getByRole("rowheader", { name: "Total" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Order type/ })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /By/ }));
    await user.click(await screen.findByRole("radio", { name: "Product" }));
    expect(await screen.findByRole("table", { name: "Dispatches by product" })).toBeInTheDocument();
  });

  it("narrows to one office with org_unit_id, matching that office's group", async () => {
    signInAs("admin");
    const byOffice = await getReport("dispatches", { ...WIDE, groupBy: "office" });
    const first = byOffice.rows.find((row) => row.kind === "group" && row.key.id !== null);
    if (first?.kind !== "group" || first.key.id === null) throw new Error("No office group");

    const one = await getReport("dispatches", {
      ...WIDE,
      dispatch: {
        productId: null,
        categoryId: null,
        partnerId: null,
        officeId: first.key.id,
        orderTypes: [],
      },
    });
    expect(one.totals.value).toBe(first.value);
  });

  it("searches products on the server, and keeps the picked name once the search moves on", async () => {
    signInAs("admin");
    const user = show(
      <ReportView name="dispatches" />,
      `?from=${WIDE.from ?? ""}&to=${WIDE.to ?? ""}`,
    );
    await screen.findByRole("table", { name: "Dispatch lines, oldest first" });

    await user.click(screen.getByRole("button", { name: /^Product/ }));
    const box = await screen.findByRole("searchbox", { name: "Search products" });
    await user.type(box, "elbow");
    const elbow = await screen.findByRole("radio", { name: "PVC ELBOW 90 MM" });
    await waitFor(() => {
      expect(screen.queryByRole("radio", { name: /EMITTING PIPE/ })).not.toBeInTheDocument();
    });
    await user.click(elbow);

    await user.clear(box);
    await user.type(box, "zzz-nothing");
    expect(await screen.findByText("No products match “zzz-nothing”.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Product.*PVC ELBOW 90 MM/ })).toBeInTheDocument();
  });

  it("filters by office from its own pill", async () => {
    signInAs("admin");
    const user = show(
      <ReportView name="dispatches" />,
      `?from=${WIDE.from ?? ""}&to=${WIDE.to ?? ""}`,
    );
    await screen.findByRole("table", { name: "Dispatch lines, oldest first" });

    await user.click(screen.getByRole("button", { name: /^Office/ }));
    expect(await screen.findByRole("searchbox", { name: "Search offices" })).toBeInTheDocument();
    const group = await screen.findByRole("radiogroup", { name: "Filter by office" });
    const [office] = within(group).getAllByRole("radio");
    if (office === undefined) throw new Error("No offices");
    await user.click(office);
    expect(await screen.findByRole("button", { name: "Reset filters" })).toBeInTheDocument();
  });
});
