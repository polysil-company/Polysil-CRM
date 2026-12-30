import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import {
  createPartnerInvoice,
  listPartnerInvoices,
  listPartnerMovements,
  listPartnerStock,
  recordPartnerMovement,
  voidPartnerInvoice,
} from "@/features/partner-stock/api/partner-stock.api";
import { isApiError, readRefusalFields } from "@/lib/api/errors";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { shiftCalendarDay, todayInIndia } from "@/lib/format";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { MyInvoicesPage, MyStockPage } from "./my-stock-page";
import { PartnerBooksCard } from "./partner-books-card";

const DEALER = "prt-201";
const SUB_DEALER = "prt-301";

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function reset(role: Role = "dealer"): void {
  resetMockDb();
  signInAs(role);
}

async function failureOf(
  call: Promise<unknown>,
): Promise<{ status: number | undefined; code: string | undefined }> {
  const error = await call.then(
    () => null,
    (caught: unknown) => caught,
  );
  return isApiError(error)
    ? { status: error.status, code: error.code }
    : { status: undefined, code: undefined };
}

let keys = 0;
function key(): string {
  keys += 1;
  return `partner-stock-test-${String(keys)}`;
}

const OWN_STOCK = { partnerId: null, productId: null, cursor: null };

describe("[CHNL-009] A partner's stock (contract)", () => {
  afterEach(() => {
    reset();
  });

  it("adds up what came in, less what was sold, with the corrections", async () => {
    reset("dealer");
    const stock = await listPartnerStock(OWN_STOCK);
    expect(stock.items.length).toBeGreaterThan(0);
    const movements = await listPartnerMovements(OWN_STOCK);
    for (const row of stock.items) {
      const sum = movements.items
        .filter((movement) => movement.product.id === row.product.id)
        .reduce((total, movement) => total + Number(movement.qty), 0);
      expect(Number(row.onHand)).toBeCloseTo(sum);
      expect(row.partner.id).toBe(DEALER);
    }
    expect(movements.items.some((movement) => movement.kind === "receipt")).toBe(true);
  });

  it("lets staff read a partner they name, and a distributor its dealer, but not the reverse", async () => {
    reset("employee");
    expect(
      (await failureOf(listPartnerStock(OWN_STOCK))).status,
      "staff must name the partner",
    ).toBe(422);
    const read = await listPartnerStock({ ...OWN_STOCK, partnerId: DEALER });
    expect(read.items[0]?.partner.id).toBe(DEALER);

    reset("sub_dealer");
    expect((await failureOf(listPartnerStock({ ...OWN_STOCK, partnerId: DEALER }))).status).toBe(
      404,
    );
    const own = await listPartnerStock(OWN_STOCK);
    expect(own.items[0]?.partner.id).toBe(SUB_DEALER);
  });
});

describe("[CHNL-010] Recording a partner's sale or correction (contract)", () => {
  afterEach(() => {
    reset();
  });

  it("takes a sale off, and refuses selling more than is held", async () => {
    reset("dealer");
    const before = (await listPartnerStock(OWN_STOCK)).items[0];
    if (before === undefined) throw new Error("No stock seeded");
    const saved = await recordPartnerMovement({
      body: {
        kind: "sale",
        reference: "SAT/2026-27/120",
        note: null,
        lines: [{ product_id: before.product.id, qty: "1" }],
      },
      idempotencyKey: key(),
    });
    expect(Number(saved[0]?.qty)).toBe(-1);
    expect(Number(saved[0]?.onHandAfter)).toBeCloseTo(Number(before.onHand) - 1);
    expect(
      (
        await failureOf(
          recordPartnerMovement({
            body: {
              kind: "sale",
              reference: null,
              note: null,
              lines: [{ product_id: before.product.id, qty: "999999" }],
            },
            idempotencyKey: key(),
          }),
        )
      ).code,
    ).toBe("negative_stock");
  });

  it("puts a refusal on its line, and refuses stock in, not out, for a switched-off product (BE-046)", async () => {
    reset("dealer");
    const held = (await listPartnerStock(OWN_STOCK)).items[0];
    if (held === undefined) throw new Error("No stock seeded");
    const tooMany = await recordPartnerMovement({
      body: {
        kind: "sale",
        reference: null,
        note: null,
        lines: [{ product_id: held.product.id, qty: "999999" }],
      },
      idempotencyKey: key(),
    }).then(
      () => null,
      (caught: unknown) => caught,
    );
    expect(isApiError(tooMany) && tooMany.status).toBe(409);
    expect(Object.keys(readRefusalFields(tooMany) ?? {})).toEqual(["lines.0.qty"]);

    const product = mockDb.products.find((item) => item.id === held.product.id);
    if (product === undefined) throw new Error("No product");
    product.is_active = false;
    const sold = await recordPartnerMovement({
      body: {
        kind: "sale",
        reference: null,
        note: null,
        lines: [{ product_id: held.product.id, qty: "1" }],
      },
      idempotencyKey: key(),
    });
    expect(Number(sold[0]?.qty)).toBe(-1);
    const added = await recordPartnerMovement({
      body: {
        kind: "adjustment",
        reference: "Count",
        note: null,
        lines: [{ product_id: held.product.id, qty: "1" }],
      },
      idempotencyKey: key(),
    }).then(
      () => null,
      (caught: unknown) => caught,
    );
    expect(isApiError(added) && added.code).toBe("product_inactive");
    expect(Object.keys(readRefusalFields(added) ?? {})).toEqual(["lines.0.product_id"]);
  });

  it("gives every movement its product's unit", async () => {
    reset("dealer");
    const movements = await listPartnerMovements(OWN_STOCK);
    for (const row of movements.items) {
      const product = mockDb.products.find((item) => item.id === row.product.id);
      expect(row.uom).toBe(product?.uom);
    }
  });

  it("lets only the partner's own users write: staff get 403", async () => {
    reset("employee");
    expect(
      (
        await failureOf(
          recordPartnerMovement({
            body: {
              kind: "adjustment",
              reference: "Opening",
              note: null,
              lines: [{ product_id: "any", qty: "5" }],
            },
            idempotencyKey: key(),
          }),
        )
      ).status,
    ).toBe(403);
  });
});

describe("[CHNL-011] A partner's invoices (contract)", () => {
  afterEach(() => {
    reset();
  });

  const invoice = {
    invoice_no: "SAT/2026-27/130",
    invoice_date: todayInIndia(),
    amount: "15500",
    buyer_name: "Kanji Bhai",
    buyer_mobile: null,
    note: null,
  };

  it("adds one, refuses its number twice and a future date, and voids it", async () => {
    reset("dealer");
    const created = await createPartnerInvoice({ body: invoice, idempotencyKey: key() });
    expect(created.invoiceNo).toBe(invoice.invoice_no);
    expect(created.file).toBeNull();
    expect(
      (await failureOf(createPartnerInvoice({ body: invoice, idempotencyKey: key() }))).code,
    ).toBe("invoice_no_taken");
    expect(
      (
        await failureOf(
          createPartnerInvoice({
            body: {
              ...invoice,
              invoice_no: "SAT/2026-27/131",
              invoice_date: shiftCalendarDay(todayInIndia(), 1),
            },
            idempotencyKey: key(),
          }),
        )
      ).status,
    ).toBe(422);

    const voided = await voidPartnerInvoice(created.id, {
      body: { reason: "Raised twice" },
      idempotencyKey: key(),
    });
    expect(voided.voided).toBe(true);
    expect(
      (
        await failureOf(
          voidPartnerInvoice(created.id, { body: { reason: "Again" }, idempotencyKey: key() }),
        )
      ).code,
    ).toBe("already_voided");
    const active = await listPartnerInvoices({
      partnerId: null,
      q: "",
      includeVoided: false,
      cursor: null,
    });
    expect(active.items.some((item) => item.id === created.id)).toBe(false);
  });

  it("finds an invoice by buyer, and shows the seeded one's file", async () => {
    reset("dealer");
    const found = await listPartnerInvoices({
      partnerId: null,
      q: "ramesh",
      includeVoided: false,
      cursor: null,
    });
    expect(found.items.map((item) => item.invoiceNo)).toEqual(["SAT/2026-27/118"]);
    expect(found.items[0]?.file?.filename).toBe("SAT-118.pdf");
  });
});

describe("[CHNL-009] MyStockPage", () => {
  afterEach(() => {
    reset();
  });

  it("shows the dealer's stock and records a sale, asking for a product first", async () => {
    reset("dealer");
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <MyStockPage />
        <Toaster />
      </>,
    );
    await screen.findByRole("list", { name: "Stock by product" });
    await user.click(screen.getByRole("button", { name: "Record a sale or correction" }));
    const form = await screen.findByRole("form", { name: "Record a sale or correction" });
    await user.click(within(form).getByRole("button", { name: "Record" }));
    expect(await within(form).findByText("Add at least one product.")).toBeInTheDocument();
  });

  it("shows what is held beside a line, puts a refusal on it, and retries with a new key", async () => {
    reset("dealer");
    const held = (await listPartnerStock(OWN_STOCK)).items[0];
    if (held === undefined) throw new Error("No stock seeded");
    const sent: (string | null)[] = [];
    server.use(
      http.post(buildApiUrl("/partner-stock/movements"), ({ request }) => {
        sent.push(request.headers.get("idempotency-key"));
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<MyStockPage />);
    await screen.findByRole("list", { name: "Stock by product" });
    await user.click(screen.getByRole("button", { name: "Record a sale or correction" }));
    const form = await screen.findByRole("form", { name: "Record a sale or correction" });
    await user.type(within(form).getByLabelText("Add a product"), held.product.name.slice(0, 6));
    await user.click(
      await screen.findByRole("option", { name: new RegExp(held.product.name.slice(0, 6)) }),
    );
    const line = await within(form).findByRole("textbox", { name: held.product.name });
    expect(await within(form).findByText(/^You hold /)).toBeInTheDocument();
    await user.type(line, "999999");
    await user.click(within(form).getByRole("button", { name: "Record" }));
    expect(await within(form).findByText(/^Only .* on hand\.$/)).toBeInTheDocument();
    expect(within(form).getByRole("alert")).toHaveTextContent("more than you hold");
    await user.click(
      await within(form).findByRole("button", { name: "Record" }, { timeout: 4000 }),
    );
    await within(form).findByText(/^Only .* on hand\.$/);
    expect(sent).toHaveLength(2);
    expect(sent[0]).not.toBe(sent[1]);
  });

  it("lists movements with what came in from our dispatches", async () => {
    reset("dealer");
    renderWithProviders(<MyStockPage />, { searchParams: "?tab=movements" });
    const list = await screen.findByRole("list", { name: "Stock movements" });
    expect(within(list).getAllByText("Received from Polysil").length).toBeGreaterThan(0);
    expect(within(list).getAllByText("Sold or used").length).toBeGreaterThan(0);
  });
});

describe("[CHNL-011] MyInvoicesPage", () => {
  afterEach(() => {
    reset();
  });

  it("lists the dealer's invoices and asks for the file before adding one", async () => {
    reset("dealer");
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <MyInvoicesPage />
        <Toaster />
      </>,
    );
    const list = await screen.findByRole("list", { name: "Invoices" });
    expect(within(list).getByText("SAT/2026-27/118")).toBeInTheDocument();
    expect(within(list).getByText("No file yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add invoice" }));
    const form = await screen.findByRole("form", { name: "Add an invoice" });
    await user.click(within(form).getByRole("button", { name: "Add invoice" }));
    expect(await within(form).findByText("Enter the invoice number.")).toBeInTheDocument();
    expect(within(form).getByText("Attach the invoice: a PDF or a photo.")).toBeInTheDocument();
  });

  it("adds an invoice with its file", async () => {
    reset("dealer");
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <MyInvoicesPage />
        <Toaster />
      </>,
    );
    await screen.findByRole("list", { name: "Invoices" });
    await user.click(screen.getByRole("button", { name: "Add invoice" }));
    const form = await screen.findByRole("form", { name: "Add an invoice" });
    await user.type(within(form).getByLabelText("Invoice number"), "SAT/2026-27/140");
    await user.type(within(form).getByLabelText("Amount (₹)"), "22000");
    await user.type(within(form).getByLabelText("Buyer"), "Ramesh Patel");
    await user.upload(
      within(form).getByLabelText("Invoice file"),
      new File(["%PDF-1.4"], "SAT-140.pdf", { type: "application/pdf" }),
    );
    await user.click(within(form).getByRole("button", { name: "Add invoice" }));
    expect(await screen.findByText("Invoice SAT/2026-27/140 added")).toBeInTheDocument();
  });
});

describe("[CHNL-009] PartnerBooksCard", () => {
  afterEach(() => {
    reset();
  });

  it("shows staff a partner's books read only", async () => {
    reset("employee");
    const user = userEvent.setup();
    renderWithProviders(<PartnerBooksCard partnerId={DEALER} />);
    await screen.findByRole("list", { name: "Stock by product" });
    expect(screen.queryByRole("button", { name: "Record a sale or correction" })).toBeNull();
    await user.click(screen.getByRole("tab", { name: "Invoices" }));
    await screen.findByRole("list", { name: "Invoices" });
    expect(screen.queryByRole("button", { name: "Add invoice" })).toBeNull();
  });

  it("hides itself from a role without the permissions", () => {
    reset("dispatch_manager");
    const { container } = renderWithProviders(<PartnerBooksCard partnerId={DEALER} />);
    expect(container).toBeEmptyDOMElement();
  });
});
