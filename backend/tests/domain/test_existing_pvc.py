"""FS-117: the farmer's existing PVC, typed per case, on a Rajasthan drip or mini sprinkler
design. The figures are made up; the scheme's tables are the public ones."""

# ruff: noqa: E501  (designs inline)

from __future__ import annotations

from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from api.domain.subsidy.types import (
    ComponentRate,
    CropInput,
    ExistingPipe,
    Line,
    QuotationInput,
    QuotationResult,
    SubsidyError,
)
from api.schemas.subsidy import CalculateRequest
from api.services.subsidy import _existing_pvc
from tests.domain import state_masters as sm

D = Decimal
SYSTEMS = {"drip": "1.5x0.30", "mini_sprinkler": "10x10"}
STANDARD = (ComponentRate("pvc_deduction", "63 mm", "Rs", D("5000"), 63),
            ComponentRate("pvc_deduction", "75 mm", "Rs", D("7000"), 75))
MODEL = "unit_cost_only"


def _run(system: str, pipes: tuple[ExistingPipe, ...] | None, *, pvc: bool = True,
         head: bool = False, standard: tuple[ComponentRate, ...] = STANDARD) -> QuotationResult:
    key = f"RJ/{system}"
    q = QuotationInput(
        system, (CropInput("Cotton", None, D(1), "", D("1.2"), (Line("Pipe", "M", D(10), D(9000)),)),),
        spacing_label=SYSTEMS[system], head_unit_existing=head, pvc_existing=pvc, existing_pvc=pipes)
    return sm.run(key, q, m=replace(sm.masters(key), component_rates=standard))


def _off(result: QuotationResult) -> Decimal:
    j = result.crops[0].jantri
    assert j.regular_for_cap == j.regular - j.deductions
    return j.deductions


@pytest.mark.parametrize("system", SYSTEMS)
def test_the_typed_pipes_replace_the_standard_figure(system: str) -> None:
    pipes = (ExistingPipe(63, D("30"), D("80")), ExistingPipe(63, D("10.5"), D("90.50")))
    typed = _run(system, pipes)
    assert _off(typed) == D("3350.25") and typed.warnings == ()
    assert _off(_run(system, pipes, head=True)) == D("11350.25")
    # the subsidy is the percent of what is left
    row = next(c for c in typed.crops[0].categories if c.code == "others")
    left = typed.crops[0].jantri.regular_for_cap
    assert row.money.subsidy == (left * D("0.7")).quantize(D("0.01"), ROUND_HALF_UP)
    # the standard's own quantities, typed, give the standard's figures
    same = _run(system, (ExistingPipe(63, D(50), D(100)), ExistingPipe(75, D(50), D(140))))
    assert same.crops[0].categories == _run(system, None).crops[0].categories


@pytest.mark.parametrize("system", SYSTEMS)
def test_a_design_without_the_table_takes_the_standard_figure_and_says_so(system: str) -> None:
    old = _run(system, None)
    assert _off(old) == D(12000)
    assert [w.split(":")[0] for w in old.warnings] == ["existing_pvc_standard"]
    assert "12000.00" in old.warnings[0]


def test_nothing_comes_off_unless_the_farmer_has_pvc() -> None:
    for pipes in (None, ()):
        result = _run("drip", pipes, pvc=False)
        assert _off(result) == 0 and result.warnings == ()


@pytest.mark.parametrize("pipes", [(), (ExistingPipe(63, D(0), D(0)),)])
def test_a_table_that_takes_nothing_off_is_refused(pipes: tuple[ExistingPipe, ...]) -> None:
    with pytest.raises(SubsidyError) as err:
        _run("drip", pipes)
    assert (err.value.code, err.value.field_path) == ("existing_pvc_empty", "existing_pvc")


def test_no_table_and_no_standard_figure_is_refused() -> None:
    with pytest.raises(SubsidyError) as err:
        _run("drip", None, standard=())
    assert (err.value.code, err.value.field_path) == ("existing_pvc_required", "existing_pvc")
    assert _off(_run("drip", (ExistingPipe(63, D(1), D(5)),), standard=())) == D(5)


def test_pipes_dearer_than_the_unit_cost_leave_no_subsidy() -> None:
    result = _run("drip", (ExistingPipe(63, D("99999999.99"), D("99999999.99")),) * 20)
    assert result.crops[0].jantri.regular_for_cap == 0
    assert any(w.startswith("unit_cost_below_zero") for w in result.warnings)


# ── the request ──────────────────────────────────────────────────────────────

def _request(rows: list[dict[str, Any]] | None, *, pvc: bool | None = True) -> CalculateRequest:
    return CalculateRequest.model_validate({
        "scheme": "RJ", "system_type": "drip", "pvc_existing": pvc, "existing_pvc": rows,
        "crops": [{"area": "1", "lateral_spacing": "1.2"}]})


def _row(qty: str = "45", rate: str = "85.50", size: int = 63) -> dict[str, Any]:
    return {"size_mm": size, "qty": qty, "rate": rate}


def test_a_half_filled_row_is_refused_by_its_cell() -> None:
    rows = [_row(), _row(rate="0"), _row(qty="0", size=90), _row("0", "0")]
    assert _existing_pvc(_request(rows), MODEL) == {
        "existing_pvc[1].rate": "Enter the rate per metre of the 63 mm pipe.",
        "existing_pvc[2].qty": "Enter the metres of the 90 mm pipe."}


def test_a_table_needs_the_switch_and_a_system_that_takes_it() -> None:
    assert _existing_pvc(_request([_row()]), MODEL) == {}
    for pvc in (None, False):
        assert "farmer already has PVC" in _existing_pvc(_request([_row()], pvc=pvc), MODEL)["existing_pvc"]
        # the system is told first: turning the switch on would not help
        assert "does not take" in _existing_pvc(_request([_row()], pvc=pvc), "full_abcdefg")["existing_pvc"]
        assert _existing_pvc(_request([], pvc=pvc), "full_abcdefg") == {}


def test_the_table_is_stored_only_when_it_has_rows() -> None:
    for rows in (None, []):
        assert "existing_pvc" not in _request(rows, pvc=False).model_dump(mode="json")
    stored = _request([_row()]).model_dump(mode="json")
    assert stored["existing_pvc"] == [{"size_mm": 63, "qty": "45", "rate": "85.50"}]
    assert CalculateRequest.model_validate(stored) == _request([_row()])


@pytest.mark.parametrize(("row", "cell"), [
    (_row(qty="1.234"), "qty"), (_row(rate="1.234"), "rate"), (_row(qty="-1"), "qty"),
    (_row(rate="100000000"), "rate"), (_row(rate="NaN"), "rate"), (_row(size=8), "size_mm"),
    ({**_row(), "note": "x"}, "note")])
def test_a_malformed_cell_names_itself(row: dict[str, Any], cell: str) -> None:
    with pytest.raises(ValidationError) as err:
        _request([_row(), row])
    assert [e["loc"] for e in err.value.errors()] == [("existing_pvc", 1, cell)]


def test_at_most_twenty_rows() -> None:
    assert len(_request([_row()] * 20).existing_pvc or []) == 20
    with pytest.raises(ValidationError):
        _request([_row()] * 21)
