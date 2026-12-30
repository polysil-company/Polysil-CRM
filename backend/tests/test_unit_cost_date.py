"""FS-119: which date each master is read on. No database."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace
from typing import Any

import pytest

from api.errors import NotFoundError, ValidationFailed
from api.schemas.subsidy import CalculateRequest
from api.services import subsidy as service

DAY, COST = dt.date(2026, 12, 30), dt.date(2026, 6, 13)


def _row(cap_mode: str = "ggrc", shape: str = "area_lookup_1d") -> Any:
    class Row(SimpleNamespace):
        def __getitem__(self, i: int) -> str:
            return "scheme"
    return Row(jantri_variant=shape, cap_mode=cap_mode, quantity_source="area_matrix")


async def test_only_the_unit_cost_tables_read_the_chosen_date(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """GGRC's two tables move together; every other master stays."""
    read: dict[str, dt.date] = {}

    async def system(*a: Any) -> Any:
        return _row()

    async def matrix(db: Any, scheme: str, system: str, variant: str, as_of: dt.date) -> Any:
        read[variant] = as_of
        return variant, 1, [(None, 1, 100)], COST

    def reader(name: str) -> Any:
        async def got(*a: Any) -> Any:
            read[name] = a[-1]
            if name == "rates":
                raise LookupError("the last read")
            return ({}, "id", ()) if name == "quantities" else {}
        return got

    monkeypatch.setattr(service, "_system_row", system)
    monkeypatch.setattr(service, "_matrix", matrix)
    monkeypatch.setattr(service, "missing_quantity_rows", lambda *a, **k: [])
    others = ("categories", "crop_spacings", "parameters", "quantities", "rates")
    for name in others:
        monkeypatch.setattr(service, f"_{name}", reader(name))
    with pytest.raises(LookupError):
        await service._resolve(None, "GGRC", "sprinkler", DAY, COST)  # type: ignore[arg-type]
    assert read == {"regular": COST, "seven_year": COST} | dict.fromkeys(others, DAY)


JUNE, DEC = dt.date(2026, 6, 13), dt.date(2026, 12, 29)
Table = tuple[str, dt.date, dt.date | None]


@pytest.mark.parametrize(("cap_mode", "tables", "bad", "want"), [
    # only the 7-year table is revised: both days have the two tables
    ("ggrc", [("regular", JUNE, None), ("seven_year", JUNE, DEC), ("seven_year", DEC, None)], None,
     [(DEC, True, ["seven_year"]), (JUNE, False, ["regular", "seven_year"])]),
    # the 7-year table came later than the regular one: the first day cannot calculate
    ("ggrc", [("regular", JUNE, None), ("seven_year", DEC, None)], None,
     [(DEC, True, ["seven_year"])]),
    # ended, with none in its place
    ("ggrc", [("regular", JUNE, None), ("seven_year", JUNE, DEC)], None,
     [(JUNE, False, ["regular", "seven_year"])]),
    # a badly shaped revision is not offered
    ("ggrc", [("regular", JUNE, None), ("seven_year", JUNE, DEC), ("seven_year", DEC, None)], DEC,
     [(JUNE, False, ["regular", "seven_year"])]),
    ("incl_gst", [("regular", JUNE, DEC), ("regular", DEC, None)], None,
     [(DEC, True, ["regular"]), (JUNE, False, ["regular"])]),
])
async def test_the_dates_listed_are_those_that_calculate(
        cap_mode: str, tables: list[Table], bad: dt.date | None, want: list[Any],
        monkeypatch: pytest.MonkeyPatch) -> None:
    async def system(*a: Any) -> Any:
        return _row(cap_mode)

    async def matrix(db: Any, scheme: str, system: str, variant: str, as_of: dt.date) -> Any:
        return "id", 2 if as_of == bad else 1, [(None, 1, 100)], as_of

    class Db:
        async def execute(self, sql: Any, params: dict[str, Any]) -> Any:
            rows = [SimpleNamespace(variant=v, start=a, stop=b, source=None)
                    for v, a, b in tables if v in params["v"] and a <= params["d"]]
            return SimpleNamespace(all=lambda: sorted(rows, key=lambda t: t.variant))
    monkeypatch.setattr(service, "_system_row", system)
    monkeypatch.setattr(service, "_matrix", matrix)
    monkeypatch.setattr(service, "today_ist", lambda: DAY)
    got = await service.unit_cost_dates(Db(), "GGRC", "sprinkler")  # type: ignore[arg-type]
    assert [(d.date, d.current, [t.variant for t in d.tables]) for d in got] == \
        [(d.isoformat(), current, names) for d, current, names in want]


async def test_each_pair_of_dates_is_kept_apart_and_the_cache_is_bounded(
        monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolved(db: Any, scheme: str, system: str, as_of: dt.date, cost: dt.date) -> Any:
        return as_of, cost
    monkeypatch.setattr(service, "_resolve", resolved)
    service.clear_cache()
    try:
        for cost, want in ((None, DAY), (COST, COST), (None, DAY)):
            assert await service.resolve(None, "GGRC", "drip", DAY, cost) == (DAY, want)  # type: ignore[arg-type]
        for n in range(service.CACHE_MAX + 20):
            await service.resolve(None, "GGRC", "drip", DAY, COST - dt.timedelta(days=n))  # type: ignore[arg-type]
        assert len(service._CACHE) <= service.CACHE_MAX
    finally:
        service.clear_cache()


async def test_a_badly_shaped_table_names_the_date_only_when_it_was_chosen(
        monkeypatch: pytest.MonkeyPatch) -> None:
    async def system(*a: Any) -> Any:
        return _row()

    async def matrix(*a: Any) -> Any:
        return "id", 2, [(None, 1, 100)], COST
    monkeypatch.setattr(service, "_system_row", system)
    monkeypatch.setattr(service, "_matrix", matrix)
    monkeypatch.setattr(service, "today_ist", lambda: DAY)
    service.clear_cache()
    body: dict[str, Any] = {"system_type": "sprinkler",
                            "crops": [{"crop": "Cotton", "area": "1", "lateral_spacing": "1"}]}
    with pytest.raises(ValidationFailed) as chosen:
        await service.calculate(None, CalculateRequest(**body, unit_cost_as_of=COST))  # type: ignore[arg-type]
    assert "2-D" in (chosen.value.fields or {})["unit_cost_as_of"]
    with pytest.raises(NotFoundError):
        await service.calculate(None, CalculateRequest(**body))  # type: ignore[arg-type]
