import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import type { LeadStage } from "@/features/leads/api/leads.schemas";
import { createOrder } from "@/features/orders/api/orders.api";
import { orderRefusal } from "@/features/orders/lib/order-lifecycle";
import {
  createQuotation,
  listPriceListChoices,
  patchQuotation,
  previewQuoteLines,
} from "@/features/quotations/api/quotations.api";
import { lifecycleRefusal } from "@/features/quotations/lib/quotation-lifecycle";
import { ApiError } from "@/lib/api/errors";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { MOCK_PRODUCTS } from "@/mocks/data/quotations";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { PriceListPicker } from "./price-list-picker";
import { NewQuotation } from "./quotation-builder-pages";

const push = vi.fn();

vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), notFound: vi.fn() }));

/** Two debounces (search, then pricing) sit between typing and the figures. */
const PRICED = { timeout: 4000 };
const PRICING_TEST = { timeout: 20_000 };

let keys = 0;
function key(): string {
  keys += 1;
  return `price-list-${String(keys)}`;
}

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function reset(): void {
  push.mockReset();
  resetMockDb();
  writeMockRole("admin");
}

function leadAt(stage: LeadStage): { id: string; territoryId: string } {
  const lead = mockDb.leads.find((item) => item.stage === stage && item.territory !== null);
  if (lead === undefined) throw new Error(`No ${stage} lead`);
  return { id: lead.id, territoryId: lead.territory.id };
}

function listNamed(name: string): string {
  const list = mockDb.priceLists.find((item) => item.name === name);
  if (list === undefined) throw new Error(`No list ${name}`);
  return list.id;
}

function product(index: number): string {
  const found = MOCK_PRODUCTS[index];
  if (found === undefined) throw new Error(`No product ${String(index)}`);
  return found.id;
}

function line(index: number): {
  product_id: string;
  qty: string;
  discount_pct: string;
  discount2_pct: string;
  discount3_pct: string;
} {
  return {
    product_id: product(index),
    qty: "10",
    discount_pct: "0",
    discount2_pct: "0",
    discount3_pct: "0",
  };
}

const COMMERCIAL = "Gujarat commercial, December";

describe("[QUOT-018] Price list choice, through the API", () => {
  afterEach(reset);

  it("offers staff the lists that apply, the sale type's own first; a dealer none", async () => {
    signInAs("admin");
    const { territoryId } = leadAt("qualified");
    const commercial = await listPriceListChoices({
      placeOfSupplyTerritoryId: territoryId,
      partnerId: null,
      asOf: null,
      salesType: "commercial",
      sellerGstinId: null,
    });
    expect(commercial.map((choice) => choice.name)).toEqual([COMMERCIAL, "GJ 2026-27"]);
    expect(commercial[0]).toMatchObject({ matchesSaleType: true, salesType: "commercial" });
    expect(commercial[1]).toMatchObject({ matchesSaleType: false, salesType: null });

    // A subsidised document is offered subsidy and general lists only.
    const subsidised = await listPriceListChoices({
      placeOfSupplyTerritoryId: territoryId,
      partnerId: null,
      asOf: null,
      salesType: "subsidised",
      sellerGstinId: null,
    });
    expect(subsidised.map((choice) => choice.name)).toEqual(["GJ 2026-27"]);

    signInAs("dealer");
    expect(
      await listPriceListChoices({
        placeOfSupplyTerritoryId: territoryId,
        partnerId: null,
        asOf: null,
        salesType: "commercial",
        sellerGstinId: null,
      }),
    ).toEqual([]);
  });

  it("prices every line from the chosen list, and refuses a product it lacks", async () => {
    signInAs("admin");
    const { territoryId } = leadAt("qualified");
    const chosen = listNamed(COMMERCIAL);
    const automatic = await previewQuoteLines({
      place_of_supply_territory_id: territoryId,
      lines: [line(0)],
      sales_type: "commercial",
    });
    const priced = await previewQuoteLines({
      place_of_supply_territory_id: territoryId,
      lines: [line(0)],
      sales_type: "commercial",
      chosen_price_list_id: chosen,
    });
    expect(Number(priced.lines[0]?.rate)).toBeLessThan(Number(automatic.lines[0]?.rate));

    await expect(
      previewQuoteLines({
        place_of_supply_territory_id: territoryId,
        lines: [line(0), line(3)],
        sales_type: "commercial",
        chosen_price_list_id: chosen,
      }),
    ).rejects.toMatchObject({
      status: 422,
      code: "product_not_priced",
      details: { fields: { "lines[1].product_id": expect.stringContaining(COMMERCIAL) } },
    });

    // A commercial list on an industrial document prices it, with a note.
    const other = await previewQuoteLines({
      place_of_supply_territory_id: territoryId,
      lines: [line(0)],
      sales_type: "industrial",
      chosen_price_list_id: chosen,
    });
    expect(other.warnings.some((warning) => warning.startsWith("price_list_other_sale_type"))).toBe(
      true,
    );
  });

  it("stores the choice on a quotation, and Automatic clears it", async () => {
    signInAs("admin");
    const lead = leadAt("qualified");
    const chosen = listNamed(COMMERCIAL);
    const quotation = await createQuotation({
      body: {
        lead_id: lead.id,
        sales_type: "commercial",
        party: { name: "Ramesh Patel", mobile: "+919812300001", address: null, gstin: null },
        terms: null,
        lines: [],
        chosen_price_list_id: chosen,
      },
      idempotencyKey: key(),
    });
    expect(quotation.chosenPriceList).toEqual({ id: chosen, name: COMMERCIAL });

    const cleared = await patchQuotation(quotation.id, {
      body: { chosen_price_list_id: null, expected_status: "draft" },
      idempotencyKey: key(),
    });
    expect(cleared.chosenPriceList).toBeNull();
  });

  it("refuses an order from quotations priced from different lists, naming each", async () => {
    signInAs("admin");
    const accepted = mockDb.quotations.filter(
      (item) =>
        item.status === "accepted" &&
        item.superseded_by === null &&
        !mockDb.orders.some(
          (order) =>
            order.status !== "cancelled" &&
            order.quotations.some((quoted) => quoted.id === item.id),
        ),
    );
    const [first, second] = accepted;
    if (first === undefined || second === undefined) throw new Error("Two accepted quotations");
    // Give them the same partner and place, then two different lists.
    second.partner = first.partner;
    second.place_of_supply = first.place_of_supply;
    first.chosen_price_list = { id: listNamed(COMMERCIAL), name: COMMERCIAL };
    second.chosen_price_list = null;
    await expect(
      createOrder({
        body: {
          quotation_ids: [first.id, second.id],
          order_type: "commercial",
          delivery_address: null,
          payment_terms: "full_payment",
          remarks: null,
        },
        idempotencyKey: key(),
      }),
    ).rejects.toMatchObject({
      status: 422,
      code: "quotations_disagree",
      details: { fields: { chosen_price_list_id: expect.stringContaining("Automatic") } },
    });
  });

  it("says why a send or submit is refused when the stored list stopped applying", () => {
    const refusal = new ApiError({
      kind: "http",
      status: 422,
      code: "price_list_not_applicable",
      message: "Some fields need correcting.",
      dataId: "QUOT-008",
      requestId: "req-1",
      method: "POST",
      path: "/quotations/q-1/send",
      details: {
        fields: { chosen_price_list_id: "GJ 2026-27 ended on 31 Mar; GJ 2027-28 covers the date" },
      },
    });
    expect(lifecycleRefusal(refusal)).toMatchObject({
      title: "The chosen price list doesn't apply",
      message: expect.stringContaining("GJ 2027-28 covers the date."),
    });
    expect(orderRefusal(refusal).message).toContain("choose another list, or Automatic");
  });
});

describe("[QUOT-018] PriceListPicker on the quotation builder", () => {
  afterEach(reset);

  it("offers Automatic and the lists, and saves the one picked", PRICING_TEST, async () => {
    signInAs("admin");
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <NewQuotation leadId={leadAt("qualified").id} />
        <Toaster />
      </>,
    );

    await screen.findByRole("form", { name: "New quotation" });
    const picker = await screen.findByRole("combobox", { name: "Price list" });
    expect(picker).toHaveTextContent("Automatic");
    await user.click(picker);
    await user.click(await screen.findByRole("option", { name: COMMERCIAL }));
    expect(await screen.findByText(/Every line prices from this list/)).toBeInTheDocument();

    const item = await screen.findByRole("listitem", { name: "Item 1" });
    await user.type(within(item).getByLabelText("Product"), "pipe");
    const [option] = await screen.findAllByRole("option", {}, PRICED);
    if (option === undefined) throw new Error("No product options");
    await user.click(option);
    await user.type(within(item).getByLabelText("Quantity"), "12");
    await waitFor(() => {
      expect(within(screen.getByLabelText("Totals")).queryByText("—")).not.toBeInTheDocument();
    }, PRICED);

    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => {
      expect(push).toHaveBeenCalledTimes(1);
    });
    expect(mockDb.quotations[0]?.chosen_price_list?.name).toBe(COMMERCIAL);
  });

  it("is hidden from a dealer, who is offered no list", async () => {
    signInAs("dealer");
    const choices = vi.fn();
    server.use(
      http.get(buildApiUrl("/pricing/price-list-choices"), () => {
        choices();
        return HttpResponse.json({ data: [] });
      }),
    );
    renderWithProviders(
      <PriceListPicker
        id="picker"
        params={{
          placeOfSupplyTerritoryId: leadAt("qualified").territoryId,
          partnerId: null,
          asOf: null,
          salesType: "commercial",
          sellerGstinId: null,
        }}
        saved={null}
        value={null}
        onValueChange={vi.fn()}
        error={null}
      />,
    );

    await waitFor(() => {
      expect(choices).toHaveBeenCalled();
    });
    await waitFor(() => {
      expect(screen.queryByText("Price list")).not.toBeInTheDocument();
    });
  });

  it("shows the quotations' list on an order made from them, fixed", () => {
    renderWithProviders(
      <PriceListPicker
        id="picker"
        params={null}
        saved={{ id: "pl-1", name: COMMERCIAL }}
        value={{ id: "pl-1", name: COMMERCIAL }}
        onValueChange={vi.fn()}
        error={null}
        fixedReason="Taken from the quotations this order was made from."
      />,
    );
    expect(screen.getByText(COMMERCIAL)).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Price list" })).not.toBeInTheDocument();
  });
});
