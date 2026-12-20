import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { patchLead } from "@/features/leads/api/leads.api";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { LeadDetail } from "./lead-detail";

vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}));

type LeadRow = (typeof mockDb.leads)[number];

/** A won lead with a dealer, its % cleared so each test starts from nothing. */
function wonLeadWithDealer(): LeadRow {
  const lead = mockDb.leads.find(
    (item) => item.stage === "won" && item.assigned_partner !== null && item.merged_into === null,
  );
  if (lead === undefined) throw new Error("No won lead with a dealer");
  lead.commission_pct = null;
  return lead;
}

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(ui: React.JSX.Element): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      {ui}
      <Toaster />
    </>,
  );
  return user;
}

let keys = 0;
function key(): string {
  keys += 1;
  return `lead-commission-${String(keys)}`;
}

async function failureOf(call: Promise<unknown>): Promise<unknown> {
  return call.then(
    () => null,
    (caught: unknown) => caught,
  );
}

describe("[LEAD-010] The dealer's commission on a lead (FS-110)", () => {
  afterEach(() => {
    resetMockDb();
    writeMockRole("admin");
  });

  it("sets it on a won lead, checking the range before sending", async () => {
    signInAs("admin");
    const lead = wonLeadWithDealer();
    const user = show(<LeadDetail leadId={lead.id} />);

    expect(await screen.findByText("Not set yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Set the dealer's commission/ }));
    const dialog = await screen.findByRole("dialog", { name: "Dealer commission" });
    const pct = within(dialog).getByLabelText("Commission %");
    await user.type(pct, "30");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("At most 25%.")).toBeInTheDocument();
    expect(pct).toHaveAttribute("aria-invalid", "true");

    await user.clear(pct);
    await user.type(pct, "4.5");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Commission % saved")).toBeInTheDocument();
    expect(await screen.findByText("4.5%")).toBeInTheDocument();
    expect(lead.commission_pct).toBe("4.50");
  });

  it("says why when the commission is already settled", async () => {
    signInAs("admin");
    const lead = wonLeadWithDealer();
    server.use(
      http.patch(buildApiUrl("/leads/:leadId"), () =>
        HttpResponse.json(
          { error: { code: "commission_settled", message: "Already paid." } },
          { status: 409 },
        ),
      ),
    );
    const user = show(<LeadDetail leadId={lead.id} />);

    await user.click(await screen.findByRole("button", { name: /Set the dealer's commission/ }));
    const dialog = await screen.findByRole("dialog", { name: "Dealer commission" });
    await user.type(within(dialog).getByLabelText("Commission %"), "5");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "The commission is settled",
    );
  });

  it("is staff only, needs a dealer, and leaves the won lead's other fields closed", async () => {
    const lead = wonLeadWithDealer();
    writeMockRole("admin");
    const saved = await patchLead({
      leadId: lead.id,
      body: { commission_pct: "5" },
      idempotencyKey: key(),
    });
    expect(saved.commissionPct).toBe("5.00");

    const other = await failureOf(
      patchLead({
        leadId: lead.id,
        body: { commission_pct: "6", village: "Elsewhere" },
        idempotencyKey: key(),
      }),
    );
    expect(isApiError(other) ? other.code : null).toBe("stage_terminal");

    const noDealer = mockDb.leads.find(
      (item) => item.assigned_partner === null && item.stage === "contacted",
    );
    if (noDealer === undefined) throw new Error("No open lead without a dealer");
    const missing = await failureOf(
      patchLead({ leadId: noDealer.id, body: { commission_pct: "5" }, idempotencyKey: key() }),
    );
    expect(readFieldErrors(missing)?.commission_pct).toMatch(/Assign a dealer/);

    writeMockRole("dealer");
    const partner = await failureOf(
      patchLead({ leadId: lead.id, body: { commission_pct: "5" }, idempotencyKey: key() }),
    );
    expect(isApiError(partner) ? partner.code : null).toBe("commission_pct_staff_only");
  });
});
