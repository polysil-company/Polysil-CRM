import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import type { Partner } from "@/features/partners/api/partners.schemas";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { PartnerDetail } from "./partner-detail";
import { draftOfPartner, patchPartnerRequestOf } from "./partner-form";
import { EditPartner } from "./partner-pages";
import { PartnersList } from "./partners-list";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), notFound: vi.fn() }));

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(ui: React.JSX.Element, searchParams = ""): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      {ui}
      <Toaster />
    </>,
    { searchParams },
  );
  return user;
}

function idOf(name: string): string {
  const partner = mockDb.partners.find((item) => item.name === name);
  if (partner === undefined) throw new Error(`No ${name}`);
  return partner.id;
}

function employeesOf(name: string): string[] {
  return (mockDb.partners.find((item) => item.name === name)?.employees ?? []).map(
    (employee) => employee.full_name,
  );
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
  push.mockReset();
}

const PARTNER: Partner = {
  id: "prt-1",
  code: "CP-1",
  name: "Test Agro",
  type: "dealer",
  parent: null,
  territory: { id: "ter-1", name: "Rajkot", level: "district" },
  contactName: null,
  mobile: null,
  email: null,
  address: null,
  gstin: null,
  pan: null,
  gstRegistered: false,
  creditLimit: null,
  paymentTermsDays: null,
  active: true,
  users: 0,
  employees: [
    { id: "usr-002", name: "Priya Nair", active: true },
    { id: "usr-010", name: "Meera Iyer", active: false },
  ],
  youLookAfter: false,
  createdAt: "2026-04-10T05:30:00Z",
};

describe("[CHNL-003] [BE-064] The code on a correction", () => {
  it("goes when staff changed it, and never from a partner", () => {
    const draft = { ...draftOfPartner(PARTNER), code: " CP-2 " };
    expect(patchPartnerRequestOf(draft, PARTNER, true)).toEqual({ code: "CP-2" });
    expect(patchPartnerRequestOf(draft, PARTNER, false)).toEqual({});
  });
});

describe("[CHNL-012] Who looks after a partner: the request", () => {
  it("sends no employee_ids when the list is the same, in any order", () => {
    const draft = {
      ...draftOfPartner(PARTNER),
      employees: [...PARTNER.employees].reverse(),
    };
    expect(patchPartnerRequestOf(draft, PARTNER, true)).toEqual({});
  });

  it("sends the whole list when it changed, and [] to clear it", () => {
    const added = {
      ...draftOfPartner(PARTNER),
      employees: [...PARTNER.employees, { id: "usr-001", name: "Aarav Desai", active: true }],
    };
    expect(patchPartnerRequestOf(added, PARTNER, true)).toEqual({
      employee_ids: ["usr-002", "usr-010", "usr-001"],
    });
    const cleared = { ...draftOfPartner(PARTNER), employees: [] };
    expect(patchPartnerRequestOf(cleared, PARTNER, true)).toEqual({ employee_ids: [] });
  });

  it("never sends it for a partner user", () => {
    const cleared = { ...draftOfPartner(PARTNER), employees: [] };
    expect(patchPartnerRequestOf(cleared, PARTNER, false)).toEqual({});
  });
});

describe("[CHNL-012] Who looks after a partner: on screen", () => {
  beforeEach(reset);
  afterEach(reset);

  it("names them on the partner, marking someone who has left", async () => {
    signInAs("admin");
    show(<PartnerDetail partnerId={idOf("Patel Agro Traders")} />);

    const item = await screen.findByRole("list", { name: "Staff who look after it" });
    expect(within(item).getByText("Priya Nair")).toBeInTheDocument();
    expect(within(item).getByText("Meera Iyer")).toBeInTheDocument();
    expect(within(item).getByText("· left")).toBeInTheDocument();
  });

  it("filters the list to my dealers, and says who looks after each", async () => {
    signInAs("admin");
    const user = show(<PartnersList />);
    const list = await screen.findByRole("list", { name: "Partners" });
    expect(within(list).getByRole("link", { name: /^Shree Ganesh Agro Agency/ })).toHaveTextContent(
      "With Aarav Desai +1",
    );

    await user.click(screen.getByRole("checkbox", { name: "My dealers" }));

    await waitFor(() => {
      expect(
        within(screen.getByRole("list", { name: "Partners" })).getAllByRole("link"),
      ).toHaveLength(2);
    });
    const mine = within(screen.getByRole("list", { name: "Partners" }));
    expect(mine.getByRole("link", { name: /^Shree Ganesh Agro Agency/ })).toBeInTheDocument();
    expect(mine.getByRole("link", { name: /^Khodiyar Irrigation/ })).toBeInTheDocument();
  });

  it("offers no My dealers to a partner user", async () => {
    signInAs("dealer");
    show(<PartnersList />);

    await screen.findByRole("list", { name: "Partners" });
    expect(screen.queryByRole("checkbox", { name: "My dealers" })).not.toBeInTheDocument();
  });

  it("adds me, takes someone off, and saves the whole list", async () => {
    signInAs("admin");
    const user = show(<EditPartner partnerId={idOf("Patel Agro Traders")} />);

    const people = await screen.findByRole("list", { name: "Staff who look after it" });
    expect(
      within(people).getByText("Has left: take them off when someone else takes over"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Take Meera Iyer off" }));
    await user.click(screen.getByRole("button", { name: "Add me" }));
    expect(within(people).getByText("(you)")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(employeesOf("Patel Agro Traders")).toEqual(["Priya Nair", "Aarav Desai"]);
    });
  });

  it("adds a colleague from the staff directory", async () => {
    signInAs("admin");
    const user = show(<EditPartner partnerId={idOf("Ambika Krishi Kendra")} />);

    await user.click(await screen.findByLabelText("Looked after by (optional)"));
    await user.click(await screen.findByRole("option", { name: /Rohan Mehta/ }));
    expect(
      within(screen.getByRole("list", { name: "Staff who look after it" })).getByText(
        "Rohan Mehta",
      ),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(employeesOf("Ambika Krishi Kendra")).toEqual(["Rohan Mehta"]);
    });
  });

  it("puts the backend's refusal on the field", async () => {
    signInAs("admin");
    server.use(
      http.patch(buildApiUrl("/partners/:partnerId"), () =>
        HttpResponse.json(
          {
            error: {
              code: "validation_error",
              message: "Some fields need correcting.",
              fields: { employee_ids: "not an active staff user: usr-099" },
            },
          },
          { status: 422 },
        ),
      ),
    );
    const user = show(<EditPartner partnerId={idOf("Ambika Krishi Kendra")} />);

    await user.click(await screen.findByRole("button", { name: "Add me" }));
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByText("Not an active staff user: usr-099.")).toBeInTheDocument();
  });
});

describe("[CHNL-012] Who may change a partner (FS-110)", () => {
  beforeEach(reset);
  afterEach(reset);

  it("shows a district manager who looks after it, but not the picker", async () => {
    signInAs("district_manager");
    show(<EditPartner partnerId={idOf("Patel Agro Traders")} />);

    const named = await screen.findByText(/Meera Iyer \(left\)/);
    expect(named).toHaveTextContent("Priya Nair");
    expect(
      screen.getByText("Only an administrator changes who looks after a partner."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add me" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
  });

  it("puts an administrator-only refusal on the field", async () => {
    signInAs("admin");
    server.use(
      http.patch(buildApiUrl("/partners/:partnerId"), () =>
        HttpResponse.json(
          {
            error: {
              code: "employees_admin_only",
              message: "Only an administrator changes who looks after a dealer.",
            },
          },
          { status: 403 },
        ),
      ),
    );
    const user = show(<EditPartner partnerId={idOf("Ambika Krishi Kendra")} />);

    await user.click(await screen.findByRole("button", { name: "Add me" }));
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(
      await screen.findByText("Only an administrator changes who looks after a dealer"),
    ).toBeInTheDocument();
    expect(employeesOf("Ambika Krishi Kendra")).toEqual([]);
  });

  it("lets the officer who looks after a dealer correct its contact, and nothing else", async () => {
    signInAs("employee");
    const user = show(<EditPartner partnerId={idOf("Shree Ganesh Agro Agency")} />);

    const form = await screen.findByRole("form", {
      name: "Edit Shree Ganesh Agro Agency's contact",
    });
    expect(within(form).queryByLabelText("Business name")).not.toBeInTheDocument();
    expect(within(form).queryByLabelText(/Credit limit/)).not.toBeInTheDocument();
    const mobile = within(form).getByLabelText("Mobile (optional)");
    await user.clear(mobile);
    await user.type(mobile, "9876501234");
    await user.click(within(form).getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(mockDb.partners.find((item) => item.name === "Shree Ganesh Agro Agency")?.mobile).toBe(
        "919876501234",
      );
    });
  });

  it("keeps an officer out of a dealer they don't look after", async () => {
    signInAs("employee");
    show(<EditPartner partnerId={idOf("Patel Agro Traders")} />);

    expect(await screen.findByText("You can't change partners")).toBeInTheDocument();
  });

  it("offers Edit contact on a dealer I look after, and no quotation where only its staff quote", async () => {
    signInAs("employee");
    const { unmount } = renderWithProviders(
      <PartnerDetail partnerId={idOf("Shree Ganesh Agro Agency")} />,
    );
    expect(await screen.findByRole("link", { name: "Edit contact" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /New quotation/ })).toBeInTheDocument();
    unmount();

    renderWithProviders(<PartnerDetail partnerId={idOf("Patel Agro Traders")} />);
    await screen.findByRole("list", { name: "Staff who look after it" });
    expect(screen.queryByRole("link", { name: /Edit/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /New quotation/ })).not.toBeInTheDocument();
  });
});
