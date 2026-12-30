"""The order page at every stage (FS-095): the approved copy is byte for byte what
it was; a draft and a pending order say so on every page; the API process renders
the internal copy without importing the worker. No database."""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
from typing import Any

import pytest

import api.doc_templates as t
from api.domain.orders import preview_filename
from tests.worker.test_order_internal_copy import _with_internal
from tests.worker.test_order_render import _doc
from tests.worker.test_quotation_render import _text

GOLDEN = pathlib.Path(__file__).parent / "golden"
DRAFT_MARK = "Draft. Not an approved order."
PENDING_MARK = "Pending approval. Not an approved order."
INTERNAL_MARK = "Internal copy. Not for the customer."


@pytest.fixture(autouse=True)
def _fixed_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(t, "today_ist", lambda: dt.date(2026, 12, 4))


def _no_logo(page: str) -> str:
    return re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "LOGO", page)


def _draft(**order: Any) -> dict[str, Any]:
    doc = _with_internal()
    doc["order"].update({"status": "draft", "order_no": None, "submitted_at": None,
                         "approved_at": None, **order})
    doc["internal"]["approvals"] = []
    return doc


def _pending() -> dict[str, Any]:
    doc = _with_internal()
    doc["order"].update(status="submitted", approved_at=None)
    doc["internal"]["approvals"][-1].update(status="pending", decided_at=None)
    for s in doc["internal"]["approvals"][-1]["steps"]:
        s.update(decision=None, by=None, decided_at=None, remark=None, decided_role=None)
    return doc


@pytest.mark.parametrize(("internal", "golden"), [
    (False, "order_approved.html"), (True, "order_approved_internal.html")])
def test_the_approved_copy_is_unchanged_byte_for_byte(internal: bool, golden: str) -> None:
    """Captured from the template before FS-095 (plan review R-1). Changed once since: the
    totals left the tfoot (BE-063)."""
    doc = _with_internal() if internal else _doc()
    page = _no_logo(t.render_order_html(doc, internal=internal))
    assert page == (GOLDEN / golden).read_text(encoding="utf-8")


def test_a_draft_never_submitted_says_draft_and_prints_no_none() -> None:
    page = t.render_order_html(_draft(), stage="draft")
    words = _text(page)
    assert "<title>Draft order</title>" in page and "Draft order" in words
    assert DRAFT_MARK in words, "the banner"
    assert f'@top-left {{ content: "{DRAFT_MARK}"' in page, "every page"
    assert "None" not in words and "Approved" not in words and "Ordered" not in words


def test_a_returned_draft_keeps_its_number_and_drops_the_old_dates() -> None:
    page = _text(t.render_order_html(_draft(order_no="SO/GJ/2026-27/00007",
                                            submitted_at="2026-10-02T10:00:00+05:30"),
                                     stage="draft"))
    assert "Draft order SO/GJ/2026-27/00007" in page and "Ordered" not in page


def test_a_pending_order_says_pending_and_when_it_was_ordered() -> None:
    page = t.render_order_html(_pending(), stage="pending")
    words = _text(page)
    assert "Sales order SO/GJ/2026-27/00007, pending approval" in words
    assert PENDING_MARK in words and "Ordered 02 Oct 2026" in words and "Approved" not in words


def test_an_internal_pending_copy_has_both_marks_and_the_waiting_steps() -> None:
    page = t.render_order_html(_pending(), internal=True, stage="pending")
    words = _text(page)
    assert f'@top-left {{ content: "{PENDING_MARK}"' in page
    assert '@top-right { content: "' + INTERNAL_MARK in page
    assert "Deliver before the sowing window." in words, "the order remarks"
    assert "Rate below the district floor" in words, "the returned round's remark"
    assert "Round 2: Waiting" in words and words.count("Waiting") >= 3


def test_a_draft_with_no_lines_renders() -> None:
    doc = _draft()
    doc["lines"] = []
    assert DRAFT_MARK in _text(t.render_order_html(doc, stage="draft"))


def test_the_filenames() -> None:
    oid = "1a2b3c4d-0000-0000-0000-000000000000"
    pending = preview_filename("SO/GJ/2026-27/00007", oid, "pending")
    assert pending == "SO-GJ-2026-27-00007-pending.pdf"
    internal = preview_filename(None, oid, "draft", internal=True)
    assert internal == "order-draft-1a2b3c4d-internal.pdf"
    assert preview_filename(None, oid, "draft", extension="html") == "order-draft-1a2b3c4d.html"


def test_the_api_renders_the_internal_copy_without_the_worker() -> None:
    """Plan review B-3: a filter registered in a worker module is missing in the API
    process, and Jinja only says so when the branch using it renders."""
    doc = json.dumps(_pending())
    script = (
        "import json, sys\n"
        "import api.doc_templates as t\n"
        "page = t.render_order_html(json.loads(sys.stdin.read()), internal=True, stage='pending')\n"
        "assert 'Round 1: Returned for changes' in page, 'the outcome filter'\n"
        "assert 'data:image/png;base64,' in page, 'the logo global'\n"
        "assert not [m for m in sys.modules if m == 'worker' or m.startswith('worker.')]\n"
        "print('ok')\n")
    out = subprocess.run([sys.executable, "-c", script], input=doc, capture_output=True,
                         text=True, encoding="utf-8", cwd=pathlib.Path(__file__).parents[2],
                         timeout=120)
    assert out.returncode == 0 and out.stdout.strip().endswith("ok"), out.stderr[-2000:]


def test_the_page_logo_is_the_one_the_api_fetcher_lets_through() -> None:
    """Code review F-5: the API renders with `logo_only_fetcher`, which fetches
    `api.pdf.logo()` and nothing else. A different data URI would draw no logo."""
    from api import pdf

    assert t.env.globals["logo"] == pdf.logo()
