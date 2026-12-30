"""A state's own quotation sheets as a PDF: Gujarat (FS-114), UP (FS-115), RJ (FS-116).

Made when asked, from the calculation stored with a subsidy application or with a
quotation, and not stored. The rows come from `ggrc_print.py`, `up_print.py` and
`rj_print.py` in `api/domain/subsidy/`, by the record's scheme; here the record is read,
under the caller's own access, and rendered in a thread.

- The renderer and a free slot are checked before any read; `render_limited` keeps two
  renders at once in a process, because the request holds its pooled connection (E-22).
- Staff only: the sheet lists the rate of every item in the design (GAP-698).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.config import get_settings
from api.doc_templates import _money as money
from api.doc_templates import _plain as plain
from api.domain.quotations import is_expired
from api.domain.subsidy import rj_print, up_print
from api.domain.subsidy.ggrc_print import SYSTEM_NAMES, PrintError, Rates, build
from api.errors import ForbiddenError, NotFoundError, ServiceUnavailableError, ValidationFailed
from api.pdf import (
    BUSY,
    env,
    logo,
    logo_only_fetcher,
    render_limited,
    renderer_available,
    slot_free,
)
from api.services import people
from api.services.clock import today_ist
from api.services.complaint_pdf import clean_name
from api.services.subsidy import STATE_DEFAULTS, _parameters

Part = Literal["all", "summary", "quotation-a"]
SCHEMES = ("GGRC", "UP", "RJ")      # by exact code: another state's scheme is refused
_NAMES = {"summary": "Quotation-Summary", "quotation-a": "Quotation-A"}
_UNSAFE = re.compile(r"[^A-Za-z0-9]+")


@dataclass(frozen=True)
class Header:
    reg_no: str = ""
    number: str = ""
    name: str = ""
    village: str = ""
    taluka: str = ""
    district: str = ""
    survey_no: str = ""
    category: str = ""
    state: str = ""
    dealer: str = ""


@dataclass(frozen=True)
class Printed:
    body: bytes
    content_type: str
    filename: str


# ── what a record prints with ────────────────────────────────────────────────

def quotation_mark(status: str, *, replaced: bool, replaced_by: int | None,
                   valid_until: dt.date | None, today: dt.date) -> str:
    """The word across the page (rule 6), or nothing."""
    if replaced:
        return f"REPLACED BY v{replaced_by}" if replaced_by else "REPLACED"
    if status in ("draft", "rejected", "expired"):
        return status.upper()
    if status != "accepted" and is_expired(valid_until, today):
        return "EXPIRED"
    return ""


def filename(part: Part, number: str | None, version: int | None = None,
             scheme: str = "GGRC") -> str:
    safe = _UNSAFE.sub("-", number or "").strip("-") or "draft"
    return f"{_NAMES.get(part, f'{scheme}-Quotation')}-{safe}" + (f"-v{version}" if version else "")


def rate(value: Decimal) -> str:
    """A rate in rupees: at least two decimals and up to the four it may hold, so the
    printed rate times the quantity is the printed amount (code review F-3)."""
    q = abs(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    whole, paise = f"{q:f}".split(".")
    sign = "-" if value < 0 else ""
    return f"{sign}{money(whole).split('.')[0]}.{paise.rstrip('0').ljust(2, '0')}"


def whole(value: Decimal) -> str:
    """Whole rupees in Indian grouping. The builder has already rounded the figure."""
    return money(value).split(".")[0]


def day(value: dt.date) -> str:
    return value.strftime("%d-%m-%Y")


def page(*, request: dict[str, Any], calculation: dict[str, Any], category_code: str,
         header: Header, rates: Rates, as_of: dt.date, part: Part, mark: str = "",
         notes: tuple[str, ...] = (), scheme: str = "GGRC",
         held_subsidy: Decimal | None = None) -> str:
    chosen = (calculation.get("masters") or {}).get("unit_cost_as_of")
    if chosen and request.get("unit_cost_as_of"):      # FS-119
        notes += (f"Unit cost table in force from {day(dt.date.fromisoformat(chosen))}.",)
    shared = {"h": header, "date": day(as_of), "part": part, "mark": mark, "notes": notes,
              "scheme": scheme,
              "logo": logo(), "money": money, "plain": plain, "rate": rate}
    try:
        if scheme == "RJ" and calculation.get("system_type") != "sprinkler":
            rj = rj_print.build(request, calculation, category_code=category_code, rates=rates,
                                held_subsidy=held_subsidy)
            return env.get_template("rj_quotation.html").render(
                s=rj, system=SYSTEM_NAMES.get(rj.system, rj.system), whole=whole, **shared)
        if scheme in ("UP", "RJ"):        # RJ's sprinkler workbook is UP's sheet
            up = up_print.build(request, calculation, category_code=category_code, rates=rates)
            return env.get_template("up_quotation.html").render(
                s=up, a=up.quotation_a, system=SYSTEM_NAMES.get(up.system, up.system), **shared)
        sheet = build(request, calculation, category_code=category_code, rates=rates)
    except PrintError as exc:
        raise ValidationFailed("The stored calculation cannot be printed. Calculate it again.",
                               code="calculation_incomplete",
                               fields={"calculation": str(exc)}) from exc
    group = request.get("group_total_area")
    return env.get_template("ggrc_quotation.html").render(
        s=sheet, a=sheet.quotation_a, n=len(sheet.crops),
        system=SYSTEM_NAMES.get(sheet.system, sheet.system),
        water_area=Decimal(str(group)) if group else sheet.total_area,
        **shared)


# ── the reads ────────────────────────────────────────────────────────────────

def _json(value: Any) -> dict[str, Any]:
    out: dict[str, Any] = value if isinstance(value, dict) else json.loads(value)
    return out


def _check_renderer() -> None:
    if get_settings().pdf_renderer == "html":
        return
    if renderer_available():
        raise ServiceUnavailableError("PDFs cannot be made right now.", code="pdf_unavailable")
    if not slot_free():
        raise ServiceUnavailableError(BUSY, code="busy")


def _staff(caller: Caller) -> None:
    if caller.partner_id is not None:
        raise ForbiddenError("The office prints this sheet.")


def _printable(scheme: str) -> str:
    code = scheme.upper()
    if code not in SCHEMES:
        raise ValidationFailed("This state's printed sheets are not built yet.",
                               code="print_not_for_scheme", fields={"scheme": code})
    return code


async def _dealer(db: AsyncSession, r: Any, scheme: str) -> str:
    """UP's and RJ's sheets name the dealer. `people` answers when the reader's own partner scope
    does not reach the name; a dealer it cannot name leaves the box empty (GAP-700)."""
    if scheme == "GGRC" or r.partner_id is None:
        return ""
    names = await people.resolve(db, [r], partners=[("partner_id", "partner_name")])
    ref = names.partner(r.partner_id, r.partner_name, None)
    return _clean(ref.name) if ref else ""


async def _places(db: AsyncSession, territory_id: Any) -> dict[str, str]:
    """The place and those above it, by level: a district never prints as a taluka."""
    rows = (await db.execute(text(
        "SELECT t.level::text AS level, t.name FROM territory_closure tc "
        "JOIN territory t ON t.id = tc.ancestor_id WHERE tc.descendant_id = CAST(:t AS uuid)"),
        {"t": str(territory_id)})).all()
    return {r.level: r.name for r in rows}


async def _rates(db: AsyncSession, scheme: str, system: str, as_of: dt.date) -> Rates:
    """One read of the scheme's parameters. A missing one prints no percentage on GGRC's
    sheet; for another state it is the default its calculation used."""
    sid: Any = (await db.execute(text("SELECT id FROM subsidy_scheme WHERE code = :c"),
                            {"c": scheme})).scalar_one()
    held = await _parameters(db, str(sid), system, as_of)

    def p(key: str) -> Decimal | None:
        if key in held:
            return held[key][0]
        return None if scheme == "GGRC" else STATE_DEFAULTS.get(key, Decimal(0))
    return Rates(material_half=p("gst_material_half"), service_half=p("gst_service_half"),
                 insurance=p("insurance_rate"), inspection=p("inspection_rate"),
                 inspection_floor=p("inspection_floor"),
                 # the engine's own default, as `services/subsidy.py` has it
                 gst=held.get("gst_inclusive_rate", (Decimal("0.05"),))[0]
                 if scheme == "RJ" else None)


async def _render(html: str, name: str) -> Printed:
    if get_settings().pdf_renderer == "html":
        return Printed(html.encode("utf-8"), "text/html; charset=utf-8", f"{name}.html")
    body = await asyncio.to_thread(render_limited, html, logo_only_fetcher)
    return Printed(body, "application/pdf", f"{name}.pdf")


def _clean(value: Any) -> str:
    return clean_name(str(value or "")).strip()


async def for_application(db: AsyncSession, caller: Caller, app_id: str, part: Part) -> Printed:
    _staff(caller)
    _check_renderer()
    r = (await db.execute(text(
        "SELECT a.application_no, a.reg_no, a.farmer_name, a.village, a.survey_no, a.territory_id, "
        "a.status::text AS status, a.system_type::text AS system_type, "
        "a.category_code::text AS category_code, a.category_name, a.calculation_request, "
        "a.calculation, a.as_of, a.partner_id, cp.name AS partner_name, s.code::text AS scheme "
        "FROM subsidy_application a JOIN subsidy_scheme s ON s.id = a.scheme_id "
        "LEFT JOIN channel_partner cp ON cp.id = a.partner_id "
        "WHERE a.id = CAST(:a AS uuid)"), {"a": app_id})).one_or_none()
    if r is None:
        raise NotFoundError("No such application.")
    scheme = _printable(r.scheme)
    place = await _places(db, r.territory_id)
    html = page(
        request=_json(r.calculation_request), calculation=_json(r.calculation),
        category_code=r.category_code,
        header=Header(reg_no=_clean(r.reg_no), number=r.application_no, name=_clean(r.farmer_name),
                      village=_clean(r.village) or place.get("village", ""),
                      taluka=place.get("taluka", ""), district=place.get("district", ""),
                      survey_no=_clean(r.survey_no), category=r.category_name,
                      state=place.get("state", ""), dealer=await _dealer(db, r, scheme)),
        rates=await _rates(db, scheme, r.system_type, r.as_of), as_of=r.as_of, part=part,
        mark="CANCELLED" if r.status == "cancelled" else "", scheme=scheme)
    return await _render(html, filename(part, r.application_no, scheme=scheme))


async def for_quotation(db: AsyncSession, caller: Caller, quotation_id: str, part: Part) -> Printed:
    _staff(caller)
    _check_renderer()
    # a deleted quotation is still visible to whoever may delete one (E-18)
    r = (await db.execute(text(
        "SELECT q.quote_no::text AS quote_no, q.version, q.status::text AS status, q.party_name, "
        "q.lead_id, q.place_of_supply_territory_id AS place_id, q.price_effective_date, "
        "q.valid_until, q.superseded_by_id, sb.version AS replaced_by, b.scheme_code, "
        "b.system_type::text AS system_type, b.category_code::text AS category_code, "
        "b.category_name, b.calculation_request, b.calculation, b.as_of, b.subsidy, "
        "q.partner_id, cp.name AS partner_name "
        "FROM quotation q LEFT JOIN quotation sb ON sb.id = q.superseded_by_id "
        "LEFT JOIN channel_partner cp ON cp.id = q.partner_id "
        "LEFT JOIN quotation_subsidy b ON b.quotation_id = q.id "
        "WHERE q.id = CAST(:q AS uuid) AND q.deleted_at IS NULL"),
        {"q": quotation_id})).one_or_none()
    if r is None:
        raise NotFoundError("No such quotation.")
    if r.scheme_code is None:
        raise ValidationFailed("This quotation has no subsidy saved.", code="subsidy_missing",
                               fields={"subsidy": "required"})
    scheme = _printable(r.scheme_code)
    app = None
    if r.lead_id is not None:
        # under the caller's own access: without the subsidy module the boxes stay blank
        app = (await db.execute(text(
            "SELECT a.reg_no, a.village, a.survey_no, a.territory_id FROM subsidy_application a "
            "WHERE a.status <> 'cancelled' AND (a.lead_id = CAST(:l AS uuid) OR EXISTS (SELECT 1 "
            "FROM lead m WHERE m.id = a.lead_id AND m.merged_into_id = CAST(:l AS uuid))) "
            "ORDER BY a.created_at DESC, a.id DESC LIMIT 1"), {"l": str(r.lead_id)})).one_or_none()
    place = await _places(db, app.territory_id if app else r.place_id)
    notes = ["Subsidy calculation. The quotation's own item total can differ."]
    if r.price_effective_date is not None and r.price_effective_date != r.as_of:
        notes.append(f"The subsidy was calculated on {day(r.as_of)}. The quotation's prices are of "
                     f"{day(r.price_effective_date)}.")
    number = f"{r.quote_no} v{r.version}" if r.quote_no else "Draft"
    html = page(
        request=_json(r.calculation_request), calculation=_json(r.calculation),
        category_code=r.category_code,
        header=Header(reg_no=_clean(app.reg_no) if app else "", number=number,
                      name=_clean(r.party_name),
                      village=(_clean(app.village) if app else "") or place.get("village", ""),
                      taluka=place.get("taluka", ""), district=place.get("district", ""),
                      survey_no=_clean(app.survey_no) if app else "", category=r.category_name,
                      state=place.get("state", ""), dealer=await _dealer(db, r, scheme)),
        rates=await _rates(db, scheme, r.system_type, r.as_of), as_of=r.as_of, part=part,
        mark=quotation_mark(r.status, replaced=r.superseded_by_id is not None,
                            replaced_by=r.replaced_by, valid_until=r.valid_until,
                            today=today_ist()),
        notes=tuple(notes), scheme=scheme, held_subsidy=r.subsidy)
    return await _render(html, filename(part, r.quote_no, r.version, scheme))
