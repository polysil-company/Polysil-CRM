import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { NewQuotation } from "./quotation-builder-pages";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

/** Two debounces (search, then pricing) sit between typing and the figures. */
const PRICED = { timeout: 4000 };
/** A test that prices items waits on those debounces more than once. */
const PRICING_TEST = { timeout: 15_000 };

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function partnerNamed(name: string): string {
  const partner = mockDb.partners.find((item) => item.name === name);
  if (partner === undefined) throw new Error(`No ${name} in the mock database`);
  return partner.id;
}

function show(partnerId: string | null): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <NewQuotation leadId={null} partnerId={partnerId} />
      <Toaster />
    </>,
  );
  return user;
}

function reset(): void {
  push.mockReset();
  resetMockDb();
  writeMockRole("admin");
}

describe("[QUOT-019] Who a new quotation is for", () => {
  afterEach(reset);

  it("sends a farmer's quotation to the leads", async () => {
    signInAs("admin");
    show(null);

    expect(await screen.findByRole("link", { name: "Go to leads" })).toHaveAttribute(
      "href",
      "/leads",
    );
  });

  it("starts a dealer's own quotation once a dealer is picked", async () => {
    signInAs("admin");
    const user = show(null);
    const start = await screen.findByRole("button", { name: "Start the quotation" });
    expect(start).toBeDisabled();

    await user.click(screen.getByLabelText("Dealer or distributor"));
    await user.click(await screen.findByRole("option", { name: /Shree Ganesh Agro Agency/ }));
    await user.click(start);

    expect(push).toHaveBeenCalledWith(
      `/quotations/new?partner=${partnerNamed("Shree Ganesh Agro Agency")}`,
    );
  });

  it("lists only the dealers I look after when asked", async () => {
    signInAs("admin");
    const user = show(null);

    await user.click(
      await screen.findByRole("checkbox", { name: "Only the dealers I look after" }),
    );
    await user.click(screen.getByLabelText("Dealer or distributor"));

    // Aarav Desai (the admin) looks after Shree Ganesh and Khodiyar, not Patel Agro.
    expect(
      await screen.findByRole("option", { name: /Shree Ganesh Agro Agency/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Khodiyar Irrigation/ })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Patel Agro Traders/ })).not.toBeInTheDocument();
  });
});

describe("[QUOT-019] NewQuotation for a dealer", () => {
  afterEach(reset);

  it(
    "fills the party from the dealer, offers commercial or industrial, and saves with no lead",
    PRICING_TEST,
    async () => {
      signInAs("admin");
      const partnerId = partnerNamed("Shree Ganesh Agro Agency");
      const user = show(partnerId);

      const form = await screen.findByRole("form", { name: "New quotation for a dealer" });
      expect(within(form).getByText(/Dealer buying stock, at their rates/)).toBeInTheDocument();
      expect(within(form).getByRole("textbox", { name: "Name" })).toHaveValue(
        "Shree Ganesh Agro Agency",
      );
      const types = within(form).getByRole("radiogroup", { name: "Sales type" });
      expect(within(types).getAllByRole("radio")).toHaveLength(2);
      expect(within(types).getByRole("radio", { name: "Commercial" })).toBeInTheDocument();
      await user.click(within(types).getByRole("radio", { name: "Industrial" }));

      const item = screen.getByRole("listitem", { name: "Item 1" });
      await user.type(within(item).getByLabelText("Product"), "pipe");
      const [option] = await screen.findAllByRole("option", {}, PRICED);
      if (option === undefined) throw new Error("The product search showed no options");
      await user.click(option);
      await user.type(within(item).getByLabelText("Quantity"), "5");
      expect(await within(item).findByText("Rate", {}, PRICED)).toBeInTheDocument();

      const before = mockDb.quotations.length;
      await user.click(await screen.findByRole("button", { name: "Save draft" }, PRICED));

      await waitFor(() => {
        expect(push).toHaveBeenCalledTimes(1);
      }, PRICED);
      const [saved] = mockDb.quotations;
      expect(mockDb.quotations).toHaveLength(before + 1);
      expect(saved).toMatchObject({ buyer: "partner", lead: null, sales_type: "industrial" });
      expect(saved?.partner?.id).toBe(partnerId);
      expect(push).toHaveBeenCalledWith(`/quotations/${saved?.id ?? ""}`);
    },
  );

  it("won't quote a closed dealer", async () => {
    signInAs("admin");
    show(partnerNamed("Balagam Krishi Seva"));

    expect(await screen.findByText("Balagam Krishi Seva is closed")).toBeInTheDocument();
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("says so when the dealer isn't found", async () => {
    signInAs("admin");
    show("0000009a-0000-4000-8000-0000000000ff");

    expect(await screen.findByText("Dealer not found")).toBeInTheDocument();
  });
});
