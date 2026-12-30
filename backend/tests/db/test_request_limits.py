"""ISS-256 and ISS-258: what `get_db` sets beside the claim. JIT is off, a read has a
time limit, an idle transaction has one, and none of it outlives the transaction."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import get_settings
from api.deps import DbSession
from api.errors import db_error_handler
from tests.conftest import Staff
from tests.db.test_claim_leak_through_deps import _token

pytestmark = [pytest.mark.db]

ROUNDS = 6
READ = ("SELECT current_setting('jit') AS jit, current_setting('statement_timeout') AS read, "
        "current_setting('idle_in_transaction_session_timeout') AS idle")


def _probe_app() -> FastAPI:
    app = FastAPI()
    app.add_exception_handler(DBAPIError, db_error_handler)

    @app.get("/limits")
    @app.post("/limits")
    async def limits(db: DbSession) -> dict[str, str]:
        return dict((await db.execute(text(READ))).one()._mapping)

    @app.get("/slow")
    async def slow(db: DbSession) -> dict[str, bool]:
        await db.execute(text("SELECT pg_sleep(5)"))
        return {"finished": True}

    return app


@pytest_asyncio.fixture
async def probe() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_probe_app()), base_url="http://probe"
    ) as c:
        yield c


@pytest_asyncio.fixture
async def auth(staff: Staff, sessions: Callable[[], AsyncSession]) -> dict[str, str]:
    return {"Authorization": f"Bearer {await _token(staff, sessions)}"}


async def test_a_read_has_a_time_limit_and_a_write_does_not(
        probe: httpx.AsyncClient, auth: dict[str, str]) -> None:
    """A write keeps the client's 120 s: an import applies thousands of rows at once."""
    assert (await probe.get("/limits", headers=auth)).json() == {
        "jit": "off", "read": "30s", "idle": "2min"}
    assert (await probe.post("/limits", headers=auth)).json() == {
        "jit": "off", "read": "0", "idle": "2min"}


async def test_the_limits_do_not_leak_into_the_next_transaction(
        probe: httpx.AsyncClient, auth: dict[str, str],
        sessions: Callable[[], AsyncSession]) -> None:
    """The worker shares the pool, and its jobs may run longer than a request."""
    plain = sessions()
    before = tuple((await plain.execute(text(READ))).one())
    await plain.rollback()
    for _ in range(ROUNDS):
        assert (await probe.get("/limits", headers=auth)).json()["read"] == "30s"
        plain = sessions()
        assert tuple((await plain.execute(text(READ))).one()) == before
        await plain.rollback()


async def test_a_read_past_the_limit_is_a_503_not_a_500(
        probe: httpx.AsyncClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "db_read_timeout", 1.0)
    r = await probe.get("/slow", headers=auth)
    assert r.status_code == 503, r.text
    assert r.json()["error"]["code"] == "query_timeout"
