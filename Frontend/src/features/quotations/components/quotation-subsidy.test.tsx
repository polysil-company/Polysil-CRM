import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import {
  createQuotation,
  getQuotationSubsidyCalculation,
  sendQuotation,
  setQuotationSubsidy,
} from "@/features/quotations/api/quotations.api";
import type { Quotation } from "@/features/quotations/api/quotations.schemas";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { MOCK_PRODUCTS } from "@/mocks/data/quotations";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { QuotationDetail } from "./quotation-detail";
import { QuotationSubsidyStep } from "./quotation-subsidy";

const push = vi.fn();
vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ push }),
}));

const SETTLE = { timeout: 4000 };
let keys = 0;

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
  push.mockReset();
}

/** A subsidised draft on a qualified drip lead in Gujarat (GGRC), with one item. */
async function subsidisedDraft(): Promise<Quotation> {
  const lead = mockDb.leads.find((item) => item.stage === "qualified");
  const product = MOCK_PRODUCTS[0];
  if (lead === undefined || product === undefined) throw new Error("No qualified lead or product");
  lead.inquiry_type = "subsidised";
  lead.mis_system = "drip";
  keys += 1;
  return createQuotation({
    body: {
      lead_id: lead.id,
      sales_type: "subsidised",
      party: { name: "Ramesh Patel", mobile: "+919876543210", address: null, gstin: null },
      terms: null,
      lines: [
        {
          product_id: product.id,
          qty: "10",
          discount_pct: "0",
          discount2_pct: "0",
          discount3_pct: "0",
        },
      ],
    },
    idempotencyKey: `subsidy-test-${String(keys)}`,
  });
}

const CALCULATION = {
  system_type: "drip" as const,
  crops: [
    {
      crop: null,
      inter_crop: null,
      area: "1.02",
      crop_spacing: "",
      lateral_spacing: "1.2",
      lines: [],
    },
  ],
  head_lines: [],
};

describe("[QUOT-014] The subsidy, through the API", () => {
  afterEach(reset);

  it("is needed before a subsidised draft is sent", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    expect(draft.subsidy).toBeNull();
    await expect(
      sendQuotation(draft.id, {
        body: { channel: "none", expected_status: "draft" },
        idempotencyKey: "send-1",
      }),
    ).rejects.toMatchObject({ status: 422, code: "subsidy_missing" });
  });

  it("stores one category's figures, and the full calculation with it", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();

    const saved = await setQuotationSubsidy(draft.id, {
      body: { category_code: "small_farmer", calculation: CALCULATION },
      idempotencyKey: "sub-1",
    });

    expect(saved.subsidy).toMatchObject({
      scheme: "GGRC",
      systemType: "drip",
      category: { code: "small_farmer" },
    });
    expect(Number(saved.subsidy?.subsidy)).toBeGreaterThan(0);
    const stored = await getQuotationSubsidyCalculation(draft.id);
    expect(stored.crops).toHaveLength(1);
  });

  it("refuses a category that doesn't apply, and a quotation that isn't subsidised", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    await expect(
      setQuotationSubsidy(draft.id, {
        body: { category_code: "nobody", calculation: CALCULATION },
        idempotencyKey: "sub-2",
      }),
    ).rejects.toMatchObject({
      status: 422,
      details: { fields: { category_code: expect.any(String) } },
    });

    const plain = mockDb.quotations.find((item) => item.id === draft.id);
    if (plain === undefined) throw new Error("No draft");
    plain.sales_type = "commercial";
    await expect(
      setQuotationSubsidy(draft.id, {
        body: { category_code: "small_farmer", calculation: CALCULATION },
        idempotencyKey: "sub-3",
      }),
    ).rejects.toMatchObject({ status: 422, code: "not_subsidised" });
  });
});

describe("[QUOT-014] The subsidy on the quotation", () => {
  afterEach(reset);

  it("says a draft has none yet, and links to the calculator", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    renderWithProviders(<QuotationDetail quotationId={draft.id} />);

    expect(
      await screen.findByText(
        "Not calculated yet. A subsidised quotation is sent with its subsidy.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Calculate the subsidy" })).toHaveAttribute(
      "href",
      `/quotations/${draft.id}/subsidy`,
    );
  });

  it("shows what the scheme and the farmer pay, and the full calculation on asking", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    await setQuotationSubsidy(draft.id, {
      body: { category_code: "small_farmer", calculation: CALCULATION },
      idempotencyKey: "sub-4",
    });
    const user = userEvent.setup();
    renderWithProviders(<QuotationDetail quotationId={draft.id} />);

    expect(await screen.findByText("The scheme pays")).toBeInTheDocument();
    expect(screen.getByText("The farmer pays")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Recalculate" })).toBeInTheDocument();
    // the lines and the calculation don't match here, so the card says so in words
    expect(
      screen.getByText(/The calculation's total differs from the quotation's lines/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show the full calculation" }));
    expect(
      await screen.findByRole("region", { name: "Quotation summary table" }),
    ).toBeInTheDocument();
  });
});

describe("[QUOT-014] The subsidy step", () => {
  afterEach(reset);

  it("calculates on the lead's scheme and system, then saves the chosen category", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <QuotationSubsidyStep quotationId={draft.id} />
        <Toaster />
      </>,
    );

    await user.type(await screen.findByRole("textbox", { name: /^Area/ }, SETTLE), "1.02");
    await user.type(screen.getByRole("textbox", { name: /^Lateral spacing/ }), "1.2");
    const form = await screen.findByRole("form", { name: "Save the subsidy" });
    const option = await within(form).findByRole("radio", { name: /^Small Farmer/ }, SETTLE);
    await user.click(option);
    await user.click(within(form).getByRole("button", { name: "Save the subsidy" }));

    expect(await screen.findByText("Subsidy saved", { selector: "[data-title]" })).toBeVisible();
    await waitFor(() => {
      expect(push).toHaveBeenCalledWith(`/quotations/${draft.id}`);
    });
  });

  it("says a sent quotation's subsidy can't change", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    const stored = mockDb.quotations.find((item) => item.id === draft.id);
    if (stored === undefined) throw new Error("No draft");
    stored.status = "sent";
    renderWithProviders(<QuotationSubsidyStep quotationId={draft.id} />);

    expect(
      await screen.findByText("Only a draft's subsidy can be calculated."),
    ).toBeInTheDocument();
  });
});

describe("[QUOT-014] GGRC lines come from the price list (FS-110)", () => {
  afterEach(reset);

  const lateral = MOCK_PRODUCTS[1];

  it("refuses a typed line on save, and takes the list's item at its rate and unit", async () => {
    signInAs("admin");
    if (lateral === undefined) throw new Error("No lateral");
    const draft = await subsidisedDraft();
    const typed = {
      ...CALCULATION,
      crops: CALCULATION.crops.map((crop) => ({
        ...crop,
        lines: [{ description: "Lateral", uom: "Mtr.", rate: "12.50", qty: "300" }],
      })),
    };
    await expect(
      setQuotationSubsidy(draft.id, {
        body: { category_code: "small_farmer", calculation: typed },
        idempotencyKey: "lock-1",
      }),
    ).rejects.toMatchObject({ status: 422, code: "product_required" });

    const listed = {
      ...CALCULATION,
      crops: CALCULATION.crops.map((crop) => ({
        ...crop,
        lines: [
          { description: lateral.name, uom: "MTR", rate: "1", qty: "300", product_id: lateral.id },
        ],
      })),
    };
    await expect(
      setQuotationSubsidy(draft.id, {
        body: { category_code: "small_farmer", calculation: listed },
        idempotencyKey: "lock-2",
      }),
    ).rejects.toMatchObject({ status: 422, code: "rate_locked" });
  });

  it("has the designer pick each item; the rate and unit are the list's, read only", async () => {
    signInAs("admin");
    if (lateral === undefined) throw new Error("No lateral");
    const draft = await subsidisedDraft();
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <QuotationSubsidyStep quotationId={draft.id} />
        <Toaster />
      </>,
    );

    expect(
      await screen.findByText(/Under GGRC every item comes from the price list/, {}, SETTLE),
    ).toBeInTheDocument();
    const row = screen.getByRole("listitem", { name: "Field unit item 1" });
    await user.type(within(row).getByRole("textbox", { name: /^Quantity/ }), "300");
    expect(
      await within(row).findByText("Pick the item from the price list.", {}, SETTLE),
    ).toBeInTheDocument();

    await user.type(within(row).getByRole("combobox", { name: /^Item/ }), "lateral");
    await user.click(await screen.findByRole("option", { name: /HDPE LATERAL/ }, SETTLE));

    const rate = await within(row).findByRole("textbox", { name: /^Rate/ }, SETTLE);
    await waitFor(() => {
      expect(rate).not.toHaveValue("—");
    });
    expect(rate).toHaveAttribute("readonly");
    expect(within(row).getByRole("textbox", { name: /^Unit/ })).toHaveValue("MTR");
    expect(within(row).getByRole("textbox", { name: /^Item/ })).toHaveValue(lateral.name);
    expect(within(row).getByRole("textbox", { name: /^Quantity/ })).toHaveValue("300");
    await waitFor(() => {
      expect(within(row).queryByText("Pick the item from the price list.")).not.toBeInTheDocument();
    });
  });

  it("takes an item sold in packs at its rate (BE-054)", async () => {
    signInAs("admin");
    const pipe = mockDb.products.find((item) => item.id === MOCK_PRODUCTS[0]?.id);
    if (pipe === undefined) throw new Error("No pipe");
    const draft = await subsidisedDraft();
    pipe.pack_multiple = "6";
    const user = userEvent.setup();
    renderWithProviders(<QuotationSubsidyStep quotationId={draft.id} />);

    const row = await screen.findByRole("listitem", { name: "Field unit item 1" }, SETTLE);
    await user.type(within(row).getByRole("combobox", { name: /^Item/ }), "upvc");
    await user.click(await screen.findByRole("option", { name: /UPVC PIPE 90 MM/ }, SETTLE));
    const rate = await within(row).findByRole("textbox", { name: /^Rate/ }, SETTLE);
    await waitFor(() => {
      expect(rate).toHaveValue("103.19");
    }, SETTLE);
  });

  it("says a revision on a new price date dropped the subsidy", async () => {
    signInAs("admin");
    const draft = await subsidisedDraft();
    const stored = mockDb.quotations.find((item) => item.id === draft.id);
    if (stored === undefined) throw new Error("No draft");
    stored.warnings = ["subsidy_not_carried: the price date changed"];
    renderWithProviders(<QuotationDetail quotationId={draft.id} />);

    expect(
      await screen.findByText(/the subsidy of the last one wasn.t carried over/, {}, SETTLE),
    ).toBeInTheDocument();
  });
});
