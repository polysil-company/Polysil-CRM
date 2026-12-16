import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { getPortalMe } from "@/features/portal/api/portal.api";
import { patchSettings } from "@/features/settings/api/settings.api";
import {
  createPortalComplaint,
  createPortalEnquiry,
  getAdminContent,
} from "@/features/website/api/website.api";
import { itemsOfKind } from "@/features/website/lib/member-items";
import { sectionOf } from "@/features/website/lib/site-sections";
import { registerAccessTokenProvider } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { buildApiUrl } from "@/lib/api/url";
import { writeMockConsumerMobile, writeMockRole } from "@/lib/dev/mock-settings";
import { resetMockDb } from "@/mocks/db";
import { mockConsumerMe, registerWebsiteNewcomer } from "@/mocks/handlers/portal";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { SiteSectionCard } from "./admin/site-section-card";
import { FarmerActionDialogs, farmerRefusal } from "./farmer-actions";
import { ProfileForm } from "./profile-form";
import { SiteSignInPage } from "./site-sign-in-page";

vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), prefetch: vi.fn() }),
}));

/** A farmer with a shipped order, in the seeded data. */
const HITESH = "+916798273387";

function reset(): void {
  registerAccessTokenProvider(null);
  resetMockDb();
  writeMockConsumerMobile(null);
  writeMockRole("admin");
}

/** Farmers reach the website's member pages only while the farmers' portal is on. */
async function portalOn(): Promise<void> {
  writeMockRole("admin");
  await patchSettings({ values: { consumer_portal: "on" } });
}

function signInAsFarmer(mobile: string): void {
  writeMockConsumerMobile(mobile);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockConsumerMe())));
}

describe("[SITE-001] The website opens on its sign-in", () => {
  afterEach(reset);

  it("asks for a mobile number first, beside what the admin wrote about Polysil", async () => {
    reset();
    renderWithProviders(<SiteSignInPage initialSite={null} next={null} themeToggle={null} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Sign in to Polysil");
    expect(screen.getByRole("button", { name: "Send code" })).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Water every root. Waste no drop." }),
    ).toBeInTheDocument();
    // The products the admin marked for the public page, by name only.
    expect(await screen.findByText("Inline drip lateral")).toBeInTheDocument();
    expect(screen.queryByText("Screen & disc filters")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Staff and dealer sign-in" })).toHaveAttribute(
      "href",
      "/sign-in",
    );
  });
});

describe("[SITE-005] A farmer raises a complaint from the website", () => {
  afterEach(reset);

  it("asks what went wrong, then gives the complaint number", async () => {
    reset();
    await portalOn();
    signInAsFarmer(HITESH);
    const user = userEvent.setup();
    renderWithProviders(<FarmerActionDialogs products={[]} />, {
      searchParams: "?action=complaint",
    });
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Raise a complaint" })).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Send complaint" }));
    expect(await within(dialog).findByText("Tell us what went wrong.")).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText("What went wrong?"), "Leaks");
    await user.click(within(dialog).getByRole("button", { name: "Send complaint" }));
    expect(
      await screen.findByRole("heading", { name: "Complaint registered" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Your complaint number is /)).toBeInTheDocument();
  });
});

describe("[SITE-005] The website forms' refusals (FS-096)", () => {
  afterEach(reset);

  it("words each refusal so the farmer knows what to do", () => {
    const refusal = (status: number, code: string): ApiError =>
      new ApiError({
        kind: "http",
        status,
        code,
        message: code,
        dataId: "SITE-005",
        requestId: "r-1",
        method: "POST",
        path: "/portal/complaints",
      });
    expect(farmerRefusal(refusal(409, "profile_required"))).toMatch(/name and place first/);
    expect(farmerRefusal(refusal(422, "no_territory"))).toMatch(/don't know your district/);
    expect(farmerRefusal(refusal(503, "no_checker"))).toMatch(/No one is taking complaints/);
    expect(farmerRefusal(refusal(429, "too_many"))).toMatch(/three today/);
  });

  it("refuses a fourth complaint in a day with the backend's 429", async () => {
    reset();
    await portalOn();
    signInAsFarmer(HITESH);
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <FarmerActionDialogs products={[]} />
        <Toaster />
      </>,
      { searchParams: "?action=complaint" },
    );
    for (let sent = 0; sent < 3; sent += 1) {
      await createPortalComplaint({
        body: { order_no: null, description: `Leak ${String(sent)}` },
        idempotencyKey: `k-${String(sent)}`,
      });
    }
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("What went wrong?"), "Another leak");
    await user.click(within(dialog).getByRole("button", { name: "Send complaint" }));
    expect(await screen.findByText(/You've sent three today/)).toBeInTheDocument();
  });

  it("says a fourth request in a day is already with us, without a new number", async () => {
    reset();
    await portalOn();
    signInAsFarmer(HITESH);
    const answers = [];
    for (let sent = 0; sent < 4; sent += 1) {
      answers.push(
        await createPortalEnquiry({
          body: { product_ids: [], land_hectares: null, note: `Need ${String(sent)}` },
          idempotencyKey: `e-${String(sent)}`,
        }),
      );
    }
    expect(answers.map((answer) => answer.created)).toContain(false);
    const repeat = answers.at(-1);
    expect(repeat?.created).toBe(false);
  });
});

describe("[SITE-006] A farmer asks for a quote from the website", () => {
  afterEach(reset);

  it("needs a product or a note, then gives the inquiry number", async () => {
    reset();
    await portalOn();
    const products = itemsOfKind((await getAdminContent()).items, "product");
    signInAsFarmer(HITESH);
    const user = userEvent.setup();
    renderWithProviders(<FarmerActionDialogs products={products} />, {
      searchParams: "?action=request",
    });
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Send request" }));
    expect(
      await within(dialog).findByText("Choose a product, or tell us what you need."),
    ).toBeInTheDocument();

    await user.click(within(dialog).getByRole("checkbox", { name: /HDPE pipes/ }));
    await user.click(within(dialog).getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("heading", { name: "Request sent" })).toBeInTheDocument();
    expect(screen.getByText(/Your inquiry number is /)).toBeInTheDocument();
  });
});

describe("[SITE-003] A farmer new to Polysil gives a name and place", () => {
  afterEach(reset);

  it("asks for the name and district before saving", async () => {
    reset();
    await portalOn();
    const newcomer = registerWebsiteNewcomer("919123400077");
    signInAsFarmer(newcomer.mobile);
    const me = await getPortalMe();
    expect(me.profileComplete).toBe(false);
    const user = userEvent.setup();
    renderWithProviders(<ProfileForm me={me} />);
    await user.click(await screen.findByRole("button", { name: "Save and continue" }));
    expect(await screen.findByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Choose your district.")).toBeInTheDocument();
  });
});

describe("[SITE-009] A section of the website in the admin tab", () => {
  afterEach(reset);

  it("lists the items in order, hides one, and reads only without edit rights", async () => {
    reset();
    const content = await getAdminContent();
    const section = sectionOf("core_value");
    const values = itemsOfKind(content.items, "core_value");
    const first = values[0];
    expect(first).toBeDefined();
    if (first === undefined) return;
    const user = userEvent.setup();
    const view = renderWithProviders(
      <>
        <SiteSectionCard section={section} items={values} groups={[]} canEdit />
        <Toaster />
      </>,
    );
    const list = screen.getByRole("list", { name: "Core values" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(values.length);
    expect(screen.getByRole("button", { name: `Move ${first.title} up` })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: `Hide ${first.title}` }));
    expect(await screen.findByText(`${first.title} is hidden`)).toBeInTheDocument();
    const saved = await getAdminContent();
    expect(saved.items.find((item) => item.id === first.id)?.visible).toBe(false);

    view.unmount();
    renderWithProviders(
      <SiteSectionCard section={section} items={values} groups={[]} canEdit={false} />,
    );
    expect(screen.queryByRole("button", { name: "Add core value" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: `Edit ${first.title}` })).not.toBeInTheDocument();
  });

  it("adds an item through the editor, refusing it without its required fields", async () => {
    reset();
    const section = sectionOf("core_value");
    const user = userEvent.setup();
    renderWithProviders(<SiteSectionCard section={section} items={[]} groups={[]} canEdit />);
    expect(screen.getByText(/Nothing in core values yet/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add core value" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /^Add/ }));
    expect(await within(dialog).findByText("Enter the value.")).toBeInTheDocument();
  });
});
