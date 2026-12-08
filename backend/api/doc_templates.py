"""The printed documents' templates (`worker/templates/`): the environment, every
filter and global, and the order's page (FS-095).

The quotation and order workers render with these, and so does the API for an
order's draft or pending PDF. Everything a template needs is attached here, at
import: Jinja raises on a missing filter only when the branch using it renders,
so a filter registered in a worker module would be missing in the API process
(FS-095 plan review B-3).

Not `api.pdf.env`, which renders `api/templates/` (complaint PDF, data sheet,
reports) with the logo-only fetcher.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import pathlib
from decimal import Decimal
from typing import Any, Literal

from jinja2 import Environment, FileSystemLoader, select_autoescape

from api.domain import quotations as quotation_domain
from api.services.clock import IST, today_ist

TEMPLATES = pathlib.Path(__file__).resolve().parents[1] / "worker" / "templates"
env = Environment(loader=FileSystemLoader(str(TEMPLATES)),
                  autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)

Stage = Literal["draft", "pending"]


def _money(v: Any) -> str:
    """Two decimals in Indian grouping: 12,34,567.89 (demo walk D-5)."""
    d = Decimal(str(v)).quantize(Decimal("0.01"))
    whole, frac = f"{abs(d):.2f}".split(".")
    if len(whole) > 3:
        head, groups = whole[:-3], [whole[-3:]]
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(([head] if head else []) + groups)
    return f"{'-' if d < 0 else ''}{whole}.{frac}"


def _rupees(v: Any) -> str:
    return "₹" + _money(v)


def _plain(v: Any) -> str:
    """A quantity or a percentage without trailing zeros: 600, 2.5, 18.25."""
    d = Decimal(str(v))
    text = format(d.normalize(), "f")
    return text if d != 0 else "0"


def discount_tiers(lines: list[dict[str, Any]]) -> list[int]:
    """The discount tiers any line uses: a tier nobody uses is three columns of
    zeros on the page (demo walk D-5). The order PDF's; the quotation folds the
    tiers into one column since FS-064."""
    keys = {1: "discount_pct", 2: "discount2_pct", 3: "discount3_pct"}
    return [t for t, k in keys.items() if any(Decimal(str(ln.get(k) or 0)) != 0 for ln in lines)]


def discount_columns(tiers: list[int]) -> int:
    return sum(2 if t == 3 else 3 for t in tiers)


def _date(v: Any) -> str:
    """A date as given, or a timestamp on the IST calendar: `sent_at` is stored
    in UTC, and a send at 00:30 IST is the day before in UTC (rule 10)."""
    if not v:
        return ""
    s = str(v)
    if len(s) > 10:
        stamp = dt.datetime.fromisoformat(s)
        if stamp.tzinfo is not None:
            stamp = stamp.astimezone(IST)
        return stamp.date().strftime("%d %b %Y")
    return dt.date.fromisoformat(s).strftime("%d %b %Y")


def _datetime(v: Any) -> str:
    """A timestamp on the IST clock, "20 Nov 2026, 14:05"; empty for none (FS-091)."""
    if not v:
        return ""
    stamp = dt.datetime.fromisoformat(str(v))
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(IST)
    return stamp.strftime("%d %b %Y, %H:%M")


def _mobile(v: Any) -> str:
    """An Indian mobile as people write it: +91 80858 10855, not +918085810855
    (walk F-15). Anything else prints as given."""
    s = str(v or "")
    digits = s[1:] if s.startswith("+") else s
    if len(digits) == 12 and digits.isdigit() and digits.startswith("91"):
        return f"+91 {digits[2:7]} {digits[7:]}"
    return s


_OUTCOMES = {"approved": "Approved", "rejected": "Returned for changes",
             "cancelled": "Withdrawn", "pending": "Waiting"}


def _outcome(v: Any) -> str:
    """An approval round's status in words (FS-091)."""
    return _OUTCOMES.get(str(v), str(v).replace("_", " ").capitalize())


env.filters.update(money=_money, rupees=_rupees, pct=_plain, qty=_plain, date=_date,
                   datetime=_datetime, mobile=_mobile, outcome=_outcome)
# the client's logo with its black background knocked out; a data URI, so the
# renderer needs no file access (walk F-15, client item 5)
env.globals["logo"] = "data:image/png;base64," + base64.b64encode(
    (TEMPLATES / "assets" / "polysil-logo.png").read_bytes()).decode("ascii")


def decode_claim(doc: Any) -> dict[str, Any]:
    """A document's jsonb with every number a Decimal: json's default float would
    put the money path through IEEE-754 (rule 4). A dict from a codec is re-read
    the same way, so both shapes decode alike."""
    raw = doc if isinstance(doc, str) else json.dumps(doc)
    return dict(json.loads(raw, parse_float=Decimal))


def render_order_html(doc: dict[str, Any], *, internal: bool = False,
                      stage: Stage | None = None) -> str:
    """Money and rates arrive as strings the filters format; the template does no
    arithmetic. The customer copy has no approver names and no remarks (FS-012
    rule 9): the document keeps them out of `order`, and only the internal copy
    (FS-091) is given its `internal` key. `stage` marks a draft or pending order
    (FS-095); None is the approved copy, unchanged."""
    o = doc["order"]
    tiers = discount_tiers(doc["lines"])
    return env.get_template("order.html").render(
        o=o, lines=doc["lines"], tiers=tiers, discount_cols=discount_columns(tiers),
        # FS-069 rule 16, FS-088 rule 11: each charge is a row of its own, so the rows
        # add up to the total
        charges=quotation_domain.charge_rows(o),
        is_provisional=bool(o.get("is_provisional")),
        intra_state=bool(o.get("intra_state")), rendered_on=today_ist().strftime("%d %b %Y"),
        internal=(doc.get("internal") or {"approvals": []}) if internal else None,
        stage=stage)
