"""Which Android release this site's app should know about (FS-101 rules 2, 5 to 8).

Pure: the service hands in each GitHub release (its id, publish time and assets)
and the release files it read; this checks them and picks the newest valid one
for the host and the oldest version still allowed.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

PREFIX: Final = "polysil-tracking-"
FILE_MAX_BYTES: Final = 16 * 1024
VERSION_CODE_MAX: Final = 2_100_000_000      # Android's ceiling
NAME_MAX: Final = 32
NOTES_MAX: Final = 1000
_SHA256: Final = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Asset:
    name: str
    url: str          # browser_download_url
    size: int
    id: int = 0
    state: str = "uploaded"   # an upload that never finished is "starter"


@dataclass(frozen=True)
class GitHubRelease:
    id: int
    tag: str
    draft: bool
    published_at: dt.datetime
    assets: tuple[Asset, ...]


@dataclass(frozen=True)
class Release:
    version_code: int
    version_name: str
    apk_url: str
    sha256: str
    size_bytes: int
    required: bool
    notes: str | None
    published_at: dt.datetime
    release_id: int


@dataclass(frozen=True)
class Latest:
    release: Release
    min_version_code: int


def for_host(name: str, host: str) -> bool:
    """Rule 2: `polysil-tracking-<version>-<host>.json`, for this host."""
    tail = f"-{host.lower()}.json"
    low = name.lower()
    return low.startswith(PREFIX) and low.endswith(tail) and len(low) > len(PREFIX) + len(tail)


def candidates(release: GitHubRelease, host: str) -> list[Asset]:
    """Rules 1 and 2: the release files to read from one GitHub release."""
    if release.draft or not release.tag.startswith("android-v"):
        return []
    return [a for a in release.assets
            if a.state == "uploaded" and for_host(a.name, host) and 0 < a.size <= FILE_MAX_BYTES]


def other_hosts(releases: Iterable[GitHubRelease]) -> set[str]:
    """Rule 11: the hosts that do have release files, for the wrong-host log."""
    found: set[str] = set()
    for r in releases:
        for a in r.assets:
            low = a.name.lower()
            if low.startswith(PREFIX) and low.endswith(".json"):
                # polysil-tracking-<version>-<host>.json; a version holds no "-"
                rest = low[len(PREFIX):-len(".json")]
                if "-" in rest:
                    found.add(rest.split("-", 1)[1])
    return found


def _time(v: Any) -> dt.datetime | None:
    if not isinstance(v, str):
        return None
    try:
        t = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    # a naive time would be read in the server's zone: refuse it (plan review 7)
    if t.tzinfo is None:
        return None
    try:
        return t.astimezone(dt.UTC)
    except OverflowError:  # year 1 at +05:30 has no UTC
        return None


def release_from_api(obj: Any) -> GitHubRelease | None:
    """One item of GitHub's release list, or None when it is not an Android release
    (rule 1). Drafts and other tags go before the time is read: a draft has none."""
    if not isinstance(obj, Mapping) or obj.get("draft") is not False:
        return None
    tag, rid = obj.get("tag_name"), _count(obj.get("id"))
    if not isinstance(tag, str) or not tag.startswith("android-v") or rid is None:
        return None
    published = _time(obj.get("published_at"))
    if published is None:
        return None
    assets: list[Asset] = []
    raw_assets = obj.get("assets")
    for a in raw_assets if isinstance(raw_assets, list) else []:
        if not isinstance(a, Mapping):
            continue
        name, url = a.get("name"), a.get("browser_download_url")
        size, aid = _count(a.get("size")), _count(a.get("id"))
        if isinstance(name, str) and isinstance(url, str) and size is not None and aid is not None:
            assets.append(Asset(name=name, url=url, size=size, id=aid,
                                state=str(a.get("state") or "")))
    return GitHubRelease(id=rid, tag=tag, draft=False, published_at=published, assets=tuple(assets))


def decode(raw: bytes) -> str | None:
    """A release file's text, or None: over 16 KB or not UTF-8 (rule 4: a bad file)."""
    if len(raw) > FILE_MAX_BYTES:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def load(text: str) -> Any:
    """The file's JSON, or None. A 5,000-digit number raises a plain ValueError,
    not a JSONDecodeError (plan review 6)."""
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _count(v: Any, top: int | None = None) -> int | None:
    # a JSON true is an int in Python, and 5.0 is not an int: neither is accepted (EC-3)
    if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
        return None
    return v if top is None or v <= top else None


def _clean(text: str, limit: int) -> str:
    """Control characters out, every other character kept (Gujarati included)."""
    kept = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    return kept.strip()[:limit]


def parse(doc: Any, release: GitHubRelease, host: str, repo: str) -> Release | None:
    """A release file as rule 5 accepts it, or None. `published_at` is the GitHub
    release's (rule 6), never the file's."""
    if not isinstance(doc, Mapping):
        return None
    code = _count(doc.get("version_code"), VERSION_CODE_MAX)
    size = _count(doc.get("size_bytes"))
    url, sha, name = doc.get("apk_url"), doc.get("sha256"), doc.get("version_name")
    required = doc.get("required", False)
    file_host = doc.get("host")
    if (code is None or size is None or not isinstance(required, bool)
            or not isinstance(file_host, str) or file_host.lower() != host.lower()
            or not isinstance(sha, str) or not _SHA256.fullmatch(sha.lower())
            or not isinstance(name, str) or not _clean(name, NAME_MAX)
            or not isinstance(url, str)
            or not url.lower().startswith(f"https://github.com/{repo.lower()}/releases/download/")):
        return None
    # EC-4: the APK is this release's own, uploaded, and the size matches what GitHub lists
    apk = next((a for a in release.assets if a.url == url and a.state == "uploaded"
                and a.name.lower().endswith(".apk")), None)
    if apk is None or apk.size != size:
        return None
    notes = doc.get("notes")
    clean_notes = _clean(notes, NOTES_MAX) if isinstance(notes, str) else ""
    return Release(version_code=code, version_name=_clean(name, NAME_MAX), apk_url=url,
                   sha256=sha.lower(), size_bytes=size, required=required,
                   notes=clean_notes or None,
                   published_at=release.published_at, release_id=release.id)


def pick(releases: Iterable[Release]) -> Latest | None:
    """Rule 7, the newest (highest version_code, then the later release, then the
    higher release id); rule 8, the highest required version_code, else 0."""
    found: Sequence[Release] = list(releases)
    if not found:
        return None
    newest = max(found, key=lambda r: (r.version_code, r.published_at, r.release_id))
    floor = max((r.version_code for r in found if r.required), default=0)
    return Latest(release=newest, min_version_code=floor)
