"""Excel import (FS-062): upload, match columns, check, commit."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.leads import UUID_RE

ImportKind = Literal["partners", "price_list_items", "lines", "products", "stock"]
ImportStatus = Literal["uploaded", "checked", "committed", "discarded"]


class ImportField(BaseModel):
    key: str = Field(description="What the mapping names.")
    label: str = Field(description="What the matching screen shows.")
    required: bool
    help: str = Field(description="One line under the dropdown. May be empty.")


class ImportRowError(BaseModel):
    row: int = Field(description="The row number in the person's sheet.")
    errors: dict[str, str] = Field(description="Field key to the reason.")


class ImportPreviewRow(BaseModel):
    row: int
    values: dict[str, object] = Field(
        description="The row as it will be saved: normalised (a mobile as 91XXXXXXXXXX, "
                    "money with two decimals), with names for the looked-up values.")


class ImportLine(BaseModel):
    """A good row of a `lines` import, ready for the line editor."""

    row: int
    product_id: str
    product: str = Field(description="The product's description.")
    qty: str
    discount_pct: str
    discount2_pct: str
    discount3_pct: str


class ProductImportCounts(BaseModel):
    """A product import's good rows, by what saving them does (FS-083)."""

    new: int = Field(description="Products the import adds.")
    update: int = Field(description="Products it changes.")
    unchanged: int = Field(description="Rows that match the catalogue already. Nothing is "
                                       "written for them, and they are not in the preview.")
    renamed: int = Field(description="Updates that rename a product. Show it beside the "
                                     "counts: the preview holds only 20 rows.")
    switched_off: int = Field(description="Updates that switch a product off.")
    switched_on: int = Field(description="Updates that switch a product back on.")
    hsn_changed: int = Field(description="Updates that start a new HSN code today.")
    still_off: int = Field(description="Rows that match a switched-off product and leave it "
                                       "off.")
    fingerprint: str = Field(description="Opaque. Commit compares it with a fresh check, and "
                                         "answers 409 when the catalogue changed meanwhile.")


class StockWarehouse(BaseModel):
    id: str
    code: str
    name: str


class StockEarlier(BaseModel):
    at: dt.datetime = Field(description="When the latest receipt with this reference was saved.")
    by: str | None = Field(description="Who saved it.")


class StockImportSummary(BaseModel):
    """A stock import's good rows, by what saving them does (FS-093)."""

    warehouse: StockWarehouse
    mode: Literal["add", "count"]
    reference: str = Field(description="Written on every movement.")
    as_of: dt.date | None = Field(description="The count date, count mode only.")
    changes: int = Field(description="Rows that write a movement.")
    unchanged: int = Field(description="Count rows equal to the stock. Nothing is written for "
                                       "them, and they are not in the preview. 0 for add.")
    decreases: int = Field(description="Rows that take stock down.")
    below_zero: int = Field(description="Add only: rows whose product is below zero in this "
                                        "warehouse now. A warning goes with it.")
    earlier: StockEarlier | None = Field(
        description="Add only: receipts with this reference already exist in this warehouse. "
                    "Saving again adds them again. A warning goes with it.")
    fingerprint: str = Field(description="Opaque. Commit compares it with a fresh check, and "
                                         "answers 409 when a row's product, unit or quantity "
                                         "changed meanwhile.")


class ImportCheck(BaseModel):
    total: int
    ok: int
    errors: int = Field(description="Rows with at least one error. The true count, even when "
                                    "`error_rows` is cut at 500.")
    error_rows: list[ImportRowError] = Field(description="At most 500, in sheet order.")
    preview: list[ImportPreviewRow] = Field(description="The first 20 good rows.")
    column_warnings: dict[str, str] = Field(
        description="Field key to a message about the whole column: empty on every row, or "
                    "formulas with no saved result. Show it beside the dropdown.")
    lines: list[ImportLine] | None = Field(
        description="`lines` imports only: every good row, for the line editor.")
    products: ProductImportCounts | None = Field(
        default=None,
        description="`products` imports only. The preview then holds the first 20 rows "
                    "that change something, renames and switch-offs first. Each has "
                    "`action` (new or update), `product`, `item_code`, `changes` (field to "
                    "`{from, to}`, plus `confirmed: true` when the row only confirms a "
                    "stand-in value) and, on a new row, `near`: an existing product with a "
                    "close name.")
    stock: StockImportSummary | None = Field(
        default=None,
        description="`stock` imports only. The preview then holds the first 20 rows that write "
                    "a movement, decreases first. Each has `product`, `item_code`, `uom`, `qty` "
                    "(the sheet's figure), `on_hand` (now), `change` and `after`.")


class ImportBatch(BaseModel):
    id: str
    kind: ImportKind
    status: ImportStatus
    target_id: str | None = Field(description="The draft price list, for price_list_items.")
    file_name: str
    sheet: str | None = Field(description="Null for a CSV.")
    sheets: list[str] = Field(description="Every sheet in the workbook. Empty for a CSV.")
    header_row: int = Field(description="The row the column names came from. Without one in "
                                        "the upload, the row among the first ten non-blank "
                                        "rows that holds the most known column names; "
                                        "otherwise the first non-blank row.")
    row_count: int
    headers: list[str] = Field(description="Column headers. A blank one reads `Column C`; a "
                                           "repeated one gets ` (2)`. When the header row was "
                                           "found below a title, short text above a column "
                                           "joins its name: `Price (GJ)`, or `UP` over a blank "
                                           "header.")
    sample: list[list[str]] = Field(description="The first five rows, cell by cell.")
    fields: list[ImportField]
    suggested_mapping: dict[str, int] = Field(
        description="Field key to column index (0-based into `headers`). From your last "
                    "saved import of this kind (never the rate), then from common header "
                    "names. A column empty on every row is never suggested. Absent means no "
                    "guess.")
    mapping: dict[str, int] | None = Field(description="The mapping last checked.")
    check: ImportCheck | None = Field(description="The last check. A discarded batch keeps "
                                                  "its counts and, for prices and lines, its "
                                                  "row errors with the cell values taken out.")
    created_at: dt.datetime


class ImportOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["replace", "merge"] = Field(
        default="replace",
        description="price_list_items only. replace: the file becomes the whole list. merge: "
                    "the list keeps its rates for products not in the file.")
    # FS-093: stock only, and refused on every other kind
    warehouse_id: str | None = Field(
        default=None, pattern=UUID_RE,
        description="stock only, required: the warehouse the sheet is for. One per import.")
    stock_mode: Literal["add", "count"] | None = Field(
        default=None,
        description="stock only, required. add: the sheet lists what came in; each row is a "
                    "receipt. count: the sheet lists what the warehouse holds; each row whose "
                    "count differs from the stock is an adjustment.")
    reference: str | None = Field(
        default=None, max_length=200,
        description="stock only. Written on every movement. Blank: \"Import <file name>\".")
    as_of: dt.date | None = Field(
        default=None,
        description="stock count only. The day the count was taken (IST), today or earlier. "
                    "Each row compares with the stock at the end of that day, so later "
                    "dispatches and receipts stay. A product adjusted after it is a row error.")


class ImportCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mapping: dict[str, int] = Field(description="Field key to column index (0-based).")
    options: ImportOptions = Field(default_factory=ImportOptions)


class ImportCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skip_invalid: bool = Field(
        default=False,
        description="Save the good rows and skip the bad ones. Without it, any bad row "
                    "refuses the whole import.")


class ImportCommitResult(BaseModel):
    status: ImportStatus
    created: int = Field(description="Partners or products created, rates written, or stock "
                                     "movements written.")
    skipped: int
    updated: int = Field(default=0, description="Products changed. 0 for other kinds.")
    unchanged: int = Field(default=0, description="Product rows that matched the catalogue "
                                                  "already, or stock rows that wrote nothing. 0 "
                                                  "for other kinds.")
    price_list_id: str | None = None
