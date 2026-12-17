"""FS-106: each person's km per day, saved by the worker, and the visits and km report."""

# ruff: noqa: E501  (request bodies inline)

from __future__ import annotations

import asyncio
import csv
import datetime as dt
import io
import uuid
from collections.abc import AsyncIterator, Callable
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

import worker.jobs.tracking as job
from api.config import get_settings
from api.domain import tracking as domain
from api.services.clock import today_ist
from api.services.reports import _duty_minutes
from tests.api import test_order_endpoints as endpoints
from tests.api import test_rewards as rewards
from tests.api import test_tracking as trk
from tests.api.conftest import V1
from worker.jobs.outbox import enter_as_principal

pytestmark = pytest.mark.db

shop = endpoints.shop
Shop = endpoints.Shop
Sessions = Callable[[], AsyncSession]
URL = f"{V1}/reports/visits-km"


@pytest_asyncio.fixture(autouse=True)
async def _forget_days(shop: Shop, sessions: Sessions) -> AsyncIterator[None]:
    """Before test_tracking's own teardown (the points and duties) and the shop's."""
    yield
    s = sessions()
    try:
        people = list(shop.ids.values())
        for stmt in ("DELETE FROM tracking_day WHERE user_id = ANY(CAST(:p AS uuid[]))",
                     "DELETE FROM tracking_day_dirty WHERE user_id = ANY(CAST(:p AS uuid[]))"):
            await s.execute(text(stmt), {"p": people})
        await s.commit()
    finally:
        await s.close()


_forget_tracking = trk._forget_tracking


def _yesterday_at(hour: int, minute: int = 0) -> dt.datetime:
    d = today_ist() - dt.timedelta(days=1)
    return dt.datetime.combine(d, dt.time(hour, minute), tzinfo=domain.IST)


async def _yesterdays_drive(sessions: Sessions, shop: Shop, *, minutes: int = 30) -> str:
    """A duty from 09:00 to 17:00 IST yesterday and a drive north, written as the app's
    batch would land them: the points through location_point, so the trigger marks."""
    s = sessions()
    duty = str(uuid.uuid4())
    office = (await s.execute(text("SELECT org_unit_id FROM app_user WHERE id = CAST(:u AS uuid)"),
                              {"u": shop.ids["field_officer"]})).scalar_one()
    await s.execute(text(
        "INSERT INTO duty_session (id, user_id, org_unit_id, device_id, started_at, ended_at, end_reason) "
        "VALUES (CAST(:d AS uuid), CAST(:u AS uuid), :o, :dev, :a, :b, 'user')"),
        {"d": duty, "u": shop.ids["field_officer"], "o": office, "dev": trk.DEVICE,
         "a": _yesterday_at(9), "b": _yesterday_at(17)})
    await _points(s, shop, duty, office, [(_yesterday_at(10, m), 23.0 + 0.002 * m) for m in range(minutes)])
    await s.commit()
    await s.close()
    return duty


async def _points(s: AsyncSession, shop: Shop, duty: str, office: Any, fixes: list[tuple[dt.datetime, float]]) -> None:
    await s.execute(text(
        "INSERT INTO location_point (id, user_id, org_unit_id, duty_id, device_id, recorded_at, lat, lng, accuracy_m) "
        "SELECT gen_random_uuid(), CAST(:u AS uuid), :o, CAST(:d AS uuid), :dev, x.at, x.lat, 72.5714, 8 "
        "FROM unnest(CAST(:ats AS timestamptz[]), CAST(:lats AS numeric[])) AS x(at, lat)"),
        {"u": shop.ids["field_officer"], "o": office, "d": duty, "dev": trk.DEVICE,
         "ats": [a for a, _ in fixes], "lats": [Decimal(str(lat)) for _, lat in fixes]})


async def _mark(sessions: Sessions, shop: Shop) -> Any:
    s = sessions()
    try:
        return (await s.execute(text(
            "SELECT marked_xid::text FROM tracking_day_dirty WHERE user_id = CAST(:u AS uuid) AND day = :d"),
            {"u": shop.ids["field_officer"], "d": today_ist() - dt.timedelta(days=1)})).scalar_one_or_none()
    finally:
        await s.close()


def test_km_rounds_once_half_up() -> None:
    """EC-13: one helper for the route and the saved day."""
    assert domain.km(1249.96) == Decimal("1.2")
    assert domain.km(1250.0) == Decimal("1.3")
    assert domain.km(0) == Decimal("0.0")


async def test_the_job_saves_the_routes_km_and_the_report_reads_it(
        client: httpx.AsyncClient, shop: Shop, sessions: Sessions) -> None:
    """Rules 1, 2, 4, 6: the trigger marks the day; the job saves the route's own km
    and clears the mark; the report adds today live; a field officer sees only
    themself; every look is logged with its range; no tracking, no report."""
    if dt.datetime.now(domain.IST).time() < dt.time(0, 30):
        pytest.skip("today's points would fall on yesterday")
    await _yesterdays_drive(sessions, shop)
    assert await _mark(sessions, shop) is not None, "the trigger marked yesterday"
    assert await job.tracking_day_km({}) >= 1
    assert await _mark(sessions, shop) is None, "cleared once saved"

    dm = await endpoints._as(client, shop, "district_manager")
    yesterday = (today_ist() - dt.timedelta(days=1)).isoformat()
    route = (await client.get(f"{V1}/tracking/users/{shop.ids['field_officer']}/route", headers=dm,
                              params={"date": yesterday})).json()["data"]
    s = sessions()
    saved = (await s.execute(text("SELECT km FROM tracking_day WHERE user_id = CAST(:u AS uuid) AND day = :d"),
                             {"u": shop.ids["field_officer"], "d": today_ist() - dt.timedelta(days=1)})).scalar_one()
    await s.close()
    assert str(saved) == route["distance_km"] and Decimal(route["distance_km"]) > 0

    fo = await endpoints._as(client, shop, "field_officer")
    duty = await trk._on_duty(client, fo)
    assert (await trk._batch(client, fo, [trk._pt(duty, m) for m in (20, 10, 1)])).status_code in (200, 201)

    live = (await client.get(f"{V1}/tracking/users/{shop.ids['field_officer']}/route", headers=dm,
                             params={"date": today_ist().isoformat()})).json()["data"]
    r = await client.get(URL, headers=dm, params={"from": yesterday, "to": today_ist().isoformat()})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    row = next(x for x in data["rows"] if x["user"]["id"] == shop.ids["field_officer"])
    km = Decimal(route["distance_km"]) + Decimal(live["distance_km"])
    assert (row["days_on_duty"], row["km_today_live"], row["visits"], row["days_without_km"]) == (2, True, 0, 0)
    assert Decimal(row["km"]) == km, "yesterday saved plus today live, each once"
    assert Decimal("9.0") <= Decimal(row["duty_hours"]) <= Decimal("9.3"), "8 h yesterday, about 1 h today"
    assert row["km_per_duty_day"] == str((km / 2).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP"))
    one = (await client.get(URL, headers=dm, params={"from": yesterday, "owner_id": shop.ids["field_officer"].upper()})).json()["data"]
    assert [x["user"]["id"] for x in one["rows"]] == [shop.ids["field_officer"]], "owner_id in capitals"

    mine = (await client.get(URL, headers=fo, params={"from": yesterday})).json()["data"]["rows"]
    assert [x["user"]["id"] for x in mine] == [shop.ids["field_officer"]]

    admin = await endpoints._as(client, shop, "admin_sales")
    log = (await client.get(f"{V1}/tracking/view-log", headers=admin,
                            params={"subject_user_id": shop.ids["field_officer"]})).json()["data"]
    seen = [x for x in log if x["what"] == "km_report" and x["viewer"]["id"] == shop.ids["district_manager"]]
    assert seen and seen[0]["viewed_date"] == yesterday and seen[0]["viewed_to"] == today_ist().isoformat()
    assert not [x for x in log if x["what"] == "km_report" and x["viewer"]["id"] == shop.ids["field_officer"]]

    r = await client.get(URL, headers=dm, params={"from": yesterday, "format": "csv"})
    head = next(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert "Km" in head and "Days with mock GPS" in head

    acc = await endpoints._as(client, shop, "account_manager")
    assert (await client.get(URL, headers=acc)).status_code == 403, "no tracking scope"


async def test_a_batch_landing_during_a_save_keeps_its_mark(shop: Shop, sessions: Sessions) -> None:
    """Plan review B-1: the save clears only the mark it read. A batch whose mark is
    rewritten while the save waits keeps it, and the next run counts its points."""
    duty = await _yesterdays_drive(sessions, shop, minutes=5)
    first = await _mark(sessions, shop)
    late = sessions()
    office = (await late.execute(text("SELECT org_unit_id FROM app_user WHERE id = CAST(:u AS uuid)"),
                                 {"u": shop.ids["field_officer"]})).scalar_one()
    await _points(late, shop, duty, office, [(_yesterday_at(15), 23.5)])   # holds the mark, uncommitted
    saver = sessions()

    async def save() -> None:
        await enter_as_principal(saver, get_settings())
        await saver.execute(text(
            "SELECT tracking_day_save(CAST(:u AS uuid), :d, NULL, 1.0, 5, 5, 0, CAST(CAST(:x AS text) AS xid8))"),
            {"u": shop.ids["field_officer"], "d": today_ist() - dt.timedelta(days=1), "x": first})
        await saver.commit()

    task = asyncio.create_task(save())
    await asyncio.sleep(1.5)
    assert not task.done(), "the save waits on the batch's mark"
    await late.commit()
    await task
    await late.close()
    await saver.close()
    after = await _mark(sessions, shop)
    assert after is not None and after != first, "the late batch's mark stays"
    await job.tracking_day_km({})
    s = sessions()
    n = (await s.execute(text("SELECT point_count FROM tracking_day WHERE user_id = CAST(:u AS uuid) AND day = :d"),
                         {"u": shop.ids["field_officer"], "d": today_ist() - dt.timedelta(days=1)})).scalar_one()
    await s.close()
    assert n == 6, "the next run counted the late point"


async def test_only_the_system_writes_and_a_day_never_shrinks(shop: Shop, sessions: Sessions) -> None:
    """EC-1, EC-8: the definers refuse a person; app_role cannot read the queue; a save
    with fewer points keeps the row but clears its mark."""
    duty = await _yesterdays_drive(sessions, shop, minutes=8)
    await job.tracking_day_km({})
    for call in ("SELECT * FROM tracking_day_take(CURRENT_DATE)",
                 "SELECT * FROM tracking_day_points(ARRAY[gen_random_uuid()], CURRENT_DATE)",
                 "SELECT tracking_day_save(gen_random_uuid(), CURRENT_DATE, NULL, 1, 1, 1, 0, pg_current_xact_id())"):
        s = await rewards._as_db(sessions, shop.ids["admin_sales"])
        try:
            with pytest.raises(DBAPIError, match=r"42501|system only"):
                await s.execute(text(call))
        finally:
            await s.rollback()
            await s.close()
    s = await rewards._as_db(sessions, shop.ids["admin_sales"])
    try:
        with pytest.raises(DBAPIError, match=r"42501|permission denied"):
            await s.execute(text("SELECT count(*) FROM tracking_day_dirty"))
    finally:
        await s.rollback()
        await s.close()
    # a mark made the real way: one more point, so the trigger writes it
    day = today_ist() - dt.timedelta(days=1)
    u = {"u": shop.ids["field_officer"], "d": day}
    s = sessions()
    office = (await s.execute(text("SELECT org_unit_id FROM app_user WHERE id = CAST(:u AS uuid)"), u)).scalar_one()
    await _points(s, shop, duty, office, [(_yesterday_at(16), 23.9)])
    await s.commit()
    xid = (await s.execute(text("SELECT marked_xid::text FROM tracking_day_dirty WHERE user_id = CAST(:u AS uuid) AND day = :d"),
                           u)).scalar_one()
    await s.commit()
    await enter_as_principal(s, get_settings())
    kept = (await s.execute(text("SELECT tracking_day_save(CAST(:u AS uuid), :d, NULL, 0.1, 2, 2, 0, CAST(CAST(:x AS text) AS xid8))"),
                            {**u, "x": xid})).scalar_one()
    await s.commit()
    await s.close()
    s = sessions()
    row = (await s.execute(text("SELECT point_count FROM tracking_day WHERE user_id = CAST(:u AS uuid) AND day = :d"), u)).scalar_one()
    left = (await s.execute(text("SELECT count(*) FROM tracking_day_dirty WHERE user_id = CAST(:u AS uuid) AND day = :d"),
                            u)).scalar_one()
    await s.close()
    assert (kept, row, left) == (False, 8, 0)


async def _elsewhere(sessions: Sessions, points: int) -> tuple[str, str]:
    """A field officer in an office outside the shop's, on duty yesterday with points."""
    s = sessions()
    tag = uuid.uuid4().hex[:8]
    office = str((await s.execute(text(
        "INSERT INTO org_unit (name, role_level) VALUES (:n, 1) RETURNING id"), {"n": f"km_{tag}"})).scalar_one())
    user = str((await s.execute(text(
        "INSERT INTO app_user (user_type, email, password_hash, full_name, role_id, org_unit_id) "
        "SELECT 'staff', :e, 'x', 'Km Elsewhere', r.id, CAST(:o AS uuid) FROM role r WHERE r.code = 'field_officer' "
        "RETURNING id"), {"e": f"km_{tag}@jobs.in", "o": office})).scalar_one())
    duty = str(uuid.uuid4())
    await s.execute(text(
        "INSERT INTO duty_session (id, user_id, org_unit_id, device_id, started_at, ended_at, end_reason) "
        "VALUES (CAST(:d AS uuid), CAST(:u AS uuid), CAST(:o AS uuid), :dev, :a, :b, 'user')"),
        {"d": duty, "u": user, "o": office, "dev": trk.DEVICE, "a": _yesterday_at(9), "b": _yesterday_at(17)})
    await s.execute(text(
        "INSERT INTO location_point (id, user_id, org_unit_id, duty_id, device_id, recorded_at, lat, lng, accuracy_m) "
        "SELECT gen_random_uuid(), CAST(:u AS uuid), CAST(:o AS uuid), CAST(:d AS uuid), :dev, x.at, 21.0 + x.n * 0.002, 72.5, 8 "
        "FROM (SELECT CAST(:t AS timestamptz) + n * interval '1 minute' AS at, n FROM generate_series(0, :k - 1) n) x"),
        {"u": user, "o": office, "d": duty, "dev": trk.DEVICE, "t": _yesterday_at(11), "k": points})
    await s.commit()
    await s.close()
    return user, office


async def _drop(sessions: Sessions, user: str, office: str) -> None:
    s = sessions()
    for stmt in ("DELETE FROM tracking_view_log WHERE subject_user_id = CAST(:u AS uuid)",
                 "DELETE FROM tracking_day WHERE user_id = CAST(:u AS uuid)",
                 "DELETE FROM location_point WHERE user_id = CAST(:u AS uuid)",
                 "DELETE FROM duty_session WHERE user_id = CAST(:u AS uuid)",
                 "DELETE FROM app_user WHERE id = CAST(:u AS uuid)",
                 "DELETE FROM org_unit WHERE id = CAST(:o AS uuid)"):
        await s.execute(text(stmt), {"u": user, "o": office})
    await s.commit()
    await s.close()


async def test_one_failing_day_does_not_stop_the_others(
        shop: Shop, sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    """Code review CR-1: a save that raises for one person leaves their mark and the
    rest are saved; the next run saves them."""
    await _yesterdays_drive(sessions, shop, minutes=30)
    user, office = await _elsewhere(sessions, 7)
    try:
        real = domain.distance_m

        def flaky(fixes: Any) -> float:
            if len(fixes) == 7:
                raise RuntimeError("boom")
            return real(fixes)

        monkeypatch.setattr(job.domain, "distance_m", flaky)
        await job.tracking_day_km({})
        assert await _mark(sessions, shop) is None, "the shop's officer was saved"
        s = sessions()
        q = text("SELECT count(*) FROM tracking_day_dirty WHERE user_id = CAST(:u AS uuid)")
        assert (await s.execute(q, {"u": user})).scalar_one() == 1, "the failed mark stays"
        await s.close()
        monkeypatch.setattr(job.domain, "distance_m", real)
        await job.tracking_day_km({})
        s = sessions()
        assert (await s.execute(q, {"u": user})).scalar_one() == 0
        await s.close()
    finally:
        await _drop(sessions, user, office)


async def test_another_offices_tracker_stays_hidden(client: httpx.AsyncClient, shop: Shop,
                                                    sessions: Sessions) -> None:
    """Code review CR-2, rule 6: a tracker in another office, with a saved day and a
    duty, is not in the district manager's report and gets no name from
    people_names(); a dealer given tracking.view still gets no name; the admin sees
    them."""
    user, office = await _elsewhere(sessions, 5)
    try:
        await job.tracking_day_km({})
        yesterday = (today_ist() - dt.timedelta(days=1)).isoformat()
        dm = await endpoints._as(client, shop, "district_manager")
        rows = (await client.get(URL, headers=dm, params={"from": yesterday})).json()["data"]["rows"]
        assert user not in [x["user"]["id"] for x in rows]
        admin = await endpoints._as(client, shop, "admin_sales")
        rows = (await client.get(URL, headers=admin, params={"from": yesterday})).json()["data"]["rows"]
        assert user in [x["user"]["id"] for x in rows], "the positive: the admin sees them"

        s = await rewards._as_db(sessions, shop.ids["district_manager"])
        try:
            got = (await s.execute(text("SELECT id FROM people_names(CAST(:i AS uuid[]))"), {"i": [user]})).all()
            n = (await s.execute(text("SELECT count(*) FROM tracking_day WHERE user_id = CAST(:u AS uuid)"),
                                 {"u": user})).scalar_one()
        finally:
            await s.rollback()
            await s.close()
        assert (got, n) == ([], 0)

        s = sessions()
        try:
            await s.execute(text(
                "INSERT INTO role_permission (role_id, module, action, scope) "
                "SELECT role_id, 'tracking', 'view', 'global' FROM app_user WHERE id = CAST(:d AS uuid)"),
                {"d": shop.ids["dealer"]})
            await s.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": shop.ids["dealer"]})
            await rewards.enter_role(s, "app_role")
            got = (await s.execute(text("SELECT id FROM people_names(CAST(:i AS uuid[]))"), {"i": [user]})).all()
        finally:
            await s.rollback()   # the grant goes with it
            await s.close()
        assert got == [], "a partner never learns a tracker's name"
    finally:
        await _drop(sessions, user, office)


def test_duty_minutes_split_at_ist_midnight_and_clip() -> None:
    """CR-7: across midnight, an open duty to now, a duty from before the range."""
    d = dt.date(2026, 12, 1)
    at = lambda day, h, m=0: dt.datetime.combine(day, dt.time(h, m), tzinfo=domain.IST)  # noqa: E731
    lo, hi = domain.day_bounds(d)[0], domain.day_bounds(d + dt.timedelta(days=2))[0]
    now = at(d + dt.timedelta(days=1), 10)
    rows = [SimpleNamespace(user_id="a", started_at=at(d, 23), ended_at=at(d + dt.timedelta(days=1), 1)),
            SimpleNamespace(user_id="b", started_at=at(d + dt.timedelta(days=1), 8), ended_at=None),
            SimpleNamespace(user_id="c", started_at=at(d - dt.timedelta(days=1), 20), ended_at=at(d, 2))]
    got = _duty_minutes(rows, lo, hi, now)
    assert dict(got["a"]) == {d: 60, d + dt.timedelta(days=1): 60}
    assert dict(got["b"]) == {d + dt.timedelta(days=1): 120}
    assert dict(got["c"]) == {d: 120}, "clipped to the range's start"
