"""The Android app's latest release for this site (FS-101, BE-048).

The worker refreshes the answer from GitHub every five minutes (`refresh`); the
endpoint only reads it (`read`). Nothing here touches the database.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import time
from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import urlsplit

import httpx
import structlog
from redis.asyncio import Redis

from api.config import Settings
from api.domain import android_release as domain

log = structlog.get_logger()

API: Final = "https://api.github.com"
ANSWER_TTL: Final = dt.timedelta(days=30)
ASSET_TTL: Final = dt.timedelta(days=30)        # a release asset never changes
COPY_FRESH: Final = 60.0                         # seconds a process copy is believed
STALE_AFTER: Final = dt.timedelta(minutes=30)    # a refresh is due every 5
PARALLEL: Final = 5


class FetchFailed(Exception):  # noqa: N818  rule 4: the run writes nothing
    """GitHub did not answer as expected: the last answer stays."""


def answer_key(repo: str, host: str) -> str:
    return f"android:answer:{repo.lower()}:{host.lower()}"


def _asset_key(asset_id: int) -> str:
    return f"android:asset:{asset_id}"


def _data(latest: domain.Latest | None) -> dict[str, Any] | None:
    if latest is None:
        return None
    r = latest.release
    return {"version_code": r.version_code, "version_name": r.version_name, "apk_url": r.apk_url,
            "sha256": r.sha256, "size_bytes": r.size_bytes, "notes": r.notes,
            "published_at": r.published_at.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "min_version_code": latest.min_version_code}


async def _get(client: httpx.AsyncClient, url: str, token: str | None) -> httpx.Response:
    """One GET. The token goes to api.github.com only; httpx drops it on a redirect
    to another host. A 401 with a token is retried once without (rule 9)."""
    to_api = urlsplit(url).hostname == "api.github.com"
    headers = {"Accept": "application/vnd.github+json"} if to_api else {}
    send_token = token is not None and "Accept" in headers
    try:
        resp = await client.get(url, headers={**headers, **({"Authorization": f"Bearer {token}"}
                                                            if send_token else {})})
        if resp.status_code == 401 and send_token:
            log.error("android.token_refused")
            resp = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        log.warning("android.fetch_failed", url=url, error=type(exc).__name__)
        raise FetchFailed(url) from exc
    if resp.status_code != 200:
        log.warning("android.fetch_failed", url=url, status=resp.status_code,
                    remaining=resp.headers.get("x-ratelimit-remaining"),
                    reset=resp.headers.get("x-ratelimit-reset"),
                    retry_after=resp.headers.get("retry-after"))
        raise FetchFailed(url)
    return resp


async def refresh(client: httpx.AsyncClient, settings: Settings,
                  redis: Redis[str]) -> dict[str, Any]:
    """Rules 1 to 9 and 11. Writes `{"answer": data or null, "fetched_at": ...}`;
    raises FetchFailed and writes nothing when GitHub did not answer properly."""
    repo, host = settings.android_release_repo, settings.android_release_host
    token = (settings.android_release_github_token.get_secret_value()
             if settings.android_release_github_token else None)
    listing_resp = await _get(client, f"{API}/repos/{repo}/releases?per_page=100", token)
    try:
        listing = listing_resp.json()
    except (ValueError, RecursionError) as exc:
        raise FetchFailed("the release list is not JSON") from exc
    if not isinstance(listing, list):
        log.warning("android.fetch_failed", reason="the release list is not a list")
        raise FetchFailed("not a list")
    if len(listing) >= 100 and 'rel="next"' in listing_resp.headers.get("link", ""):
        log.warning("android.release_page_full")  # GAP-639
    releases = [r for r in (domain.release_from_api(o) for o in listing) if r is not None]
    wanted = [(rel, a) for rel in releases for a in domain.candidates(rel, host)]
    gate = asyncio.Semaphore(PARALLEL)

    async def text_of(asset: domain.Asset) -> str | None:
        cached: str | None = await redis.get(_asset_key(asset.id))
        if cached is not None:
            return cached
        async with gate:
            resp = await _get(client, asset.url, None)
        text = domain.decode(resp.content)
        if text is not None:  # only a file that read and decoded is kept (rule 3)
            await redis.set(_asset_key(asset.id), text, ex=ASSET_TTL)
        return text

    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(text_of(a)) for _, a in wanted]
    except* FetchFailed as failed:
        raise failed.exceptions[0] from None
    texts = [t.result() for t in tasks]
    found: list[domain.Release] = []
    for (rel, asset), text in zip(wanted, texts, strict=True):
        parsed = domain.parse(domain.load(text), rel, host, repo) if text is not None else None
        if parsed is None:
            # it may be the required one: an error, not a warning (EC-2)
            log.error("android.release_file_skipped", asset=asset.name, release=rel.tag)
            continue
        found.append(parsed)
    if not wanted:
        elsewhere = domain.other_hosts(releases)
        if elsewhere:
            log.warning("android.no_release_for_host", host=host, found=sorted(elsewhere))
    doc = {"answer": _data(domain.pick(found)),
           "fetched_at": dt.datetime.now(tz=dt.UTC).isoformat()}
    await redis.set(answer_key(repo, host), json.dumps(doc), ex=ANSWER_TTL)
    return doc


@dataclass
class _Copy:
    doc: dict[str, Any]
    checked: float


_COPIES: dict[str, _Copy] = {}


async def read(settings: Settings, redis: Redis[str]) -> dict[str, Any] | None:
    """Rule 10: this process's copy when under a minute old, else Redis; when Redis
    does not answer, any copy, checked again a minute later. None: nothing yet."""
    key = answer_key(settings.android_release_repo, settings.android_release_host)
    copy, now = _COPIES.get(key), time.monotonic()
    if copy is not None and now - copy.checked < COPY_FRESH:
        return copy.doc
    try:
        raw: str | None = await redis.get(key)
    except Exception as exc:  # Redis down or hung: serve what this process has
        log.warning("android.cache_unavailable", error=type(exc).__name__)
        if copy is None:
            return None
        copy.checked = now
        return copy.doc
    if raw is None:
        _COPIES.pop(key, None)
        return None
    try:
        doc: dict[str, Any] = json.loads(raw)
        fetched = dt.datetime.fromisoformat(doc["fetched_at"])
        age = dt.datetime.now(tz=dt.UTC) - fetched
    except (ValueError, KeyError, TypeError):
        log.error("android.answer_unreadable")
        return None
    if age > STALE_AFTER:  # a stopped worker is not silent (plan review delta 4)
        log.warning("android.answer_stale", age_minutes=int(age.total_seconds() // 60))
    _COPIES[key] = _Copy(doc, now)
    return doc
