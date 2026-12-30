import { describe, expect, it } from "vitest";

import { acceptFor, fileProblem, fileTypesLine, takesSeveralFiles } from "./document-files";

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const PHOTOS_AND_PDF = "Only JPEG, PNG, WebP, HEIC or PDF files.";
const SAVE_AS =
  "Only .docx and .xlsx files without macros. Open it, use Save As, choose .docx or .xlsx, and add it again.";

function file(name: string, type: string): File {
  return new File(["x"], name, { type });
}

describe("[DOC-002] [BE-056] The files a record takes", () => {
  it("offers Word and Excel on a sales order only, and says so", () => {
    expect(acceptFor("sales_order").split(",")).toEqual(
      expect.arrayContaining(["application/pdf", DOCX, XLSX, ".docx", ".xlsx", ".rar"]),
    );
    expect(fileTypesLine("sales_order")).toBe(
      "JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR (.rar), up to 10 MB each.",
    );
    for (const other of ["lead", "quotation", "dispatch", "partner_invoice"] as const) {
      expect(acceptFor(other)).not.toMatch(/officedocument|docx|xlsx|rar/);
      expect(fileTypesLine(other)).toBe("JPEG, PNG, WebP, HEIC or PDF, up to 10 MB.");
      expect(fileProblem(file("po.docx", DOCX), other)).toBe(PHOTOS_AND_PDF);
      expect(fileProblem(file("po.xlsx", ""), other)).toBe(PHOTOS_AND_PDF);
      expect(fileProblem(file("po.rar", "application/vnd.rar"), other)).toBe(PHOTOS_AND_PDF);
      expect(takesSeveralFiles(other)).toBe(false);
    }
  });

  it.each([
    ["po.docx", DOCX],
    ["po.xlsx", XLSX],
    // A PC without Office names no type; another office suite can name its own.
    ["PO.DOCX", ""],
    ["po.xlsx", ""],
    ["po.xlsx", "application/wps-office.xlsx"],
    // BE-067: browsers often name no type for a RAR, or an old one.
    ["drawings.rar", ""],
    ["Drawings.RAR", "application/x-rar-compressed"],
    ["po.pdf", "application/pdf"],
    ["photo.heic", ""],
  ])("takes %s named as “%s” on a sales order", (name, type) => {
    expect(fileProblem(file(name, type), "sales_order")).toBeNull();
  });

  it.each(["po.doc", "po.xls", "po.docm", "PO.XLSM", "po.xlsb"])(
    "says how to save %s again",
    (name) => {
      expect(fileProblem(file(name, ""), "sales_order")).toBe(SAVE_AS);
    },
  );

  it.each(["drawings.zip", "drawings.7z", "drawings.r00", "rar.exe"])("refuses %s", (name) => {
    expect(fileProblem(file(name, ""), "sales_order")).toMatch(/^Only JPEG/);
  });

  it("names what a sales order takes for anything else, and checks the size", () => {
    expect(fileProblem(file("notes.txt", "text/plain"), "sales_order")).toBe(
      "Only JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR (.rar) files.",
    );
    expect(fileProblem(new File([], "po.docx", { type: DOCX }), "sales_order")).toBe(
      "This file is empty.",
    );
    const big = new File([new Uint8Array(10 * 1024 * 1024 + 1)], "po.xlsx", { type: XLSX });
    expect(fileProblem(big, "sales_order")).toBe("Files up to 10 MB.");
  });
});
