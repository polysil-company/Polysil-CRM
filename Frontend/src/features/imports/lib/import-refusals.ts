import type { ImportKind } from "@/features/imports/api/imports.schemas";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";

/**
 * MSTR-007 · An import refusal in words (handover `excel-import.md`, "Refusals"). The backend's
 * own message is shown where the handover says so: it names the fix ("save it as .xlsx").
 */
export interface ImportRefusal {
  /** Said above the buttons; null when everything lands on a dropdown or a row. */
  readonly message: string | null;
  /** `mapping.<key>` errors, by field key: shown on that field's dropdown. */
  readonly mapping: Readonly<Record<string, string>>;
  /** MSTR-020 · `options.<key>` errors on a stock import's check: shown on that option. */
  readonly options: Readonly<Record<string, string>>;
  /**
   * MSTR-020 · A stock import's commit found the stock or the catalogue changed since the
   * check: go back and check again; the upload still stands.
   */
  readonly stale: boolean;
  /** `rows[<row>].<field>` errors on a commit: the rows changed since the check. */
  readonly rows: readonly {
    readonly row: number;
    readonly field: string;
    readonly reason: string;
  }[];
  /** Nothing more can be done with this import: upload the file again. */
  readonly finished: boolean;
  /**
   * MSTR-013 · What the upload itself was refused on, shown under its own control: the file
   * (unreadable, a header with no rows under it), the sheet, or the column-names row.
   */
  readonly upload: {
    readonly file?: string;
    readonly sheet?: string;
    readonly headerRow?: string;
  };
}

const MAPPING_PATH = /^mapping\.(.+)$/;
const OPTION_PATH = /^options\.(.+)$/;
const ROW_PATH = /^rows\[(\d+)\]\.(.+)$/;

const NO_FIELDS: ImportRefusal = {
  message: null,
  mapping: {},
  options: {},
  stale: false,
  rows: [],
  finished: false,
  upload: {},
};

/** Where an upload refusal's `fields` key lands. */
const UPLOAD_FIELDS: Readonly<Record<string, keyof ImportRefusal["upload"]>> = {
  file: "file",
  sheet: "sheet",
  header_row: "headerRow",
};

/** Where the refusal came from: a stock import's commit reads `import_wrong_state` as stale. */
export interface ImportRefusalContext {
  readonly kind: ImportKind;
  readonly at: "upload" | "check" | "commit";
}

export function importRefusal(error: unknown, context?: ImportRefusalContext): ImportRefusal {
  if (!isApiError(error)) {
    return { ...NO_FIELDS, message: toUserFacingError(error).title };
  }
  if (error.status === 413 || error.code === "attachment_too_large") {
    return { ...NO_FIELDS, message: "Files up to 10 MB." };
  }
  switch (error.code) {
    case "import_unreadable":
    case "import_too_many_rows": {
      // The backend's own words name the fix ("save it as .xlsx"); they go under the file.
      const onFile = readFieldErrors(error)?.file;
      return { ...NO_FIELDS, upload: { file: onFile ?? error.message } };
    }
    case "import_wrong_state":
      if (context?.kind === "stock" && context.at === "commit") {
        return {
          ...NO_FIELDS,
          message: "The stock or the catalogue changed since the check. Check again.",
          stale: true,
        };
      }
      return {
        ...NO_FIELDS,
        message: "This import is finished. Upload the file again.",
        finished: true,
      };
    case "warehouse_inactive":
      return {
        ...NO_FIELDS,
        message: "That warehouse is switched off. Choose another.",
        options: { warehouse_id: "Switched off." },
      };
    case "price_list_published":
      return {
        ...NO_FIELDS,
        message: "This list is published. Make a new draft to import into.",
        finished: true,
      };
    default:
      break;
  }
  if (error.status === 403) {
    return { ...NO_FIELDS, message: "You may not import this.", finished: true };
  }
  const fields = readFieldErrors(error);
  if (fields !== null) {
    const mapping: Record<string, string> = {};
    const options: Record<string, string> = {};
    const rows: { row: number; field: string; reason: string }[] = [];
    const rest: string[] = [];
    const upload: { file?: string; sheet?: string; headerRow?: string } = {};
    for (const [path, reason] of Object.entries(fields)) {
      const onMapping = MAPPING_PATH.exec(path);
      const onOption = OPTION_PATH.exec(path);
      const onRow = ROW_PATH.exec(path);
      const onUpload = UPLOAD_FIELDS[path];
      if (onUpload !== undefined) upload[onUpload] = reason;
      else if (onMapping?.[1] !== undefined) mapping[onMapping[1]] = reason;
      else if (onOption?.[1] !== undefined) options[onOption[1]] = reason;
      else if (onRow?.[1] !== undefined && onRow[2] !== undefined)
        rows.push({ row: Number(onRow[1]), field: onRow[2], reason });
      else rest.push(reason);
    }
    const message =
      error.code === "import_has_errors"
        ? "Some rows changed since the check. Fix them in the file, or import the good rows only."
        : rest.length > 0
          ? rest.join(" ")
          : Object.keys(mapping).length > 0
            ? "Match the columns named below, then check again."
            : null;
    return { message, mapping, options, stale: false, rows, finished: false, upload };
  }
  return { ...NO_FIELDS, message: toUserFacingError(error).title };
}
