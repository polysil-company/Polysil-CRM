"""ISS-265: the image and CI install the versions in requirements.txt, all of them, so a
release never carries a library version the suite has not run with."""

from __future__ import annotations

import os
import re
import sys
import tomllib
from importlib.metadata import distributions
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import deploy_staging  # noqa: E402
import lock_libraries  # noqa: E402

FILE = "requirements.txt"


def _locked() -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (ROOT / FILE).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            req = Requirement(line)
            (spec,) = req.specifier
            assert spec.operator == "==" and "*" not in spec.version, f"not one version: {line}"
            name = canonicalize_name(req.name)
            assert name not in out, f"{name} is there twice"
            out[name] = spec.version
    return out


def test_every_library_we_ask_for_has_a_version_that_fits() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    locked = _locked()
    extras = project["optional-dependencies"].values()
    asked = [Requirement(r) for r in [*project["dependencies"], *(r for e in extras for r in e)]]
    assert len(asked) > 20
    have = {str(r): locked.get(canonicalize_name(r.name), "0") for r in asked}
    wrong = [str(r) for r in asked if not r.specifier.contains(have[str(r)], prereleases=True)]
    assert not wrong, f"run scripts/lock_libraries.py: {wrong}"


def test_a_misspelt_library_name_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    before = (ROOT / FILE).read_bytes()
    assert lock_libraries.main(["fastapii"]) == 2
    assert "fastapii" in capsys.readouterr().err
    assert (ROOT / FILE).read_bytes() == before


def test_the_image_installs_the_locked_versions() -> None:
    source = (ROOT / "infra/Dockerfile").read_text(encoding="utf-8")
    installs = [line for line in source.splitlines()
                if re.search(r"\bpip install\b", line) and not line.startswith("#")]
    assert len(installs) == 2
    assert all(f"-c {FILE}" in line for line in installs), installs
    assert FILE in deploy_staging.INCLUDE, "the box builds from the files the deploy sends"


@pytest.mark.skipif(not os.environ.get("CI"), reason="a laptop's venv may lag behind")
def test_ci_runs_on_the_locked_versions_and_no_other() -> None:
    locked = _locked()
    ours = {"polysil-crm", "pip", "setuptools", "wheel"}
    found = {canonicalize_name(d.metadata["Name"]): d.version for d in distributions()}
    differ = {n: (v, locked.get(n)) for n, v in found.items()
              if n not in ours and locked.get(n) != v}
    assert not differ, f"installed, locked: {differ}"
