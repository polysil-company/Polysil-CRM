"""Reports (FS-024) and the 360° lead view.

Live aggregates scoped as the lists are. A figure the caller has no right to is
null, never 0; a report whose base module the caller lacks is 403. `format=xlsx`,
`csv` or `pdf` returns the same rows as a file (GAP-220, FS-077)."""

# ruff: noqa: E501  (route signatures and their descriptions)

from __future__ import annotations

import asyncio
import datetime as dt
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import JSONResponse

from api.authz.predicate import Caller
from api.deps import CallerDep, DbSession, require
from api.routers.exporting import REPORT_EXPORT_RESPONSE, file_response
from api.schemas.auth import ErrorResponse
from api.schemas.leads import UUID_RE
from api.services import exports, report_exports, report_pdf, teams
from api.services import forecast as forecast_service
from api.services import reports as service

router = APIRouter(prefix="/reports", tags=["reports"], dependencies=[Depends(require("reports", "view"))])
leads = APIRouter(prefix="/leads", tags=["reports"])

_ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse, "description": "Not signed in."},
    403: {"model": ErrorResponse, "description": "No reports.view, or not the report's base module, or a dealer on a staff report."},
    422: {"model": ErrorResponse, "description": "A bad window or filter."},
    503: REPORT_EXPORT_RESPONSE[503],
    200: {"description": "The report as JSON; with `format=xlsx`, `csv` or `pdf`, the same rows as an "
                         "attachment.",
          "content": {"application/json": {}, **REPORT_EXPORT_RESPONSE[200]["content"]}},
}

From = Annotated[dt.date | None, Query(alias="from", description="IST date, inclusive. Default: 30 days before `to`.")]
To = Annotated[dt.date | None, Query(description="IST date, inclusive. Default: today.")]
Territory = Annotated[str | None, Query(description="Up to 20 territory ids, comma-separated; in or under any.")]
Owner = Annotated[str | None, Query(pattern=UUID_RE, description="One person.")]
TeamOf = Annotated[str | None, Query(pattern=UUID_RE, description="FS-082: this person and everyone below them on the org chart. You, someone below you, or anyone with users.view at global scope; `404 not_in_your_line` otherwise. Not with `owner_id`. Leads with no owner, or an owner who has left, are outside every team.")]
Roles = Annotated[str | None, Query(max_length=400, description="FS-082: up to 10 role codes, comma-separated (`field_officer,district_manager`). Only people holding one of these roles now. Staff only.")]
def _format(fmt: Annotated[Literal["json", "xlsx", "csv", "pdf"], Query(alias="format", description="`xlsx`, `csv` or `pdf`: the same rows as a file, with a Total line and a note when only the first 1,000 rows were kept. A figure you may not see is an empty cell. `pdf` answers `503 busy` while two PDFs are being made. Lower case.")] = "json") -> str:
    """A PDF that cannot be made is refused before the report's queries run
    (FS-077 EC-9, plan review S-2). Best effort: the render thread decides."""
    if fmt == "pdf":
        report_pdf.check_ready()
    return fmt


Format = Annotated[str, Depends(_format)]


async def _filters(db: DbSession, start: dt.date | None, end: dt.date | None, territory_id: str | None,
                   owner_id: str | None, caller: Caller | None = None, team_of: str | None = None,
                   roles: str | None = None) -> service.Filters:
    team, rows = (await teams.resolve(db, caller, team_of=team_of, roles=roles, owner_id=owner_id)
                  if caller is not None else (None, None))
    f = service.Filters(start=start, end=end, territory_id=territory_id, owner_id=owner_id, team=team)
    f.lines = rows
    return await f.load_sale_mode(db)


async def _answer(data: dict[str, Any], fmt: str, report: str, caller: Caller,
                  db: DbSession | None = None) -> Response:
    if fmt == "json":
        return JSONResponse({"data": data})
    stem = f"report-{report}"
    if fmt == "pdf":
        made_by = await report_pdf.caller_name(db) if db is not None else None
        page = report_pdf.html(report_pdf.report_page(report, data), made_by)
        body, media, ext = await report_pdf.render(page)
        # after the render: a busy refusal is not an export (code review F-7)
        exports.log_export(caller.user_id, stem, data.get("filters") or {},
                           len(data.get("rows") or []), fmt=fmt)
        return file_response(body, media, stem, ext)
    exports.log_export(caller.user_id, stem, data.get("filters") or {},
                       len(data.get("rows") or []), fmt=fmt)
    cols = report_exports.columns(report, data)
    rows = report_exports.rows(report, data)
    if fmt == "csv":
        return file_response(await asyncio.to_thread(exports.csv_bytes, cols, rows),
                             exports.CSV_TYPE, stem, "csv")
    body = await asyncio.to_thread(exports.workbook, report.replace("-", " ").capitalize(), cols, rows)
    return file_response(body, exports.XLSX_TYPE, stem, "xlsx")


@router.get("/lead-conversion", responses=_ERRORS)
async def lead_conversion(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                          territory_id: Territory = None, owner_id: Owner = None, team_of: TeamOf = None, roles: Roles = None, fmt: Format = "json",
                          group_by: Literal["source", "owner", "territory"] = "source") -> Response:
    """Leads created in the window, per source, owner or territory: how many reached
    each stage, won, lost and are open, and the conversion rate."""
    return await _answer(await service.lead_conversion(db, caller, await _filters(db, from_, to, territory_id, owner_id, caller, team_of, roles), group_by), fmt, "lead-conversion", caller, db)


@router.get("/salesperson-performance", responses=_ERRORS)
async def salesperson_performance(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                                  territory_id: Territory = None, owner_id: Owner = None, team_of: TeamOf = None, roles: Roles = None,
                                  fmt: Format = "json") -> Response:
    """Per person: leads created and won, quotations sent, orders, visits, tasks done
    and overdue. A figure you may not see is null. Staff only."""
    return await _answer(await service.salesperson_performance(db, caller, await _filters(db, from_, to, territory_id, owner_id, caller, team_of, roles)), fmt, "salesperson-performance", caller, db)


@router.get("/visits-km", responses=_ERRORS)
async def visits_km(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                    owner_id: Owner = None, team_of: TeamOf = None, roles: Roles = None,
                    fmt: Format = "json") -> Response:
    """Per field person: days on duty, duty hours, visits and km travelled, for a month
    (send its first and last day) or any range up to a year. Km is the phone's GPS track,
    the same figure as the day's route; today's is provisional. People you may track
    only; people who left or moved still show for the days they worked. `team_of` and
    `roles` cover current staff. Staff only, and needs tracking."""
    return await _answer(await service.visits_km(db, caller, await _filters(db, from_, to, None, owner_id, caller, team_of, roles)), fmt, "visits-km", caller, db)


@router.get("/lost-leads", responses=_ERRORS)
async def lost_leads(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                     territory_id: Territory = None, owner_id: Owner = None, team_of: TeamOf = None, roles: Roles = None, fmt: Format = "json",
                     group_by: Literal["reason", "owner"] = "reason") -> Response:
    """Leads lost in the window, per reason or owner, with the days to loss and the
    stage they dropped off at."""
    return await _answer(await service.lost_leads(db, caller, await _filters(db, from_, to, territory_id, owner_id, caller, team_of, roles), group_by), fmt, "lost-leads", caller, db)


@router.get("/follow-ups", responses=_ERRORS)
async def follow_ups(db: DbSession, caller: CallerDep, owner_id: Owner = None, team_of: TeamOf = None,
                     roles: Roles = None, fmt: Format = "json") -> Response:
    """Open tasks per person, as of now: due today and overdue by age. Staff only."""
    return await _answer(await service.follow_ups(db, caller, await _filters(db, None, None, None, owner_id, caller, team_of, roles)), fmt, "follow-ups", caller, db)


@router.get("/dealer-performance", responses=_ERRORS)
async def dealer_performance(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                             territory_id: Territory = None, fmt: Format = "json") -> Response:
    """Per dealer: orders and value in the window, value shipped, leads assigned, and
    the all-time received and balance."""
    return await _answer(await service.dealer_performance(db, caller, await _filters(db, from_, to, territory_id, None)), fmt, "dealer-performance", caller, db)


@router.get("/campaign-performance", responses=_ERRORS)
async def campaign_performance(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                               territory_id: Territory = None, owner_id: Owner = None, team_of: TeamOf = None, roles: Roles = None,
                               fmt: Format = "json") -> Response:
    """Per campaign: the leads you can see created in the window that name it, how far
    they got, their sales (whenever sold, under the company's sale setting), and cost
    per lead and per win. A campaign whose dates overlap the window shows with zeros
    (no end date is one day); with `owner_id`, only campaigns with leads show.
    Cost figures need campaigns.view; sales need sales_orders. Staff only."""
    return await _answer(await service.campaign_performance(db, caller, await _filters(db, from_, to, territory_id, owner_id, caller, team_of, roles)), fmt, "campaign-performance", caller, db)


@router.get("/sales-forecast", responses=_ERRORS)
async def sales_forecast(db: DbSession, caller: CallerDep, territory_id: Territory = None, owner_id: Owner = None,
                         team_of: TeamOf = None, roles: Roles = None,
                         group_by: Literal["owner", "territory", "source"] = "owner",
                         level: Annotated[Literal["district", "taluka"], Query(description="With `group_by=territory`: the level rows roll up to.")] = "district",
                         history_days: Annotated[int, Query(ge=90, le=365, description="How far back the win rates look: leads won or lost in these days.")] = 180,
                         fmt: Format = "json") -> Response:
    """What the open pipeline is likely to bring in, and roughly when (FS-079).

    Each open lead's value (its newest live quotation, GST included, else its
    estimated value) is weighted by the win rate of the stage it is at. Win rates
    come from leads won or lost in the last `history_days`, across your whole lead
    scope: the territory and owner filters choose the rows, not the rates
    (`filters.rates_from`). `rates` lists each stage's rate so the screen can explain
    the number; `low_confidence` marks a stage that borrowed an earlier stage's rate.
    With too little history, every weighted figure is null and `reason` is
    `not_enough_history`; never 0. `by_month` is this month, the next two, and
    `later`. Staff only."""
    team, _ = await teams.resolve(db, caller, team_of=team_of, roles=roles, owner_id=owner_id)
    return await _answer(await forecast_service.sales_forecast(
        db, caller, group_by=group_by, territory_id=territory_id, owner_id=owner_id,
        history_days=history_days, level=level, team=team), fmt, "sales-forecast", caller, db)


@router.get("/insights", responses=_ERRORS)
async def insights(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                   territory_id: Territory = None, owner_id: Owner = None, team_of: TeamOf = None, roles: Roles = None, fmt: Format = "json") -> Response:
    """Plain sentences about the period against the same number of days before it
    (FS-079): the lost reason that is growing, the stage most losses come from, the
    best and worst lead sources, how quotations are answered, how fast new leads are
    contacted. Rows come in a fixed order; a missing row means its data was too thin,
    not that something is wrong. `link` names the report behind a row. Staff only."""
    return await _answer(await forecast_service.insights(
        db, caller, await _filters(db, from_, to, territory_id, owner_id, caller, team_of, roles)), fmt, "insights", caller, db)


@router.get("/territory-performance", responses=_ERRORS)
async def territory_performance(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                                territory_id: Territory = None, fmt: Format = "json",
                                level: Literal["district", "taluka"] = "district",
                                team_of: TeamOf = None, roles: Roles = None) -> Response:
    """Per district or taluka: leads, won, conversion, orders and value. Staff only."""
    return await _answer(await service.territory_performance(db, caller, await _filters(db, from_, to, territory_id, None, caller, team_of, roles), level), fmt, "territory-performance", caller, db)


@router.get("/complaints", responses=_ERRORS)
async def complaints(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                     territory_id: Territory = None, owner_id: Owner = None, fmt: Format = "json",
                     group_by: Literal["type", "status", "severity"] = "type") -> Response:
    """Complaints first submitted in the window: resolved, within SLA, response
    breaches, and refunds paid."""
    return await _answer(await service.complaints(db, caller, await _filters(db, from_, to, territory_id, owner_id), group_by), fmt, "complaints", caller, db)


@router.get("/dispatches", responses=_ERRORS)
async def dispatches(db: DbSession, caller: CallerDep, from_: From = None, to: To = None,
                     territory_id: Territory = None, fmt: Format = "json",
                     group_by: Annotated[Literal["product", "category", "dealer", "district", "office", "state", "month", "order_type"] | None, Query(description="Absent: one row per dispatch line, the first 1,000. Grouped rows carry `qty_by_uom` (a dealer row can hold Nos and Mtr); `qty` and `uom` only when grouped by product with one unit. A null key is its own bucket: No dealer, No district.")] = None,
                     product_id: Annotated[str | None, Query(pattern=UUID_RE)] = None,
                     category_id: Annotated[str | None, Query(pattern=UUID_RE)] = None,
                     partner_id: Annotated[str | None, Query(pattern=UUID_RE, description="The order's dealer or distributor.")] = None,
                     org_unit_id: Annotated[str | None, Query(pattern=UUID_RE, description="The order's office.")] = None,
                     order_type: Annotated[str | None, Query(max_length=200, description="Comma-separated order types; replacement and sample orders count unless left out.")] = None) -> Response:
    """FS-110 (60.21, 60.22): what left the warehouses, for material planning. Live
    dispatches by dispatch date in IST, in your order scope; voided ones are left out.
    Value is the line's taxable amount (after discounts, before GST) for the share
    dispatched; order charges are left out. Staff only; needs `dispatch.view` and
    `sales_orders.view`."""
    return await _answer(await service.dispatches(
        db, caller, await _filters(db, from_, to, territory_id, None), group_by, product_id=product_id,
        category_id=category_id, partner_id=partner_id, org_unit_id=org_unit_id, order_type=order_type),
        fmt, "dispatches", caller, db)


@leads.get("/{lead_id}/360", responses=_ERRORS,
           dependencies=[Depends(require("leads", "view")), Depends(require("reports", "view"))])
async def lead_360(lead_id: Annotated[str, Path(pattern=UUID_RE)], db: DbSession, caller: CallerDep) -> Response:
    """The lead with summary tiles and other leads on the same mobile. The timeline is
    `GET /leads/{id}/timeline`. Needs `leads.view` and `reports.view`. A tile you
    may not see is null."""
    return JSONResponse({"data": await service.lead_360(db, caller, lead_id)})
