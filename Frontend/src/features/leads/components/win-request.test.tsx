import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { answerWinRequest, listLeads, transitionLead } from "@/features/leads/api/leads.api";
import type { LeadWire } from "@/features/leads/api/leads.schemas";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { LeadDetail } from "./lead-detail";
import { LeadsTable } from "./leads-table";
import { LeadsToolbar } from "./leads-toolbar";

vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}));

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function reset(): void {
  resetMockDb();
  writeMockRole("state_manager");
}

/** The demo dealer's lead the mock seeds as waiting for the dealer (FS-105). */
function waitingLead(): LeadWire {
  const lead = mockDb.leads.find((item) => item.win_request != null);
  if (lead === undefined) throw new Error("No lead waiting for its partner in the mock");
  return lead;
}

/** A lead in negotiation with a dealer or distributor, not a dealership inquiry. */
function partnerLeadInNegotiation(): LeadWire {
  const lead = mockDb.leads.find(
    (item) =>
      item.stage === "negotiation" &&
      item.assigned_partner !== null &&
      item.inquiry_type !== "dealership" &&
      item.merged_into === null,
  );
  if (lead === undefined) throw new Error("No partner lead in negotiation in the mock");
  return lead;
}

function showLead(leadId: string): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <LeadDetail leadId={leadId} />
      <Toaster />
    </>,
  );
  return user;
}

describe("[LEAD-021] A partner confirms a won lead, through the API", () => {
  afterEach(reset);

  it("asks the partner when staff mark a partner's lead won, and refuses lost while it waits", async () => {
    writeMockRole("state_manager");
    const lead = partnerLeadInNegotiation();

    const asked = await transitionLead({
      leadId: lead.id,
      body: {
        to_stage: "won",
        expected_stage: "negotiation",
        lost_reason_id: null,
        lost_note: null,
      },
      idempotencyKey: "win-1",
    });
    expect(asked.stage).toBe("negotiation");
    expect(asked.winRequest).toMatchObject({ via: "stage_change" });
    expect(asked.winRequest?.requestedBy).not.toBeNull();
    expect(asked.winPending).toBe(true);

    await expect(
      transitionLead({
        leadId: lead.id,
        body: {
          to_stage: "lost",
          expected_stage: "negotiation",
          lost_reason_id: "x",
          lost_note: null,
        },
        idempotencyKey: "lost-1",
      }),
    ).rejects.toMatchObject({ status: 409, code: "win_request_open" });
  });

  it("sends requested_at back exactly, and refuses a stale one, staff and a decline with no reason", async () => {
    const lead = waitingLead();
    const requestedAt = lead.win_request?.requested_at ?? "";
    // The backend's form: microseconds and an offset, not what Date would print.
    expect(requestedAt).toMatch(/\.\d{6}\+00:00$/);

    writeMockRole("state_manager");
    await expect(
      answerWinRequest({
        leadId: lead.id,
        body: { decision: "confirm", requested_at: requestedAt },
        idempotencyKey: "a-1",
      }),
    ).rejects.toMatchObject({ status: 403, code: "win_confirm_partner_only" });

    writeMockRole("dealer");
    await expect(
      answerWinRequest({
        leadId: lead.id,
        body: { decision: "confirm", requested_at: "2026-12-07T04:45:00Z" },
        idempotencyKey: "a-2",
      }),
    ).rejects.toMatchObject({ status: 409, code: "win_request_changed" });
    await expect(
      answerWinRequest({
        leadId: lead.id,
        body: { decision: "decline", requested_at: requestedAt },
        idempotencyKey: "a-3",
      }),
    ).rejects.toMatchObject({ status: 422, code: "remark_required" });

    const won = await answerWinRequest({
      leadId: lead.id,
      body: { decision: "confirm", requested_at: requestedAt },
      idempotencyKey: "a-4",
    });
    expect(won.stage).toBe("won");
    expect(won.winRequest).toBeNull();
    await expect(
      answerWinRequest({
        leadId: lead.id,
        body: { decision: "confirm", requested_at: requestedAt },
        idempotencyKey: "a-5",
      }),
    ).rejects.toMatchObject({ status: 409, code: "no_win_request" });
  });

  it("lists only the waiting leads with win_pending=true", async () => {
    writeMockRole("state_manager");
    const page = await listLeads({
      cursor: null,
      pageSize: 100,
      sort: "createdAt",
      order: "desc",
      q: "",
      stage: [],
      source: null,
      type: null,
      areas: [],
      campaign: null,
      winPending: true,
    });
    expect(page.items.map((lead) => lead.id)).toEqual([waitingLead().id]);
    expect(page.items[0]?.winPending).toBe(true);
  });
});

describe("[LEAD-021] The lead page while a win waits for the partner", () => {
  afterEach(reset);

  it("shows staff who it waits for, hides delete and the stage menu, and withdraws", async () => {
    signInAs("admin");
    const lead = waitingLead();
    const user = showLead(lead.id);

    const banner = await screen.findByRole("region", { name: "Win waiting for the partner" });
    // The staff wording once the session says who is reading.
    expect(
      await within(banner).findByText(
        `Waiting for ${lead.assigned_partner?.name ?? ""} to confirm the win`,
      ),
    ).toBeInTheDocument();
    expect(within(banner).getByText(/a subsidy application was started/)).toBeInTheDocument();
    expect(within(banner).getByText(/ by /)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    // Lost waits for the partner's answer too; contacting on is still offered.
    await user.click(screen.getByRole("button", { name: "Update stage" }));
    const menu = await screen.findByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "Mark as qualified" })).toBeInTheDocument();
    expect(within(menu).queryByRole("menuitem", { name: "Mark as lost…" })).not.toBeInTheDocument();
    await user.keyboard("{Escape}");

    await user.click(within(banner).getByRole("button", { name: "Withdraw" }));

    expect(await screen.findByText("Win request withdrawn")).toBeInTheDocument();
    await waitFor(() => {
      expect(
        screen.queryByRole("region", { name: "Win waiting for the partner" }),
      ).not.toBeInTheDocument();
    });
    expect(lead.win_request).toBeNull();
  });

  it("says a staff win on a partner's lead goes to the partner first", async () => {
    signInAs("state_manager");
    const lead = partnerLeadInNegotiation();
    const user = showLead(lead.id);

    await user.click(await screen.findByRole("button", { name: "Update stage" }));
    await user.click(await screen.findByRole("menuitem", { name: "Mark as won" }));
    const dialog = await screen.findByRole("dialog", { name: "Mark as won" });
    expect(
      within(dialog).getByText(
        `${lead.assigned_partner?.name ?? ""} is asked to confirm first. The lead is won when they do.`,
      ),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Mark as won" }));

    expect(
      await screen.findByText(`Sent to ${lead.assigned_partner?.name ?? ""} to confirm`),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("region", { name: "Win waiting for the partner" }),
    ).toBeInTheDocument();
    expect(lead.stage).toBe("negotiation");
  });

  it("lets the dealer say not won, with a reason, and never shows who asked", async () => {
    signInAs("dealer");
    const lead = waitingLead();
    const user = showLead(lead.id);

    const banner = await screen.findByRole("region", { name: "Win waiting for the partner" });
    expect(within(banner).getByText("Waiting for you to confirm the win")).toBeInTheDocument();
    expect(within(banner).queryByText(/ by /)).not.toBeInTheDocument();
    expect(within(banner).queryByRole("button", { name: "Withdraw" })).not.toBeInTheDocument();

    await user.click(within(banner).getByRole("button", { name: "Not won" }));
    const dialog = await screen.findByRole("dialog", { name: "Not won" });
    await user.click(within(dialog).getByRole("button", { name: "Not won" }));
    expect(await within(dialog).findByText("Say why it is not won")).toBeInTheDocument();

    await user.type(
      within(dialog).getByRole("textbox", { name: "Why is it not won?" }),
      "The farmer bought elsewhere",
    );
    await user.click(within(dialog).getByRole("button", { name: "Not won" }));

    expect(await screen.findByText("Told Polysil it is not won")).toBeInTheDocument();
    await waitFor(() => {
      expect(lead.win_request).toBeNull();
    });
    expect(lead.stage).toBe("contacted");
  });

  it("lets the dealer confirm the win", async () => {
    signInAs("dealer");
    const lead = waitingLead();
    const user = showLead(lead.id);

    const banner = await screen.findByRole("region", { name: "Win waiting for the partner" });
    await user.click(within(banner).getByRole("button", { name: "Confirm win" }));

    expect(await screen.findByText("Lead won")).toBeInTheDocument();
    await waitFor(() => {
      expect(lead.stage).toBe("won");
    });
  });

  it("tells the dealer to reload when the request changed meanwhile", async () => {
    signInAs("dealer");
    const lead = waitingLead();
    const user = showLead(lead.id);
    const banner = await screen.findByRole("region", { name: "Win waiting for the partner" });
    if (lead.win_request) lead.win_request.requested_at = "2026-12-08T01:00:00.000000+00:00";

    await user.click(within(banner).getByRole("button", { name: "Confirm win" }));

    expect(await screen.findByText("The request has changed")).toBeInTheDocument();
    expect(lead.stage).toBe("contacted");
  });
});

describe("[LEAD-021] Awaiting the partner, on the leads list", () => {
  afterEach(reset);

  it("filters to the waiting leads and marks them", async () => {
    signInAs("admin");
    const sent: URL[] = [];
    server.use(
      http.get(buildApiUrl("/leads"), ({ request }) => {
        sent.push(new URL(request.url));
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <LeadsToolbar />
        <LeadsTable />
      </>,
    );
    await screen.findByRole("table", { name: "Leads" });

    const filter = screen.getByRole("button", { name: "Awaiting the partner" });
    expect(filter).toHaveAttribute("aria-pressed", "false");
    await user.click(filter);

    await waitFor(() => {
      expect(sent.at(-1)?.searchParams.get("win_pending")).toBe("true");
    });
    expect(filter).toHaveAttribute("aria-pressed", "true");
    const table = screen.getByRole("table", { name: "Leads" });
    expect(await within(table).findByText(waitingLead().farmer_name)).toBeInTheDocument();
    expect(within(table).getByText("Awaiting the partner")).toBeInTheDocument();
  });
});
