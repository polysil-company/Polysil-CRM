"""A price list chosen for a document (FS-098 rules 1, 2, 2c, 4b)."""

from __future__ import annotations

import datetime as dt

import pytest

from api.domain.pricing.resolve import chosen_list_problems, other_sale_type
from api.domain.pricing.types import PriceList, Tier

GJ, MH = "state-gj", "state-mh"
AUG, NOV, DEC = dt.date(2026, 8, 1), dt.date(2026, 11, 1), dt.date(2026, 12, 6)


def plist(*, state: str | None = None, tier: Tier | None = None, sales_type: str | None = None,
          frm: dt.date = AUG, to: dt.date | None = None) -> PriceList:
    return PriceList(id="pl", name="C&C", state_territory_id=state, channel_tier=tier,
                     effective_from=frm, effective_to=to, is_provisional=False,
                     sales_type=sales_type)


def problems(pl: PriceList, *, status: str = "published", is_active: bool = True,
             day: dt.date = DEC, state: str | None = GJ, tier: str | None = "farmer",
             doc: str | None = "commercial", new: bool = True) -> str | None:
    return chosen_list_problems(pl, status=status, is_active=is_active, day=day,
                                state_territory_id=state, tier=tier, document_type=doc, new=new)


def test_an_all_state_published_list_in_force_applies() -> None:
    assert problems(plist(sales_type="commercial")) is None


@pytest.mark.parametrize("status", ["draft", "archived"])
def test_only_a_published_list(status: str) -> None:
    assert "not published" in (problems(plist(), status=status) or "")


@pytest.mark.parametrize(("frm", "to", "day"), [
    (AUG, NOV, DEC),          # ended
    (AUG, DEC, DEC),          # the end is exclusive
    (DEC, None, NOV),         # not started
])
def test_only_a_list_in_force_on_the_price_date(frm: dt.date, to: dt.date | None,
                                               day: dt.date) -> None:
    assert "not in force" in (problems(plist(frm=frm, to=to), day=day) or "")


def test_the_first_day_is_in_force() -> None:
    assert problems(plist(frm=DEC), day=DEC) is None


def test_a_state_list_for_its_own_state_only() -> None:
    assert problems(plist(state=GJ), state=GJ) is None
    assert "another state" in (problems(plist(state=MH), state=GJ) or "")


def test_a_tier_list_for_its_own_tier_only() -> None:
    assert problems(plist(tier=Tier.DEALER), tier="dealer") is None
    assert "another tier" in (problems(plist(tier=Tier.DEALER), tier="farmer") or "")


@pytest.mark.parametrize("list_type", ["industrial", "subsidised", None])
def test_a_commercial_document_takes_any_sale_type(list_type: str | None) -> None:
    assert problems(plist(sales_type=list_type), doc="commercial") is None


@pytest.mark.parametrize(("list_type", "ok"), [("subsidised", True), (None, True),
                                               ("commercial", False), ("industrial", False)])
def test_a_subsidised_document_takes_a_subsidy_or_a_general_list(list_type: str | None,
                                                                  ok: bool) -> None:
    got = problems(plist(sales_type=list_type), doc="subsidised")
    assert (got is None) is ok, got


def test_a_switched_off_list_is_refused_as_a_new_choice_only() -> None:
    assert "switched off" in (problems(plist(), is_active=False, new=True) or "")
    assert problems(plist(), is_active=False, new=False) is None


@pytest.mark.parametrize(("doc", "list_type", "warns"), [
    ("commercial", "commercial", False),
    ("commercial", "industrial", True),
    ("commercial", None, False),
    ("industrial", "commercial", True),
    ("sample", "commercial", False),
    ("replacement", "commercial", False),
    ("sample", "industrial", True),
    ("export", "commercial", True),
    ("export", None, False),
    ("subsidised", "subsidised", False),
])
def test_the_other_sale_type_warning(doc: str, list_type: str | None, warns: bool) -> None:
    assert other_sale_type(plist(sales_type=list_type), doc) is warns
