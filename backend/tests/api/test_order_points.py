"""FS-104: reward points shown on a sales order. Builds on the FS-032 rewards tests'
fixtures (tests/api/test_rewards.py)."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.predicate import Caller
from api.services import order_points
from api.services.clock import today_ist
from tests.api import test_order_endpoints as endpoints
from tests.api import test_rewards as rewards
from tests.api import test_schemes as schemes
from tests.api.conftest import V1, _key

pytestmark = pytest.mark.db

shop = rewards.shop
ruled = rewards.ruled
made = schemes.made
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]


def _expected(value: Decimal, per: str, pts: int) -> int:
    """The trigger's arithmetic: floor(value / per_amount) * points."""
    return int(value // Decimal(per)) * pts


def _line_sum(order: dict[str, Any]) -> Decimal:
    return sum((Decimal(ln["taxable"]) for ln in order["lines"]), Decimal(0))


async def _points(client: httpx.AsyncClient, shop: Shop, role: str, order_id: str) -> dict[str, Any] | None:
    h = await endpoints._as(client, shop, role)
    r = await client.get(f"{V1}/orders/{order_id}", headers=h)
    assert r.status_code == 200, r.text
    p: dict[str, Any] | None = r.json()["data"]["points"]
    return p


def _by(p: dict[str, Any]) -> dict[str, int]:
    return {h["holder"]: h["points"] for h in p["holders"]}


async def _submitted(client: httpx.AsyncClient, shop: Shop, *, freight: bool = False) -> dict[str, Any]:
    order = await schemes._order(client, shop, schemes._with_partner(shop))
    if freight:
        fo = await endpoints._as(client, shop, "field_officer")
        r = await client.patch(f"{V1}/orders/{order['id']}", json={"freight": {"amount": "500.00"}},
                               headers={**fo, **_key()})
        assert r.status_code == 200, r.text
    return await schemes._submit(client, shop, order["id"])


async def test_expected_then_earned_then_expected_again_after_a_void(
        client: httpx.AsyncClient, shop: Shop, ruled: list[str], made: list[str]) -> None:
    """Rules 2 to 4, EC-2 to EC-4, EC-9, EC-10: freight never earns; two rules for one
    holder are summed; expected before dispatch equals earned after it; scheme points
    stay out of earned; a void reverses, and a re-dispatch under a changed rule shows
    only the new earning."""
    await schemes._scheme(client, shop, made, scheme_type="order_points",
                          benefit={"kind": "points", "value": "150"})
    await rewards._rule(client, shop, ruled, holder="partner", points=2, per_amount="100")
    await rewards._rule(client, shop, ruled, holder="partner", points=1, per_amount="100")
    await rewards._rule(client, shop, ruled, holder="staff", points=1, per_amount="500")
    order = await _submitted(client, shop, freight=True)
    assert order["status"] == "submitted"
    value = _line_sum(order)
    assert Decimal(order["totals"]["taxable"]) > value, "the freight is in the order's taxable"
    want = {"partner": _expected(value, "100", 2) + _expected(value, "100", 1), "staff": _expected(value, "500", 1)}
    assert want["partner"] > 0 and want["staff"] > 0

    before = await _points(client, shop, "admin_sales", order["id"])
    assert before is not None and before["kind"] == "expected" and before["as_of"] == today_ist().isoformat()
    assert _by(before) == want
    assert [h["holder"] for h in before["holders"]] == ["partner", "staff"]

    order = await endpoints._approve_all(client, shop, order)
    sent = await schemes._dispatch_all(client, shop, order)
    after = await _points(client, shop, "admin_sales", order["id"])
    assert after is not None and after["kind"] == "earned" and after["as_of"] == today_ist().isoformat()
    assert _by(after) == want, "expected equals earned on the same rules and day"

    await schemes._void(client, shop, sent)
    again = await _points(client, shop, "admin_sales", order["id"])
    assert again is not None and again["kind"] == "expected" and _by(again) == want

    await rewards._rule(client, shop, ruled, holder="partner", points=5, per_amount="100")
    want["partner"] += _expected(value, "100", 5)
    order = await schemes._get(client, shop, order["id"])
    await schemes._dispatch_all(client, shop, order)
    final = await _points(client, shop, "admin_sales", order["id"])
    assert final is not None and final["kind"] == "earned" and _by(final) == want, \
        "the reversed earning is not counted again"
    assert len(final["holders"]) == 2


async def test_each_reader_sees_only_the_holders_the_ledger_shows_them(
        client: httpx.AsyncClient, shop: Shop, ruled: list[str], sessions: Sessions) -> None:
    """Rule 5, EC-7: the field officer owner sees only their own; the district manager
    both; the dealer only its own, before and after dispatch."""
    await rewards._rule(client, shop, ruled, holder="partner", points=2, per_amount="100")
    await rewards._rule(client, shop, ruled, holder="staff", points=1, per_amount="500")
    order = await endpoints._approve_all(client, shop, await _submitted(client, shop))
    dealer = Caller(shop.ids["dealer"], None, shop.partner,
                    scopes={"sales_orders": "partner_subtree", "rewards": "partner_subtree",
                            "dispatch": "partner_subtree"}, user_type="partner_user")

    async def dealer_sees(kind: str) -> set[str]:
        s = await rewards._as_db(sessions, shop.ids["dealer"])
        try:
            got = await order_points.order_points(
                s, dealer, order_id=order["id"], status="approved" if kind == "expected" else "dispatched",
                order_type="commercial", partner_id=shop.partner, owner_user_id=shop.ids["field_officer"],
                dispatches=[])
        finally:
            await s.rollback()
            await s.close()
        assert got is not None and got.kind == kind
        return {h.holder for h in got.holders}

    # EC-8: an owner who is a partner user gets no staff points, even for a global reader
    admin = Caller(shop.ids["admin_sales"], None, None, scopes={"rewards": "global", "users": "global"})
    s = await rewards._as_db(sessions, shop.ids["admin_sales"])
    try:
        got = await order_points.order_points(
            s, admin, order_id=order["id"], status="approved", order_type="commercial",
            partner_id=shop.partner, owner_user_id=shop.ids["dealer"], dispatches=[])
    finally:
        await s.rollback()
        await s.close()
    assert got is not None and [h.holder for h in got.holders] == ["partner"]

    for phase in ("expected", "earned"):
        if phase == "earned":
            await schemes._dispatch_all(client, shop, order)
        fo = await _points(client, shop, "field_officer", order["id"])
        dm = await _points(client, shop, "district_manager", order["id"])
        assert fo is not None and fo["kind"] == phase and set(_by(fo)) == {"staff"}, phase
        assert dm is not None and set(_by(dm)) == {"partner", "staff"}, phase
        assert await dealer_sees(phase) == {"partner"}, phase


async def test_a_manager_who_cannot_read_the_partner_sees_only_the_staff_points(
        client: httpx.AsyncClient, shop: Shop, ruled: list[str], sessions: Sessions) -> None:
    """Rule 5, the negative case: the district manager reads the order but not a dealer
    moved out of their area; the dealer's points and name stay hidden."""
    await rewards._rule(client, shop, ruled, holder="partner", points=2, per_amount="100")
    await rewards._rule(client, shop, ruled, holder="staff", points=1, per_amount="500")
    order = await endpoints._approve_all(client, shop, await _submitted(client, shop))
    c = sessions()
    far = str((await c.execute(text(
        "INSERT INTO territory (level, name, parent_id) SELECT 'district', :n, parent_id FROM territory "
        "WHERE id = CAST(:d AS uuid) RETURNING id"), {"n": f"Far {uuid.uuid4().hex[:6]}", "d": shop.district})).scalar_one())
    await c.execute(text("UPDATE channel_partner SET territory_id = CAST(:t AS uuid) WHERE id = CAST(:p AS uuid)"),
                    {"t": far, "p": shop.partner})
    await c.commit()
    await c.close()
    try:
        dm = await _points(client, shop, "district_manager", order["id"])
        assert dm is not None and set(_by(dm)) == {"staff"}
        await schemes._dispatch_all(client, shop, order)
        dm = await _points(client, shop, "district_manager", order["id"])
        assert dm is not None and dm["kind"] == "earned" and set(_by(dm)) == {"staff"}
        admin = await _points(client, shop, "admin_sales", order["id"])
        assert admin is not None and set(_by(admin)) == {"partner", "staff"}
    finally:
        c = sessions()
        await c.execute(text("UPDATE channel_partner SET territory_id = CAST(:t AS uuid) WHERE id = CAST(:p AS uuid)"),
                        {"t": shop.district, "p": shop.partner})
        await c.execute(text("DELETE FROM territory WHERE id = CAST(:t AS uuid)"), {"t": far})
        await c.commit()
        await c.close()


async def test_closed_short_with_nothing_sent_is_earned_with_no_holders(
        client: httpx.AsyncClient, shop: Shop, ruled: list[str]) -> None:
    """EC-3 and EC-9: the trigger earns nothing when nothing was sent."""
    await rewards._rule(client, shop, ruled, holder="partner", points=2, per_amount="100")
    order = await endpoints._approve_all(client, shop, await _submitted(client, shop))
    hd = await endpoints._as(client, shop, "dispatch_manager")
    r = await client.post(f"{V1}/orders/{order['id']}/close-short", json={"remark": "Stopped"},
                          headers={**hd, **_key()})
    assert r.status_code == 200 and r.json()["data"]["status"] == "closed_short", r.text
    assert r.json()["data"]["points"] is None, "the dispatch manager holds no rewards.view"
    p = await _points(client, shop, "admin_sales", order["id"])
    assert p == {"kind": "earned", "holders": [], "as_of": None}


async def test_a_huge_rule_is_capped_and_a_draft_shows_nothing(
        client: httpx.AsyncClient, shop: Shop, ruled: list[str]) -> None:
    """EC-5: past int4 and JavaScript's safe range, the estimate stops at the cap, per holder."""
    await rewards._rule(client, shop, ruled, holder="partner", points=1000000, per_amount="0.01")
    await rewards._rule(client, shop, ruled, holder="partner", points=1000000, per_amount="0.01")
    await rewards._rule(client, shop, ruled, holder="staff", points=1, per_amount="500")
    draft = await schemes._order(client, shop, schemes._with_partner(shop))
    assert await _points(client, shop, "admin_sales", draft["id"]) is None
    await schemes._submit(client, shop, draft["id"])
    p = await _points(client, shop, "admin_sales", draft["id"])
    assert p is not None and _by(p) == {"partner": order_points.CAP,
                                        "staff": _expected(_line_sum(draft), "500", 1)}


async def test_rule_dates_are_read_from_the_india_clock_inclusive(
        client: httpx.AsyncClient, shop: Shop, ruled: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """EC-6, R-2: the date comes from the service's India clock, and is inclusive. The
    clock is moved 30 days on: a rule ending on that day counts, one ending today or
    starting the day after does not."""
    day = today_ist() + dt.timedelta(days=30)
    monkeypatch.setattr(order_points, "today_ist", lambda: day)
    await rewards._rule(client, shop, ruled, holder="partner", points=1, per_amount="100",
                        valid_from="2020-01-01", valid_to=day.isoformat())
    await rewards._rule(client, shop, ruled, holder="partner", points=50, per_amount="100",
                        valid_from="2020-01-01", valid_to=today_ist().isoformat())
    await rewards._rule(client, shop, ruled, holder="partner", points=70, per_amount="100",
                        valid_from=(day + dt.timedelta(days=1)).isoformat())
    order = await _submitted(client, shop)
    p = await _points(client, shop, "admin_sales", order["id"])
    assert p is not None and p["as_of"] == day.isoformat()
    assert _by(p) == {"partner": _expected(_line_sum(order), "100", 1)}


class _NoDb:
    async def execute(self, *_a: Any, **_k: Any) -> Any:
        raise AssertionError("no query expected")


@pytest.mark.parametrize(("order_type", "status", "scopes"), [
    ("subsidised", "submitted", {"rewards": "global"}),
    ("sample", "dispatched", {"rewards": "global"}),
    ("export", "approved", {"rewards": "global"}),
    ("commercial", "draft", {"rewards": "global"}),
    ("commercial", "cancelled", {"rewards": "global"}),
    ("commercial", "submitted", {"sales_orders": "global"}),
    ("industrial", "dispatched", {}),
])
async def test_the_gate_answers_null_without_a_query(order_type: str, status: str, scopes: dict[str, str]) -> None:
    """Rule 1, EC-1, EC-11: other types, draft, cancelled, no rewards.view."""
    caller = Caller("00000000-0000-0000-0000-000000000001", None, None, scopes=scopes)
    got = await order_points.order_points(
        _NoDb(), caller, order_id="x", status=status, order_type=order_type,  # type: ignore[arg-type]
        partner_id=None, owner_user_id=None, dispatches=[])
    assert got is None
