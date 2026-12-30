"""/website: the admin's Website tab (FS-097, BE-049). Staff with the module
`website`; the public front page, the signed-in read and the media addresses are
in /public and /portal."""

# ruff: noqa: E501  (SQL and field descriptions)

from __future__ import annotations

import hashlib
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Path, Response, UploadFile
from fastapi.responses import JSONResponse

from api.config import get_settings
from api.deps import CallerDep, Claims, DbSession, IdemKey, require, require_any
from api.domain import website as domain
from api.idempotency import payload_digest, run_idempotent
from api.schemas.auth import Envelope, ErrorResponse
from api.schemas.leads import UUID_RE
from api.schemas.website import (
    WebsiteContent,
    WebsiteItem,
    WebsiteItemCreate,
    WebsiteItemOrder,
    WebsiteItemPatch,
    WebsiteMedia,
    WebsiteSettings,
    WebsiteSettingsPatch,
)
from api.services import website as service
from api.storage import get_storage
from api.upload_limit import BodyTooLarge

router = APIRouter(prefix="/website", tags=["website"])

ItemId = Annotated[str, Path(pattern=UUID_RE)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse,
          "description": "`idempotency_key_required`: a write sent without an Idempotency-Key."},
    401: {"model": ErrorResponse, "description": "Not signed in."},
    403: {"model": ErrorResponse, "description": "Not staff, or without the `website` permission it needs."},
    404: {"model": ErrorResponse, "description": "`not_found`: the item was deleted. Reload the list."},
    422: {"model": ErrorResponse,
          "description": "`validation_error` with `fields`: `title`, `subtitle`, `body`, `url`, "
                         "`group_id`, `media_ids`, `lists`, or a settings field."},
}


async def _write(db: DbSession, claims: Claims, idem: IdemKey, route: str, body: Any, status: int,
                 work: Any) -> Response:
    async def run() -> tuple[int, dict[str, Any]]:
        result = await work()
        if result is None:
            return status, {}
        data = result.model_dump(mode="json") if hasattr(result, "model_dump") else [
            r.model_dump(mode="json") for r in result]
        return status, {"data": data}
    outcome = await run_idempotent(
        db, key=idem, user_id=claims.sub, route=route,
        # absent and null differ in a PATCH (code review F-8)
        payload_hash=payload_digest(body.model_dump(mode="json", exclude_unset=True) if body is not None else {}),
        work=run)
    if outcome.status_code == 204:
        return Response(status_code=204)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@router.get("/content", response_model=Envelope[WebsiteContent], responses=_ERRORS,
            dependencies=[Depends(require("website", "view"))])
async def content(db: DbSession, caller: CallerDep) -> Envelope[WebsiteContent]:
    """Everything the Website tab edits: the settings, and every item, hidden ones
    included, by kind then position."""
    return Envelope(data=await service.content(db, caller))


@router.post("/media", status_code=201, response_model=Envelope[WebsiteMedia],
             responses={**_ERRORS,
                        413: {"model": ErrorResponse,
                              "description": "`file_too_large`: a picture over 8 MB, a file over 20 MB."},
                        415: {"model": ErrorResponse,
                              "description": "`unsupported_type`: not JPEG, PNG or WebP (or PDF for a "
                                             "file), a picture we cannot read, or over 40 megapixels."},
                        503: {"model": ErrorResponse, "description": "`storage_unavailable`: retry later."}},
             dependencies=[Depends(require_any(("website", "create"), ("website", "edit")))])
async def upload_media(db: DbSession, caller: CallerDep, claims: Claims, idem: IdemKey,
                       file: Annotated[UploadFile, File()],
                       purpose: Annotated[Literal["image", "file"], Form()] = "image") -> Response:
    """Upload one picture (`purpose=image`: JPEG, PNG or WebP, up to 8 MB) or one
    file to download (`purpose=file`: a PDF or a picture, up to 20 MB), judged by
    its content. Then name it by id in an item's `media_ids` or the settings. Its
    `url` is fixed and works without sign-in; `width` and `height` let the page
    reserve the space. The same file again answers `200` with the earlier one."""
    data = await file.read(domain.FILE_MAX_BYTES + 1)
    if len(data) > domain.FILE_MAX_BYTES:
        raise BodyTooLarge("Up to 20 MB.")
    digest = {"sha256": hashlib.sha256(data).hexdigest(), "purpose": purpose,
              "filename": file.filename or ""}
    storage = get_storage(get_settings(), bounded=True)

    async def run() -> tuple[int, dict[str, Any]]:
        media, new = await service.upload(db, caller, purpose=purpose, filename=file.filename,
                                          data=data, storage=storage)
        return (201 if new else 200), {"data": media.model_dump(mode="json")}
    outcome = await run_idempotent(db, key=idem, user_id=claims.sub, route="POST /api/v1/website/media",
                                   payload_hash=payload_digest(digest), work=run)
    return JSONResponse(outcome.body, status_code=outcome.status_code)


@router.post("/items", status_code=201, response_model=Envelope[WebsiteItem], responses=_ERRORS,
             dependencies=[Depends(require("website", "create"))])
async def create_item(body: WebsiteItemCreate, db: DbSession, caller: CallerDep, claims: Claims,
                      idem: IdemKey) -> Response:
    """Add an item to a section. It goes last in its kind. Fields the kind does not
    use are cleared."""
    return await _write(db, claims, idem, "POST /api/v1/website/items", body, 201,
                        lambda: service.create_item(db, caller, body))


@router.put("/items/order", response_model=Envelope[list[WebsiteItem]],
            responses={**_ERRORS, 409: {"model": ErrorResponse,
                                        "description": "`order_out_of_date`: the ids are not exactly the "
                                                       "kind's live items. Reload and try again."}},
            dependencies=[Depends(require("website", "edit"))])
async def reorder(body: WebsiteItemOrder, db: DbSession, caller: CallerDep, claims: Claims,
                  idem: IdemKey) -> Response:
    """Put a section's items in a new order: send every live item of the kind,
    hidden ones included, each once. Answers the kind's items in their new order."""
    return await _write(db, claims, idem, "PUT /api/v1/website/items/order", body, 200,
                        lambda: service.reorder(db, caller, body))


@router.patch("/items/{item_id}", response_model=Envelope[WebsiteItem], responses=_ERRORS,
              dependencies=[Depends(require("website", "edit"))])
async def patch_item(item_id: ItemId, body: WebsiteItemPatch, db: DbSession, caller: CallerDep,
                     claims: Claims, idem: IdemKey) -> Response:
    """Change any of an item's fields but its kind; `visible: false` hides it.
    The item is checked as it stands after the change."""
    return await _write(db, claims, idem, f"PATCH /api/v1/website/items/{item_id}", body, 200,
                        lambda: service.patch_item(db, caller, item_id, body))


@router.delete("/items/{item_id}", status_code=204,
               responses={**_ERRORS, 409: {"model": ErrorResponse,
                                           "description": "`group_has_members`: a team group still has "
                                                          "people in it, hidden ones included."}},
               dependencies=[Depends(require("website", "delete"))])
async def delete_item(item_id: ItemId, db: DbSession, caller: CallerDep, claims: Claims,
                      idem: IdemKey) -> Response:
    """Delete an item. The rest of its section close up. Its pictures stay at their
    addresses."""
    async def work() -> None:
        await service.delete_item(db, caller, item_id)
    return await _write(db, claims, idem, f"DELETE /api/v1/website/items/{item_id}", None, 204, work)


@router.patch("/settings", response_model=Envelope[WebsiteSettings], responses=_ERRORS,
              dependencies=[Depends(require("website", "edit"))])
async def patch_settings(body: WebsiteSettingsPatch, db: DbSession, caller: CallerDep, claims: Claims,
                         idem: IdemKey) -> Response:
    """Change the front page, the contact details or the SEO. Send `contact` and
    `seo` whole. An image id must be a picture; null removes it."""
    return await _write(db, claims, idem, "PATCH /api/v1/website/settings", body, 200,
                        lambda: service.patch_settings(db, caller, body))
