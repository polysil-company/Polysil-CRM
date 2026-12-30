import {
  DOCUMENT_CONTENT_TYPES,
  DOCUMENT_MAX_BYTES,
  OFFICE_CONTENT_TYPES,
  RAR_CONTENT_TYPE,
  type RecordDocument,
  type RecordType,
} from "@/features/documents/api/documents.schemas";

/**
 * DOC-002 · Which files a record takes, judged here before sending; the backend judges the
 * content again. A sales order also takes Word (.docx), Excel (.xlsx) (BE-056) and RAR (BE-067);
 * every other record takes photos and PDFs only.
 */
export function takesOfficeFiles(recordType: RecordType): boolean {
  return recordType === "sales_order";
}

/** What a document is called: its own name, or its type. */
export function documentTitle(document: RecordDocument): string {
  return document.name ?? document.docTypeLabel;
}

/** BE-065 · Which records take several files in one go. */
export function takesSeveralFiles(recordType: RecordType): boolean {
  return recordType === "sales_order";
}

/** What the file picker offers. RAR by type too: a phone's picker can't read the extension. */
export function acceptFor(recordType: RecordType): string {
  return [
    ...DOCUMENT_CONTENT_TYPES,
    ".heic",
    ".heif",
    ...(takesOfficeFiles(recordType)
      ? [...OFFICE_CONTENT_TYPES, ".docx", ".xlsx", RAR_CONTENT_TYPE, ".rar"]
      : []),
  ].join(",");
}

/** The dialog's line. */
export function fileTypesLine(recordType: RecordType): string {
  return takesOfficeFiles(recordType)
    ? "JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR (.rar), up to 10 MB each."
    : "JPEG, PNG, WebP, HEIC or PDF, up to 10 MB.";
}

/**
 * HEIC by its extension only when the browser names no type. Word, Excel and RAR by their
 * extension whatever it says: a PC without Office names none, and each app can name its own.
 */
function acceptedType(file: File, recordType: RecordType): boolean {
  if (DOCUMENT_CONTENT_TYPES.some((type) => type === file.type)) return true;
  if (file.type === "" && /\.(heic|heif)$/i.test(file.name)) return true;
  return (
    takesOfficeFiles(recordType) &&
    (OFFICE_CONTENT_TYPES.some((type) => type === file.type) ||
      /\.(docx|xlsx|rar)$/i.test(file.name))
  );
}

/** Word and Excel files the backend refuses: old formats, templates and those with macros. */
const OTHER_OFFICE_FILE = /\.(doc|docm|dot|dotx|dotm|xls|xlsm|xlsb|xlt|xltx|xltm)$/i;

/** What's wrong with the chosen file, or null when it may be sent. */
export function fileProblem(file: File, recordType: RecordType): string | null {
  if (!acceptedType(file, recordType)) {
    if (!takesOfficeFiles(recordType)) return "Only JPEG, PNG, WebP, HEIC or PDF files.";
    return OTHER_OFFICE_FILE.test(file.name)
      ? "Only .docx and .xlsx files without macros. Open it, use Save As, choose .docx or .xlsx, and add it again."
      : "Only JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR (.rar) files.";
  }
  if (file.size > DOCUMENT_MAX_BYTES) return "Files up to 10 MB.";
  return file.size === 0 ? "This file is empty." : null;
}
