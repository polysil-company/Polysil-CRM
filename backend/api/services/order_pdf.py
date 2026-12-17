"""A draft or pending order's PDF, made when asked for (FS-095).

The approved copy is rendered once by the worker and stored (FS-012); this is
everything before it. The complaint PDF's shape (FS-074):

- the renderer and a free slot are checked before the read they would waste;
- one read, `order_document()`: the worker's own builder, gated on the caller's
  scope, no `internal` key for a dealer. The stage mark comes from that same
  document, so an order approved between the reads is never marked pending (R-3);
- the render runs in a worker thread with the logo-only fetcher: the party name,
  addresses and descriptions are user input (R-6);
- stored under `order-preview/`, apart from the approved copies, keyed by the
  HTML's sha256. Nothing is written to the database.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import get_settings
from api.doc_templates import Stage, decode_claim, render_order_html
from api.domain import orders as domain
from api.errors import ConflictError, ServiceUnavailableError
from api.pdf import BUSY, logo_only_fetcher, render_limited, renderer_available, slot_free
from api.schemas.quotations import PdfLink
from api.services.quotations import _STORAGE_DOWN
from api.storage import Storage

log = structlog.get_logger(__name__)

PREFIX = "order-preview"


async def preview_link(db: AsyncSession, order_id: str, storage: Storage, *,
                       internal: bool) -> PdfLink | None:
    """A ten-minute link, or None when the order is no longer a draft or pending
    (or the caller cannot see it): the caller then takes the stored path. A
    dealer never reaches here with `internal` (403 first)."""
    html_mode = get_settings().pdf_renderer == "html"
    if not html_mode:
        if renderer_available():
            raise ServiceUnavailableError("PDFs cannot be made right now.", code="pdf_unavailable")
        if not slot_free():
            raise ServiceUnavailableError(BUSY, code="busy")
    raw: Any = (await db.execute(text("SELECT CAST(order_document(CAST(:id AS uuid)) AS text)"),
                            {"id": order_id})).scalar_one()
    if raw is None:
        return None
    # as text, then Decimal: the jsonb codec gives floats (R-2)
    doc = decode_claim(raw)
    o = doc["order"]
    stage: Stage = "draft" if o["status"] == "draft" else "pending"
    page = render_order_html(doc, internal=internal, stage=stage)
    digest = hashlib.sha256(page.encode("utf-8")).hexdigest()
    extension, content_type = (("html", "text/html; charset=utf-8") if html_mode
                               else ("pdf", "application/pdf"))
    key = f"{PREFIX}/{order_id}/{digest}.{extension}"
    body = (page.encode("utf-8") if html_mode
            else await asyncio.to_thread(render_limited, page, logo_only_fetcher))
    name = domain.preview_filename(o.get("order_no"), order_id, stage, internal=internal,
                                   extension=extension)
    try:
        await asyncio.to_thread(storage.put, key, body, content_type)
        url, expires = storage.presign_get(key, filename=name)
    except Exception as exc:   # network errors are not RuntimeError (complaint PDF R-6)
        log.warning("order.storage_unavailable", reason=type(exc).__name__)
        raise ConflictError(_STORAGE_DOWN, code="storage_unavailable") from exc
    return PdfLink(url=url, expires_at=expires.isoformat(), filename=name)
