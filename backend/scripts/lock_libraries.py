"""Write requirements.txt: the exact version of every library (ISS-265).

    python scripts/lock_libraries.py            follow pyproject.toml; keep the rest
    python scripts/lock_libraries.py fastapi    take the newest fastapi too
    python scripts/lock_libraries.py --all      take the newest of everything

Needs `pip install uv`. Open a pull request with the result: CI installs these versions
and runs the whole suite on them.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "requirements.txt"


def header(text: str) -> str:
    """The comment block at the top: ours, kept as it is."""
    lines = text.splitlines(keepends=True)
    end = next((i for i, line in enumerate(lines) if not line.startswith("#")), len(lines))
    return "".join(lines[:end])


def main(names: list[str]) -> int:
    newer = ["--upgrade"] if names == ["--all"] else [f"--upgrade-package={n}" for n in names]
    top = header(LOCK.read_text(encoding="utf-8"))
    done = subprocess.run(
        [sys.executable, "-m", "uv", "pip", "compile", "pyproject.toml", "--extra", "dev",
         # Linux for the image and CI, and the Windows-only entries for a laptop
         "--universal", "--python-version", "3.12", "--no-header", "--quiet",
         "--output-file", str(LOCK), *newer], cwd=ROOT, check=False)
    if done.returncode == 0:
        LOCK.write_text(top + LOCK.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
