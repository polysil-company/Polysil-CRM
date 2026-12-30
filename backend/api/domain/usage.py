
"""Usage counts for the managing agency (FS-111): a month's figures from its saved
days, and the check of the key that opens them. Pure: no database, no clock."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

ALL = "all"
TYPES = ("staff", "dealer")
YEARS = range(2026, 2101)
NO_KEY = hashlib.sha256(b"").hexdigest()   # what `sha256sum` gives when the key was lost on the way

_MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])", re.ASCII)
_HASH = re.compile(r"[0-9a-f]{64}", re.ASCII)


@dataclass(frozen=True)
class DayRow:
    """One group's saved counts for one finished day."""
    day: dt.date
    grp: str
    accounts: int
    active_day: int
    active_month: int      # different people, from the 1st to this day
    peak: int
    peak_at: dt.datetime | None


@dataclass(frozen=True)
class Group:
    name: str
    accounts: int
    active: int


@dataclass(frozen=True)
class Month:
    first: dt.date
    counted_to: dt.date | None
    complete: bool
    accounts: int = 0
    highest_accounts: int = 0
    active: int = 0
    peak: int = 0
    peak_at: dt.datetime | None = None
    types: tuple[Group, ...] = ()
    days: tuple[DayRow, ...] = field(default=())


def parse_month(value: str) -> dt.date | None:
    """The first of the month, or None when it is not YYYY-MM."""
    m = _MONTH.fullmatch(value)
    if m is None or int(m[1]) not in YEARS:
        return None
    return dt.date(int(m[1]), int(m[2]), 1)


def next_month(first: dt.date) -> dt.date:
    return (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)


def month_of(first: dt.date, rows: Iterable[DayRow]) -> Month:
    """The month's figures. The last saved day carries the count of different people
    since the 1st: daily counts cannot be added up."""
    by_day: dict[dt.date, dict[str, DayRow]] = {}
    for r in rows:
        by_day.setdefault(r.day, {})[r.grp] = r
    if not by_day:
        return Month(first=first, counted_to=None, complete=False)
    last = max(by_day)
    end = by_day[last]
    totals = [by_day[d][ALL] for d in sorted(by_day)]
    busiest = max(totals, key=lambda r: r.peak)
    return Month(
        first=first, counted_to=last,
        # every day, not only the last: a gap means the records were gone
        complete=len(by_day) == (next_month(first) - first).days,
        accounts=end[ALL].accounts,
        highest_accounts=max(r.accounts for r in totals),
        active=end[ALL].active_month,
        peak=busiest.peak, peak_at=busiest.peak_at,
        types=tuple(Group(t, end[t].accounts, end[t].active_month) if t in end else Group(t, 0, 0)
                    for t in TYPES),
        days=tuple(totals))


def key_hashes(entries: Iterable[str]) -> tuple[str, ...]:
    """The valid keys' SHA-256 digests, in lower case; empty entries are dropped."""
    out = tuple(h for h in (p.strip().lower() for p in entries) if h)
    bad = [i for i, h in enumerate(out, 1) if not _HASH.fullmatch(h) or h == NO_KEY]
    if bad:
        # the position, never the text: someone may have pasted the key itself
        raise ValueError(f"entry {bad[0]} is not the SHA-256 of a key")
    return out


def key_matches(key: str, hashes: Sequence[str]) -> bool:
    """Compared against every hash, in constant time."""
    if not key:
        return False
    given = hashlib.sha256(key.encode()).hexdigest()
    found = False
    for h in hashes:
        found = hmac.compare_digest(given, h) or found
    return found
