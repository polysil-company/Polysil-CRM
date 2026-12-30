# Android update check: backend ready (FS-101)

The endpoint APP-017 needs (frontend PR #274) is ready. Point the app at it in place of the mocks.

## The call

`GET /api/v1/app/android/latest`, at app launch. **No sign-in.** Optional query `version_code=<the app's own>`: only logged.

```json
{"data": {"version_code": 5, "version_name": "0.1.4", "apk_url": "https://github.com/...apk",
          "sha256": "<64 hex>", "size_bytes": 9876543, "notes": "Download Excel works in the app.",
          "published_at": "2026-12-03T10:00:00Z", "min_version_code": 4}}
```

| Answer | Do |
|---|---|
| `200`, `data` present | the app's code below `min_version_code`: block until updated. Below `version_code`: show the banner. **At or above `version_code`: show nothing** (a rolled-back release then does nothing) |
| `200 {"data": null}` | no release for this site; carry on |
| `503 releases_unavailable` | carry on; ask again later (`Retry-After: 60`) |
| `429 rate_limited` | carry on |

Never block the app on an error from this call.

## Where the answer comes from

The backend reads this site's release files from the public repo's GitHub Releases every 5 minutes. A file is `polysil-tracking-<version>-<host>.json` beside the APK, as your release workflow writes it. A new release shows here within about 11 minutes. No backend deploy is needed.

The backend skips a file when:

- `required` is not a JSON true or false;
- `version_code` or `size_bytes` is not a whole number;
- `apk_url` is not the same release's own APK;
- `size_bytes` does not match the APK GitHub lists.

## Things to check on your side

- **Host.** Production serves the files whose `host` is `crm.polysilirrigation.com`. The test site serves `host: "staging"`, as BE-048 says: staging sets `ANDROID_RELEASE_HOST=staging`.
- **How the app calls the API.** This is an unauthenticated GET. From a WebView it is a cross-origin call, and the app's origin must be allowed by CORS. With native HTTP it is not. Which one does the app use?
- **Timeout.** The endpoint answers at once from a cache. A short timeout (5 s) is fine.
- **Dev box.** Locally the answer is `503` until the worker has run once.
