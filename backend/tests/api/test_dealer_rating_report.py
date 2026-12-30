"""FS-103: the dealer rating in the Dealer Performance report. Builds on the FS-043
rating tests' fixtures (tests/api/test_ratings.py)."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.services import reports
from api.services.clock import today_ist
from tests.api import test_order_endpoints as endpoints
from tests.api import test_ratings as ratings_t
from tests.api import test_rewards as rewards
from tests.api.conftest import V1, _key

pytestmark = pytest.mark.db

shop = ratings_t.shop
remedies = ratings_t.remedies
rx = ratings_t.rx
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]
URL = f"{V1}/reports/dealer-performance"


async def _paid_order(client: httpx.AsyncClient, shop: Shop) -> dict[str, Any]:
    """A dealer order shipped and paid the day it was placed: a counted order."""
    order = await ratings_t._dispatched(client, shop, partner_id=shop.partner)
    accounts = await endpoints._as(client, shop, "account_manager")
    total = order["totals"]["total"]
    r = await client.post(f"{V1}/payments", headers={**accounts, **_key()}, json={
        "mode": "neft", "ref_no": "UTR" + uuid.uuid4().hex[:10], "received_on": today_ist().isoformat(),
        "partner_id": shop.partner, "amount": total,
        "allocations": [{"sales_order_id": order["id"], "amount": total}]})
    assert r.status_code == 201, r.text
    return order


def _row(data: dict[str, Any], partner: str) -> dict[str, Any]:
    return next(x for x in data["rows"] if x["partner"]["id"] == partner)


async def test_each_reader_sees_the_cards_figures(
        client: httpx.AsyncClient, rx: Shop, capsys: pytest.CaptureFixture[str]) -> None:
    """Rule 1 and EC-2: the same figures as GET /partners/{id}/dealer-rating, for a
    global reader and a district manager, where partner_visible_to_caller decides."""
    await _paid_order(client, rx)
    for role in ("admin_sales", "district_manager"):
        h = await endpoints._as(client, rx, role)
        card = (await client.get(f"{V1}/partners/{rx.partner}/dealer-rating", headers=h)).json()["data"]
        r = await client.get(URL, headers=h, params={"territory_id": rx.district})
        assert r.status_code == 200, r.text
        row = _row(r.json()["data"], rx.partner)
        assert row["rating"] is not None, role
        assert (row["rating"], row["feedback_average"], row["feedback_count"]) == (
            card["rating"], card["feedback"]["average"], card["feedback"]["count"]), role
    assert "reports.dealer_rating_failed" not in capsys.readouterr().out


async def test_an_unreadable_or_deleted_partner_is_null_and_nothing_raises(
        client: httpx.AsyncClient, rx: Shop, sessions: Sessions, capsys: pytest.CaptureFixture[str]) -> None:
    """EC-1 and plan review B-1: the function never runs where the gate fails."""
    await _paid_order(client, rx)
    setup = sessions()
    far = str((await setup.execute(text(
        "INSERT INTO territory (level, name, parent_id) SELECT 'district', :n, parent_id FROM territory "
        "WHERE id = CAST(:d AS uuid) RETURNING id"), {"n": f"Far {uuid.uuid4().hex[:6]}", "d": rx.district})).scalar_one())
    out_of_area = str((await setup.execute(text(
        "INSERT INTO channel_partner (partner_type, code, name, territory_id, price_tier) "
        "VALUES ('dealer', :c, 'Far Dealer', CAST(:t AS uuid), 'dealer') RETURNING id"),
        {"c": f"FAR{uuid.uuid4().hex[:6]}".upper(), "t": far})).scalar_one())
    gone = str((await setup.execute(text(
        "INSERT INTO channel_partner (partner_type, code, name, territory_id, price_tier, deleted_at) "
        "VALUES ('dealer', :c, 'Gone Dealer', CAST(:t AS uuid), 'dealer', now()) RETURNING id"),
        {"c": f"GON{uuid.uuid4().hex[:6]}".upper(), "t": rx.district})).scalar_one())
    await setup.commit()
    await setup.close()
    try:
        for role in ("district_manager", "admin_sales"):
            s = await rewards._as_db(sessions, rx.ids[role])
            try:
                rows: list[dict[str, Any]] = [{"partner": {"id": p}} for p in (rx.partner, out_of_area, gone, str(uuid.uuid4()))]
                for row in rows:
                    row.update(rating=None, feedback_average=None, feedback_count=None)
                await reports._ratings(s, rows)
            finally:
                await s.rollback()
                await s.close()
            assert rows[0]["rating"] is not None, role
            assert all(r["rating"] is None and r["feedback_count"] is None for r in rows[2:]), role
            if role == "district_manager":
                assert rows[1]["feedback_count"] is None, "out of area: the card would refuse"
            else:
                assert rows[1]["feedback_count"] == 0, "the global arm fills what the district arm leaves"
        assert "reports.dealer_rating_failed" not in capsys.readouterr().out
    finally:
        c = sessions()
        await c.execute(text("DELETE FROM channel_partner WHERE id = ANY(CAST(:p AS uuid[]))"), {"p": [out_of_area, gone]})
        await c.execute(text("DELETE FROM territory WHERE id = CAST(:t AS uuid)"), {"t": far})
        await c.commit()
        await c.close()


async def test_a_raise_anyway_leaves_the_report_standing(
        client: httpx.AsyncClient, rx: Shop, sessions: Sessions, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """The backstop: the savepoint keeps the request's transaction, the rest of the row stays.
    The forced raise happens while the statement runs, row by row, not while it is planned."""
    await _paid_order(client, rx)
    monkeypatch.setattr(reports, "_RATING", "SELECT p::text AS k, to_jsonb(CAST('x' || p::text AS int)) AS r FROM unnest(CAST(:ids AS uuid[])) p")
    s = await rewards._as_db(sessions, rx.ids["admin_sales"])
    try:
        rows: list[dict[str, Any]] = [{"partner": {"id": rx.partner}, "rating": None, "feedback_average": None, "feedback_count": None}]
        await reports._ratings(s, rows)
        assert rows[0]["rating"] is None and rows[0]["feedback_count"] is None
        assert (await s.execute(text("SELECT current_setting('app.current_user_id')"))).scalar_one() == rx.ids["admin_sales"], \
            "the request's transaction and claim survive (the PDF path reads the caller's name next)"
    finally:
        await s.rollback()
        await s.close()
    out = capsys.readouterr().out
    assert "reports.dealer_rating_failed" in out and "22P02" in out
    h = await endpoints._as(client, rx, "admin_sales")
    r = await client.get(URL, headers=h, params={"territory_id": rx.district})
    assert r.status_code == 200, r.text
    row = _row(r.json()["data"], rx.partner)
    assert row["orders"] >= 1 and (row["rating"], row["feedback_average"], row["feedback_count"]) == (None, None, None)


async def test_a_reader_without_payments_view_gets_empty_columns(client: httpx.AsyncClient, rx: Shop) -> None:
    """Rule 2, the negative case: no payments.view, no figures, and empty cells in the export."""
    await _paid_order(client, rx)
    h = await endpoints._as(client, rx, "field_officer")
    r = await client.get(URL, headers=h, params={"territory_id": rx.district})
    assert r.status_code in (200, 403), r.text
    if r.status_code == 403:
        return  # the report itself is closed to this reader
    for row in r.json()["data"]["rows"]:
        assert (row["rating"], row["feedback_average"], row["feedback_count"]) == (None, None, None)
    r = await client.get(URL, headers=h, params={"territory_id": rx.district, "format": "csv"})
    table = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert all(x[-3:] == ["", "", ""] for x in table[1:] if x and x[0] and not x[0].startswith("Total"))


async def test_the_export_carries_the_three_columns(client: httpx.AsyncClient, rx: Shop) -> None:
    """EC-7 and EC-10: one header in every format; 0 prints 0, a hidden figure is empty."""
    await _paid_order(client, rx)
    h = await endpoints._as(client, rx, "admin_sales")
    r = await client.get(URL, headers=h, params={"territory_id": rx.district, "format": "csv"})
    assert r.status_code == 200, r.text
    table = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    head = table[0]
    assert head[-3:] == ["Rating (today)", "Feedback avg", "Feedback count"]
    data = (await client.get(URL, headers=h, params={"territory_id": rx.district})).json()["data"]
    name = _row(data, rx.partner)["partner"]["name"]
    line = next(x for x in table[1:] if x and x[0] == name)
    card = (await client.get(f"{V1}/partners/{rx.partner}/dealer-rating", headers=h)).json()["data"]
    assert line[-3] == card["rating"] and line[-2] == "" and line[-1] == "0", "rated, no customer feedback yet"
    from api.services import report_exports
    assert len(report_exports.columns("dealer-performance", {})) == 11
