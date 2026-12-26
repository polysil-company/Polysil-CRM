"""FS-114 to FS-116: the printed state sheets (Gujarat, UP, Rajasthan), from a subsidy application and from a quotation.
The rows and the page are in tests/domain/test_*_print.py; here is who may print
what, and what the record adds to the page."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import datetime as dt
import html
import json
from collections.abc import AsyncIterator, Callable
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api import pdf
from api.domain.subsidy.ggrc_print import Rates
from api.errors import ForbiddenError
from api.pdf import renderer_available
from api.schemas.subsidy import CalculateRequest
from api.services import ggrc_print
from api.services.clock import today_ist
from tests.api import test_order_endpoints as endpoints
from tests.api import test_subsidy_applications as apps_t
from tests.api.conftest import _key
from tests.api.test_dispatch_report import partner_headers
from tests.api.test_subsidised_quotations import Q, _put, _quotation, _sent_with_block
from tests.api.test_subsidy_applications import APPS, Office, _app, _as, _code
from tests.domain import test_rj_print as rj_t
from tests.domain import test_up_print as up_t

pytestmark = pytest.mark.db

shop = endpoints.shop
office = apps_t.office
fake_engine = apps_t.fake_engine
Sessions = Callable[[], AsyncSession]


def _settings(monkeypatch: pytest.MonkeyPatch, renderer: str) -> None:
    monkeypatch.setattr(ggrc_print, "get_settings", lambda: type("S", (), {"pdf_renderer": renderer})())


@pytest.fixture(autouse=True)
def as_html(monkeypatch: pytest.MonkeyPatch) -> None:
    _settings(monkeypatch, "html")


async def _get(client: httpx.AsyncClient, h: dict[str, str], path: str, **params: str) -> httpx.Response:
    return await client.get(f"{path}/subsidy-quotation.pdf", headers=h, params=params)


async def _sql(sessions: Sessions, statement: str, **values: Any) -> None:
    s = sessions()
    try:
        await s.execute(text(statement), values)
        await s.commit()
    finally:
        await s.close()


async def test_an_application_prints_with_its_own_details(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    path = f"{APPS}/{app['id']}"
    r = await _get(client, fo, path)
    assert r.status_code == 200, r.text
    name = "GGRC-Quotation-" + app["application_no"].replace("/", "-")
    assert r.headers["content-disposition"] == f'attachment; filename="{name}.html"'
    page = r.text
    for word in ("Rameshbhai Patel", "Anand", "112/2", "15-06-2020", app["application_no"], "Small Farmer",
                 "Cotton", "Screen filter", "16 mm lateral",
                 "95,000.75", "70,000.50", "17,500.25"):
        assert word in page, word
    # the stub's calculation is of 2020, before the scheme's percentages begin (rule 5)
    assert "<td>CGST</td>" in page and "CGST @" not in page
    # the first address answers the same (FS-115)
    assert (await client.get(f"{path}/ggrc-quotation.pdf", headers=fo)).text == page
    # a district-level place prints no taluka
    assert f'<td class="k">Taluka</td><td></td><td class="k">District</td><td>{app["territory"]["name"]}' in page
    assert 'class="mark"' not in page

    assert "<h1>Quotation A</h1>" not in (await _get(client, fo, path, part="summary")).text
    assert "Quotation Summary" not in (await _get(client, fo, path, part="quotation-a")).text
    assert (await _get(client, fo, path, part="other")).status_code == 422

    stranger = await _as(client, office, "stranger")                       # no territory
    assert (await _get(client, stranger, path)).status_code == 404
    dealer = await partner_headers(sessions, office.shop.ids["dealer"])
    assert (await _get(client, dealer, path)).status_code == 403


async def test_the_service_refuses_a_partner_by_itself() -> None:
    """No partner role holds the subsidy module today; one that did is still refused,
    before any read (code review F-6)."""
    partner: Any = SimpleNamespace(partner_id="p")
    nothing: Any = None
    for call in (ggrc_print.for_application, ggrc_print.for_quotation):
        with pytest.raises(ForbiddenError):
            await call(nothing, partner, "x", "all")


async def test_a_cancelled_application_is_marked_and_another_scheme_refused(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    path = f"{APPS}/{app['id']}"
    sc = await _as(client, office, "state_coordinator")
    r = await client.post(f"{path}/cancel", headers={**sc, **_key()}, json={"reason": "Farmer withdrew"})
    assert r.status_code == 200, r.text
    assert '<div class="mark">CANCELLED</div>' in (await _get(client, fo, path)).text
    # the stored calculation without a total: named, not a 500
    await _sql(sessions, "UPDATE subsidy_application SET calculation = calculation - 'total' "
                         "WHERE id = CAST(:a AS uuid)", a=app["id"])
    r = await _get(client, fo, path)
    assert r.status_code == 422 and _code(r) == "calculation_incomplete", r.text


async def test_a_quotation_prints_its_subsidy_and_its_applications_details(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)
    path = f"{Q}/{q['id']}"
    r = await _get(client, fo, path)
    assert r.status_code == 422 and _code(r) == "subsidy_missing", r.text
    assert (await _put(client, fo, q["id"], office)).status_code == 200
    r = await _get(client, fo, path)
    assert r.status_code == 200, r.text
    assert '<div class="mark">DRAFT</div>' in r.text and "item total can differ" in r.text
    assert "The quotation's prices are of" not in r.text.replace("&#39;", "'")      # one date
    assert r.headers["content-disposition"].endswith(f'-v{q["version"]}.html"')
    assert "112/2" not in r.text

    # the lead's application gives the registration and survey numbers
    app = (await client.post(APPS, headers={**fo, **_key()}, json={
        "lead_id": q["lead"]["id"], "category_code": "small_farmer", "calculation": apps_t._calc(office),
        "survey_no": "112/2"})).json()["data"]
    assert "112/2" in (await _get(client, fo, path)).text
    await _sql(sessions, "UPDATE subsidy_application SET survey_no = '9/9', reg_no = '2526-TEST-1' "
                         "WHERE id = CAST(:a AS uuid)", a=app["id"])
    page = (await _get(client, fo, path)).text
    assert "9/9" in page and "2526-TEST-1" in page

    # two dates
    await _sql(sessions, "UPDATE quotation SET price_effective_date = DATE '2020-06-20' "
                         "WHERE id = CAST(:q AS uuid)", q=q["id"])
    page = (await _get(client, fo, path)).text
    assert "calculated on 15-06-2020" in page and "prices are of 20-06-2020" in page


async def test_a_replaced_or_deleted_quotation(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    q = await _sent_with_block(client, office, fo)
    path = f"{Q}/{q['id']}"
    r = await client.post(f"{path}/revise", headers={**fo, **_key()},
                          json={"price_effective_date": endpoints.AS_OF})
    assert r.status_code == 201, r.text
    new = r.json()["data"]
    assert '<div class="mark">' not in (await _get(client, fo, path)).text      # still the live one
    r = await client.post(f"{Q}/{new['id']}/send", headers={**fo, **_key()}, json={"channel": "none"})
    assert r.status_code == 200, r.text
    assert f'<div class="mark">REPLACED BY v{new["version"]}</div>' in (await _get(client, fo, path)).text

    draft = await _quotation(client, office, fo)
    assert (await _put(client, fo, draft["id"], office)).status_code == 200
    await _sql(sessions, "UPDATE quotation SET deleted_at = now() WHERE id = CAST(:q AS uuid)", q=draft["id"])
    admin = await _as(client, office, "admin_sales")
    for h in (fo, admin):
        assert (await _get(client, h, f"{Q}/{draft['id']}")).status_code == 404


async def test_who_may_print_a_quotation(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    """GAP-698: the sheet lists the rate of every item, so a dealer is refused even on
    a quotation of their own."""
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)               # a draft: a sent one is locked
    assert (await _put(client, fo, q["id"], office)).status_code == 200
    path = f"{Q}/{q['id']}"
    stranger = await _as(client, office, "stranger")
    assert (await _get(client, stranger, path)).status_code == 404
    await _sql(sessions, "UPDATE quotation SET partner_id = CAST(:p AS uuid) WHERE id = CAST(:q AS uuid)",
               p=office.shop.partner, q=q["id"])
    dealer = await partner_headers(sessions, office.shop.ids["dealer"])
    assert (await client.get(path, headers=dealer)).status_code == 200     # theirs to open
    r = await _get(client, dealer, path)
    assert r.status_code == 403 and _code(r) == "insufficient_permission", r.text
    # another state's scheme
    await _sql(sessions, "UPDATE quotation_subsidy SET scheme_code = 'CG' WHERE quotation_id = CAST(:q AS uuid)",
               q=q["id"])
    r = await _get(client, fo, path)
    assert r.status_code == 422 and _code(r) == "print_not_for_scheme", r.text


@pytest_asyncio.fixture
async def up_scheme(sessions: Sessions) -> AsyncIterator[str]:
    """A UP scheme, when this database has none: a revised material rate and no other."""
    s = sessions()
    try:
        held = (await s.execute(text("SELECT id FROM subsidy_scheme WHERE code = 'UP'"))).scalar_one_or_none()
        sid: Any = held or (await s.execute(text(
            "INSERT INTO subsidy_scheme (code, name) VALUES ('UP', 'UP test') RETURNING id"))).scalar_one()
        await s.commit()
        yield str(sid)
        if held is None:
            await s.execute(text("UPDATE subsidy_application a SET scheme_id = g.id FROM subsidy_scheme g "
                                 "WHERE g.code = 'GGRC' AND a.scheme_id = CAST(:i AS uuid)"), {"i": sid})
            await s.execute(text("DELETE FROM subsidy_scheme WHERE id = CAST(:i AS uuid)"), {"i": sid})
            await s.commit()
    finally:
        await s.close()


async def test_up_prints_its_own_sheet_from_both_records(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions, up_scheme: str) -> None:
    request, calculation = up_t._stored(up_t._worked())
    held = {"r": json.dumps(request), "c": json.dumps(calculation)}
    fo = await _as(client, office, "field_officer")

    q = await _quotation(client, office, fo)
    assert (await _put(client, fo, q["id"], office)).status_code == 200
    await _sql(sessions, "UPDATE quotation_subsidy SET scheme_code = 'UP', category_code = 'small', "
                         "calculation_request = CAST(:r AS jsonb), calculation = CAST(:c AS jsonb) "
                         "WHERE quotation_id = CAST(:q AS uuid)", q=q["id"], **held)
    await _sql(sessions, "UPDATE quotation SET partner_id = CAST(:p AS uuid) WHERE id = CAST(:q AS uuid)",
               p=office.shop.partner, q=q["id"])
    r = await _get(client, fo, f"{Q}/{q['id']}")
    assert r.status_code == 200, r.text
    assert "UP-Quotation-" in r.headers["content-disposition"]
    assert (await client.get(f"{Q}/{q['id']}/ggrc-quotation.pdf", headers=fo)).text == r.text
    s = sessions()
    try:
        dealer: Any = (await s.execute(text("SELECT name FROM channel_partner WHERE id = CAST(:p AS uuid)"),
                                  {"p": office.shop.partner})).scalar_one()
    finally:
        await s.close()
    page = html.unescape(r.text)
    for word in ("Subsidy and Farmer Share Calculation", "GST @ 5%", "2,835.21", "48,727.54", "5,414.17",
                 f'Dealer Name</td><td colspan="3">{dealer}</td>', '<div class="mark">DRAFT</div>'):
        assert word in page, word
    assert "GGRC" not in page

    app = await _app(client, office, fo)
    await _sql(sessions, "UPDATE subsidy_application SET scheme_id = CAST(:s AS uuid), category_code = 'small', "
                         "calculation_request = CAST(:r AS jsonb), calculation = CAST(:c AS jsonb), "
                         "partner_id = NULL WHERE id = CAST(:a AS uuid)", s=up_scheme, a=app["id"], **held)
    r = await _get(client, fo, f"{APPS}/{app['id']}")
    assert r.status_code == 200, r.text
    assert "48,727.54" in r.text and '<td class="k">Dealer Name</td><td colspan="3"></td>' in r.text
    assert app["application_no"] in r.text and "Rameshbhai Patel" in r.text


async def test_rajasthan_prints_its_quotation_and_the_subsidy_it_holds(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    async def rates(*_: Any) -> Rates:             # this database may have no RJ scheme
        return rj_t.RATES
    monkeypatch.setattr(ggrc_print, "_rates", rates)
    small = rj_t._design(lines=[rj_t._line("Pipe", "10", "100", "carrier")])
    request, calculation = rj_t._stored(small)     # a subsidy of 42,012.95 on a cost of 5,775.63
    fo = await _as(client, office, "field_officer")
    q = await _quotation(client, office, fo)
    assert (await _put(client, fo, q["id"], office)).status_code == 200
    await _sql(sessions, "UPDATE quotation_subsidy SET scheme_code = 'RJ', category_code = 'others', "
                         "subsidy = 5775.63, farmer_share = 0, total_cost = 5775.63, flat_charge = 0, "
                         "calculation_request = CAST(:r AS jsonb), calculation = CAST(:c AS jsonb) "
                         "WHERE quotation_id = CAST(:q AS uuid)", q=q["id"], r=json.dumps(request),
               c=json.dumps(calculation))
    await _sql(sessions, "UPDATE quotation SET partner_id = CAST(:p AS uuid) WHERE id = CAST(:q AS uuid)",
               p=office.shop.partner, q=q["id"])
    r = await _get(client, fo, f"{Q}/{q['id']}")
    assert r.status_code == 200, r.text
    assert "RJ-Quotation-" in r.headers["content-disposition"]
    for word in ("<h1>QUOTATION</h1>", "Water carrier system", "42,013", '<div class="mark">DRAFT</div>',
                 "The quotation holds the subsidy to the cost: Rs. 5,776."):
        assert word in r.text, word
    assert '<td class="k">Dealer Name</td><td></td>' not in r.text

    s = sessions()
    try:
        scheme: Any = (await s.execute(text("SELECT id FROM subsidy_scheme WHERE code = 'RJ'"))).scalar_one_or_none()
        held = scheme is not None
        if not held:
            scheme = (await s.execute(text("INSERT INTO subsidy_scheme (code, name) VALUES ('RJ', 'RJ test') "
                                           "RETURNING id"))).scalar_one()
            await s.commit()
        app = await _app(client, office, fo)
        old: Any = (await s.execute(text("SELECT scheme_id FROM subsidy_application WHERE id = CAST(:a AS uuid)"),
                                    {"a": app["id"]})).scalar_one()
        await _sql(sessions, "UPDATE subsidy_application SET scheme_id = CAST(:s AS uuid), category_code = 'others', "
                             "calculation_request = CAST(:r AS jsonb), calculation = CAST(:c AS jsonb) "
                             "WHERE id = CAST(:a AS uuid)", s=str(scheme), a=app["id"], r=json.dumps(request),
                   c=json.dumps(calculation))
        try:
            r = await _get(client, fo, f"{APPS}/{app['id']}", part="summary")
            assert r.status_code == 200 and "42,013" in r.text, r.text
            assert "The quotation holds" not in r.text and app["application_no"] in r.text
        finally:
            await _sql(sessions, "UPDATE subsidy_application SET scheme_id = CAST(:s AS uuid) "
                                 "WHERE id = CAST(:a AS uuid)", s=str(old), a=app["id"])
            if not held:
                await _sql(sessions, "DELETE FROM subsidy_scheme WHERE id = CAST(:s AS uuid)", s=str(scheme))
    finally:
        await s.close()


async def test_a_section_is_stored_with_the_design_and_never_as_null(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        sessions: Sessions) -> None:
    fo = await _as(client, office, "field_officer")
    calc = apps_t._calc(office)
    kept = []
    for section in (None, "carrier"):
        body = json.loads(json.dumps(calc))
        if section:
            body["crops"][0]["lines"][0]["section"] = section
        lead = await apps_t._lead(client, office, fo)
        r = await client.post(APPS, headers={**fo, **_key()}, json={
            "lead_id": lead["id"], "category_code": "small_farmer", "calculation": body})
        assert r.status_code == 201, r.text
        app = r.json()["data"]
        s = sessions()
        try:
            kept.append((await s.execute(text(
                "SELECT calculation_request->'crops'->0->'lines'->0 FROM subsidy_application "
                "WHERE id = CAST(:a AS uuid)"), {"a": app["id"]})).scalar_one())
        finally:
            await s.close()
    assert "section" not in kept[0] and kept[1]["section"] == "carrier"
    body["crops"][0]["lines"][0]["section"] = "pump"
    r = await client.post("/api/v1/subsidy/calculate", headers=fo, json=body)
    assert r.status_code == 422 and "section" in r.text, r.text


async def test_a_state_reads_its_own_percentages(sessions: Sessions, up_scheme: str) -> None:
    """Never GGRC's: with no row of its own, the default its calculation used (FS-115)."""
    s = sessions()
    try:
        got = await ggrc_print._rates(s, "UP", "drip", dt.date(2020, 6, 15))
        assert got == Rates(Decimal("0.025"), Decimal("0.09"), Decimal(0), Decimal("0.004"), Decimal(0))
        await s.execute(text("INSERT INTO subsidy_parameter (scheme_id, key, value, unit, effective_from) "
                             "SELECT CAST(:i AS uuid), 'gst_material_half', 0.03, unit, DATE '2020-01-01' "
                             "FROM subsidy_parameter WHERE key = 'gst_material_half' LIMIT 1"), {"i": up_scheme})
        assert (await ggrc_print._rates(s, "UP", "drip", dt.date(2020, 6, 15))).material_half == Decimal("0.03")
        # RJ's one GST rate: the engine's default without a row, then its own
        sid: Any = (await s.execute(text("SELECT id FROM subsidy_scheme WHERE code = 'RJ'"))).scalar_one_or_none()
        if sid is None:
            sid = (await s.execute(text("INSERT INTO subsidy_scheme (code, name) VALUES ('RJ', 'RJ test') "
                                        "RETURNING id"))).scalar_one()
        assert (await ggrc_print._rates(s, "RJ", "drip", dt.date(2020, 6, 15))).gst == Decimal("0.05")
        await s.execute(text("INSERT INTO subsidy_parameter (scheme_id, key, value, unit, effective_from) "
                             "SELECT CAST(:i AS uuid), 'gst_inclusive_rate', 0.12, unit, DATE '2020-01-01' "
                             "FROM subsidy_parameter WHERE key = 'gst_material_half' LIMIT 1"), {"i": str(sid)})
        assert (await ggrc_print._rates(s, "RJ", "drip", dt.date(2020, 6, 15))).gst == Decimal("0.12")
    finally:
        await s.rollback()
        await s.close()


async def test_the_percentages_are_the_schemes_on_the_date(sessions: Sessions) -> None:
    s = sessions()
    try:
        now = await ggrc_print._rates(s, "GGRC", "drip", today_ist())
        assert (now.material_half, now.service_half, now.insurance, now.inspection) == (
            Decimal("0.025"), Decimal("0.09"), Decimal("0.0028"), Decimal("0.004"))
        assert (await ggrc_print._rates(s, "GGRC", "mini_sprinkler", today_ist())).inspection_floor == 200
        assert await ggrc_print._rates(s, "GGRC", "drip", dt.date(2020, 6, 15)) == Rates()
    finally:
        await s.rollback()
        await s.close()


async def test_a_taluka_and_a_village_print_with_the_places_above(sessions: Sessions) -> None:
    s = sessions()
    try:
        for level in ("taluka", "village"):
            got = (await s.execute(text("SELECT id, name FROM territory WHERE level = CAST(:l AS territory_level) "
                                        "AND deleted_at IS NULL ORDER BY id LIMIT 1"), {"l": level})).one_or_none()
            if got is None:
                continue
            place = await ggrc_print._places(s, got.id)
            assert place[level] == got.name and {"district", "state"} <= set(place), place
    finally:
        await s.rollback()
        await s.close()


async def test_a_third_pdf_waits_and_a_box_without_the_renderer_says_so(
        client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
        monkeypatch: pytest.MonkeyPatch) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    path = f"{APPS}/{app['id']}"
    _settings(monkeypatch, "weasyprint")
    monkeypatch.setattr(ggrc_print, "renderer_available", lambda: "no library")
    r = await _get(client, fo, path)
    assert r.status_code == 503 and _code(r) == "pdf_unavailable", r.text
    monkeypatch.setattr(ggrc_print, "renderer_available", lambda: None)
    held = 0
    while pdf.slots.acquire(blocking=False):
        held += 1
    try:
        r = await _get(client, fo, path)
        assert r.status_code == 503 and _code(r) == "busy", r.text
    finally:
        for _ in range(held):
            pdf.slots.release()


@pytest.mark.skipif(renderer_available() is not None, reason="WeasyPrint's libraries are not on this box")
async def test_a_real_pdf(client: httpx.AsyncClient, office: Office, fake_engine: list[CalculateRequest],
                          monkeypatch: pytest.MonkeyPatch) -> None:
    fo = await _as(client, office, "field_officer")
    app = await _app(client, office, fo)
    _settings(monkeypatch, "weasyprint")
    r = await _get(client, fo, f"{APPS}/{app['id']}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF"), r.status_code
    assert r.headers["content-type"] == "application/pdf"
