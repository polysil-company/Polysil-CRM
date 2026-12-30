"""Price lists, and the pricing preview (FS-010 section 4).

Thin: parse, gate, delegate, shape.

Two gates matter here and are worth stating in one place:

* **Reading a price list needs `pricing.view`; writing one needs `pricing.edit`.**
  A partner who can read is still narrowed to their own tier by a restrictive
  policy in the database, not by anything in this file.
* **`POST /pricing/quote-lines` takes no idempotency key.** It stores nothing, for
  the same reason `POST /subsidy/calculate` takes none.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi.responses import JSONResponse

from api.deps import CallerDep, Claims, DbSession, IdemKey, require
from api.idempotency import payload_digest, run_idempotent
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.leads import UUID_RE
from api.schemas.products import (
    DocumentSalesType,
    GstSlabChoices,
    PriceList,
    PriceListChoice,
    PriceListCreate,
    PriceListItemsPage,
    PriceListItemsPut,
    PriceListPage,
    PriceListPatch,
    PublishRequest,
    PublishResult,
    QuoteLinesRequest,
    QuoteLinesResponse,
)
from api.services import pricing as service

price_lists = APIRouter(prefix="/price-lists", tags=["pricing"],
                        dependencies=[Depends(require("pricing", "view"))],
                        responses={403: {"model": ErrorResponse,
                                         "description": "No pricing.view."}})
router = APIRouter(prefix="/pricing", tags=["pricing"],
                   dependencies=[Depends(require("pricing", "view"))],
                   responses={403: {"model": ErrorResponse, "description": "No pricing.view."}})

_EDIT = Depends(require("pricing", "edit"))
_WRITE_ERRORS = {
    400: {"model": ErrorResponse, "description": "Idempotency-Key missing."},
    403: {"model": ErrorResponse, "description": "No pricing.edit."},
    404: {"model": ErrorResponse, "description": "No such price list."},
    409: {"model": ErrorResponse,
          "description": "Published, unpriced, or overlapping another list."},
    422: {"model": ErrorResponse, "description": "A field failed a rule; `fields` names it."},
}

ListId = Annotated[str, Path(pattern=UUID_RE)]


@price_lists.get("", response_model=PriceListPage)
async def list_price_lists(
    db: DbSession,
    status_: Annotated[Literal["draft", "published"] | None,
                       Query(alias="status", description="draft or published.")] = None,
    state_territory_id: Annotated[str | None, Query(pattern=UUID_RE)] = None,
    channel_tier: Annotated[Literal["distributor", "dealer", "sub_dealer", "farmer"] | None,
                            Query(description="distributor, dealer, sub_dealer or farmer.")] = None,
    sales_type: Annotated[Literal["commercial", "industrial", "subsidised", "general"] | None,
                          Query(description="commercial, industrial or subsidised; general for "
                                            "the lists with no sale type.")] = None,
    # a page past this is past any catalogue; a larger offset overflows bigint (a 500)
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> PriceListPage:
    """Every price list you may see, newest first.

    A list is scoped by state, by tier, by both, or by neither, and the most
    specific published list in force wins **per product**. So a state list holding
    three corrections sits over a complete base list and overrides only those
    three.

    A list may also be scoped to a sale type: commercial, industrial or
    subsidised. A quotation or order of that type prices from it before any
    general list; other sale types never use it (FS-061).

    `unpriced_count` is how many active products the list holds no rate for. It is
    the number the publish step refuses on, so show it on the editing screen
    rather than at publish time.

    A partner sees only their own tier's lists and the untiered ones. That is
    enforced in the database, so an empty page is an answer, not a failure.
    """
    return await service.list_price_lists(db, status=status_,
                                          state_territory_id=state_territory_id,
                                          channel_tier=channel_tier, page=page, limit=limit,
                                          sales_type=sales_type)


@price_lists.get("/{list_id}", response_model=Envelope[PriceList],
                 responses={404: {"model": ErrorResponse, "description": "No such price list."}})
async def get_price_list(list_id: ListId, db: DbSession) -> Envelope[PriceList]:
    """One price list, in the same shape the list returns."""
    return Envelope(data=await service.get_price_list(db, list_id))


@price_lists.post("", response_model=Envelope[PriceList], status_code=status.HTTP_201_CREATED,
                  responses=_WRITE_ERRORS, dependencies=[_EDIT])
async def create_price_list(body: PriceListCreate, db: DbSession, claims: Claims,
                            idem: IdemKey) -> JSONResponse:
    """Start a new price list. It is always a draft.

    Fill it with `PUT /price-lists/{id}/items`, then publish it. Nothing it holds
    affects a quotation until it is published, so a list can be built over weeks.

    `state_territory_id` must be a state; a district or taluka is a 422. Leave it
    and `channel_tier` null for the base list that applies everywhere.
    """
    payload_hash = payload_digest(body.model_dump(mode="json", exclude_unset=True))

    async def work() -> tuple[int, dict]:
        created = await service.create_price_list(db, body)
        return status.HTTP_201_CREATED, {"data": created.model_dump(mode="json")}

    outcome = await run_idempotent(db, key=idem, user_id=claims.sub,
                                   route="POST /api/v1/price-lists", payload_hash=payload_hash,
                                   work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@price_lists.patch("/{list_id}", response_model=Envelope[PriceList], responses=_WRITE_ERRORS,
                   dependencies=[_EDIT])
async def patch_price_list(list_id: ListId, body: PriceListPatch, db: DbSession, claims: Claims,
                           idem: IdemKey) -> JSONResponse:
    """Close a price list at a date. `effective_to` is the only editable field.

    A published list's rates and scope never change. A correction is a new list
    effective from the day the new rates start, because editing one in place would
    restate every order already priced from it.

    The date is exclusive and must be forward: later than the list's own start,
    and not in the past.
    """
    payload_hash = payload_digest(body.model_dump(mode="json"))

    async def work() -> tuple[int, dict]:
        updated = await service.patch_price_list(db, list_id, body)
        return status.HTTP_200_OK, {"data": updated.model_dump(mode="json")}

    outcome = await run_idempotent(db, key=idem, user_id=claims.sub,
                                   route="PATCH /api/v1/price-lists/{id}",
                                   payload_hash=payload_hash, work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@price_lists.get("/{list_id}/items", response_model=PriceListItemsPage,
                 responses={404: {"model": ErrorResponse, "description": "No such price list."}})
async def list_items(
    list_id: ListId, db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    unpriced: Annotated[bool, Query(
        description="Only the active products this list has no rate for.")] = False,
    # a page past this is past any catalogue; a larger offset overflows bigint (a 500)
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> PriceListItemsPage:
    """The rate sheet: every product beside this list's rate for it.

    Products with no rate in this list come back with `rate: null` rather than
    being left out, because the screen's job is filling the gaps. `?unpriced=true`
    narrows it to exactly those.
    """
    return await service.list_items(db, list_id, q=q, unpriced=unpriced, page=page, limit=limit)


@price_lists.put("/{list_id}/items", response_model=PriceListItemsPage, responses=_WRITE_ERRORS,
                 dependencies=[_EDIT])
async def replace_items(list_id: ListId, body: PriceListItemsPut, db: DbSession, claims: Claims,
                        idem: IdemKey) -> JSONResponse:
    """Set a draft's rates. This replaces them all: a product left out has no rate.

    Draft only. A published list is a `409 price_list_published`.

    A rate with more than two decimals is **refused, not rounded**. It is the
    client's number and we may not quietly change it. A rate of zero or below is
    refused too: a blank cell means no row, never a zero row.

    At most 2,000 items in one call.
    """
    payload_hash = payload_digest(body.model_dump(mode="json"))

    async def work() -> tuple[int, dict]:
        page = await service.replace_items(db, list_id, body)
        return status.HTTP_200_OK, page.model_dump(mode="json")

    outcome = await run_idempotent(db, key=idem, user_id=claims.sub,
                                   route="PUT /api/v1/price-lists/{id}/items",
                                   payload_hash=payload_hash, work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@price_lists.post("/{list_id}/publish", response_model=Envelope[PublishResult],
                  responses=_WRITE_ERRORS, dependencies=[_EDIT])
async def publish(list_id: ListId, body: PublishRequest, db: DbSession, claims: Claims,
                  idem: IdemKey) -> JSONResponse:
    """Put a draft into force, closing the list it supersedes.

    Both happen in one transaction, closing first, so there is no instant where
    two lists cover the same scope and the same day, and none where neither does.
    `closed_predecessor_id` names what was closed.

    **Publishing refuses a list that does not price every active product**, with
    `409 price_list_unpriced` and the count. That is the case worth understanding:
    a successor built over March and only half filled would, on the day it starts,
    leave every other product falling through to a less specific list or refusing
    to price at all. Send `allow_unpriced: true` when a partial list is what you
    mean, which is the normal case for a state list that corrects a few rates.
    """
    payload_hash = payload_digest(body.model_dump(mode="json"))

    async def work() -> tuple[int, dict]:
        result = await service.publish(db, list_id, body)
        return status.HTTP_200_OK, {"data": result.model_dump(mode="json")}

    outcome = await run_idempotent(db, key=idem, user_id=claims.sub,
                                   route="POST /api/v1/price-lists/{id}/publish",
                                   payload_hash=payload_hash, work=work)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


# ── the preview ──────────────────────────────────────────────────────────────

@router.post("/quote-lines", response_model=Envelope[QuoteLinesResponse],
             responses={404: {"model": ErrorResponse,
                              "description": "No seller registration is in force."},
                        422: {"model": ErrorResponse,
                              "description": "A field failed a rule; `fields` names it."}})
async def quote_lines(body: QuoteLinesRequest, db: DbSession) -> Envelope[QuoteLinesResponse]:
    """Price and tax a set of lines without creating anything.

    A quotation screen needs live totals while the user types, so this is a
    preview: safe to call on every change, debounce it on the client. **Nothing is
    stored and nothing is locked**, and it takes no idempotency key.

    Send the products, the quantities and any per-line discount, plus where the
    goods are delivered. The rate comes from the most specific published list in
    force for that state and tier, per product. A partner's tier comes from their
    own account; `partner_id` is for a staff user pricing on a partner's behalf.

    **Every printed figure comes back, in print order**, including `gross`,
    `cgst_rate` and `sgst_rate`, so nothing on the screen re-derives them and
    lands on a different paisa. `intra_state` says which tax applies. Intra-state
    supply splits into CGST and SGST, each computed at half the slab and rounded
    on its own, so the two are always equal and a small line carries a paisa more
    than the same value would inter-state. Both are correct.

    Keep `price_list_item_id` and `gst_rate_id` on each line. Saving a quotation
    re-resolves and compares them, which is how a rate that changed between the
    preview and the save is caught without locking anything.

    Read `warnings`. Each is `code: sentence`. `provisional_pricing` means some
    figures are still our stand-ins and the quotation must not go to a farmer;
    `future_price_date` means you asked for a date ahead of today;
    `mixed_price_lists` means the lines drew from more than one list, which is
    right if a state list is a discount layer and a mispricing if it replaces the
    base, and nobody has told us which.

    **GST choice and freight (FS-069), commercial and industrial only.** A line may
    carry `gst_slab`, picked from `GET /pricing/gst-slabs`; send it only for a slab
    the user picked. Each line returns `gst_slab` (the slab used), `hsn_slab` and
    `gst_slab_chosen`, so the screen can mark a changed rate. `freight` adds one
    charge before tax; with no `gst_slab` it takes the highest slab among the lines.
    It returns priced under `freight`, and `totals.taxable`, the taxes and
    `totals.total` include it, while `totals.gross` and `totals.discount` are the
    goods only. Errors: 422 `gst_choice_not_allowed`, `gst_slab_not_offered`,
    `freight_not_allowed`, `freight_without_lines`, `freight_amount_invalid`.

    **Installation and fittings (FS-088)** work as `freight` does, each optional.
    Installation's default slab is 18 %; fittings take the highest goods slab. Errors
    name the charge's field: `charge_not_allowed`, `charge_without_lines`,
    `charge_amount_invalid`. A subsidised document's installation comes from its
    subsidy calculation when it is saved, so this preview never has it (FS-118).

    **Reading a rate, not previewing a line:** send `rates_only: true` with a quantity
    of 1. Some products are sold only in multiples (a pipe by six metres), and without
    it a quantity of 1 is a 422 on `lines[i].qty`. The figures come back for the
    quantity sent; take the rate, the unit and the list from them.
    """
    return Envelope(data=await service.quote_lines(db, body))


@router.get("/price-list-choices", response_model=Envelope[list[PriceListChoice]],
            responses={404: {"model": ErrorResponse,
                             "description": "An export: no seller registration in force."},
                        422: {"model": ErrorResponse,
                              "description": "A field failed a rule; `fields` names it."}})
async def price_list_choices(
        db: DbSession, caller: CallerDep,
        place_of_supply_territory_id: Annotated[str, Query(
            pattern=UUID_RE, description="Where the goods go; resolved up to its state.")],
        partner_id: Annotated[str | None, Query(
            pattern=UUID_RE, description="The document's partner, which decides the tier. "
                                         "Omit for a direct sale.")] = None,
        as_of: Annotated[dt.date | None, Query(
            description="The document's price date. Today in India by default.")] = None,
        sales_type: Annotated[DocumentSalesType | None, Query(
            description="The quotation's sale type or the order's type.")] = None,
        seller_gstin_id: Annotated[str | None, Query(
            pattern=UUID_RE, description="An export only: its registration, whose state "
                                         "prices it. Omit for the default.")] = None,
) -> Envelope[list[PriceListChoice]]:
    """The lists a quotation or order may be priced from (FS-098). Fill the "Price
    list" select with "Automatic" first, then these.

    Published, switched-on lists in force on `as_of`, for the delivery state or every
    state, and the document's tier or every tier. The document's own sale type comes
    first (`matches_sale_type`), then general lists, then lists of another type,
    which price the document with the warning `price_list_other_sale_type`. A
    subsidised document is offered subsidy and general lists only. An export is
    priced from the seller's state, so pass its `seller_gstin_id`.

    **Only staff choose.** A dealer, distributor or farmer gets an empty list: hide
    the select. Reload it when the place of supply, the partner, the date or the type
    changes.
    """
    return Envelope(data=await service.price_list_choices(
        db, staff=caller.user_type == "staff",
        place_of_supply_territory_id=place_of_supply_territory_id, partner_id=partner_id,
        as_of=as_of, sales_type=sales_type, seller_gstin_id=seller_gstin_id))


@router.get("/gst-slabs", response_model=Envelope[GstSlabChoices])
async def gst_slabs(db: DbSession) -> Envelope[GstSlabChoices]:
    """The GST slabs a line's dropdown and the freight dropdown offer (FS-069).

    The admin keeps the list in the setting `gst_slab_choices`. Read it once per
    screen. Preset each line to its `hsn_slab`, even when that slab is not in the
    list: a product taxed at 12 % shows 12 %, and leaving it there is not a choice.
    """
    return Envelope(data=await service.gst_slabs(db))
