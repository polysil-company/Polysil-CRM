import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { useEffect, useState } from "react";
import type * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { listApplications } from "@/features/subsidy/api/subsidy-applications.api";
import type { Application } from "@/features/subsidy/api/subsidy-applications.schemas";
import { ApplicationDetail } from "@/features/subsidy/components/application-detail";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { MOCK_PRODUCTS } from "@/mocks/data/quotations";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { NewQuotation } from "./quotation-builder-pages";
import { QuotationDetail } from "./quotation-detail";
import { QuotationSubsidyStep } from "./quotation-subsidy";

const push = vi.fn();
vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ push }),
}));

/** The backend refuses any other quantity of the item, except on a `rates_only` preview. */
function sellInPacks(productId: string, multiple: string): void {
  const product = mockDb.products.find((item) => item.id === productId);
  if (product === undefined) throw new Error("No such product");
  product.pack_multiple = multiple;
}

const SETTLE = { timeout: 5000 };
const LONG = { timeout: 25_000 };
const DESIGN_PATH = "/subsidy-applications/:applicationId/calculation-request";
const pipe = MOCK_PRODUCTS[0];
const lateral = MOCK_PRODUCTS[1];
const filter = MOCK_PRODUCTS[3];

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

/** An application on a drip lead, whose seeded design has two picked items and a typed one. */
async function application(status: Application["status"] = "open"): Promise<Application> {
  const page = await listApplications({
    status,
    stage: null,
    q: "",
    leadId: null,
    cursor: null,
  });
  const found = page.items.find((item) => status !== "open" || item.systemType === "drip");
  if (found === undefined) throw new Error(`No ${status} application in the seed`);
  return found;
}

/** Drops the seeded design's typed line, so every item has a price and the subsidy can be filled. */
function pickEveryItem(applicationId: string): void {
  const stored = mockDb.subsidyDesigns.get(applicationId);
  if (stored === undefined) throw new Error("No stored design");
  mockDb.subsidyDesigns.set(applicationId, {
    ...stored,
    crops: stored.crops.map((crop) => ({
      ...crop,
      lines: crop.lines?.filter((line) => line.product_id != null),
    })),
  });
}

async function saveDraft(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  // the button names its last result for a moment after a refusal
  const save = await screen.findByRole("button", { name: /Save draft/ }, SETTLE);
  await waitFor(() => {
    expect(save).toBeEnabled();
  }, SETTLE);
  await user.click(save);
  await waitFor(() => {
    expect(push).toHaveBeenCalled();
  }, SETTLE);
}

function startAsAdmin(): void {
  signInAs("admin");
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
  push.mockReset();
}

describe("[SUBS-023] Create quotation on an application", () => {
  beforeEach(startAsAdmin);
  afterEach(reset);

  it("opens a quotation for the same lead with the application named", async () => {
    const { id, lead } = await application();
    show(<ApplicationDetail applicationId={id} />);
    expect(await screen.findByRole("link", { name: "Create quotation" }, SETTLE)).toHaveAttribute(
      "href",
      `/quotations/new?lead=${lead.id}&application=${id}`,
    );
  });

  it("isn't offered on a cancelled application", async () => {
    const { id, number } = await application("cancelled");
    show(<ApplicationDetail applicationId={id} />);
    expect(await screen.findByRole("heading", { name: number }, SETTLE)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Create quotation" })).not.toBeInTheDocument();
  });
});

describe("[SUBS-023] The builder from an application", () => {
  beforeEach(startAsAdmin);
  afterEach(reset);

  it(
    "fills the items, names the typed one, then opens the subsidy step (BE-055)",
    LONG,
    async () => {
      if (lateral === undefined || filter === undefined) throw new Error("No products");
      const { id, lead, number } = await application();
      const user = show(<NewQuotation leadId={lead.id} applicationId={id} />);

      const first = await screen.findByRole("listitem", { name: "Item 1" }, SETTLE);
      expect(within(first).getByLabelText("Quantity")).toHaveValue("1");
      const second = screen.getByRole("listitem", { name: "Item 2" });
      expect(within(second).getByLabelText("Quantity")).toHaveValue("6500");
      expect(screen.queryByRole("listitem", { name: "Item 3" })).not.toBeInTheDocument();
      expect(screen.getByText(number)).toBeInTheDocument();
      expect(screen.getByText("63 mm PVC sub-main · 120 Mtr.")).toBeInTheDocument();

      const save = screen.getByRole("button", { name: "Save draft" });
      await waitFor(() => {
        expect(save).toBeEnabled();
      }, SETTLE);
      await user.click(save);
      await waitFor(() => {
        expect(push).toHaveBeenCalled();
      }, SETTLE);
      const saved = mockDb.quotations.find(
        (item) => item.lead?.id === lead.id && item.status === "draft",
      );
      expect(saved?.lines.map((line) => line.product_id)).toEqual([filter.id, lateral.id]);
      // the typed item has no price-list product, so the save couldn't fill the subsidy in
      expect(saved?.subsidy ?? null).toBeNull();
      expect(push).toHaveBeenCalledWith(`/quotations/${saved?.id ?? ""}/subsidy?application=${id}`);
    },
  );

  it("saves the quotation with its subsidy, and opens it (BE-055)", LONG, async () => {
    const { id, lead } = await application();
    pickEveryItem(id);
    const user = show(<NewQuotation leadId={lead.id} applicationId={id} />);
    expect(await screen.findByText(/Saving calculates its subsidy too/, {}, SETTLE)).toBeVisible();
    // the Sales type's own line agrees
    expect(screen.getByText(/^Saving the draft calculates its subsidy/)).toBeVisible();
    expect(screen.queryByText(/^Save the draft, then calculate its subsidy/)).toBeNull();
    await saveDraft(user);

    const saved = mockDb.quotations.find((item) => item.lead?.id === lead.id);
    expect(push).toHaveBeenCalledWith(`/quotations/${saved?.id ?? ""}`);
    expect(saved?.subsidy).toMatchObject({ scheme: "GGRC" });
    expect(await screen.findByText("Draft saved with its subsidy")).toBeInTheDocument();
  });

  it("says the installation is not in the total yet, then saves it (BE-062)", LONG, async () => {
    const { id, lead } = await application();
    pickEveryItem(id);
    const design = mockDb.subsidyDesigns.get(id);
    if (design === undefined) throw new Error("No stored design");
    mockDb.subsidyDesigns.set(id, { ...design, installation_rate_per_ha: "3000" });
    const user = show(<NewQuotation leadId={lead.id} applicationId={id} />);
    expect(
      await screen.findByText(/^This total is without installation/, {}, SETTLE),
    ).toBeVisible();
    await saveDraft(user);

    const saved = mockDb.quotations.find((item) => item.lead?.id === lead.id);
    expect(saved?.installation?.gst_slab).toBe("5.000");
    expect(Number(saved?.installation?.amount)).toBeGreaterThan(0);
  });

  it("says why an application can't be used, and saves without it next", LONG, async () => {
    const { id, lead } = await application();
    pickEveryItem(id);
    const user = show(<NewQuotation leadId={lead.id} applicationId={id} />);
    const save = await screen.findByRole("button", { name: "Save draft" }, SETTLE);
    await waitFor(() => {
      expect(save).toBeEnabled();
    }, SETTLE);
    const stored = mockDb.subsidyApplications?.find((item) => item.id === id);
    if (stored === undefined) throw new Error("No stored application");
    stored.status = "cancelled";
    const before = mockDb.quotations.length;
    await user.click(save);

    expect(
      await screen.findByText(/It was cancelled. Save again to keep this quotation/, {}, SETTLE),
    ).toBeInTheDocument();
    expect(mockDb.quotations).toHaveLength(before);
    expect(screen.queryByText(/Saving calculates its subsidy too/)).not.toBeInTheDocument();
    expect(screen.getByText(/^Save the draft, then calculate its subsidy/)).toBeInTheDocument();

    await saveDraft(user);
    const [saved] = mockDb.quotations;
    expect(mockDb.quotations).toHaveLength(before + 1);
    expect(push).toHaveBeenCalledWith(`/quotations/${saved?.id ?? ""}`);
  });

  it("opens empty and says so when the backend has no design to give", async () => {
    server.use(
      http.get(buildApiUrl(DESIGN_PATH), () =>
        HttpResponse.json({ error: { code: "not_found", message: "Not Found" } }, { status: 404 }),
      ),
    );
    const { id, lead } = await application();
    show(<NewQuotation leadId={lead.id} applicationId={id} />);
    expect(
      await screen.findByText(/items couldn.t be copied. Add them here/, {}, SETTLE),
    ).toBeInTheDocument();
    expect(screen.getByRole("listitem", { name: "Item 1" })).toBeInTheDocument();
  });

  it("offers a start without the items when reading them fails", async () => {
    server.use(
      http.get(buildApiUrl(DESIGN_PATH), () =>
        HttpResponse.json({ error: { code: "forbidden", message: "No" } }, { status: 403 }),
      ),
    );
    const { id, lead } = await application();
    show(<NewQuotation leadId={lead.id} applicationId={id} />);
    expect(
      await screen.findByRole("link", { name: /Start without the application/ }, SETTLE),
    ).toHaveAttribute("href", `/quotations/new?lead=${lead.id}`);
  });

  it("copies nothing from another lead's application", async () => {
    const { id, lead } = await application();
    const other = mockDb.leads.find((item) => item.stage === "qualified" && item.id !== lead.id);
    if (other === undefined) throw new Error("No other lead");
    show(<NewQuotation leadId={other.id} applicationId={id} />);
    expect(await screen.findByText(/items couldn.t be copied/, {}, SETTLE)).toBeInTheDocument();
    expect(screen.queryByRole("listitem", { name: "Item 2" })).not.toBeInTheDocument();
  });
});

describe("[SUBS-023] The subsidy step from an application", () => {
  beforeEach(startAsAdmin);
  afterEach(reset);

  /** A draft on the application's lead, made through the builder. */
  async function draftFor(source: Application): Promise<string> {
    const { createQuotation } = await import("@/features/quotations/api/quotations.api");
    if (lateral === undefined) throw new Error("No lateral");
    const draft = await createQuotation({
      body: {
        lead_id: source.lead.id,
        sales_type: "subsidised",
        party: { name: "Ramesh Patel", mobile: "+919876543210", address: null, gstin: null },
        terms: null,
        lines: [
          {
            product_id: lateral.id,
            qty: "10",
            discount_pct: "0",
            discount2_pct: "0",
            discount3_pct: "0",
          },
        ],
      },
      idempotencyKey: "from-application-1",
    });
    return draft.id;
  }

  it("fills the design at the price list's rates, and the category", LONG, async () => {
    if (lateral === undefined) throw new Error("No lateral");
    const source = await application();
    const user = show(
      <QuotationSubsidyStep quotationId={await draftFor(source)} applicationId={source.id} />,
    );

    const row = await screen.findByRole("listitem", { name: "Field unit item 1" }, SETTLE);
    expect(within(row).getByRole("textbox", { name: /^Item/ })).toHaveValue(lateral.name);
    expect(within(row).getByRole("textbox", { name: /^Quantity/ })).toHaveValue("6500");
    // the application was made at 12.50; the list says 14.50
    expect(within(row).getByRole("textbox", { name: /^Rate/ })).toHaveValue("14.50");
    const typed = screen.getByRole("listitem", { name: "Field unit item 2" });
    expect(within(typed).getByText(/63 mm PVC sub-main/)).toBeInTheDocument();

    // without the typed line the design is complete, so the category is ready to save
    await user.click(within(typed).getByRole("button", { name: /^Remove/ }));
    const form = await screen.findByRole("form", { name: "Save the subsidy" });
    await waitFor(() => {
      expect(
        within(form).getByRole("radio", { name: new RegExp(source.category.name) }),
      ).toBeChecked();
    }, SETTLE);
    await user.click(within(form).getByRole("button", { name: "Save the subsidy" }));
    expect(
      await screen.findByText("Subsidy saved", { selector: "[data-title]" }, SETTLE),
    ).toBeVisible();
  });

  it("offers the lead's application when the step is opened on its own", LONG, async () => {
    const source = await application();
    const user = show(<QuotationSubsidyStep quotationId={await draftFor(source)} />);
    await user.click(
      await screen.findByRole("button", { name: "Use the application's design" }, SETTLE),
    );
    expect(await screen.findByText(/Filled from application/, {}, SETTLE)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /^Area/ })).not.toHaveValue("");
  });

  it("fills a design with an item sold in packs (BE-054)", LONG, async () => {
    if (pipe === undefined) throw new Error("No pipe");
    sellInPacks(pipe.id, "6");
    const source = await application();
    const quotationId = await draftFor(source);
    const stored = mockDb.subsidyDesigns.get(source.id);
    const head = stored?.head_lines?.[0];
    if (stored === undefined || head === undefined) throw new Error("No stored design");
    mockDb.subsidyDesigns.set(source.id, {
      ...stored,
      head_lines: [{ ...head, product_id: pipe.id, qty: "100" }],
    });
    const user = show(<QuotationSubsidyStep quotationId={quotationId} applicationId={source.id} />);

    const row = await screen.findByRole("listitem", { name: "Head unit item 1" }, SETTLE);
    expect(within(row).getByRole("textbox", { name: /^Item/ })).toHaveValue(pipe.name);
    expect(within(row).getByRole("textbox", { name: /^Rate/ })).toHaveValue("103.19");
    expect(within(row).getByRole("textbox", { name: /^Quantity/ })).toHaveValue("100");

    // and the subsidy saves: the calculator isn't held to whole packs, the quotation is
    const typed = screen.getByRole("listitem", { name: "Field unit item 2" });
    await user.click(within(typed).getByRole("button", { name: /^Remove/ }));
    const form = await screen.findByRole("form", { name: "Save the subsidy" });
    await waitFor(() => {
      expect(
        within(form).getByRole("radio", { name: new RegExp(source.category.name) }),
      ).toBeChecked();
    }, SETTLE);
    await user.click(within(form).getByRole("button", { name: "Save the subsidy" }));
    expect(
      await screen.findByText("Subsidy saved", { selector: "[data-title]" }, SETTLE),
    ).toBeVisible();
  });

  it("leaves an item no list prices without a rate, and fills the rest", LONG, async () => {
    if (lateral === undefined || filter === undefined) throw new Error("No products");
    const source = await application();
    const quotationId = await draftFor(source);
    const stored = mockDb.subsidyDesigns.get(source.id);
    const head = stored?.head_lines?.[0];
    if (stored === undefined || head === undefined) throw new Error("No stored design");
    mockDb.subsidyDesigns.set(source.id, {
      ...stored,
      head_lines: [{ ...head, product_id: "a0000000-0000-4000-8000-00000000dead" }],
    });
    show(<QuotationSubsidyStep quotationId={quotationId} applicationId={source.id} />);

    const row = await screen.findByRole("listitem", { name: "Head unit item 1" }, SETTLE);
    expect(within(row).getByRole("textbox", { name: /^Rate/ })).toHaveValue("—");
    expect(
      within(screen.getByRole("listitem", { name: "Field unit item 1" })).getByRole("textbox", {
        name: /^Rate/,
      }),
    ).toHaveValue("14.50");
  });
});

describe("[SUBS-023] What the save said about the subsidy (BE-055)", () => {
  beforeEach(startAsAdmin);
  afterEach(reset);

  /** The builder's save, then the screen it opens, in one session. */
  function BuilderThen({
    leadId,
    applicationId,
    next,
  }: {
    leadId: string;
    applicationId: string;
    next: (quotationId: string) => React.JSX.Element;
  }): React.JSX.Element {
    const [savedId, setSavedId] = useState<string | null>(null);
    useEffect(() => {
      push.mockImplementation((href: string) => {
        setSavedId(/^\/quotations\/([^/?]+)/.exec(href)?.[1] ?? null);
      });
    }, []);
    return savedId === null ? (
      <NewQuotation leadId={leadId} applicationId={applicationId} />
    ) : (
      next(savedId)
    );
  }

  it("warns before sending when the figures aren't the application's", LONG, async () => {
    const { id, lead } = await application();
    pickEveryItem(id);
    const user = show(
      <BuilderThen
        leadId={lead.id}
        applicationId={id}
        next={(quotationId) => <QuotationDetail quotationId={quotationId} />}
      />,
    );
    await saveDraft(user);

    // made at 12.50 a metre; the list says 14.50. A later read doesn't repeat it, so it is kept.
    const saved = mockDb.quotations.find((item) => item.lead?.id === lead.id);
    expect(saved?.warnings.join()).not.toContain("subsidy_differs_from_application");
    expect(
      await screen.findByText(/the farmer's share is not the application's/, {}, SETTLE),
    ).toBeInTheDocument();
    expect(screen.getByText("The farmer pays")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeInTheDocument();
  });

  it("gives the reason on the subsidy step, until the subsidy is saved", LONG, async () => {
    const { id, lead } = await application();
    const user = show(
      <BuilderThen
        leadId={lead.id}
        applicationId={id}
        next={(quotationId) => (
          <>
            <QuotationSubsidyStep quotationId={quotationId} applicationId={id} />
            <QuotationDetail quotationId={quotationId} />
          </>
        )}
      />,
    );
    await saveDraft(user);

    const reason = /63 mm PVC sub-main: Pick the item from the price list/;
    // on the step, and on the quotation for whoever goes back to it
    await waitFor(() => {
      expect(screen.getAllByText(reason)).toHaveLength(2);
    }, SETTLE);
    const typed = await screen.findByRole("listitem", { name: "Field unit item 2" }, SETTLE);
    await user.click(within(typed).getByRole("button", { name: /^Remove/ }));
    const form = await screen.findByRole("form", { name: "Save the subsidy" });
    await waitFor(() => {
      expect(within(form).getAllByRole("radio", { checked: true })).toHaveLength(1);
    }, SETTLE);
    await user.click(within(form).getByRole("button", { name: "Save the subsidy" }));
    await waitFor(() => {
      expect(screen.queryByText(reason)).not.toBeInTheDocument();
    }, SETTLE);
  });
});
