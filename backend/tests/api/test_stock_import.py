# ruff: noqa: E501  (embedded SQL and sheet data)

"""FS-093: the stock import, through the endpoints.

Built on the order endpoints' `shop`: its staff and its product (whole units). A
warehouse of its own keeps the ledger apart, with a second product and a
switched-off one. Everything the fixture adds is removed before the shop's teardown.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.errors import ConflictError, ForbiddenError, ValidationFailed
from api.schemas.imports import ImportOptions
from api.services import imports as service
from api.services.clock import today_ist
from tests.api import test_order_endpoints as endpoints
from tests.api.conftest import V1
from tests.api.test_imports import _check, _commit, _upload, _xlsx
from tests.api.test_order_endpoints import Shop
from tests.api.test_order_partners import _as_dealer

pytestmark = pytest.mark.db

shop = endpoints.shop
__all__ = ["shop"]

Sessions = Callable[[], AsyncSession]


@dataclass
class Depot:
    shop: Shop
    warehouse: str
    pipe: str          # the shop's product
    pipe_name: str
    pump: str
    pump_name: str
    off: str           # switched off
    off_name: str
    unit: str          # the unit all three use


@pytest_asyncio.fixture
async def depot(shop: Shop, sessions: Sessions) -> AsyncIterator[Depot]:
    tag = uuid.uuid4().hex[:6].upper()
    s = sessions()

    async def one(sql: str, **p: object) -> Any:
        return (await s.execute(text(sql), p)).one()

    pipe_name, unit = await one(
        "SELECT p.description::text, u.code::text FROM product p JOIN uom u ON u.id = p.uom_id "
        "WHERE p.id = CAST(:p AS uuid)", p=shop.product)
    warehouse = str((await one("INSERT INTO warehouse (code, name) VALUES (:c, 'Import depot') RETURNING id",
                               c=f"IM{tag}"))[0])
    made = []
    for name, active in ((f"IMPORT PUMP {tag}", True), (f"IMPORT FILTER {tag}", False)):
        made.append(str((await one(
            "INSERT INTO product (description, product_category_id, quotation_category, uom_id, is_active) "
            "SELECT CAST(:d AS citext), product_category_id, 'field', uom_id, :a FROM product "
            "WHERE id = CAST(:p AS uuid) RETURNING id", d=name, a=active, p=shop.product))[0]))
    await s.commit()
    await s.close()
    try:
        yield Depot(shop, warehouse, shop.product, pipe_name, made[0], f"IMPORT PUMP {tag}",
                    made[1], f"IMPORT FILTER {tag}", unit)
    finally:
        c = sessions()
        for stmt in ("DELETE FROM import_batch WHERE created_by = ANY(CAST(:u AS uuid[]))",
                     "DELETE FROM stock_movement WHERE warehouse_id = CAST(:w AS uuid)",
                     "DELETE FROM product WHERE id = ANY(CAST(:p AS uuid[]))",
                     "DELETE FROM warehouse WHERE id = CAST(:w AS uuid)"):
            await c.execute(text(stmt), {"u": list(shop.ids.values()), "w": warehouse, "p": made})
        await c.commit()
        await c.close()


async def _seed(sessions: Sessions, d: Depot, product: str, qty: int, *, kind: str = "receipt",
                days: int = 0) -> None:
    s = sessions()
    await s.execute(text(
        "INSERT INTO stock_movement (warehouse_id, product_id, qty, kind, created_at) "
        "VALUES (CAST(:w AS uuid), CAST(:p AS uuid), :q, CAST(:k AS stock_kind), now() - make_interval(days => :d))"),
        {"w": d.warehouse, "p": product, "q": qty, "k": kind, "d": days})
    await s.commit()
    await s.close()


async def _ledger(sessions: Sessions, d: Depot) -> list[tuple[str, str, Decimal, str | None, str | None]]:
    s = sessions()
    rows = (await s.execute(text(
        "SELECT p.description::text, m.kind::text, m.qty, m.reference, m.note FROM stock_movement m "
        "JOIN product p ON p.id = m.product_id WHERE m.warehouse_id = CAST(:w AS uuid) "
        "AND m.created_by IS NOT NULL ORDER BY m.created_at, p.description"), {"w": d.warehouse})).all()
    await s.close()
    return [tuple(r) for r in rows]   # type: ignore[misc]


async def _checked(client: httpx.AsyncClient, h: dict[str, str], rows: list[list[object]], *,
                   header: str = "Qty", name: str = "stock.xlsx", **options: str) -> tuple[str, httpx.Response]:
    r = await _upload(client, h, "stock", _xlsx([["Item", header], *rows]), name=name)
    assert r.status_code == 201, r.text
    batch = r.json()["data"]
    return batch["id"], await _check(client, h, batch["id"], {"description": 0, "qty": 1}, **options)


async def test_a_count_then_a_delivery_through_the_endpoints(
        client: httpx.AsyncClient, depot: Depot, sessions: Sessions) -> None:
    d = depot
    await _seed(sessions, d, d.pipe, 900)
    await _seed(sessions, d, d.pump, 4)
    h = await endpoints._as(client, d.shop, "dispatch_manager")

    batch, r = await _checked(client, h, [[d.pipe_name, "1,250"], [d.pump_name, "4"]],
                              header="Closing Stock", warehouse_id=d.warehouse, stock_mode="count",
                              reference="Stock statement")
    assert r.status_code == 200, r.text
    result = r.json()["data"]
    assert result["errors"] == 0, result["error_rows"]
    stock = result["stock"]
    assert len(stock.pop("fingerprint")) == 64
    assert stock == {"warehouse": {"id": d.warehouse, "code": stock["warehouse"]["code"], "name": "Import depot"},
                     "mode": "count", "reference": "Stock statement", "as_of": None, "changes": 1,
                     "unchanged": 1, "decreases": 0, "below_zero": 0, "earlier": None}
    assert [p["values"] for p in result["preview"]] == [{
        "product_id": d.pipe, "product": d.pipe_name, "item_code": None, "uom": d.unit,
        "qty": "1250", "on_hand": "900", "change": "350", "after": "1250"}]
    assert result["column_warnings"] == {"description": "Products not in this file keep their stock."}
    assert await _ledger(sessions, d) == [], "a check saves nothing"

    r = await _commit(client, h, batch)
    assert r.status_code == 200, r.text
    assert r.json()["data"] == {"status": "committed", "created": 1, "skipped": 0,
                                "price_list_id": None, "updated": 0, "unchanged": 1}
    assert await _ledger(sessions, d) == [
        (d.pipe_name, "adjustment", Decimal(350), "Stock statement", "Imported from stock.xlsx")]

    # a delivery, from a sheet whose column reads like a balance: warned, not refused
    batch, r = await _checked(client, h, [[d.pump_name, "6"]], header="Closing Stock", name="grn-2231.xlsx",
                              warehouse_id=d.warehouse, stock_mode="add")
    result = r.json()["data"]
    assert "looks like a balance" in result["column_warnings"]["qty"]
    assert result["stock"]["reference"] == "Import grn-2231.xlsx"
    assert (await _commit(client, h, batch)).json()["data"]["created"] == 1

    # the same file again: the earlier receipts are named
    batch, r = await _checked(client, h, [[d.pump_name, "6"]], name="grn-2231.xlsx",
                              warehouse_id=d.warehouse, stock_mode="add")
    result = r.json()["data"]
    assert result["stock"]["earlier"]["by"] == "Dispatch Manager"
    assert "Saving again adds them again" in result["column_warnings"]["reference"]
    assert (await _ledger(sessions, d))[-1] == (d.pump_name, "receipt", Decimal(6), "Import grn-2231.xlsx",
                                                "Imported from grn-2231.xlsx")


async def test_a_count_date_keeps_later_movements(client: httpx.AsyncClient, depot: Depot,
                                                  sessions: Sessions) -> None:
    d = depot
    await _seed(sessions, d, d.pipe, 10000, days=5)     # the stock at the count date
    await _seed(sessions, d, d.pipe, 500, days=1)       # came in after it
    await _seed(sessions, d, d.pump, 3, days=5)
    await _seed(sessions, d, d.pump, 1, kind="adjustment", days=1)   # corrected after it
    h = await endpoints._as(client, d.shop, "dispatch_manager")
    as_of = (today_ist() - dt.timedelta(days=3)).isoformat()
    batch, r = await _checked(client, h, [[d.pipe_name, "9000"], [d.pump_name, "2"]],
                              warehouse_id=d.warehouse, stock_mode="count", as_of=as_of)
    result = r.json()["data"]
    assert result["stock"]["as_of"] == as_of
    assert result["error_rows"] == [{"row": 3, "errors": {"qty": result["error_rows"][0]["errors"]["qty"]}}]
    assert "after the count date" in result["error_rows"][0]["errors"]["qty"]
    assert {k: result["preview"][0]["values"][k] for k in ("on_hand", "change", "after")} == {
        "on_hand": "10500", "change": "-1000", "after": "9500"}
    r = await _commit(client, h, batch, skip_invalid=True)
    assert r.json()["data"]["created"] == 1 and r.json()["data"]["skipped"] == 1
    s = sessions()
    on_hand = (await s.execute(text(
        "SELECT sum(qty) FROM stock_movement WHERE warehouse_id = CAST(:w AS uuid) AND product_id = CAST(:p AS uuid)"),
        {"w": d.warehouse, "p": d.pipe})).scalar_one()
    await s.close()
    assert on_hand == 9500, "the 500 that came in after the count stays"


async def test_rows_that_changed_since_the_check_are_refused(
        client: httpx.AsyncClient, depot: Depot, sessions: Sessions) -> None:
    d = depot
    h = await endpoints._as(client, d.shop, "dispatch_manager")
    batch, r = await _checked(client, h, [[d.pump_name, "5"]], warehouse_id=d.warehouse, stock_mode="add")
    assert r.status_code == 200, r.text
    s = sessions()
    await s.execute(text("UPDATE product SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": d.pump})
    await s.commit()
    await s.close()
    r = await _commit(client, h, batch)
    assert r.status_code == 409 and r.json()["error"]["code"] == "import_wrong_state"
    assert await _ledger(sessions, d) == []


async def test_options_are_checked_for_each_kind(client: httpx.AsyncClient, depot: Depot,
                                                 sessions: Sessions) -> None:
    d = depot
    h = await endpoints._as(client, d.shop, "dispatch_manager")
    _, r = await _checked(client, h, [[d.pipe_name, "5"]])
    assert r.status_code == 422
    assert set(r.json()["error"]["fields"]) == {"options.warehouse_id", "options.stock_mode"}
    _, r = await _checked(client, h, [[d.pipe_name, "5"]], warehouse_id=d.warehouse, stock_mode="add",
                          as_of=today_ist().isoformat())
    assert r.json()["error"]["fields"] == {"options.as_of": "a count date goes with Set to the count only"}
    _, r = await _checked(client, h, [[d.pipe_name, "5"]], warehouse_id=d.warehouse, stock_mode="count",
                          as_of=(today_ist() + dt.timedelta(days=1)).isoformat())
    assert r.json()["error"]["fields"] == {"options.as_of": "today or earlier"}
    _, r = await _checked(client, h, [[d.pipe_name, "5"]], warehouse_id=str(uuid.uuid4()), stock_mode="add")
    assert r.json()["error"]["fields"] == {"options.warehouse_id": "no such warehouse"}
    s = sessions()
    await s.execute(text("UPDATE warehouse SET is_active = false WHERE id = CAST(:w AS uuid)"), {"w": d.warehouse})
    await s.commit()
    await s.close()
    _, r = await _checked(client, h, [[d.pipe_name, "5"]], warehouse_id=d.warehouse, stock_mode="add")
    assert r.status_code == 409 and r.json()["error"]["code"] == "warehouse_inactive"
    # another kind refuses the stock options
    with pytest.raises(ValidationFailed) as refused:
        service.refuse_stock_options("products", ImportOptions(warehouse_id=d.warehouse, as_of=today_ist()))
    assert refused.value.fields == {"options.warehouse_id": "only a stock import takes this",
                                    "options.as_of": "only a stock import takes this"}
    service.refuse_stock_options("stock", ImportOptions(mode="merge"))   # ignored, not refused


async def test_only_stock_create_holders_import_stock(client: httpx.AsyncClient, depot: Depot,
                                                      sessions: Sessions) -> None:
    d = depot
    h = await endpoints._as(client, d.shop, "field_officer")
    r = await _upload(client, h, "stock", _xlsx([["Item", "Qty"], [d.pipe_name, "5"]]))
    assert r.status_code == 403
    s, caller = await _as_dealer(sessions, d.shop)
    try:
        with pytest.raises(ForbiddenError):
            await service.upload(s, caller, kind="stock", target_id=None, file_name="s.xlsx",
                                 data=b"", sha256="0" * 64, sheet=None, header_row=None)
    finally:
        await s.rollback()
        await s.close()


class _PgError(Exception):
    def __init__(self, state: str, msg: str) -> None:
        super().__init__(msg)
        self.sqlstate = state


def test_a_refusal_under_the_lock_names_its_row() -> None:
    """EC-6: switched off between the re-check and the definer."""
    good = [service.RowResult(7, values={"product_id": "11111111-1111-1111-1111-111111111111"})]
    exc = DBAPIError("SELECT stock_count(...)", {}, _PgError(
        "STKPI", "product 11111111-1111-1111-1111-111111111111 is inactive"))
    mapped = service._stock_refusal(exc, good)
    assert isinstance(mapped, ValidationFailed) and mapped.code == "import_has_errors"
    assert mapped.fields == {"rows[7].qty": "switched off since the check"}
    inactive = service._stock_refusal(DBAPIError("x", {}, _PgError("STKWI", "the warehouse is inactive")), good)
    assert isinstance(inactive, ConflictError) and inactive.code == "warehouse_inactive"


def test_a_count_date_ends_at_midnight_ist() -> None:
    """Code review F-1: rule 10's cutoff is the first moment after the date, in IST."""
    target = service.StockTarget(warehouse=None, mode="count", reference="r",  # type: ignore[arg-type]
                                 as_of=dt.date(2026, 12, 1))
    assert target.before == dt.datetime(2026, 12, 2, tzinfo=service.IST)
    assert target.before.astimezone(dt.UTC) == dt.datetime(2026, 12, 1, 18, 30, tzinfo=dt.UTC)
    assert service.StockTarget(warehouse=None, mode="count", reference="r",  # type: ignore[arg-type]
                               as_of=None).before is None


async def test_stock_that_moved_since_the_check_ends_at_the_count(
        client: httpx.AsyncClient, depot: Depot, sessions: Sessions) -> None:
    """Code review F-2 and EC-8: the answer and the stored result come from what was
    written, not from the check."""
    d = depot
    await _seed(sessions, d, d.pipe, 900)
    h = await endpoints._as(client, d.shop, "dispatch_manager")
    batch, r = await _checked(client, h, [[d.pipe_name, "1250"]], warehouse_id=d.warehouse,
                              stock_mode="count")
    assert r.json()["data"]["preview"][0]["values"]["change"] == "350"
    await _seed(sessions, d, d.pipe, 100)        # a delivery recorded meanwhile
    r = await _commit(client, h, batch)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["created"] == 1
    stored = (await client.get(f"{V1}/imports/{batch}", headers=h)).json()["data"]["check"]
    values = stored["preview"][0]["values"]
    assert (values["on_hand"], values["change"], values["after"]) == ("1000", "250", "1250")
    assert stored["stock"]["changes"] == 1
