"""/subsidy/boq-templates: BOQ templates for the subsidy calculator (FS-108).

Its own router, outside `/subsidy`'s router-level `subsidy.view` gate, so head
office with `masters.edit` alone can edit (rule 1)."""

# ruff: noqa: E501  (field descriptions)

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import JSONResponse

from api.deps import CallerDep, Claims, DbSession, IdemKey, require, require_any
from api.idempotency import payload_digest, run_idempotent
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.boq_templates import (
    FillOut,
    FillRequest,
    TemplateIn,
    TemplateOut,
    TemplatePut,
    TemplateSummary,
    TemplateSystem,
)
from api.schemas.leads import UUID_RE
from api.services import boq_templates as service

router = APIRouter(prefix="/subsidy/boq-templates", tags=["boq-templates"])

TemplateId = Annotated[str, Path(pattern=UUID_RE)]

_READ = Depends(require_any(("subsidy", "view"), ("masters", "edit")))
_EDIT = Depends(require("masters", "edit"))

_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse,
          "description": "`idempotency_key_required`: a write sent without an Idempotency-Key."},
    401: {"model": ErrorResponse, "description": "Not signed in."},
    403: {"model": ErrorResponse,
          "description": "Not staff, or without the permission: reading needs `subsidy.view` or "
                         "`masters.edit`; writing and `include_retired` need `masters.edit`."},
    404: {"model": ErrorResponse,
          "description": "`not_found`: no such template, or a retired one and you cannot edit templates."},
    422: {"model": ErrorResponse,
          "description": "`validation_error` with `fields`: `name`, `version`, `system_type`, "
                         "`state_territory_id`, `rows`, `rows[i].product_id`, `rows[i].block`, "
                         "`rows[i].qty`."},
}
_CONFLICTS: dict[int | str, dict[str, Any]] = {409: {"model": ErrorResponse,
                    "description": "`stale_version`: someone changed it since you read it. "
                                   "`name_taken`: another template (maybe retired) has the name. "
                                   "`template_retired`: restore it before editing."}}


async def _write(db: DbSession, claims: Claims, idem: IdemKey, route: str, body: Any, status: int,
                 work: Any) -> Response:
    async def run() -> tuple[int, dict[str, Any]]:
        result = await work()
        return status, {"data": result.model_dump(mode="json")}
    outcome = await run_idempotent(
        db, key=idem, user_id=claims.sub, route=route,
        payload_hash=payload_digest(body.model_dump(mode="json") if body is not None else {}),
        work=run)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@router.get("", response_model=Envelope[list[TemplateSummary]], responses=_ERRORS, dependencies=[_READ])
async def list_templates(db: DbSession, caller: CallerDep,
                         system_type: Annotated[TemplateSystem | None, Query()] = None,
                         state_territory_id: Annotated[str | None, Query(pattern=UUID_RE,
                                                                         description="A state or any territory under one: that state's templates and the all-states ones.")] = None,
                         include_retired: Annotated[bool, Query(description="Head office only.")] = False,
                         ) -> Envelope[list[TemplateSummary]]:
    """The templates a co-ordinator can start from, for a system and the lead's
    state, or head office's whole list. Rows are counted, not listed."""
    return Envelope(data=await service.list_templates(db, caller, system_type=system_type,
                                                      state_territory_id=state_territory_id,
                                                      include_retired=include_retired))


@router.get("/{template_id}", response_model=Envelope[TemplateOut], responses=_ERRORS, dependencies=[_READ])
async def get_template(template_id: TemplateId, db: DbSession, caller: CallerDep) -> Envelope[TemplateOut]:
    """One template with its rows in order. Each row's `problem` says why fill
    would leave it out. The editor sends `version` back on save."""
    return Envelope(data=await service.get_template(db, caller, template_id))


@router.post("", status_code=201, response_model=Envelope[TemplateOut],
             responses={**_ERRORS, **_CONFLICTS}, dependencies=[_EDIT])
async def create_template(body: TemplateIn, db: DbSession, caller: CallerDep, claims: Claims,
                          idem: IdemKey) -> Response:
    """Head office makes a template: a name, a system, a state or all, and its rows."""
    return await _write(db, claims, idem, "POST /api/v1/subsidy/boq-templates", body, 201,
                        lambda: service.create(db, caller, body))


@router.put("/{template_id}", response_model=Envelope[TemplateOut],
            responses={**_ERRORS, **_CONFLICTS}, dependencies=[_EDIT])
async def replace_template(template_id: TemplateId, body: TemplatePut, db: DbSession, caller: CallerDep,
                           claims: Claims, idem: IdemKey) -> Response:
    """Replace a template whole, rows included. Send the `version` you read. The
    system cannot change. Past calculations keep their own lines."""
    return await _write(db, claims, idem, f"PUT /api/v1/subsidy/boq-templates/{template_id}", body, 200,
                        lambda: service.replace(db, caller, template_id, body))


@router.post("/{template_id}/retire", response_model=Envelope[TemplateOut],
             responses=_ERRORS, dependencies=[_EDIT])
async def retire_template(template_id: TemplateId, db: DbSession, caller: CallerDep, claims: Claims,
                          idem: IdemKey) -> Response:
    """Hide a template from co-ordinators. Retiring a retired one changes nothing."""
    return await _write(db, claims, idem, f"POST /api/v1/subsidy/boq-templates/{template_id}/retire",
                        None, 200, lambda: service.set_active(db, caller, template_id, False))


@router.post("/{template_id}/restore", response_model=Envelope[TemplateOut],
             responses=_ERRORS, dependencies=[_EDIT])
async def restore_template(template_id: TemplateId, db: DbSession, caller: CallerDep, claims: Claims,
                           idem: IdemKey) -> Response:
    """Bring a retired template back. Its rows are not re-checked: fill leaves out
    any that can no longer be used, and the detail shows why."""
    return await _write(db, claims, idem, f"POST /api/v1/subsidy/boq-templates/{template_id}/restore",
                        None, 200, lambda: service.set_active(db, caller, template_id, True))


@router.post("/{template_id}/fill", response_model=Envelope[FillOut],
             responses={**_ERRORS,
                        409: {"model": ErrorResponse, "description": "`template_retired`: pick another template."},
                        422: {"model": ErrorResponse,
                              "description": "`validation_error` with `fields`: `crops` (count, or more lines than "
                                             "the calculator takes), `crops[i].area`, `group_total_area`, `as_of`, "
                                             "`place_of_supply_territory_id`, `quotation_id`, `system_type`, "
                                             "`chosen_price_list_id` (`price_list_not_applicable`), or a field sent "
                                             "with `quotation_id`."}},
             dependencies=[Depends(require("subsidy", "view"))])
async def fill_template(template_id: TemplateId, body: FillRequest, db: DbSession,
                        caller: CallerDep) -> Envelope[FillOut]:
    """Turn a template into calculator lines for this farmer: head lines once,
    field lines in every crop block, rates from the price list in force. Stores
    nothing. A null rate or quantity must be typed before calculating; never send
    it as 0. Send only `description`, `uom`, `rate`, `qty` and `product_id` on to
    the calculator."""
    return Envelope(data=await service.fill(db, caller, template_id, body))
