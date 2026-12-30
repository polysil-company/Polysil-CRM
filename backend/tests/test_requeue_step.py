"""The deploy step `requeue-pdfs`: what it asks the box to run."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import deploy_staging


@pytest.mark.parametrize(("options", "sent"), [
    ({}, "scripts/requeue_pdfs.py"),
    ({"remake": 12, "dry_run": True}, "scripts/requeue_pdfs.py --remake-orders 12 --dry-run"),
    ({"remake": 4}, "scripts/requeue_pdfs.py --remake-orders 4"),
    ({"restore": True}, "scripts/requeue_pdfs.py --restore-orders"),
])
def test_the_step_passes_its_options(
        options: dict[str, Any], sent: str, monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[str] = []
    monkeypatch.setattr(deploy_staging, "guard", lambda env: None)
    monkeypatch.setattr(deploy_staging, "compose", lambda env, *a, **k: " ".join(a))
    monkeypatch.setattr(deploy_staging, "run_remote", lambda env, command, **k: ran.append(command))
    deploy_staging.requeue_pdfs({}, **options)
    assert len(ran) == 1 and ran[0].endswith("python " + sent)


@pytest.mark.parametrize("options", [{"dry_run": True}, {"remake": 4, "restore": True}])
def test_a_mix_that_means_nothing_runs_nothing(
        options: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(deploy_staging, "guard", lambda env: None)
    monkeypatch.setattr(deploy_staging, "run_remote", lambda *a, **k: pytest.fail("it ran"))
    with pytest.raises(SystemExit):
        deploy_staging.requeue_pdfs({}, **options)
