"""FS-101: the Android app's latest release (BE-048). GitHub is faked with
`httpx.MockTransport`; Redis is the stack's, under a random repo per test so the
keys never collide."""

# ruff: noqa: E501  (test data kept on one line)

from __future__ import annotations

import datetime as dt
import json
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr

from api.config import Settings, get_settings
from api.integrations import cache
from api.services import android_release as service
from tests.api.conftest import V1

HOST = "crm.polysilirrigation.com"
LIST = "https://api.github.com/repos/{repo}/releases?per_page=100"


@pytest_asyncio.fixture
async def repo(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[str]:
    name = f"test-owner/r{uuid.uuid4().hex[:10]}"
    s = get_settings()
    monkeypatch.setattr(s, "android_release_repo", name)
    monkeypatch.setattr(s, "android_release_host", HOST)
    service._COPIES.clear()
    yield name
    service._COPIES.clear()
    r = cache.get_redis()
    await r.delete(service.answer_key(name, HOST))
    async for k in r.scan_iter("android:asset:9*"):
        await r.delete(k)


def _settings(**over: Any) -> Settings:
    return get_settings().model_copy(update=over)


def _apk(repo: str, v: str) -> str:
    return f"https://github.com/{repo}/releases/download/android-v{v}/polysil-tracking-{v}-{HOST}.apk"


def _release(repo: str, n: int, *, required: bool = False, code: int | None = None, host: str = HOST,
             file: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """One GitHub release object and the JSON its release file holds. Asset ids
    start with 9 and are unique per test, so the fixture can clear them."""
    v = f"0.1.{n}"
    base = 900_000_000 + uuid.uuid4().int % 90_000_000
    body = {"version_code": code or n, "version_name": v, "host": host, "apk_url": _apk(repo, v),
            "sha256": "b" * 64, "size_bytes": 1000 + n, "required": required, "notes": f"build {n}",
            **(file or {})}
    rel = {"id": n, "tag_name": f"android-v{v}", "draft": False, "prerelease": False,
           "published_at": f"2026-12-0{n % 9 + 1}T10:00:00Z",
           "assets": [{"id": base, "name": f"polysil-tracking-{v}-{host}.apk", "state": "uploaded",
                       "size": 1000 + n, "browser_download_url": _apk(repo, v)},
                      {"id": base + 1, "name": f"polysil-tracking-{v}-{host}.json", "state": "uploaded",
                       "size": 300, "browser_download_url": f"https://github.com/{repo}/releases/download/android-v{v}/polysil-tracking-{v}-{host}.json"}]}
    return rel, body


class GitHub:
    """A fake of the release list and its downloads. A download answers 302 to
    another host, as GitHub's do."""

    def __init__(self, repo: str, releases: list[tuple[dict[str, Any], dict[str, Any]]]) -> None:
        self.repo = repo
        self.listing: Any = [r for r, _ in releases]
        self.files = {r["assets"][1]["browser_download_url"]: b for r, b in releases}
        self.calls: list[httpx.Request] = []
        self.list_status = 200
        self.fail_download: str | None = None
        self.refuse_token = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        url = str(request.url)
        if request.url.host == "api.github.com":
            if self.refuse_token and "authorization" in request.headers:
                return httpx.Response(401, json={"message": "Bad credentials"})
            if self.list_status != 200:
                return httpx.Response(self.list_status, headers={"x-ratelimit-remaining": "0"})
            return httpx.Response(200, json=self.listing)
        if request.url.host == "github.com":
            return httpx.Response(302, headers={"location": "https://release-assets.example/" + url.split("/download/")[1]})
        if request.url.host == "release-assets.example":
            original = f"https://github.com/{self.repo}/releases/download/" + url.split("example/")[1]
            if self.fail_download and self.fail_download in original:
                return httpx.Response(502)
            body = self.files[original]
            return httpx.Response(200, content=body if isinstance(body, bytes) else json.dumps(body).encode())
        return httpx.Response(404)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler), follow_redirects=True)

    def lists(self) -> int:
        return sum(1 for c in self.calls if c.url.host == "api.github.com")


async def _run(gh: GitHub, **over: Any) -> dict[str, Any]:
    async with gh.client() as c:
        return await service.refresh(c, _settings(**over) if over else get_settings(), cache.get_redis())


async def _stored(repo: str) -> dict[str, Any] | None:
    raw = await cache.get_redis().get(service.answer_key(repo, HOST))
    return json.loads(raw) if raw else None


async def test_the_newest_and_the_highest_required_through_the_redirects(repo: str) -> None:
    gh = GitHub(repo, [_release(repo, 3, required=True), _release(repo, 4, required=True), _release(repo, 5)])
    doc = await _run(gh)
    assert doc["answer"]["version_code"] == 5 and doc["answer"]["min_version_code"] == 4
    assert doc["answer"]["published_at"].endswith("Z")
    assert await _stored(repo) == doc
    assert not [c for c in gh.calls if c.url.host != "api.github.com" and "authorization" in c.headers]


async def test_the_token_goes_to_the_api_only_and_a_refused_token_is_retried_without(repo: str) -> None:
    gh = GitHub(repo, [_release(repo, 5)])
    doc = await _run(gh, android_release_github_token=SecretStr("t0ken"))
    assert doc["answer"]["version_code"] == 5
    assert [c.url.host for c in gh.calls if "authorization" in c.headers] == ["api.github.com"]
    gh.refuse_token = True
    gh.calls.clear()
    await cache.get_redis().delete(service.answer_key(repo, HOST))
    doc = await _run(gh, android_release_github_token=SecretStr("expired"))
    assert doc["answer"]["version_code"] == 5 and gh.lists() == 2


async def test_a_failed_download_writes_nothing_so_the_required_release_stays(repo: str) -> None:
    """EC-2: a 502 on the required release's file is not a bad file."""
    rels = [_release(repo, 4, required=True), _release(repo, 5)]
    assert (await _run(GitHub(repo, rels)))["answer"]["min_version_code"] == 4
    before = await _stored(repo)
    r = cache.get_redis()
    for rel, _ in rels:
        await r.delete(f"android:asset:{rel['assets'][1]['id']}")
    gh = GitHub(repo, rels)
    gh.fail_download = "0.1.4-"
    with pytest.raises(service.FetchFailed):
        await _run(gh)
    assert await _stored(repo) == before
    assert await r.get(f"android:asset:{rels[0][0]['assets'][1]['id']}") is None


@pytest.mark.parametrize("listing", [{"message": "x"}, "oops", None])
async def test_a_list_that_is_not_a_list_writes_nothing(repo: str, listing: Any) -> None:
    gh = GitHub(repo, [_release(repo, 5)])
    await _run(gh)
    before = await _stored(repo)
    gh.listing = listing
    with pytest.raises(service.FetchFailed):
        await _run(gh)
    assert await _stored(repo) == before


async def test_a_rate_limited_list_writes_nothing(repo: str) -> None:
    gh = GitHub(repo, [_release(repo, 5)])
    gh.list_status = 403
    with pytest.raises(service.FetchFailed):
        await _run(gh)
    assert await _stored(repo) is None


async def test_bad_files_are_skipped_and_the_rest_still_count(repo: str) -> None:
    gh = GitHub(repo, [_release(repo, 3, required=True),
                       _release(repo, 6, required=True, file={"required": "true"}),
                       _release(repo, 7, file={"apk_url": "https://evil.example/x.apk"}),
                       _release(repo, 5)])
    doc = await _run(gh)
    assert (doc["answer"]["version_code"], doc["answer"]["min_version_code"]) == (5, 3)


async def test_a_file_that_is_not_utf8_is_skipped_and_not_cached(repo: str) -> None:
    rel, _ = _release(repo, 5)
    gh = GitHub(repo, [(rel, b"\xff\xfe\x00")])  # type: ignore[list-item]
    doc = await _run(gh)
    assert doc["answer"] is None
    assert await cache.get_redis().get(f"android:asset:{rel['assets'][1]['id']}") is None


async def test_the_files_are_read_once_then_from_the_cache(repo: str) -> None:
    gh = GitHub(repo, [_release(repo, 4), _release(repo, 5)])
    await _run(gh)
    downloads = len([c for c in gh.calls if c.url.host != "api.github.com"])
    gh.calls.clear()
    await _run(gh)
    assert downloads == 4 and [c.url.host for c in gh.calls] == ["api.github.com"]


async def test_no_file_for_this_host_is_a_null_answer_and_says_which_hosts_have_one(
        repo: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Delta 3: written as null, never a delete, so the API answers 200 null, not 503."""
    gh = GitHub(repo, [_release(repo, 5, host="polysil-test.pranayx.tech")])
    doc = await _run(gh)
    assert doc["answer"] is None and (await _stored(repo) or {})["answer"] is None
    assert "android.no_release_for_host" in capsys.readouterr().out


# ── the endpoint ─────────────────────────────────────────────────────────────

async def test_the_endpoint_needs_no_sign_in_and_reads_the_answer(
        client: httpx.AsyncClient, repo: str) -> None:
    r = await client.get(f"{V1}/app/android/latest")
    assert r.status_code == 503 and r.json()["error"]["code"] == "releases_unavailable"
    assert r.headers["cache-control"] == "no-store" and r.headers["retry-after"] == "60"
    await _run(GitHub(repo, [_release(repo, 4, required=True), _release(repo, 5)]))
    service._COPIES.clear()
    r = await client.get(f"{V1}/app/android/latest", params={"version_code": "4"})
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=300"
    data = r.json()["data"]
    assert (data["version_code"], data["min_version_code"], data["notes"]) == (5, 4, "build 5")
    assert set(data) == {"version_code", "version_name", "apk_url", "sha256", "size_bytes", "notes",
                         "published_at", "min_version_code"}


@pytest.mark.parametrize("q", ["abc", "", "0.1.4", "x" * 500, "٣"])
async def test_a_bad_version_code_query_never_changes_the_answer(
        client: httpx.AsyncClient, repo: str, q: str) -> None:
    await _run(GitHub(repo, [_release(repo, 5)]))
    r = await client.get(f"{V1}/app/android/latest", params={"version_code": q})
    assert r.status_code == 200 and r.json()["data"]["version_code"] == 5


async def test_nothing_found_answers_200_null(client: httpx.AsyncClient, repo: str) -> None:
    await _run(GitHub(repo, []))
    r = await client.get(f"{V1}/app/android/latest")
    assert r.status_code == 200 and r.json() == {"data": None}


class _DeadRedis:
    def __init__(self) -> None:
        self.calls = 0

    async def get(self, key: str) -> str:
        self.calls += 1
        raise ConnectionError("redis down")


async def test_redis_down_serves_this_process_copy_and_tries_again_a_minute_later(
        repo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    await _run(GitHub(repo, [_release(repo, 5)]))
    s = get_settings()
    assert (await service.read(s, cache.get_redis()) or {})["answer"]["version_code"] == 5
    now = [10_000.0]
    monkeypatch.setattr(service.time, "monotonic", lambda: now[0])
    service._COPIES[service.answer_key(repo, HOST)].checked = now[0]
    dead = _DeadRedis()
    now[0] += 61
    for _ in range(20):
        doc = await service.read(s, dead)  # type: ignore[arg-type]
        assert doc is not None and doc["answer"]["version_code"] == 5
    assert dead.calls == 1, "one Redis try, then the copy for a minute"
    now[0] += 61
    await service.read(s, dead)  # type: ignore[arg-type]
    assert dead.calls == 2


async def test_redis_down_and_no_copy_is_none(repo: str) -> None:
    assert await service.read(get_settings(), _DeadRedis()) is None  # type: ignore[arg-type]


async def test_a_stale_answer_is_served_and_logged(repo: str, capsys: pytest.CaptureFixture[str]) -> None:
    old = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(hours=2)).isoformat()
    await cache.get_redis().set(service.answer_key(repo, HOST), json.dumps({"answer": None, "fetched_at": old}))
    assert await service.read(get_settings(), cache.get_redis()) == {"answer": None, "fetched_at": old}
    assert "android.answer_stale" in capsys.readouterr().out


async def test_the_worker_job_runs_and_swallows_a_failure(
        repo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from worker.jobs import android as job
    gh = GitHub(repo, [_release(repo, 5)])
    real: Callable[..., httpx.AsyncClient] = httpx.AsyncClient
    monkeypatch.setattr(job.httpx, "AsyncClient",
                        lambda **k: real(transport=httpx.MockTransport(gh.handler), **k))
    await job.android_release_refresh({})
    assert (await _stored(repo) or {})["answer"]["version_code"] == 5
    gh.list_status = 500
    await job.android_release_refresh({})
    assert (await _stored(repo) or {})["answer"]["version_code"] == 5


def test_the_host_defaults_to_the_frontends() -> None:
    s = Settings(public_web_url="https://CRM.Example.com", android_release_host="")
    assert s.android_release_host == "crm.example.com"
    assert Settings(android_release_host=" Staging.Example ").android_release_host == "staging.example"


async def test_an_empty_token_setting_is_no_token() -> None:
    """Code review F-3: compose passes ${VAR:-}; "" must not become `Bearer `."""
    assert Settings(android_release_github_token="").android_release_github_token is None


class _Moved(GitHub):
    """Code review F-4: the list redirects, to the API (a renamed repo) or elsewhere."""

    def __init__(self, repo: str, releases: Any, target: str) -> None:
        super().__init__(repo, releases)
        self.target = target

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com" and "/repos/" in str(request.url):
            self.calls.append(request)
            return httpx.Response(301, headers={"location": self.target})
        if request.url.host == "mirror.example":
            self.calls.append(request)
            return httpx.Response(200, json=self.listing)
        if str(request.url).startswith("https://api.github.com/repositories/"):
            self.calls.append(request)
            return httpx.Response(200, json=self.listing)
        return super().handler(request)


async def test_a_renamed_repo_is_followed_with_the_token(repo: str) -> None:
    gh = _Moved(repo, [_release(repo, 5)], "https://api.github.com/repositories/1/releases?per_page=100")
    doc = await _run(gh, android_release_github_token=SecretStr("t0ken"))
    assert doc["answer"]["version_code"] == 5
    moved = [c for c in gh.calls if "/repositories/" in str(c.url)]
    assert moved and all("authorization" in c.headers for c in moved)


async def test_the_token_never_follows_a_redirect_to_another_host(repo: str) -> None:
    gh = _Moved(repo, [_release(repo, 5)], "https://mirror.example/releases")
    await _run(gh, android_release_github_token=SecretStr("t0ken"))
    elsewhere = [c for c in gh.calls if c.url.host != "api.github.com"]
    assert any(c.url.host == "mirror.example" for c in elsewhere)
    assert not [c for c in elsewhere if "authorization" in c.headers]


async def test_one_failed_download_stops_the_others(repo: str) -> None:
    """Code review F-5: nothing downloads or caches after the run has failed."""
    rels = [_release(repo, n) for n in range(1, 8)]
    gh = GitHub(repo, rels)
    gh.fail_download = "0.1.1-"
    with pytest.raises(service.FetchFailed):
        await _run(gh)
    seen = len(gh.calls)
    import asyncio
    await asyncio.sleep(0.2)
    assert len(gh.calls) == seen


async def test_over_the_limit_is_429_and_a_broken_limiter_still_answers(
        client: httpx.AsyncClient, repo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Code review F-7."""
    await _run(GitHub(repo, [_release(repo, 5)]))

    async def over(*a: Any, **k: Any) -> bool:
        return True

    async def broken(*a: Any, **k: Any) -> bool:
        raise ConnectionError("redis down")

    monkeypatch.setattr(cache, "hit_rate_limit", over)
    r = await client.get(f"{V1}/app/android/latest")
    assert r.status_code == 429 and r.headers["cache-control"] == "no-store"
    assert r.json()["error"]["code"] == "rate_limited"
    monkeypatch.setattr(cache, "hit_rate_limit", broken)
    r = await client.get(f"{V1}/app/android/latest")
    assert r.status_code == 200 and r.json()["data"]["version_code"] == 5
