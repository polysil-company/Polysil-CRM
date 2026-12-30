"""Picking this site's Android release (FS-101 rules 2, 5 to 8)."""

# ruff: noqa: E501  (test data kept on one line)

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from api.domain.android_release import (
    Asset,
    GitHubRelease,
    candidates,
    decode,
    for_host,
    load,
    other_hosts,
    parse,
    pick,
    release_from_api,
)

HOST = "crm.polysilirrigation.com"
REPO = "polysil-company/Polysil-CRM"
T0 = dt.datetime(2026, 12, 3, 10, tzinfo=dt.UTC)


def apk_url(v: str = "0.1.4") -> str:
    return f"https://github.com/{REPO}/releases/download/android-v{v}/polysil-tracking-{v}-{HOST}.apk"


def gh(rid: int = 1, v: str = "0.1.4", size: int = 9876543, at: dt.datetime = T0, **over: Any) -> GitHubRelease:
    base: dict[str, Any] = {"id": rid, "tag": f"android-v{v}", "draft": False, "published_at": at,
                            "assets": (Asset(f"polysil-tracking-{v}-{HOST}.apk", apk_url(v), size),
                                       Asset(f"polysil-tracking-{v}-{HOST}.json", "https://x/json", 400))}
    return GitHubRelease(**{**base, **over})


def doc(v: str = "0.1.4", **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version_code": 5, "version_name": v, "host": HOST, "apk_url": apk_url(v),
        "sha256": "a" * 64, "size_bytes": 9876543, "required": False,
        "notes": "Download Excel works in the app.", "published_at": "2026-12-03T10:00:00"}
    return {**base, **over}


def test_a_good_file_parses_with_the_releases_publish_time() -> None:
    r = parse(doc(), gh(), HOST, REPO)
    assert r is not None and (r.version_code, r.required, r.notes, r.release_id) == (5, False, "Download Excel works in the app.", 1)
    assert r.published_at == T0, "EC-9: GitHub's time, not the file's naive one"


@pytest.mark.parametrize("bad", [
    {"host": "polysil-test.pranayx.tech"},
    {"apk_url": "https://evil.example/x.apk"},
    {"apk_url": apk_url("0.1.3")},
    {"sha256": "abc"},
    {"sha256": "b" * 64 + "\n"},
    {"version_code": "5"},
    {"version_code": True},
    {"version_code": 5.0},
    {"version_code": 2_100_000_001},
    {"version_code": 0},
    {"size_bytes": True},
    {"size_bytes": 123},
    {"required": "false"},
    {"version_name": ""},
])
def test_a_bad_file_is_skipped(bad: dict[str, Any]) -> None:
    assert parse(doc(**bad), gh(), HOST, REPO) is None


@pytest.mark.parametrize("top", [[], None, "x", 5])
def test_a_file_that_is_not_an_object_is_skipped(top: Any) -> None:
    assert parse(top, gh(), HOST, REPO) is None


def test_an_apk_missing_from_its_release_is_skipped() -> None:
    """EC-4: a required update that installs nothing new would block for ever."""
    release = gh(assets=(Asset(f"polysil-tracking-0.1.4-{HOST}.json", "https://x/json", 400),))
    assert parse(doc(), release, HOST, REPO) is None


def test_an_upper_case_host_and_sha_are_accepted() -> None:
    r = parse(doc(host=HOST.upper(), sha256="A" * 64), gh(), HOST, REPO)
    assert r is not None and r.sha256 == "a" * 64


def test_notes_lose_control_characters_and_keep_gujarati() -> None:
    r = parse(doc(notes="નવું\x00 સંસ્કરણ\x07" + "x" * 2000, version_name="v" * 100), gh(), HOST, REPO)
    assert r is not None and r.notes is not None
    assert r.notes.startswith("નવું સંસ્કરણ") and len(r.notes) == 1000 and len(r.version_name) == 32


def test_the_newest_and_the_highest_required() -> None:
    rs = [parse(doc(v, version_code=c, required=req), gh(i, v), HOST, REPO)
          for i, (v, c, req) in enumerate([("0.1.2", 3, True), ("0.1.3", 4, True), ("0.1.4", 5, False)], 1)]
    got = pick(r for r in rs if r)
    assert got is not None and (got.release.version_code, got.min_version_code) == (5, 4)


def test_no_required_release_means_zero_and_no_release_means_none() -> None:
    r = parse(doc(), gh(), HOST, REPO)
    got = pick([r] if r else [])
    assert got is not None and got.min_version_code == 0
    assert pick([]) is None


def test_a_tie_takes_the_later_release_then_the_higher_id() -> None:
    a = parse(doc(notes="first"), gh(1, at=T0), HOST, REPO)
    b = parse(doc(notes="second"), gh(2, at=T0 + dt.timedelta(days=1)), HOST, REPO)
    c = parse(doc(notes="third"), gh(3, at=T0 + dt.timedelta(days=1)), HOST, REPO)
    assert a and b and c
    got = pick([a, c, b])
    assert got is not None and got.release.notes == "third"


@pytest.mark.parametrize(("name", "ours"), [
    (f"polysil-tracking-0.1.4-{HOST}.json", True),
    (f"polysil-tracking-0.1.4-{HOST.upper()}.json", True),
    ("polysil-tracking-0.1.4-polysil-test.pranayx.tech.json", False),
    (f"polysil-tracking-0.1.4-{HOST}.apk", False),
    (f"polysil-tracking--{HOST}.json", False),
    ("notes.json", False),
])
def test_only_this_sites_release_files(name: str, ours: bool) -> None:
    assert for_host(name, HOST) is ours


def test_candidates_skip_drafts_other_tags_and_big_files() -> None:
    assert len(candidates(gh(), HOST)) == 1
    assert candidates(gh(draft=True), HOST) == []
    assert candidates(gh(tag="web-v1.0"), HOST) == []
    big = gh(assets=(Asset(f"polysil-tracking-0.1.4-{HOST}.json", "https://x/json", 50_000),))
    assert candidates(big, HOST) == []


def api_obj(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": 7, "tag_name": "android-v0.1.4", "draft": False, "prerelease": False,
        "published_at": "2026-12-03T10:00:00Z",
        "assets": [{"id": 70, "name": f"polysil-tracking-0.1.4-{HOST}.apk", "state": "uploaded",
                    "size": 9876543, "browser_download_url": apk_url()},
                   {"id": 71, "name": f"polysil-tracking-0.1.4-{HOST}.json", "state": "uploaded",
                    "size": 400, "browser_download_url": "https://x/json"}]}
    return {**base, **over}


def test_a_release_from_the_api() -> None:
    r = release_from_api(api_obj())
    assert r is not None and (r.id, r.published_at, len(r.assets)) == (7, T0, 2)
    assert [a.id for a in candidates(r, HOST)] == [71]


@pytest.mark.parametrize("over", [
    {"draft": True, "published_at": None},
    {"draft": None},
    {"tag_name": "v1.0"},
    {"published_at": "2026-12-03T10:00:00"},
    {"published_at": None},
    {"id": True},
    {"published_at": "0001-01-01T00:00:00+05:30"},
])
def test_drafts_other_tags_and_naive_times_are_not_releases(over: dict[str, Any]) -> None:
    assert release_from_api(api_obj(**over)) is None


def test_an_upload_that_never_finished_is_neither_a_file_nor_the_apk() -> None:
    obj = api_obj()
    obj["assets"][1]["state"] = "starter"
    r = release_from_api(obj)
    assert r is not None and candidates(r, HOST) == []
    obj = api_obj()
    obj["assets"][0]["state"] = "starter"
    r = release_from_api(obj)
    assert r is not None and parse(doc(), r, HOST, REPO) is None


def test_a_lower_case_repo_setting_still_matches() -> None:
    assert parse(doc(), gh(), HOST, REPO.lower()) is not None


def test_decoding_a_file() -> None:
    assert decode('{"a": "નવું"}'.encode()) == '{"a": "નવું"}'
    assert decode(b"\xff\xfe") is None
    assert decode(b" " * (16 * 1024 + 1)) is None
    assert load('{"version_code": ' + "9" * 5000 + "}") is None, "a huge number is a bad file, not a crash"
    assert load("[" * 100_000) is None
    assert load('{"a": 1}') == {"a": 1}


def test_the_hosts_that_have_files() -> None:
    r = release_from_api(api_obj())
    assert r is not None and other_hosts([r]) == {HOST}


@pytest.mark.parametrize("assets", [5, True, "x", {"a": 1}])
def test_assets_that_are_not_a_list_give_a_release_with_none(assets: Any) -> None:
    r = release_from_api(api_obj(assets=assets))
    assert r is not None and r.assets == ()
