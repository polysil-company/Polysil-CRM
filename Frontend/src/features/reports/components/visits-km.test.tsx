import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getReport } from "@/features/reports/api/reports.api";
import type { ReportParams } from "@/features/reports/api/reports.schemas";
import { TrackingSettings } from "@/features/tracking/components/tracking-settings";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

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

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
  server.events.removeAllListeners();
}

describe("[RPT-007] Visits and km, through the API", () => {
  afterEach(reset);

  it("gives a manager each tracked person's duty, visits and km, with the sums", async () => {
    signInAs("district_manager");
    const report = await getReport("visits-km", {
      ...DEFAULTS,
      from: "2026-11-01",
      to: "2026-11-30",
    });

    expect(report.filters).toMatchObject({ from: "2026-11-01", to: "2026-11-30" });
    expect(report.rows.length).toBeGreaterThan(1);
    const first = report.rows[0];
    expect(first?.role).toBe("Field Officer");
    expect(first?.km).toMatch(/^\d+\.\d$/);
    expect(report.totals.visits).toBe(report.rows.reduce((sum, row) => sum + row.visits, 0));
    expect(report.rows.some((row) => row.daysWithMock > 0)).toBe(true);
    expect(report.rows.some((row) => row.user.active === false)).toBe(true);
    // A past month has nothing provisional.
    expect(report.rows.every((row) => !row.kmTodayLive)).toBe(true);
  });

  it("refuses a dealer", async () => {
    signInAs("dealer");
    await expect(getReport("visits-km", DEFAULTS)).rejects.toMatchObject({
      status: 403,
      code: "insufficient_permission",
    });
  });

  it("is written to the tracking view log with its range", async () => {
    signInAs("admin");
    await getReport("visits-km", { ...DEFAULTS, from: "2026-11-01", to: "2026-11-30" });

    expect(mockDb.viewLog?.[0]).toMatchObject({
      what: "km_report",
      viewed_date: "2026-11-01",
      viewed_to: "2026-11-30",
    });
  });
});

describe("[RPT-007] The visits and km report page", () => {
  afterEach(reset);

  it("picks a month as its first and last day, and marks fake locations and leavers", async () => {
    signInAs("admin");
    const onUrlChange = vi.fn<(queryString: string) => void>();
    const user = userEvent.setup();
    renderWithProviders(<ReportView name="visits-km" />, { onUrlChange });

    const table = await screen.findByRole("table", { name: "Visits and km per person" });
    expect(within(table).getByText(/^Fake location on 1 day$/)).toBeInTheDocument();
    expect(within(table).getByText("Deactivated")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Km comes from the phone's GPS track. Days with no GPS show no km. Today's km is provisional.",
      ),
    ).toBeInTheDocument();

    const month = screen.getByLabelText("Month");
    await user.clear(month);
    await user.type(month, "2026-02");

    await waitFor(() => {
      expect(onUrlChange).toHaveBeenLastCalledWith(
        expect.stringMatching(/from=2026-02-01.*to=2026-02-28/),
      );
    });
    expect(await screen.findByText(/1 February to .*28 February\.$/)).toBeInTheDocument();
  });

  it("shows on the reports home without asking for its figures", async () => {
    signInAs("district_manager");
    const asked: string[] = [];
    server.events.on("request:start", ({ request }) => {
      asked.push(new URL(request.url).pathname);
    });
    renderWithProviders(<ReportsHome />);

    expect(await screen.findByRole("link", { name: "Visits and km" })).toBeInTheDocument();
    expect(
      screen.getByText("Open it to see the figures. Opening it is noted in the tracking view log."),
    ).toBeInTheDocument();
    await screen.findByRole("link", { name: "Lead conversion" });
    expect(asked.some((path) => path.endsWith("/reports/visits-km"))).toBe(false);
  });

  it("is not offered to a dealer", async () => {
    signInAs("dealer");
    renderWithProviders(<ReportsHome />);
    await waitFor(() => {
      expect(screen.queryByRole("status")).not.toBeInTheDocument();
    });
    expect(screen.queryByRole("link", { name: "Visits and km" })).not.toBeInTheDocument();
  });

  it("names the range when someone opened the km report, in the view log", async () => {
    signInAs("admin");
    await getReport("visits-km", { ...DEFAULTS, from: "2026-11-01", to: "2026-11-30" });
    renderWithProviders(<TrackingSettings />, { searchParams: "?tab=views" });

    const list = await screen.findByRole("list", { name: "Who looked, newest first" });
    expect(
      within(list).getByText(/opened the km report for .*1 November to .*30 November/),
    ).toBeInTheDocument();
  });
});
