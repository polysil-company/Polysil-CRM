# ruff: noqa: E501  (test data kept on one line)

"""FS-111: GET /usage over the real app. Only the usage key opens it, and a wrong key
never reaches the database."""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio

from api.config import get_settings
from api.deps import get_db_anon
from api.domain.usage import DayRow
from api.integrations import cache
from api.main import app
from api.routers import usage as router
from tests.api.conftest import V1

URL = f"{V1}/usage"
KEY = "usage_test-key"
AUTH = {"Authorization": f"Bearer {KEY}"}


@pytest_asyncio.fixture(autouse=True)
async def _on(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    monkeypatch.setattr(get_settings(), "usage_api_key_hashes", (hashlib.sha256(KEY.encode()).hexdigest(),))

    async def _under(*_a: Any) -> bool:
        return False
    monkeypatch.setattr(cache, "hit_rate_limit", _under)
    yield


@pytest.fixture
def no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    # the session itself, not the query: a wrong key must not take a connection
    async def _never() -> None:
        raise AssertionError("a database session was opened")
    monkeypatch.setitem(app.dependency_overrides, get_db_anon, _never)


@pytest.mark.parametrize("headers", [
    {}, {"Authorization": "Bearer "}, {"Authorization": "Bearer wrong"}, {"Authorization": f"Basic {KEY}"},
    {"Authorization": f"Bearer {hashlib.sha256(KEY.encode()).hexdigest()}"}])
async def test_anything_but_the_key_is_refused_before_the_database(
        client: httpx.AsyncClient, no_database: None, headers: dict[str, str]) -> None:
    r = await client.get(URL, headers=headers)
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_key"
    assert KEY not in r.text


async def test_the_key_in_the_address_is_not_read(client: httpx.AsyncClient, no_database: None) -> None:
    assert (await client.get(URL, params={"key": KEY, "token": KEY})).status_code == 401


async def test_with_no_key_set_the_address_does_not_exist(
        client: httpx.AsyncClient, no_database: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "usage_api_key_hashes", ())
    assert (await client.get(URL, headers=AUTH)).status_code == 404


async def test_too_many_calls_are_refused_even_with_the_key(
        client: httpx.AsyncClient, no_database: None, monkeypatch: pytest.MonkeyPatch) -> None:
    async def _over(key: str, limit: int, _window: dt.timedelta) -> bool:
        assert key.startswith("usage:ip:") and limit == 60
        return True
    monkeypatch.setattr(cache, "hit_rate_limit", _over)
    r = await client.get(URL, headers=AUTH)
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


@pytest.mark.db
@pytest.mark.parametrize("month", ["2026-13", "2026-1", "", "9999-12", "2026-12-01"])
async def test_a_bad_month_is_422(client: httpx.AsyncClient, month: str) -> None:
    r = await client.get(URL, headers=AUTH, params={"month": month})
    assert r.status_code == 422 and "month" in r.json()["error"]["fields"]


@pytest.mark.db
async def test_a_month_nobody_saved_is_zeros_from_the_real_function(client: httpx.AsyncClient) -> None:
    r = await client.get(URL, headers=AUTH, params={"month": "2099-01"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json()["data"] == {
        "month": "2099-01", "complete": False, "counted_to": None, "total_accounts": 0, "highest_accounts": 0,
        "active_users": 0, "peak_online": {"people": 0, "at": None},
        "by_type": [],
        "days": []}


@pytest.mark.db
async def test_the_limiter_being_down_does_not_close_it(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def _down(*_a: Any) -> bool:
        raise ConnectionError("redis")
    monkeypatch.setattr(cache, "hit_rate_limit", _down)
    assert (await client.get(URL, headers=AUTH, params={"month": "2099-01"})).status_code == 200
    assert (await client.get(URL, headers={"Authorization": "Bearer wrong"})).status_code == 401


async def test_the_answer_names_no_person_and_marks_a_part_month(monkeypatch: pytest.MonkeyPatch) -> None:
    class Rows:
        def all(self) -> list[DayRow]:
            at = dt.datetime(2026, 12, 1, 5, 15, tzinfo=dt.UTC)
            d = dt.date(2026, 12, 1)
            return [DayRow(d, "all", 56, 38, 38, 21, at), DayRow(d, "staff", 49, 34, 34, 20, at),
                    DayRow(d, "dealer", 7, 4, 4, 2, at)]

    class Db:
        async def execute(self, _sql: Any, args: dict[str, Any]) -> Rows:
            assert args == {"f": None}
            return Rows()
    out = (await router.service.month(Db(), None)).model_dump()     # type: ignore[arg-type]
    assert out == {
        "month": "2026-12", "complete": False, "counted_to": "2026-12-01", "total_accounts": 56,
        "highest_accounts": 56, "active_users": 38, "peak_online": {"people": 21, "at": "2026-12-01T05:15:00Z"},
        "by_type": [{"type": "staff", "total_accounts": 49, "active_users": 34}, {"type": "dealer", "total_accounts": 7, "active_users": 4}],
        "days": [{"date": "2026-12-01", "total_accounts": 56, "active_users": 38, "peak_online": 21}]}
