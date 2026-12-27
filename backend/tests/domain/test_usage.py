# ruff: noqa: E501  (field notes and one-line figures)

"""FS-111: a month's figures from its saved days, the key check and the settings."""

from __future__ import annotations

import datetime as dt
import hashlib

import pytest
from pydantic import ValidationError

from api.config import Settings
from api.domain import usage as u

DEC = dt.date(2026, 12, 1)


def _row(day: int, grp: str = "all", *, accounts: int = 5, active: int = 2, month: int = 3,
         peak: int = 1) -> u.DayRow:
    at = dt.datetime(2026, 12, day, 6, tzinfo=dt.UTC) if peak else None
    return u.DayRow(dt.date(2026, 12, day), grp, accounts, active, month, peak, at)


@pytest.mark.parametrize(("text", "first"), [
    ("2026-12", dt.date(2026, 12, 1)), ("2027-01", dt.date(2027, 1, 1)), ("2100-12", dt.date(2100, 12, 1)),
    ("2026-13", None), ("2026-00", None), ("2026-1", None), ("2026-12-01", None), ("", None),
    (" 2026-12", None), ("2025-12", None), ("9999-12", None), ("२०२६-१२", None)])
def test_a_month_is_read_or_refused(text: str, first: dt.date | None) -> None:
    assert u.parse_month(text) == first


def test_the_months_active_users_come_from_the_last_day_not_a_sum() -> None:
    rows = [_row(1, month=2), _row(2, accounts=9, month=3, peak=4), _row(3, accounts=7, month=4, peak=4),
            _row(3, "staff", accounts=6, month=3)]
    m = u.month_of(DEC, reversed(rows))
    assert (m.active, m.accounts, m.highest_accounts, m.counted_to) == (4, 7, 9, dt.date(2026, 12, 3))
    assert m.peak == 4 and m.peak_at is not None and m.peak_at.day == 2, "the first of two equal peaks"
    assert [d.day.day for d in m.days] == [1, 2, 3] and not m.complete
    assert m.types == (u.Group("staff", 6, 3), u.Group("dealer", 0, 0))


def test_a_month_is_complete_only_with_every_day() -> None:
    assert u.month_of(DEC, [_row(d) for d in range(1, 32)]).complete
    assert not u.month_of(DEC, [_row(d) for d in range(1, 31)]).complete, "the last day is missing"
    assert not u.month_of(DEC, [_row(d) for d in range(17, 32)]).complete, "its first days were gone"


def test_an_empty_month_is_zeros() -> None:
    m = u.month_of(DEC, [])
    assert (m.counted_to, m.complete, m.accounts, m.active, m.peak_at, m.days) == (None, False, 0, 0, None, ())


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def test_any_configured_key_opens_and_nothing_else_does() -> None:
    hashes = u.key_hashes((_hash("old"), " " + _hash("new").upper() + " ", ""))
    assert u.key_matches("old", hashes) and u.key_matches("new", hashes)
    assert not any(u.key_matches(k, hashes) for k in ("", "Old", "other", _hash("old"), "कुंजी"))
    assert not u.key_matches("old", ())


@pytest.mark.parametrize("bad", ["the-key-itself", _hash("x")[:-1], hashlib.sha256(b"").hexdigest()])
def test_a_wrong_hash_stops_the_start_without_printing_it(bad: str) -> None:
    with pytest.raises(ValidationError) as err:
        Settings(usage_api_key_hashes=f"{_hash('good')},{bad}")  # type: ignore[arg-type]
    assert "entry 2" in str(err.value) and bad not in str(err.value)


def test_sign_in_records_outlive_the_85_days_the_job_goes_back() -> None:
    """Migration 114 starts a month up to 85 days late. With records kept for less, that
    month would be counted too low and still be called complete."""
    assert Settings().session_retention > dt.timedelta(days=86)


def test_the_settings_read_comma_lists_and_empty_values() -> None:
    s = Settings(usage_api_key_hashes="", usage_skip_user_ids=" , ")  # type: ignore[arg-type]
    assert (s.usage_api_key_hashes, s.usage_skip_user_ids) == ((), ())
    one = "0B0E7A52-6C1B-4B0E-9B0B-0A2F7D6C1E11"
    assert Settings(usage_skip_user_ids=one).usage_skip_user_ids == (one.lower(),)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Settings(usage_skip_user_ids="not-an-id")  # type: ignore[arg-type]
