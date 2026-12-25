"""FS-095: the order PDF at every stage, end to end. A draft and a pending order
get a PDF made when asked for, marked so on every page; staff get the remarks in
the internal copy, a dealer gets neither the internal copy nor anyone else's
order; cancelled stays withdrawn; an approved order keeps its stored copy."""

# ruff: noqa: F811  (the fixture is imported from the module that defines it)

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.errors import ForbiddenError
from api.pdf import renderer_available
from api.services import order_pdf
from api.services import orders as service
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1, _key
from tests.api.test_order_endpoints import Shop, shop  # noqa: F401  (the fixture)
from tests.api.test_order_partners import _as_dealer

pytestmark = pytest.mark.db

Sessions = Callable[[], AsyncSession]

DRAFT_MARK = "Draft. Not an approved order."
PENDING_MARK = "Pending approval. Not an approved order."
REMARK = "Deliver before the sowing window"


class _Keep:
    """A storage that keeps what it is given, so the test reads the page."""

    name = "keep"

    def __init__(self) -> None:
        self.files: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.files[key] = (data, content_type)

    def presign_get(self, key: str, *, filename: str, disposition: str = "inline",
                    ttl: dt.timedelta = dt.timedelta(minutes=10)) -> tuple[str, dt.datetime]:
        return f"https://files.test/{key}", dt.datetime.now(tz=dt.UTC) + dt.timedelta(minutes=10)

    def page(self, url: str) -> str:
        return self.files[url.removeprefix("https://files.test/")][0].decode("utf-8")


@pytest.fixture
def kept(monkeypatch: pytest.MonkeyPatch) -> _Keep:
    store = _Keep()
    monkeypatch.setattr("api.routers.orders.get_storage", lambda *a, **k: store)
    monkeypatch.setattr(order_pdf, "get_settings",
                        lambda: type("S", (), {"pdf_renderer": "html"})())
    return store


async def _pdf(client: httpx.AsyncClient, h: dict[str, str], order_id: str,
               copy: str = "customer") -> httpx.Response:
    return await client.get(f"{V1}/orders/{order_id}/pdf", headers=h, params={"copy": copy})


async def test_a_draft_gets_a_marked_pdf_and_staff_get_the_remarks(
        client: httpx.AsyncClient, shop: Shop, kept: _Keep) -> None:
    ho = await endpoints._as(client, shop, "field_officer")
    draft = await endpoints._create(client, ho, endpoints._direct(shop, remarks=REMARK))
    assert draft["pdf_state"] == "none"

    r = await _pdf(client, ho, draft["id"])
    assert r.status_code == 200, r.text
    link = r.json()["data"]
    assert link["filename"] == f"order-draft-{draft['id'].replace('-', '')[:8]}.html"
    assert link["url"].startswith(f"https://files.test/order-preview/{draft['id']}/")
    page = kept.page(link["url"])
    assert DRAFT_MARK in page and "Rameshbhai Patel" in page and "None" not in page
    assert REMARK not in page, "the customer copy has no remarks"

    r = await _pdf(client, ho, draft["id"], copy="internal")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["filename"].endswith("-internal.html")
    internal = kept.page(r.json()["data"]["url"])
    assert DRAFT_MARK in internal and REMARK in internal and "Approval trail" in internal

    got = (await client.get(f"{V1}/orders/{draft['id']}", headers=ho)).json()["data"]
    assert got["pdf_state"] == "none", "a preview is not recorded on the order"


async def test_a_pending_order_is_marked_pending_with_its_waiting_round(
        client: httpx.AsyncClient, shop: Shop, kept: _Keep) -> None:
    ho = await endpoints._as(client, shop, "field_officer")
    order = await endpoints._submit(client, ho, (await endpoints._create(
        client, ho, endpoints._direct(shop, remarks=REMARK)))["id"])
    order, _ = await endpoints._until(client, shop, order)   # Accounts said "Payment seen"
    hd = await endpoints._as(client, shop, "district_manager")
    r = await _pdf(client, hd, order["id"], copy="internal")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["filename"] == (
        order["order_no"].replace("/", "-") + "-pending-internal.html")
    page = kept.page(r.json()["data"]["url"])
    for words in (PENDING_MARK, "pending approval", "Round 1: Waiting", "Payment seen", REMARK):
        assert words in page, words
    assert "Approved " not in page


async def test_a_cancelled_order_has_no_pdf_and_an_approved_one_keeps_the_stored_path(
        client: httpx.AsyncClient, shop: Shop, kept: _Keep) -> None:
    ho = await endpoints._as(client, shop, "field_officer")
    order = await endpoints._submit(client, ho, (await endpoints._create(
        client, ho, endpoints._direct(shop)))["id"])
    r = await client.post(f"{V1}/orders/{order['id']}/cancel", headers={**ho, **_key()},
                          json={"remark": "Not needed", "expected_status": "submitted"})
    assert r.status_code == 200, r.text
    r = await _pdf(client, ho, order["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "order_cancelled", r.text

    approved = await endpoints._approve_all(client, shop, await endpoints._submit(
        client, ho, (await endpoints._create(client, ho, endpoints._direct(shop)))["id"]))
    r = await _pdf(client, ho, approved["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "pdf_pending", \
        "the worker's copy, not a preview"
    assert not [k for k in kept.files if approved["id"] in k]


async def test_a_dealer_gets_its_own_drafts_customer_copy_only(
        client: httpx.AsyncClient, shop: Shop, kept: _Keep, sessions: Sessions) -> None:
    ho = await endpoints._as(client, shop, "field_officer")
    own = await endpoints._create(client, ho, endpoints._direct(
        shop, partner_id=shop.partner, remarks=REMARK))
    direct = await endpoints._create(client, ho, endpoints._direct(shop))
    s, dealer = await _as_dealer(sessions, shop)
    try:
        with pytest.raises(ForbiddenError):
            await service.pdf_link(s, dealer, own["id"], kept,  # type: ignore[arg-type]
                                   internal=True)
        link = await service.pdf_link(s, dealer, own["id"], kept,  # type: ignore[arg-type]
                                      internal=False)
        page = kept.page(link.url)
        assert DRAFT_MARK in page and REMARK not in page and "Approval trail" not in page
        with pytest.raises(Exception, match="No such order"):
            await service.pdf_link(s, dealer, direct["id"], kept,  # type: ignore[arg-type]
                                   internal=False)
    finally:
        await s.rollback()
        await s.close()


async def test_busy_and_no_renderer_are_503_before_any_read(
        client: httpx.AsyncClient, shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    ho = await endpoints._as(client, shop, "field_officer")
    draft = await endpoints._create(client, ho, endpoints._direct(shop))
    monkeypatch.setattr(order_pdf, "get_settings",
                        lambda: type("S", (), {"pdf_renderer": "weasyprint"})())
    monkeypatch.setattr(order_pdf, "renderer_available", lambda: "no library")
    r = await _pdf(client, ho, draft["id"])
    assert r.status_code == 503 and r.json()["error"]["code"] == "pdf_unavailable", r.text
    monkeypatch.setattr(order_pdf, "renderer_available", lambda: None)
    monkeypatch.setattr(order_pdf, "slot_free", lambda: False)
    r = await _pdf(client, ho, draft["id"])
    assert r.status_code == 503 and r.json()["error"]["code"] == "busy", r.text


@pytest.mark.skipif(renderer_available() is not None,
                    reason="needs WeasyPrint's libraries (CI has them)")
async def test_a_real_pdf_renders_for_a_draft(
        client: httpx.AsyncClient, shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    """Code review F-5: the WeasyPrint path, with the logo-only fetcher."""
    store = _Keep()
    monkeypatch.setattr("api.routers.orders.get_storage", lambda *a, **k: store)
    monkeypatch.setattr(order_pdf, "get_settings",
                        lambda: type("S", (), {"pdf_renderer": "weasyprint"})())
    ho = await endpoints._as(client, shop, "field_officer")
    draft = await endpoints._create(client, ho, endpoints._direct(shop))
    r = await _pdf(client, ho, draft["id"])
    assert r.status_code == 200, r.text
    assert r.json()["data"]["filename"] == f"order-draft-{draft['id'].replace('-', '')[:8]}.pdf"
    body, ctype = next(iter(store.files.values()))
    assert ctype == "application/pdf" and body.startswith(b"%PDF")


async def test_an_order_approved_between_the_reads_takes_the_stored_path(
        client: httpx.AsyncClient, shop: Shop, kept: _Keep,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Code review F-7, plan review R-3: the status read says submitted; by the time
    the document is built the order is approved. The re-read decides."""
    ho = await endpoints._as(client, shop, "field_officer")
    order = await endpoints._submit(client, ho, (await endpoints._create(
        client, ho, endpoints._direct(shop)))["id"])

    async def approved_meanwhile(*_a: Any, **_k: Any) -> None:
        done = await endpoints._approve_all(client, shop, order)
        assert done["status"] == "approved"

    monkeypatch.setattr(order_pdf, "preview_link", approved_meanwhile)
    r = await _pdf(client, ho, order["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "pdf_pending", r.text
    assert not kept.files, "no preview of an approved order"


async def test_an_order_deleted_between_the_reads_is_404(
        client: httpx.AsyncClient, shop: Shop, kept: _Keep, sessions: Sessions,
        monkeypatch: pytest.MonkeyPatch) -> None:
    ho = await endpoints._as(client, shop, "field_officer")
    draft = await endpoints._create(client, ho, endpoints._direct(shop))

    async def gone(*_a: Any, **_k: Any) -> None:
        s = sessions()
        try:
            await s.execute(text("UPDATE sales_order SET deleted_at = now() "
                                 "WHERE id = CAST(:o AS uuid)"), {"o": draft["id"]})
            await s.commit()
        finally:
            await s.close()

    monkeypatch.setattr(order_pdf, "preview_link", gone)
    r = await _pdf(client, ho, draft["id"])
    assert r.status_code == 404, r.text
