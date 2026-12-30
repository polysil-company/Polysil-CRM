"""A dealer's own stock and invoices (FS-092, BE-046). The partner's own users
record; its distributor and the staff who see it read."""

# ruff: noqa: E501  (route signatures and their descriptions)

from __future__ import annotations

import datetime as dt
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api.deps import CallerDep, Claims, DbSession, IdemKey, require
from api.idempotency import payload_digest, run_idempotent
from api.schemas import partner_stock as sch
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.leads import UUID_RE
from api.services import partner_stock as service

stock = APIRouter(prefix="/partner-stock", tags=["partner stock"])
invoices = APIRouter(prefix="/partner-invoices", tags=["partner stock"])

Id = Annotated[str, Path(pattern=UUID_RE)]
PartnerId = Annotated[str | None, Query(pattern=UUID_RE, description="Required for staff. A partner user may leave it out for its own.")]
_ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse, "description": "Not signed in."},
    403: {"model": ErrorResponse, "description": "Not in your permissions."},
    404: {"model": ErrorResponse, "description": "The partner or invoice is outside your reach."},
    422: {"model": ErrorResponse, "description": "See `code` and `fields`."},
}
_MUTATION_ERRORS: dict[int | str, dict[str, object]] = {
    **_ERRORS,
    400: {"model": ErrorResponse, "description": "Idempotency-Key missing."},
    403: {"model": ErrorResponse, "description": "Staff, a distributor writing for a dealer, or no permission: only the partner records its own books."},
    409: {"model": ErrorResponse, "description": "See `code`: negative_stock, product_inactive, invoice_no_taken, already_voided. A refusal is stored against its Idempotency-Key: retry with a new key."},
}


async def _idem(db: Any, claims: Any, idem: str, route: str, body: BaseModel,
                work: Callable[[], Awaitable[BaseModel]], status: int = 200) -> Response:
    async def run() -> tuple[int, dict[str, Any]]:
        out = await work()
        return status, {"data": out.model_dump(mode="json")}
    outcome = await run_idempotent(db, key=idem, user_id=claims.sub, route=route,
                                   payload_hash=payload_digest(body.model_dump(mode="json")), work=run)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


# ── stock ───────────────────────────────────────────────────────────────────

@stock.get("", response_model=sch.PartnerStockPage, responses=_ERRORS,
           dependencies=[Depends(require("partner_stock", "view"))])
async def partner_stock_list(db: DbSession, caller: CallerDep, partner_id: PartnerId = None,
                             product_id: Annotated[str | None, Query(pattern=UUID_RE)] = None,
                             limit: Annotated[int, Query(ge=1, le=200)] = 50,
                             cursor: Annotated[str | None, Query()] = None) -> sch.PartnerStockPage:
    """On hand per product, for one partner: every product it has ever held, by name."""
    return await service.stock_list(db, caller, partner_id=partner_id, product_id=product_id,
                                    limit=limit, cursor=cursor)


@stock.get("/movements", response_model=sch.PartnerStockMovementPage, responses=_ERRORS,
           dependencies=[Depends(require("partner_stock", "view"))])
async def partner_stock_movements(db: DbSession, caller: CallerDep, partner_id: PartnerId = None,
                                  product_id: Annotated[str | None, Query(pattern=UUID_RE)] = None,
                                  kind: Literal["receipt", "receipt_void", "sale", "adjustment"] | None = None,
                                  limit: Annotated[int, Query(ge=1, le=100)] = 50,
                                  cursor: Annotated[str | None, Query()] = None) -> sch.PartnerStockMovementPage:
    """One partner's stock ledger, newest first. Receipts carry the dispatch and order
    they came from."""
    return await service.movements(db, caller, partner_id=partner_id, product_id=product_id, kind=kind,
                                   limit=limit, cursor=cursor)


@stock.post("/movements", status_code=201, response_model=Envelope[sch.StockMovementsOut],
            responses=_MUTATION_ERRORS, dependencies=[Depends(require("partner_stock", "create"))])
async def record_partner_stock(body: sch.StockMovementIn, db: DbSession, caller: CallerDep, claims: Claims,
                               idem: IdemKey) -> Response:
    """The partner's own users record what went out (`sale`, sent positive) or a
    correction (`adjustment`, signed). An opening balance is an adjustment referenced
    "Opening". Stock may not go below zero: `409 negative_stock` on `lines.N.qty`.
    Stock cannot go in on a switched-off product: `409 product_inactive`. Too many
    decimals: `422 qty_precision`."""
    return await _idem(db, claims, idem, "POST /api/v1/partner-stock/movements", body,
                       lambda: service.record(db, caller, body), status=201)


# ── invoices ────────────────────────────────────────────────────────────────

@invoices.get("", response_model=sch.PartnerInvoicePage, responses=_ERRORS,
              dependencies=[Depends(require("partner_invoices", "view"))])
async def partner_invoice_list(db: DbSession, caller: CallerDep, partner_id: PartnerId = None,
                               q: Annotated[str | None, Query(max_length=100, description="The number, the buyer's name or the mobile.")] = None,
                               date_from: Annotated[dt.date | None, Query(alias="from")] = None,
                               date_to: Annotated[dt.date | None, Query(alias="to")] = None,
                               include_voided: bool = False,
                               limit: Annotated[int, Query(ge=1, le=100)] = 50,
                               cursor: Annotated[str | None, Query()] = None) -> sch.PartnerInvoicePage:
    """One partner's invoices, newest invoice date first. Voided ones only with
    `include_voided`."""
    return await service.invoices(db, caller, partner_id=partner_id, q=q, date_from=date_from, date_to=date_to,
                                  include_voided=include_voided, limit=limit, cursor=cursor)


@invoices.post("", status_code=201, response_model=Envelope[sch.PartnerInvoice], responses=_MUTATION_ERRORS,
               dependencies=[Depends(require("partner_invoices", "create"))])
async def add_partner_invoice(body: sch.InvoiceIn, db: DbSession, caller: CallerDep, claims: Claims,
                              idem: IdemKey) -> Response:
    """Record an invoice. Then upload its file through `POST /documents` with
    `record_type=partner_invoice` and `doc_type=invoice`. `409 invoice_no_taken`
    when the number is already active for this partner (ignoring case)."""
    return await _idem(db, claims, idem, "POST /api/v1/partner-invoices", body,
                       lambda: service.add_invoice(db, caller, body), status=201)


@invoices.post("/{invoice_id}/void", response_model=Envelope[sch.PartnerInvoice], responses=_MUTATION_ERRORS,
               dependencies=[Depends(require("partner_invoices", "create"))])
async def void_partner_invoice(invoice_id: Id, body: sch.InvoiceVoidIn, db: DbSession, caller: CallerDep,
                               claims: Claims, idem: IdemKey) -> Response:
    """Void an invoice with a reason. It stays on record; its files freeze.
    `409 already_voided` on a second void."""
    return await _idem(db, claims, idem, f"POST /api/v1/partner-invoices/{invoice_id}/void", body,
                       lambda: service.void_invoice(db, caller, invoice_id, body))
