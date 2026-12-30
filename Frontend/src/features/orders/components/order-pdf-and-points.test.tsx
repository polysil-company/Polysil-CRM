import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import type { OrderWire } from "@/features/orders/api/orders.schemas";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole, writeMockScenario } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { OrderDetail } from "./order-detail";

vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ push: vi.fn() }),
}));

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function seeded(match: (order: OrderWire) => boolean): OrderWire {
  const order = mockDb.orders.find(match);
  if (order === undefined) throw new Error("No such order in the mock");
  return order;
}

/** Makes the order the signed-in dealer's own, so a partner user can read it. */
function ownedByDealer(order: OrderWire): void {
  const mine = mockMeFor("dealer").data.partner;
  if (mine !== null && mine !== undefined) {
    order.partner = { id: mine.id, name: mine.name ?? "Dealer", partner_type: "dealer" };
  }
}

function stubNewTab(): { closed: boolean; opener: unknown; location: { href: string } } {
  const tab = { closed: false, opener: {}, location: { href: "" }, close: vi.fn() };
  vi.stubGlobal(
    "open",
    vi.fn(() => tab),
  );
  return tab;
}

function showOrder(orderId: string): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <OrderDetail orderId={orderId} />
      <Toaster />
    </>,
  );
  return user;
}

function reset(): void {
  resetMockDb();
  writeMockRole("state_manager");
  writeMockScenario("realistic");
  vi.unstubAllGlobals();
}

describe("[SO-014] The order's PDF at every stage, and the internal copy", () => {
  afterEach(reset);

  it("offers a draft's PDF, marked as a draft, with staff's internal copy beside it", async () => {
    signInAs("state_manager");
    const draft = seeded((order) => order.status === "draft");
    const tab = stubNewTab();
    const user = showOrder(draft.id);

    await user.click(await screen.findByRole("button", { name: "Download draft PDF" }));

    await waitFor(() => {
      expect(tab.location.href).toMatch(/-draft\.pdf$/);
    });
    expect(screen.getByRole("button", { name: "Download internal copy" })).toBeEnabled();
  });

  it("asks for the internal copy with copy=internal", async () => {
    signInAs("state_manager");
    const pending = seeded((order) => order.status === "submitted");
    const tab = stubNewTab();
    const user = showOrder(pending.id);

    expect(
      await screen.findByRole("button", { name: "Download PDF (pending approval)" }),
    ).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Download internal copy" }));

    await waitFor(() => {
      expect(tab.location.href).toMatch(/-pending-internal\.pdf$/);
    });
  });

  it("gives a dealer the customer copy only", async () => {
    signInAs("dealer");
    const pending = seeded((order) => order.status === "submitted");
    ownedByDealer(pending);
    showOrder(pending.id);

    expect(
      await screen.findByRole("button", { name: "Download PDF (pending approval)" }),
    ).toBeEnabled();
    expect(
      screen.queryByRole("button", { name: "Download internal copy" }),
    ).not.toBeInTheDocument();
  });

  it("says the server is busy making other PDFs, so the reader tries again", async () => {
    signInAs("state_manager");
    const draft = seeded((order) => order.status === "draft");
    stubNewTab();
    server.use(
      http.get(buildApiUrl("/orders/:orderId/pdf"), () =>
        HttpResponse.json(
          { error: { code: "busy", message: "Two PDFs are being made." } },
          { status: 503 },
        ),
      ),
    );
    const user = showOrder(draft.id);

    await user.click(await screen.findByRole("button", { name: "Download draft PDF" }));

    expect(await screen.findByText("Busy making other PDFs")).toBeInTheDocument();
    expect(screen.getByText("Try again in a moment.")).toBeInTheDocument();
  });

  it("shows no PDF on a cancelled order", async () => {
    signInAs("state_manager");
    const cancelled = seeded((order) => order.status === "cancelled");
    showOrder(cancelled.id);

    await screen.findByRole("heading", { level: 2 });
    expect(screen.queryByRole("button", { name: /PDF|internal copy/ })).not.toBeInTheDocument();
  });
});

describe("[RWD-005] Reward points on a sales order", () => {
  afterEach(reset);

  it("shows the points an order in progress is expected to earn, for each holder", async () => {
    signInAs("state_manager");
    const order = seeded((item) => item.status === "approved" && item.order_type === "commercial");
    server.use(
      http.get(buildApiUrl("/orders/:orderId"), () =>
        HttpResponse.json({
          data: {
            ...order,
            points: {
              kind: "expected",
              holders: [
                { holder: "partner", name: "Shah Irrigation", points: 120 },
                { holder: "staff", name: "Ravi Patel", points: 40 },
              ],
              as_of: "2026-12-07",
            },
          },
        }),
      ),
    );
    showOrder(order.id);

    expect(await screen.findByRole("heading", { name: "Expected points" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "Final points are set when the order is fully dispatched or closed, on what was sent.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Shah Irrigation")).toBeInTheDocument();
    expect(screen.getByText("120 points")).toBeInTheDocument();
    expect(screen.getByText("Ravi Patel")).toBeInTheDocument();
    expect(screen.getByText("40 points")).toBeInTheDocument();
  });

  it("says Points earned once the order is fully dispatched", async () => {
    signInAs("state_manager");
    const order = seeded((item) => item.status === "dispatched");
    order.order_type = "commercial";
    showOrder(order.id);

    expect(await screen.findByRole("heading", { name: "Points earned" })).toBeInTheDocument();
    expect(screen.getByText(/Credited for what was sent/)).toBeInTheDocument();
  });

  it("hides the box on a draft, where no points apply yet", async () => {
    signInAs("state_manager");
    const draft = seeded((order) => order.status === "draft");
    showOrder(draft.id);

    await screen.findByRole("button", { name: "Download draft PDF" });
    expect(screen.queryByRole("heading", { name: "Expected points" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Points earned" })).not.toBeInTheDocument();
  });
});

describe("[ADMN-010] The order's step waiting on a named manager", () => {
  afterEach(reset);

  it("says Waiting on <name> instead of the role's place in the chain", async () => {
    signInAs("state_manager");
    const order = seeded((item) => item.status === "submitted" && item.approval !== null);
    const waiting = order.approval?.steps.find((step) => step.decision == null);
    if (waiting === undefined) throw new Error("No waiting step");
    server.use(
      http.get(buildApiUrl("/orders/:orderId"), () =>
        HttpResponse.json({
          data: {
            ...order,
            approval:
              order.approval === null || order.approval === undefined
                ? null
                : {
                    ...order.approval,
                    steps: order.approval.steps.map((step) =>
                      step.id === waiting.id
                        ? {
                            ...step,
                            stalled: false,
                            waiting_on_person: { id: "usr-0xx", full_name: "Meera Shah" },
                          }
                        : step,
                    ),
                  },
          },
        }),
      ),
    );
    showOrder(order.id);

    const steps = await screen.findByRole("list", { name: "Approval steps, in order" });
    expect(await within(steps).findByText("Waiting on Meera Shah")).toBeInTheDocument();
  });
});
