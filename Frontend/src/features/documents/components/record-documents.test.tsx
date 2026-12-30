import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { RecordDocuments, type RecordDocumentsProps } from "./record-documents";

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(props: RecordDocumentsProps): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <RecordDocuments {...props} />
      <Toaster />
    </>,
  );
  return user;
}

function story(): { leadId: string; orderId: string } {
  const order = mockDb.orders.find((item) =>
    mockDb.documents.some((document) => document.record_id === item.id),
  );
  if (order?.lead === undefined || order.lead === null) throw new Error("No seeded story");
  return { leadId: order.lead.id, orderId: order.id };
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
}

describe("[DOC-001] RecordDocuments", () => {
  beforeEach(reset);
  afterEach(reset);

  it("lists an order's documents, each opened by its link, and HEIC offered as a download", async () => {
    signInAs("admin");
    const { orderId } = story();
    show({ scope: { kind: "record", recordType: "sales_order", recordId: orderId }, canAdd: true });
    const list = await screen.findByRole("list", { name: "Documents" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Advance, NEFT");
    expect(rows[0]).toHaveTextContent("Payment slip or receipt");
    expect(rows[0]).toHaveTextContent("IMG_4412.HEIC · 2.3 MB");
    expect(
      await within(list).findByRole("link", { name: /^Download Advance, NEFT/ }),
    ).toHaveAttribute("href", "/icon.png");
    expect(await within(list).findByRole("link", { name: /^Open Purchase order/ })).toHaveAttribute(
      "target",
      "_blank",
    );
  });

  it("shows a lead's whole story, each document naming its record", async () => {
    signInAs("admin");
    const { leadId } = story();
    show({ scope: { kind: "lead", leadId }, canAdd: true });
    const list = await screen.findByRole("list", { name: "Documents" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(5);
    expect(within(list).getByRole("link", { name: /^Quotation / })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/quotations\//),
    );
    expect(within(list).getByText(/^Dispatch /)).toBeInTheDocument();
    expect(
      screen.getByText("On this lead and on its quotations, orders and dispatches"),
    ).toBeInTheDocument();
  });

  it("offers nothing to add without permission, or on a closed record", async () => {
    signInAs("admin");
    const { orderId } = story();
    show({
      scope: { kind: "record", recordType: "sales_order", recordId: orderId },
      canAdd: true,
      closed: true,
    });
    await screen.findByRole("list", { name: "Documents" });
    expect(screen.queryByRole("button", { name: "Attach a file" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Remove/ })).not.toBeInTheDocument();
  });
});

describe("[DOC-002] Attach a file", () => {
  beforeEach(reset);
  afterEach(reset);

  it("names what is missing, asks Other for a name, then attaches the file", async () => {
    signInAs("admin");
    const quotation = mockDb.quotations[0];
    if (quotation === undefined) throw new Error("No quotation");
    const user = show({
      scope: { kind: "record", recordType: "quotation", recordId: quotation.id },
      canAdd: true,
    });
    expect(
      await screen.findByText(
        "No documents yet. Attach the purchase order, a payment slip or a photo.",
      ),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Attach a file" }));
    const dialog = await screen.findByRole("dialog", { name: "Attach a file" });
    await user.click(within(dialog).getByRole("button", { name: "Attach" }));
    expect(within(dialog).getByText("Choose what it is.")).toBeInTheDocument();
    expect(within(dialog).getByText("Choose a file.")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("combobox", { name: "What it is" }));
    await user.click(await screen.findByRole("option", { name: "Other" }));
    expect(within(dialog).getByText("Name the document.")).toBeInTheDocument();
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Borewell report");
    await user.upload(
      within(dialog).getByTestId("document-file-input"),
      new File([new Uint8Array(4096)], "report.pdf", { type: "application/pdf" }),
    );
    expect(within(dialog).getByText("report.pdf · 4 KB")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Attach" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(await screen.findByText("Attached")).toBeInTheDocument();
    const list = await screen.findByRole("list", { name: "Documents" });
    expect(within(list).getByText("Borewell report")).toBeInTheDocument();
    expect(mockDb.documents[0]).toMatchObject({ record_id: quotation.id, doc_type: "other" });
  });

  it("refuses a file that isn't a photo or a PDF before sending it", async () => {
    signInAs("admin");
    const quotation = mockDb.quotations[0];
    if (quotation === undefined) throw new Error("No quotation");
    const user = show({
      scope: { kind: "record", recordType: "quotation", recordId: quotation.id },
      canAdd: true,
    });
    await user.click(await screen.findByRole("button", { name: "Attach a file" }));
    const dialog = await screen.findByRole("dialog", { name: "Attach a file" });
    await user.click(within(dialog).getByRole("combobox", { name: "What it is" }));
    await user.click(await screen.findByRole("option", { name: "Invoice" }));
    // A picker that ignores `accept` (some phones) still hands over any file.
    fireEvent.change(within(dialog).getByTestId("document-file-input"), {
      target: { files: [new File(["x"], "invoice.docx", { type: "application/msword" })] },
    });
    await user.click(within(dialog).getByRole("button", { name: "Attach" }));
    expect(
      within(dialog).getByText("Only JPEG, PNG, WebP, HEIC or PDF files."),
    ).toBeInTheDocument();
  });

  /** The order's attach dialog, with "Purchase order" chosen. */
  async function openOnOrder(): Promise<{
    user: ReturnType<typeof userEvent.setup>;
    dialog: HTMLElement;
    input: HTMLElement;
  }> {
    signInAs("admin");
    const { orderId } = story();
    const user = show({
      scope: { kind: "record", recordType: "sales_order", recordId: orderId },
      canAdd: true,
    });
    await user.click(await screen.findByRole("button", { name: "Attach files" }));
    const dialog = await screen.findByRole("dialog", { name: "Attach files" });
    await user.click(within(dialog).getByRole("combobox", { name: "What it is" }));
    await user.click(await screen.findByRole("option", { name: "Purchase order" }));
    return { user, dialog, input: within(dialog).getByTestId("document-file-input") };
  }

  it("[BE-056] attaches an Excel file to an order, and gives the backend's reason for one with macros", async () => {
    const { user, dialog, input } = await openOnOrder();
    expect(
      within(dialog).getByText(
        "JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR (.rar), up to 10 MB each.",
      ),
    ).toBeInTheDocument();
    await user.upload(input, new File(["x"], "po-macros.xlsx"));
    await user.click(within(dialog).getByRole("button", { name: "Attach" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Not attached. The reason is under the file.",
    );
    expect(
      within(dialog).getByText(
        "This file has macros. Open it, use Save As, choose .docx or .xlsx, and add it again.",
      ),
    ).toBeInTheDocument();

    // The file that can't be taken goes once another is picked.
    await user.upload(input, new File(["x"], "PO-5120.xlsx"));
    expect(within(dialog).queryByText(/po-macros/)).not.toBeInTheDocument();
    await user.click(
      await within(dialog).findByRole("button", { name: /^(Attach|Not attached)$/ }),
    );
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    const row = (await screen.findAllByRole("listitem")).find((item) =>
      item.textContent.includes("PO-5120.xlsx"),
    );
    if (row === undefined) throw new Error("No row");
    expect(
      await within(row).findByRole("link", { name: /^Download Purchase order/ }),
    ).toBeVisible();
  });

  it("[BE-065] [BE-067] sends several files one by one, keeps those attached and says why one wasn't", async () => {
    const { user, dialog, input } = await openOnOrder();
    const keys: (string | null)[] = [];
    const onRequest = ({ request }: { request: Request }): void => {
      if (request.method === "POST" && request.url.endsWith("/documents")) {
        keys.push(request.headers.get("idempotency-key"));
      }
    };
    server.events.on("request:start", onRequest);
    await user.type(within(dialog).getByRole("textbox", { name: "Note (optional)" }), "PO 77");
    await user.upload(input, [
      new File(["a"], "drawings.rar"),
      new File(["b"], "rates-macro.xlsx"),
      new File(["c"], "po.pdf", { type: "application/pdf" }),
    ]);
    expect(within(dialog).getByText(/Every file gets the same one\./)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Attach 3 files" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "2 files attached, 1 not. The reason is under each one left here.",
    );
    const left = within(within(dialog).getByRole("list", { name: "Files to attach" }));
    expect(left.getAllByRole("listitem")).toHaveLength(1);
    expect(left.getByRole("listitem")).toHaveTextContent(/rates-macro\.xlsx.*This file has macros/);
    expect(new Set(keys).size).toBe(3);
    expect(keys).not.toContain(null);
    server.events.removeListener("request:start", onRequest);

    const leaveOut = within(dialog).getByRole("button", { name: "Leave out rates-macro.xlsx" });
    await waitFor(() => {
      expect(leaveOut).toBeEnabled();
    });
    await user.click(leaveOut);
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    const list = await screen.findByRole("list", { name: "Documents" });
    await waitFor(() => {
      expect(within(list).getAllByText("PO 77")).toHaveLength(2);
    });
    const rar = within(list)
      .getAllByRole("listitem")
      .find((item) => item.textContent.includes("drawings.rar"));
    if (rar === undefined) throw new Error("No row");
    expect(await within(rar).findByRole("link", { name: /^Download PO 77/ })).toBeVisible();
  });

  it("[BE-065] tries a file again with the same key when the answer never came", async () => {
    const { user, dialog, input } = await openOnOrder();
    const keys: (string | null)[] = [];
    server.use(
      http.post(
        buildApiUrl("/documents"),
        ({ request }) => {
          keys.push(request.headers.get("idempotency-key"));
          return HttpResponse.error();
        },
        { once: true },
      ),
      http.post(buildApiUrl("/documents"), ({ request }) => {
        keys.push(request.headers.get("idempotency-key"));
        return undefined;
      }),
    );
    await user.upload(input, new File(["a"], "drawings.rar"));
    await user.click(within(dialog).getByRole("button", { name: "Attach" }));
    await within(dialog).findByRole("alert");
    await user.click(
      await within(dialog).findByRole("button", { name: /^(Attach|Not attached)$/ }),
    );
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
  });

  it("[BE-065] asks to leave some out when the order has no room, and marks a file it can't take at once", async () => {
    const { orderId } = story();
    const [sample] = mockDb.documents.filter((document) => document.record_id === orderId);
    if (sample === undefined) throw new Error("No document");
    // Two are seeded: 49 leaves room for one.
    for (let index = 0; index < 47; index += 1) {
      mockDb.documents.push({ ...sample, id: `filler-${String(index)}` });
    }
    const { user, dialog, input } = await openOnOrder();
    fireEvent.change(input, {
      target: { files: [new File(["a"], "a.rar"), new File(["b"], "b.7z")] },
    });
    expect(
      within(dialog).getByText(
        "Only JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR (.rar) files.",
      ),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Attach 2 files" }));
    expect(
      within(dialog).getByText("This record takes 1 file more. Leave 1 out."),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Leave out b.7z" }));
    await user.click(within(dialog).getByRole("button", { name: "Attach" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });
});

describe("[DOC-003] Remove a document", () => {
  beforeEach(reset);
  afterEach(reset);

  it("asks first, then takes it off the list", async () => {
    signInAs("admin");
    const { orderId } = story();
    const user = show({
      scope: { kind: "record", recordType: "sales_order", recordId: orderId },
      canAdd: true,
    });
    await user.click(await screen.findByRole("button", { name: "Remove Purchase order" }));
    const dialog = await screen.findByRole("dialog", { name: "Remove this document?" });
    await user.click(within(dialog).getByRole("button", { name: "Remove" }));

    expect(await screen.findByText("Document removed")).toBeInTheDocument();
    await waitFor(() => {
      expect(
        within(screen.getByRole("list", { name: "Documents" })).getAllByRole("listitem"),
      ).toHaveLength(1);
    });
  });
});
