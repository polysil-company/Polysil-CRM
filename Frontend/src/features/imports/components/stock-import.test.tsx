import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { checkImport, commitImport, uploadImport } from "@/features/imports/api/imports.api";
import { importRefusal } from "@/features/imports/lib/import-refusals";
import { StockPage } from "@/features/stock/components/stock-page";
import { isApiError } from "@/lib/api/errors";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockStockId } from "@/mocks/data/stock";
import { mockDb, resetMockDb } from "@/mocks/db";
import { stockOnHand } from "@/mocks/handlers/stock";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

const AHMEDABAD = mockStockId(1, 1);
const CLOSED = mockStockId(1, 3);

let keys = 0;
function key(): string {
  keys += 1;
  return `stock-import-test-${String(keys)}`;
}

function signInAs(role: Role): void {
  resetMockDb();
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function productId(code: string): string {
  const product = mockDb.products.find((item) => item.item_code === code);
  if (product === undefined) throw new Error(`No product ${code}`);
  return product.id;
}

function held(code: string): number {
  return Number(stockOnHand(AHMEDABAD, productId(code)));
}

/** A count sheet for Ahmedabad: one product up 100, one down 20, one the same, one unknown. */
function countSheet(): File {
  const text = [
    "Item Code,Closing Qty",
    `PL-1001,${String(held("PL-1001") + 100)}`,
    `PL-1002,${String(held("PL-1002") - 20)}`,
    `PL-1003,${String(held("PL-1003"))}`,
    "PL-9999,15",
  ].join("\n");
  return new File([text], "count.csv", { type: "text/csv" });
}

async function refused(call: Promise<unknown>): Promise<unknown> {
  return call.then(
    () => {
      throw new Error("Expected the call to be refused");
    },
    (error: unknown) => error,
  );
}

describe("[MSTR-020] Stock import (contract)", () => {
  afterEach(() => {
    signInAs("dispatch_manager");
  });

  it("needs a warehouse and a mode, and refuses a closed warehouse", async () => {
    signInAs("dispatch_manager");
    const batch = await uploadImport({ kind: "stock", file: countSheet(), idempotencyKey: key() });
    const mapping = { item_code: 0, qty: 1 };

    const missing = await refused(
      checkImport({ batchId: batch.id, body: { mapping }, idempotencyKey: key() }),
    );
    expect(importRefusal(missing, "stock", "check").options).toEqual({
      warehouse_id: "required",
      stock_mode: "required",
    });

    const closed = await refused(
      checkImport({
        batchId: batch.id,
        body: { mapping, options: { warehouse_id: CLOSED, stock_mode: "count" } },
        idempotencyKey: key(),
      }),
    );
    expect(importRefusal(closed, "stock", "check").options.warehouse_id).toMatch(/switched off/);
  });

  it("counts what a count changes, previews falls first, and writes one movement per change", async () => {
    signInAs("dispatch_manager");
    const batch = await uploadImport({ kind: "stock", file: countSheet(), idempotencyKey: key() });
    const check = await checkImport({
      batchId: batch.id,
      body: {
        mapping: { item_code: 0, qty: 1 },
        options: { warehouse_id: AHMEDABAD, stock_mode: "count", reference: "Count 30 Nov" },
      },
      idempotencyKey: key(),
    });
    expect(check.stock).toMatchObject({
      warehouse: { code: "AHD-1" },
      mode: "count",
      reference: "Count 30 Nov",
      changes: 2,
      unchanged: 1,
      decreases: 1,
    });
    expect(check.errors).toBe(1);
    expect(check.preview.map((row) => row.values.change)).toEqual(["-20", "100"]);
    expect(check.columnWarnings.description).toBe("Products not in this file keep their stock.");

    const before = mockDb.stockMovements.length;
    const result = await commitImport({
      batchId: batch.id,
      skipInvalid: true,
      idempotencyKey: key(),
    });
    expect(result).toEqual({ created: 2, skipped: 1 });
    expect(mockDb.stockMovements.length).toBe(before + 2);
    expect(mockDb.stockMovements[0]).toMatchObject({
      kind: "adjustment",
      reference: "Count 30 Nov",
      note: "Imported from count.csv",
    });
  });

  it("answers a commit after the stock moved with a fresh check", async () => {
    signInAs("dispatch_manager");
    const batch = await uploadImport({ kind: "stock", file: countSheet(), idempotencyKey: key() });
    await checkImport({
      batchId: batch.id,
      body: {
        mapping: { item_code: 0, qty: 1 },
        options: { warehouse_id: AHMEDABAD, stock_mode: "count" },
      },
      idempotencyKey: key(),
    });
    const moved = mockDb.stockMovements.find(
      (row) => row.warehouse.id === AHMEDABAD && row.product.id === productId("PL-1002"),
    );
    if (moved === undefined) throw new Error("No movement to copy");
    mockDb.stockMovements.unshift({ ...moved, id: "moved-since", qty: "5" });

    const error = await refused(
      commitImport({ batchId: batch.id, skipInvalid: true, idempotencyKey: key() }),
    );
    expect(isApiError(error) ? error.code : null).toBe("import_wrong_state");
    expect(importRefusal(error, "stock", "commit")).toMatchObject({
      message: "The stock or the catalogue changed since the check. Check again.",
      recheck: true,
      finished: false,
    });
    // Elsewhere the same code still means the import is finished.
    expect(importRefusal(error).finished).toBe(true);
  });

  it("keeps the import from dealers", async () => {
    signInAs("dealer");
    const error = await refused(
      uploadImport({ kind: "stock", file: countSheet(), idempotencyKey: key() }),
    );
    expect(isApiError(error) ? error.status : null).toBe(403);
  });
});

describe("[MSTR-020] Stock import on the Stock page", () => {
  afterEach(() => {
    signInAs("dispatch_manager");
  });

  function show(): ReturnType<typeof userEvent.setup> {
    const user = userEvent.setup();
    renderWithProviders(
      <>
        <StockPage />
        <Toaster />
      </>,
    );
    return user;
  }

  async function openAndMatch(user: ReturnType<typeof userEvent.setup>): Promise<HTMLElement> {
    await user.click(await screen.findByRole("button", { name: "Import from Excel" }));
    const dialog = await screen.findByRole("dialog", { name: "Import stock from Excel" });
    await user.upload(within(dialog).getByTestId("import-file-input"), countSheet());
    await user.click(within(dialog).getByRole("button", { name: "Upload" }));
    await within(dialog).findByRole("list", { name: "Columns in your file" });
    return dialog;
  }

  it("asks what the sheet lists, then shows what a count changes and writes it", async () => {
    signInAs("dispatch_manager");
    const user = show();
    const dialog = await openAndMatch(user);

    // The default warehouse is chosen; what the sheet lists has no default.
    expect(within(dialog).getByRole("combobox", { name: "Warehouse" })).toHaveTextContent(
      "Ahmedabad depot",
    );
    expect(within(dialog).queryByLabelText("Count date")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Check the rows" }));
    expect(await within(dialog).findByText("Choose what the sheet lists.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("radio", { name: /Set to the count/ }));
    expect(within(dialog).getByLabelText("Count date")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Check the rows" }));

    expect(await within(dialog).findByText("2 changes, 1 unchanged, 1 goes down")).toBeVisible();
    expect(within(dialog).getByText(/^Set 3 products in AHD-1 to the count\?/)).toBeVisible();
    const preview = within(dialog).getByRole("table", { name: /Each product the import changes/ });
    // A fall is red, and says "down" to a screen reader.
    expect(within(preview).getByRole("cell", { name: /−20\s*\(down\)/ })).toHaveClass(
      "text-danger",
    );
    // One row has an error: all or nothing is locked, the good rows can go.
    expect(within(dialog).getByRole("button", { name: "Set to the count" })).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: "Import good rows only" }));

    expect(await within(dialog).findByText("2 movements written to AHD-1.")).toBeVisible();
    expect(
      within(dialog).getByText("1 row skipped; those products keep their stock."),
    ).toBeVisible();
    expect(within(dialog).getByRole("link", { name: "See them in the ledger" })).toHaveAttribute(
      "href",
      `/stock?tab=ledger&warehouse=${AHMEDABAD}`,
    );
  });

  it("offers a fresh check when the stock moved before saving", async () => {
    signInAs("dispatch_manager");
    const user = show();
    const dialog = await openAndMatch(user);
    await user.click(within(dialog).getByRole("radio", { name: /Set to the count/ }));
    await user.click(within(dialog).getByRole("button", { name: "Check the rows" }));
    await within(dialog).findByText("2 changes, 1 unchanged, 1 goes down");

    const moved = mockDb.stockMovements.find(
      (row) => row.warehouse.id === AHMEDABAD && row.product.id === productId("PL-1003"),
    );
    if (moved === undefined) throw new Error("No movement to copy");
    mockDb.stockMovements.unshift({ ...moved, id: "moved-since", qty: "7" });
    await user.click(within(dialog).getByRole("button", { name: "Import good rows only" }));

    expect(
      await within(dialog).findByText(
        "The stock or the catalogue changed since the check. Check again.",
      ),
    ).toBeVisible();
    await user.click(within(dialog).getByRole("button", { name: "Check again" }));
    // PL-1003 now differs from the sheet by the 7 recorded since.
    expect(await within(dialog).findByText("3 changes, 0 unchanged, 2 go down")).toBeVisible();
  });

  it("offers no import to a reader", async () => {
    signInAs("employee");
    show();
    await screen.findByRole("table");
    expect(screen.queryByRole("button", { name: "Import from Excel" })).not.toBeInTheDocument();
  });
});
