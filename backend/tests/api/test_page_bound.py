"""A page number past any catalogue is a 422, not a bigint overflow (a 500 the
schema fuzzer found on GET /products)."""

# ruff: noqa: F811  (the fixture is imported from the module that defines it)

from __future__ import annotations

import httpx
import pytest

from tests.api.conftest import V1
from tests.api.test_order_endpoints import Shop, _as, shop  # noqa: F401  (the fixture)

pytestmark = pytest.mark.db


@pytest.mark.parametrize("path", ["/products", "/price-lists"])
async def test_a_huge_page_is_refused(client: httpx.AsyncClient, shop: Shop, path: str) -> None:
    h = await _as(client, shop, "admin_sales")
    r = await client.get(f"{V1}{path}", headers=h, params={"page": "104811045873349727"})
    assert r.status_code == 422, r.text
    r = await client.get(f"{V1}{path}", headers=h, params={"page": "100000"})
    assert r.status_code == 200, r.text
