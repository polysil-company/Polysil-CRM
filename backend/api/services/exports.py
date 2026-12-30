"""List exports to Excel (FS-030): drain a list service's pages, then write a workbook.

The export never has a query of its own. Each endpoint hands `drain()` a closure
over the list service the screen calls, with the caller's session, so the service
predicate and RLS both apply and a field officer who sees forty leads downloads
forty (Build-Plan 9.3). Reports (FS-02x) reuse `drain()` and `workbook()`.

The writer works from `model_dump(mode="json")`, so every value arrives as JSON:
money as a decimal string, timestamps as ISO strings. The column spec types each
column and the writer turns it back into a cell Excel can sum or sort.
"""

from __future__ import annotations

import datetime as dt
import io
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Final, Literal

import structlog
from pydantic import BaseModel

from api.errors import ApiError

# structlog, as the rest of api/: a stdlib logger here was never configured and its
# INFO line was dropped (code review F-1)
log = structlog.get_logger()

IST: Final = dt.timezone(dt.timedelta(hours=5, minutes=30))
MAX_ROWS: Final = 5000             # GAP-301: refuse above, never truncate
PAGE: Final = 100                  # every list service clamps to 100
CELL_MAX: Final = 32767            # Excel's own limit; it drops a longer cell on "repair"
XLSX_TYPE: Final = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# what openpyxl refuses to store (its own ILLEGAL_CHARACTERS_RE, restated so the
# rule is visible here): C0 controls except tab, newline and carriage return
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

Kind = Literal["text", "money", "decimal", "int", "datetime", "date", "bool", "names"]


class ExportTooLargeError(ApiError):
    status_code = 422
    code = "export_too_large"


class FormatNotAvailableError(ApiError):
    status_code = 422
    code = "format_not_available"


class FilterNotExportableError(ApiError):
    status_code = 422
    code = "filter_not_exportable"


@dataclass(frozen=True)
class Column:
    """One column: its header, where the value sits in the item (dotted), and how to
    write it. `names` joins a list of objects by their `name`."""

    header: str
    path: str
    kind: Kind = "text"
    # FS-081: turns a list-valued field into one cell's text. Its output still goes
    # through cell_value(), so the formula guard and cleaning apply (plan review S-5)
    fmt: Callable[[Any], Any] | None = None


Page = tuple[Sequence[BaseModel], str | None]


async def drain(fetch: Callable[[str | None], Awaitable[Page]], *,
                cap: int | None = None, message: str | None = None) -> list[dict[str, Any]]:
    """Every row the list would show, across all pages, as JSON dicts.

    `fetch(cursor)` returns one page and the next cursor (None on the last). Stops
    as soon as the count passes `cap`, so a too-large export costs one page past the
    limit, not the whole table.
    """
    cap = MAX_ROWS if cap is None else cap
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        items, cursor = await fetch(cursor)
        rows.extend(i.model_dump(mode="json") for i in items)
        if len(rows) > cap:
            raise ExportTooLargeError(
                message or f"This list has more than {cap} rows. Narrow the filters and try again.")
        if not cursor:
            return rows


def _get(item: dict[str, Any], path: str) -> Any:
    value: Any = item
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def raw(item: dict[str, Any], col: Column) -> Any:
    """The value a column reads from an item, before cell_value(). Every format reads
    through here, so a column's `fmt` applies to Excel, CSV and PDF alike."""
    value = _get(item, col.path)
    return col.fmt(value) if col.fmt is not None else value


async def once(fetch: Callable[[], Awaitable[Sequence[BaseModel]]], *,
               cap: int | None = None) -> list[dict[str, Any]]:
    """FS-081: the whole list in one call, for lists without a real cursor. One
    statement is one snapshot and one "today" (EC-1, EC-4); more than `cap` rows back
    is refused, never cut."""
    cap = MAX_ROWS if cap is None else cap
    items = await fetch()
    if len(items) > cap:
        raise ExportTooLargeError(
            f"This list has more than {cap} rows. Narrow the filters and try again.")
    return [i.model_dump(mode="json") for i in items]


def clean_text(value: str) -> str:
    """Strip what Excel cannot store, and cut what it would drop."""
    out = _ILLEGAL.sub("", value)
    if len(out) > CELL_MAX:
        out = out[:CELL_MAX - 1] + "…"
    return out


def _to_ist(value: str) -> dt.datetime | None:
    # every exported timestamp is a timestamptz serialised with its offset; a naive
    # string would be read as UTC (code review F-2)
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    # Excel stores no zone: write the IST wall time (rule 12)
    return parsed.astimezone(IST).replace(tzinfo=None)


def cell_value(value: Any, kind: Kind) -> Any:
    """The Python value for one cell, or None for an empty one."""
    if value is None or value == "":
        return None
    if kind in ("money", "decimal"):
        try:
            return Decimal(str(value))      # openpyxl writes Decimal as a number (rule 4)
        except InvalidOperation:
            return clean_text(str(value))
    if kind == "int":
        return int(value)
    if kind == "bool":
        return "Yes" if value else "No"
    if kind == "datetime":
        return _to_ist(str(value)) or clean_text(str(value))
    if kind == "date":
        try:
            return dt.date.fromisoformat(str(value)[:10])
        except ValueError:
            return clean_text(str(value))
    if kind == "names":
        if not isinstance(value, list):
            return None
        # FS-109: people carry full_name, partners and products name
        names = [str(v.get("name") or v.get("full_name") or "") if isinstance(v, dict) else str(v)
                 for v in value]
        return clean_text(", ".join(n for n in names if n)) or None
    return clean_text(str(value))


_FORMATS: Final[dict[str, str]] = {"money": "#,##0.00", "datetime": "yyyy-mm-dd hh:mm",
                                   "date": "yyyy-mm-dd"}


def workbook(title: str, columns: Sequence[Column], rows: Sequence[dict[str, Any]]) -> bytes:
    """One sheet: a frozen, filterable header row, then one row per item.

    Every text cell is forced to the string type after assignment. openpyxl reads a
    value starting with `=` as a formula, and `append()` does the same, so without
    this a farmer named `=HYPERLINK(...)` becomes a live link (rule 9).
    """
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = title[:31]
    for c, col in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=c, value=col.header)
        cell.data_type = "s"
    for r, item in enumerate(rows, start=2):
        for c, col in enumerate(columns, start=1):
            value = cell_value(raw(item, col), col.kind)
            if value is None:
                continue
            cell = ws.cell(row=r, column=c, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
            fmt = _FORMATS.get(col.kind)
            if fmt and not isinstance(value, str):
                cell.number_format = fmt
    ws.freeze_panes = "A2"
    if columns:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{max(1, len(rows) + 1)}"
    for c, col in enumerate(columns, start=1):
        width = 20 if col.kind in ("datetime", "money") else max(10, min(40, len(col.header) + 4))
        ws.column_dimensions[get_column_letter(c)].width = width
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def filename(stem: str, today: dt.date | None = None, *, ext: str = "xlsx") -> str:
    day = today or dt.datetime.now(IST).date()
    return f"{stem}-{day.isoformat()}.{ext}"


def log_export(user_id: str, stem: str, filters: dict[str, Any], count: int, *,
               fmt: str = "xlsx") -> None:
    """One line per export: who, which list, which filters were set (names only, as
    `q` can hold a mobile number: rule 13), the format, and how many rows left."""
    used = sorted(k for k, v in filters.items() if v not in (None, "", False))
    log.info("export", list=stem, user=user_id, filters=used, rows=count, format=fmt)


# ── CSV (FS-077) ─────────────────────────────────────────────────────────────

CSV_TYPE: Final = "text/csv; charset=utf-8"
PDF_TYPE: Final = "application/pdf"
# a spreadsheet reads these as the start of a formula; the full-width forms too, as
# some locales do (FS-077 EC-17, plan review N-4)
_FORMULA_START: Final = ("=", "+", "-", "@", "\t", "\r",
                         "\uff1d", "\uff0b", "\uff0d", "\uff20")
_PLAIN_NUMBER: Final = re.compile(r"[+-]?\d+(\.\d+)?")
_CENT: Final = Decimal("0.01")


def money_text(value: Decimal) -> str:
    """`1050.00`: two places, no exponent, never `-0.00` (FS-077 EC-20, plan review S-8)."""
    q = value.quantize(_CENT)
    if q == 0:
        q = abs(q)
    return format(q, "f")


def decimal_text(value: Decimal) -> str:
    text_ = format(value, "f")
    return text_[1:] if text_.startswith("-") and value == 0 else text_


def formula_safe(value: str) -> str:
    """A leading `'` on text a spreadsheet would run as a formula. A value that is
    wholly a plain number (a `+91` mobile, `-5`) cannot be a formula and is left
    alone (FS-077 EC-4)."""
    if value.startswith(_FORMULA_START) and not _PLAIN_NUMBER.fullmatch(value):
        return "'" + value
    return value


def csv_text(value: Any, kind: Kind) -> str | None:
    """One CSV field from a `cell_value()` result: None stays None (an empty,
    unquoted field: ADR-047), every text value is formula-guarded after cleaning."""
    if value is None:
        return None
    if isinstance(value, str):
        return formula_safe(value)
    if isinstance(value, Decimal):
        return money_text(value) if kind == "money" else decimal_text(value)
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)


def csv_bytes(columns: Sequence[Column], rows: Sequence[dict[str, Any]]) -> bytes:
    """UTF-8 with a byte-order mark, so a spreadsheet reads Gujarati and Hindi names;
    CRLF; every value quoted and a hidden figure an empty unquoted field, which a
    database import reads as null (FS-077 EC-16)."""
    import csv

    out = io.StringIO(newline="")
    writer = csv.writer(out, quoting=csv.QUOTE_NOTNULL, lineterminator="\r\n")
    writer.writerow([col.header for col in columns])
    for item in rows:
        writer.writerow([csv_text(cell_value(raw(item, col), col.kind), col.kind)
                         for col in columns])
    return ("﻿" + out.getvalue()).encode("utf-8")


# ── the columns of each list (FS-030 6.1) ────────────────────────────────────

LEADS: Final = (
    Column("Inquiry no", "inquiry_no"), Column("Stage", "stage"), Column("Priority", "priority"),
    Column("Score", "score", "decimal"), Column("Farmer name", "farmer_name"),
    Column("Mobile", "mobile"), Column("Email", "email"), Column("Village", "village"),
    Column("Territory", "territory.name"), Column("Inquiry type", "inquiry_type"),
    Column("Source", "source"), Column("MIS system", "mis_system"),
    Column("Crops", "crops", "names"), Column("Land (ha)", "land_hectares", "decimal"),
    Column("Land (acres)", "land_acres", "decimal"), Column("State", "state_name"),
    Column("Estimated value", "estimated_value", "money"), Column("Owner", "owner.full_name"),
    Column("Office", "owner_org_unit.name"), Column("Partner", "assigned_partner.name"),
    Column("Lost reason", "lost_reason.name"), Column("Lost note", "lost_note"),
    Column("First contacted", "first_contacted_at", "datetime"),
    Column("Last activity", "last_activity_at", "datetime"),
    Column("Created", "created_at", "datetime"), Column("Created by", "created_by.full_name"),
    Column("Campaign", "campaign_name"),
)

_TOTALS: Final = (
    Column("Subtotal", "totals.gross", "money"), Column("Discount", "totals.discount", "money"),
    Column("Transportation", "totals.freight", "money"),
    Column("Installation", "totals.installation", "money"),
    Column("Fittings", "totals.fittings", "money"), Column("Taxable", "totals.taxable", "money"),
    Column("CGST", "totals.cgst", "money"),
    Column("SGST", "totals.sgst", "money"), Column("IGST", "totals.igst", "money"),
    Column("Total", "totals.total", "money"),
)

QUOTATIONS: Final = (
    Column("Quote no", "quote_no"), Column("Version", "version", "int"),
    Column("Status", "status"), Column("Sales type", "sales_type"),
    Column("Party", "party_name"), Column("Party mobile", "party_mobile"),
    Column("Buyer", "buyer"),   # FS-109: farmer, or partner for a dealer's own purchase
    Column("Lead", "lead.inquiry_no"), Column("Partner", "partner.name"),
    Column("Owner", "owner.full_name"), *_TOTALS,
    Column("Provisional", "is_provisional", "bool"), Column("Valid until", "valid_until", "date"),
    Column("Sent", "sent_at", "datetime"), Column("Viewed", "viewed_at", "datetime"),
    Column("Awaiting approval", "awaiting_approval", "bool"),
    Column("Superseded by version", "superseded_by.version", "int"),
    Column("Created", "created_at", "datetime"),
)

ORDERS: Final = (
    Column("Order no", "order_no"), Column("Status", "status"), Column("Order type", "order_type"),
    Column("Party", "party_name"), Column("Partner", "partner.name"),
    Column("Owner", "owner.full_name"), *_TOTALS,
    Column("Provisional", "is_provisional", "bool"),
    Column("Dispatched %", "dispatched_pct", "int"),
    Column("Waiting on", "approval_waiting_on"), Column("Submitted", "submitted_at", "datetime"),
    Column("Created", "created_at", "datetime"),
)

COMPLAINTS: Final = (
    Column("Complaint no", "complaint_no"), Column("Status", "status"),
    Column("Type", "complaint_type.name"), Column("Severity", "severity"),
    Column("Contact", "contact_name"), Column("Partner", "partner.name"),
    Column("Owner", "owner.full_name"), Column("Submitted", "first_submitted_at", "datetime"),
    Column("SLA breached", "breached", "bool"), Column("Created", "created_at", "datetime"),
)

TASKS: Final = (
    Column("Title", "title"), Column("Type", "task_type"), Column("Status", "status"),
    Column("Overdue", "overdue", "bool"), Column("Due", "due_at", "datetime"),
    Column("Assigned to", "assigned_to.full_name"), Column("Assigned by", "assigned_by.full_name"),
    Column("Lead", "lead.inquiry_no"), Column("Partner", "partner.name"),
    Column("Order", "sales_order.order_no"), Column("Outcome", "outcome"),
    Column("Completed", "completed_at", "datetime"), Column("Created", "created_at", "datetime"),
)

SUBSIDY_APPLICATIONS: Final = (
    Column("Application no", "application_no"), Column("Reg no", "reg_no"),
    Column("Status", "status"), Column("Stage", "current_stage.name"),
    Column("Scheme", "scheme"), Column("System", "system_type"),
    Column("Category", "category.name"), Column("Farmer", "farmer_name"),
    Column("Mobile", "mobile"), Column("Village", "village"), Column("Survey no", "survey_no"),
    Column("Territory", "territory.name"), Column("Partner", "partner.name"),
    Column("Area (ha)", "total_area", "decimal"),
    Column("Total cost", "figures.total_cost", "money"),
    Column("Subsidy", "figures.subsidy", "money"),
    Column("Farmer share", "figures.farmer_share", "money"),
    Column("Owner", "owner.full_name"), Column("Office", "owner_org_unit.name"),
    Column("Days at stage", "ageing.days_in_stage", "int"),
    Column("Full FP received", "full_fp_received_on", "date"),
    Column("Created", "created_at", "datetime"),
)

PARTNERS: Final = (
    Column("Code", "code"), Column("Name", "name"), Column("Type", "partner_type"),
    Column("Price tier", "price_tier"), Column("Parent", "parent.name"),
    Column("Territory", "territory.name"), Column("Contact", "contact_name"),
    Column("Mobile", "mobile"), Column("Email", "email"), Column("GSTIN", "gstin"),
    Column("GST registered", "is_gst_registered", "bool"),
    Column("Credit limit", "credit_limit", "money"),
    Column("Payment terms (days)", "payment_terms_days", "int"),
    Column("Active", "is_active", "bool"), Column("Users", "users", "int"),
    Column("Employees", "employees", "names"),   # FS-109: who looks after it
    Column("Created", "created_at", "datetime"),
)

USERS: Final = (
    Column("Name", "full_name"), Column("Type", "user_type"), Column("Role", "role.name"),
    Column("Office", "org_unit.name"), Column("Partner", "partner.name"),
    Column("Email", "email"), Column("Mobile", "mobile"), Column("Active", "is_active", "bool"),
    Column("Last sign-in", "last_login_at", "datetime"), Column("Open leads", "open_leads", "int"),
)

DEALER_COMMISSIONS: Final = (
    Column("Application no", "application.application_no"), Column("Reg no", "application.reg_no"),
    Column("Dealer", "partner.name"), Column("Status", "status"),
    Column("Cost excl. GST", "cost_excl_gst", "money"), Column("GI fitting", "gi_fitting", "money"),
    Column("PVC-HDPE fitting", "pvc_hdpe_fitting", "money"),
    Column("Installation", "installation", "money"),
    Column("Commission base", "commission_base", "money"),
    Column("Commission %", "commission_pct", "decimal"),
    Column("Commission", "commission_amount", "money"), Column("TOD base", "tod_base", "money"),
    Column("TOD %", "tod_pct", "decimal"), Column("TOD", "tod_amount", "money"),
    Column("Total", "total", "money"), Column("Recorded by", "recorded_by.name"),
    Column("Recorded", "recorded_at", "datetime"), Column("Paid on", "paid_on", "date"),
    Column("Payment reference", "payment_reference"),
)

MARKETING_ORDERS: Final = (
    Column("Order no", "order_no"), Column("Status", "status"), Column("Partner", "partner.name"),
    Column("Requested by", "requested_by.name"), Column("Office", "office.name"),
    Column("Value", "totals.value", "money"),
    Column("Company share", "totals.company_share", "money"),
    Column("Dealer share", "totals.dealer_share", "money"),
    Column("Provisional", "is_provisional", "bool"), Column("Created", "created_at", "datetime"),
)

_AGE = ("today_to_supply", "inward_to_submission", "wo_to_tpa_received",
        "tpa_cleared_to_inspection_sent", "inspection_sent_to_tr", "fp_submitted_to_full_fp")
SUBSIDY_AGEING: Final = (
    Column("Application no", "application.application_no"), Column("Reg no", "application.reg_no"),
    Column("Farmer", "application.farmer_name"), Column("District", "application.district"),
    Column("Status", "application.status"), Column("Stage", "application.stage"),
    *(Column(name.replace("_", " ").capitalize() + " (days)", f"{name}.days", "int")
      for name in _AGE),
)
SUBSIDY_STAGES: Final = (
    Column("Stage", "seq", "int"), Column("Name", "name"), Column("Applications", "count", "int"),
    Column("Total cost", "total_cost", "money"), Column("Subsidy", "subsidy", "money"),
    Column("Farmer share", "farmer_share", "money"),
    Column("Oldest days in stage", "oldest_days_in_stage", "int"),
)
SUBSIDY_SUPPLY: Final = (
    Column("District", "district"), Column("Supplied", "supplied", "int"),
    Column("Not supplied", "not_supplied", "int"),
    Column("Supplied cost", "supplied_cost", "money"),
    Column("Not supplied cost", "not_supplied_cost", "money"),
)


# ── FS-081: the other lists ──────────────────────────────────────────────────

def _allocations(value: Any) -> str | None:
    """`SO/…/00012: 1000.00; …`: which orders a payment went to (EC-5)."""
    if not isinstance(value, list):
        return None
    parts = [f"{(a.get('sales_order') or {}).get('order_no') or ''}: {a.get('amount') or ''}"
             for a in value if isinstance(a, dict)]
    return "; ".join(parts) or None


def _luts(value: Any) -> str | None:
    if not isinstance(value, list):
        return None
    return "; ".join(f"{u.get('arn', '')} ({u.get('valid_from', '')} to {u.get('valid_to', '')})"
                     for u in value if isinstance(u, dict)) or None


def _targets(value: Any) -> str | None:
    """An empty list is a scheme for everyone. A name the caller cannot see is marked,
    not dropped, so a hidden target never reads as everyone (EC-6)."""
    if not isinstance(value, list):
        return None
    if not value:
        return "Everyone"
    return "; ".join(f"{t.get('type', '')}: {t.get('name') or '(not visible)'}"
                     for t in value if isinstance(t, dict))


PRODUCTS: Final = (
    Column("Item code", "item_code"), Column("Description", "description"),
    Column("Category", "product_category"), Column("Quotation block", "quotation_category"),
    Column("Unit", "uom"), Column("HSN", "hsn_code"), Column("GST slab", "gst_slab"),
    Column("MRP", "mrp", "money"), Column("Pack multiple", "pack_multiple", "decimal"),
    Column("Subsidy eligible", "is_subsidy_eligible", "bool"),
    Column("Active", "is_active", "bool"), Column("Stand-in fields", "provisional_fields", "names"),
)

TAX_RATES: Final = (
    Column("HSN", "hsn_code"), Column("GST rate", "rate", "decimal"),
    Column("From", "effective_from", "date"), Column("To", "effective_to", "date"),
    Column("Active", "is_active", "bool"),
)

PRICE_LISTS: Final = (
    Column("Name", "name"), Column("State", "state_territory.name"),
    Column("Channel tier", "channel_tier"), Column("Sale type", "sales_type"),
    Column("Status", "status"), Column("Published", "published_at", "datetime"),
    Column("From", "effective_from", "date"), Column("To", "effective_to", "date"),
    Column("Active", "is_active", "bool"), Column("Stand-in", "is_provisional", "bool"),
    Column("Items", "item_count", "int"), Column("Unpriced", "unpriced_count", "int"),
)

PRICE_LIST_ITEMS: Final = (
    Column("Product", "description"), Column("Unit", "uom"), Column("Rate", "rate", "money"),
    Column("Product active", "is_active", "bool"),
)

CUSTOMERS: Final = (
    Column("Name", "name"), Column("Type", "customer_type"), Column("Mobile", "mobile"),
    Column("Email", "email"), Column("Territory", "territory.name"), Column("Village", "village"),
    Column("Address", "address"), Column("Survey no.", "survey_no"),
    Column("Consent given", "consent_given_at", "datetime"),
    Column("Consent channel", "consent_channel"), Column("Leads", "lead_count", "int"),
    Column("Created", "created_at", "datetime"),
)

STOCK: Final = (
    Column("Warehouse", "warehouse.name"), Column("Product code", "product.code"),
    Column("Product", "product.name"), Column("Unit", "uom"),
    Column("On hand", "on_hand", "decimal"), Column("Committed", "committed", "decimal"),
    Column("Available", "available", "decimal"),
)

STOCK_MOVEMENTS: Final = (
    Column("When", "created_at", "datetime"), Column("Warehouse", "warehouse.name"),
    Column("Product code", "product.code"), Column("Product", "product.name"),
    Column("Quantity", "qty", "decimal"), Column("Kind", "kind"),
    Column("Reference", "reference"), Column("Dispatch", "dispatch_no"),
    Column("Order", "order"), Column("Note", "note"), Column("By", "created_by.full_name"),
)

PARTNER_STOCK: Final = (
    Column("Partner", "partner.name"), Column("Product code", "product.code"),
    Column("Product", "product.name"), Column("On hand", "on_hand", "decimal"),
    Column("Unit", "uom"), Column("Last movement", "last_movement_at", "datetime"),
)

PARTNER_STOCK_MOVEMENTS: Final = (
    Column("When", "created_at", "datetime"), Column("Partner", "partner.name"),
    Column("Product code", "product.code"), Column("Product", "product.name"),
    Column("Quantity", "qty", "decimal"), Column("Unit", "uom"), Column("Kind", "kind"),
    Column("Reference", "reference"), Column("Dispatch", "dispatch_no"), Column("Order", "order"),
    Column("Note", "note"), Column("By", "created_by.full_name"),
)

PARTNER_INVOICES: Final = (
    Column("Invoice date", "invoice_date", "date"), Column("Invoice no", "invoice_no"),
    Column("Partner", "partner.name"), Column("Buyer", "buyer_name"),
    Column("Buyer mobile", "buyer_mobile"), Column("Amount", "amount", "money"),
    Column("Status", "status"), Column("Void reason", "void_reason"), Column("Note", "note"),
    Column("File", "file.filename"), Column("By", "created_by.full_name"),
    Column("Added", "created_at", "datetime"),
)

WAREHOUSES: Final = (
    Column("Code", "code"), Column("Name", "name"), Column("Default", "is_default", "bool"),
    Column("Active", "is_active", "bool"),
)

PAYMENTS: Final = (
    Column("Received on", "received_on", "date"), Column("Partner", "partner.name"),
    Column("Mode", "mode"), Column("Reference", "ref_no"), Column("Amount", "amount", "money"),
    Column("Allocated", "allocated", "money"), Column("Unallocated", "unallocated", "money"),
    Column("Short payment", "is_short_payment", "bool"),
    Column("Allocations", "allocations", "text", _allocations), Column("Remark", "remark"),
    Column("Entered by", "entered_by.full_name"), Column("Entered", "entered_at", "datetime"),
    Column("Voided", "voided.at", "datetime"), Column("Void reason", "voided.reason"),
)

WARRANTY_TERMS: Final = (
    Column("Product category", "product_category.name"), Column("Months", "months", "int"),
    Column("From", "effective_from", "date"), Column("To", "effective_to", "date"),
)

ORG_UNITS: Final = (
    Column("Name", "name"), Column("Level", "role_level", "int"), Column("Parent", "parent.name"),
    Column("Territory", "territory.name"), Column("Open", "is_open", "bool"),
    Column("Closed", "closed_at", "datetime"), Column("Active people", "active_users", "int"),
    Column("Created", "created_at", "datetime"),
)

TERRITORIES: Final = (
    Column("Name", "name"), Column("Level", "level"), Column("Code", "code"),
    Column("Parent", "parent.name"), Column("Created", "created_at", "datetime"),
)

DEALER_APPLICATIONS: Final = (
    Column("Firm", "firm_name"), Column("Contact", "contact_name"), Column("Type", "partner_type"),
    Column("Territory", "territory_name"), Column("Status", "status"),
    Column("Deposit", "deposit_status"), Column("Created", "created_at", "datetime"),
    Column("Submitted", "submitted_at", "datetime"),
)

CAMPAIGNS: Final = (
    Column("Name", "name"), Column("Type", "type"), Column("Territory", "territory.name"),
    Column("Start", "start_date", "date"), Column("End", "end_date", "date"),
    Column("Planned cost", "cost_planned", "money"), Column("Actual cost", "cost_actual", "money"),
    Column("Active", "is_active", "bool"), Column("Leads", "lead_count", "int"),
    Column("Won", "summary.won", "int"), Column("Sales value", "summary.sales_value", "money"),
    Column("Description", "description"),
)

SCHEMES: Final = (
    Column("Code", "code"), Column("Name", "name"), Column("Type", "scheme_type"),
    Column("Metric", "condition.metric"), Column("Minimum", "condition.min", "decimal"),
    Column("Maximum", "condition.max", "decimal"), Column("Benefit", "benefit.kind"),
    Column("Value", "benefit.value", "decimal"), Column("Cap", "benefit.cap", "money"),
    Column("Period", "period"), Column("From", "valid_from", "date"),
    Column("To", "valid_to", "date"), Column("For", "targets", "text", _targets),
    Column("Priority", "priority", "int"), Column("Stackable", "stackable", "bool"),
    Column("Active", "is_active", "bool"),
)

SCHEME_ENTITLEMENTS: Final = (
    Column("Scheme", "scheme.name"), Column("Partner", "partner.name"), Column("Kind", "kind"),
    Column("Value", "value", "decimal"), Column("Cap", "cap", "money"), Column("Status", "status"),
    Column("Earned", "earned_at", "datetime"), Column("Expires", "expires_at", "datetime"),
    Column("From order", "source_order.order_no"),
    Column("Used on order", "consumed_order.order_no"),
)

REWARD_LEDGER: Final = (
    Column("When", "at", "datetime"), Column("Points", "points", "int"), Column("Kind", "kind"),
    Column("Reason", "reason"), Column("Expires", "expires_at", "datetime"),
)

GIFT_REDEMPTIONS: Final = (
    Column("Requested", "created_at", "datetime"), Column("Holder", "holder.name"),
    Column("Holder type", "holder.type"), Column("Kind", "kind"), Column("Gift", "gift.name"),
    Column("Points", "points", "int"), Column("Amount", "amount", "money"),
    Column("Status", "status"), Column("Decided", "decided_at", "datetime"),
    Column("Remark", "remark"),
)

REWARD_RULES: Final = (
    Column("Code", "code"), Column("Name", "name"), Column("For", "holder"),
    Column("Basis", "basis"), Column("Points", "points", "int"),
    Column("Per amount", "per_amount", "money"), Column("From", "valid_from", "date"),
    Column("To", "valid_to", "date"), Column("Expiry (days)", "expiry_days", "int"),
    Column("Active", "is_active", "bool"),
)

GIFTS: Final = (
    Column("Name", "name"), Column("Description", "description"),
    Column("Points", "points_cost", "int"), Column("Active", "is_active", "bool"),
)

SUBSIDY_SCHEMES: Final = (
    Column("Code", "code"), Column("Name", "name"), Column("State", "state.name"),
    Column("Systems", "systems", "names"), Column("Ready", "ready", "bool"),
    Column("Active", "is_active", "bool"), Column("Applications", "applications", "int"),
)

HOLIDAYS: Final = (Column("Date", "day", "date"), Column("Name", "name"))

SELLER_GSTINS: Final = (
    Column("GSTIN", "gstin"), Column("Legal name", "legal_name"),
    Column("State code", "state_code"), Column("Default", "is_default", "bool"),
    Column("Active", "is_active", "bool"), Column("LUTs", "luts", "text", _luts),
)

RATINGS: Final = (
    Column("When", "created_at", "datetime"), Column("About", "target"),
    Column("Score", "score", "int"), Column("Comment", "comment"), Column("Rated by", "rated_by"),
    Column("Entered via", "entered_via"), Column("Entered by", "entered_by.full_name"),
    Column("Partner", "partner.name"), Column("Lead", "lead.inquiry_no"),
    Column("Order", "order.number"), Column("Complaint", "complaint.number"),
    Column("Product", "product.description"),
)
