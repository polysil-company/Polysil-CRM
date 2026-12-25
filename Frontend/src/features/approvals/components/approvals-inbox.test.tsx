import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import type { QueuePageWire } from "@/features/approvals/api/approvals.schemas";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { ApprovalsInbox } from "./approvals-inbox";

/** Unit tests have no access token, so the session is served directly for one role. */
function signInAs(role: Role): void {
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(searchParams = ""): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <ApprovalsInbox />
      <Toaster />
    </>,
    { searchParams },
  );
  return user;
}

async function rows(): Promise<HTMLElement[]> {
  const list = await screen.findByRole("list", { name: /Waiting for your decision/ });
  return within(list).getAllByRole("listitem");
}

describe("[APPR-001] ApprovalsInbox", () => {
  afterEach(() => {
    resetMockDb();
  });

  it("shows quotation discounts and sales orders waiting on the manager, with the count", async () => {
    signInAs("state_manager");
    show();

    const items = await rows();
    expect(
      screen.getByText(`${String(items.length)} waiting for your decision, oldest first.`),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Quotation discount").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Sales order").length).toBeGreaterThan(0);
    expect(screen.getByText("No District Manager to decide")).toBeInTheDocument();
    expect(screen.getAllByText(/discount asked$/).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Open the quotation" }).length).toBeGreaterThan(0);
  });

  it("needs a reason to reject, then removes the request from the inbox", async () => {
    signInAs("state_manager");
    const user = show();
    const [first] = await rows();
    if (first === undefined) {
      throw new Error("The inbox is empty");
    }
    const before = (await rows()).length;

    await user.click(within(first).getByRole("button", { name: /^Reject/ }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(
      await within(dialog).findByText("Say why. The person who asked reads it."),
    ).toBeVisible();
    await user.type(within(dialog).getByLabelText(/^Reason/), "Offer 8% instead");
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));

    expect(await screen.findByText("Rejected", { selector: "[data-title]" })).toBeInTheDocument();
    await waitFor(async () => {
      expect(await rows()).toHaveLength(before - 1);
    });
  });

  it("shows why the salesperson asked, on the row and again in the decision dialog", async () => {
    signInAs("state_manager");
    const user = show();
    const reason = "Repeat customer; matching a competitor's offer.";

    const asked = (await rows()).find((row) => within(row).queryByText(reason) !== null);
    if (asked === undefined) {
      throw new Error("No request carries a reason");
    }
    // Requests raised without one show nothing extra.
    expect((await rows()).some((row) => within(row).queryByText(reason) === null)).toBe(true);

    await user.click(within(asked).getByRole("button", { name: /^Approve/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/'s reason:|Their reason:/)).toBeInTheDocument();
    expect(within(dialog).getByText(reason)).toBeInTheDocument();
  });

  it("[QUOT-015] says on how many lines the GST slab was changed", async () => {
    signInAs("state_manager");
    const step = mockDb.approvalSteps.find(
      (item) => item.docType === "quotation" && item.role === "state_manager",
    );
    const quotation = mockDb.quotations.find((item) => item.id === step?.docId);
    if (quotation === undefined) throw new Error("No quotation waiting on a State Manager");
    quotation.gst_changed_lines = 2;
    const user = show();

    const changed = (await rows()).find(
      (row) => within(row).queryByText("GST changed on 2 lines") !== null,
    );
    if (changed === undefined) throw new Error("No row says the GST changed");
    // Rows whose slabs follow the HSN say nothing.
    expect(screen.getAllByText(/^GST changed on/)).toHaveLength(1);

    await user.click(within(changed).getByRole("button", { name: /^Approve/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/GST changed on 2 lines/)).toBeInTheDocument();
  });

  it("approves without a remark", async () => {
    signInAs("state_manager");
    const user = show();
    const [first] = await rows();
    if (first === undefined) {
      throw new Error("The inbox is empty");
    }

    await user.click(within(first).getByRole("button", { name: /^Approve/ }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Approve" }));

    expect(await screen.findByText("Approved", { selector: "[data-title]" })).toBeInTheDocument();
    expect(mockDb.approvalSteps.some((step) => step.decision === "approve")).toBe(true);
    // F-13 · The dialog goes at once, so the next row takes the next click.
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes the dialog and refreshes when someone decided the step first", async () => {
    signInAs("state_manager");
    server.use(
      http.post(buildApiUrl("/approvals/steps/:stepId/decision"), () =>
        HttpResponse.json(
          { error: { code: "step_already_decided", message: "decided" } },
          { status: 409 },
        ),
      ),
    );
    const user = show();
    const [first] = await rows();
    if (first === undefined) {
      throw new Error("The inbox is empty");
    }

    await user.click(within(first).getByRole("button", { name: /^Approve/ }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Approve" }),
    );

    expect(await screen.findByText("Already decided")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("includes lower steps from the URL, and offers no decisions without the permission", async () => {
    signInAs("employee");
    show("?below=true");

    await rows();
    expect(screen.getByRole("checkbox", { name: "Include steps below me" })).toBeChecked();
    expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
  });

  it("says when nothing is waiting", async () => {
    signInAs("state_manager");
    server.use(
      http.get(buildApiUrl("/approvals/pending"), () => {
        const body: QueuePageWire = {
          data: [],
          meta: { limit: 25, next_cursor: null, total: 0, total_capped: false },
        };
        return HttpResponse.json(body);
      }),
    );
    show();

    expect(await screen.findByText("Nothing waits on you")).toBeInTheDocument();
    expect(screen.getByText("Nothing is waiting for you.")).toBeInTheDocument();
  });
});

describe("[ADMN-010] A step named for one person (Reports to)", () => {
  afterEach(() => {
    resetMockDb();
  });

  function row(waitingOn: { id: string; full_name: string }): QueuePageWire["data"][number] {
    return {
      step_id: "step-named",
      seq: 1,
      role: "district_manager",
      stalled: false,
      waiting_on_person: waitingOn,
      doc_type: "sales_order",
      document: {
        id: "order-named",
        number: "SO-GJ-2026-27-00042",
        party_name: "Mehta Farms",
        total: "120000.00",
        is_provisional: false,
        raised_by: { id: "usr-077", full_name: "Ravi Joshi" },
        raised_at: "2026-12-07T05:30:00Z",
        discount_pct: null,
        request_remark: null,
        gst_changed_lines: 0,
      },
      waiting_since: "2026-12-07T05:30:00Z",
    };
  }

  function serve(data: QueuePageWire["data"]): void {
    server.use(
      http.get(buildApiUrl("/approvals/pending"), () => {
        const body: QueuePageWire = {
          data,
          meta: { limit: 25, next_cursor: null, total: data.length, total_capped: false },
        };
        return HttpResponse.json(body);
      }),
    );
  }

  it("says whom another's step waits on, by name", async () => {
    signInAs("state_manager");
    serve([row({ id: "usr-0xx", full_name: "Meera Shah" })]);
    show();
    const [first] = await rows();
    if (first === undefined) throw new Error("No row");
    expect(within(first).getByText("Waiting on Meera Shah")).toBeInTheDocument();
  });

  it("treats a step named for you as yours, whatever its role", async () => {
    signInAs("state_manager");
    const me = mockMeFor("state_manager").data;
    serve([row({ id: me.id, full_name: me.full_name })]);
    show();
    const [first] = await rows();
    if (first === undefined) throw new Error("No row");
    expect(within(first).queryByText(/^Waiting on /)).not.toBeInTheDocument();
    expect(within(first).queryByText("District Manager's step")).not.toBeInTheDocument();
  });
});
