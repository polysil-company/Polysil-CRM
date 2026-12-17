---
date: 2026-12-11
type: chore
title: CI also builds the frontend as the test box does
dataIds:
  - SITE-001
author: Nakul Srivastava
breaking: false
---

## Before

CI built the frontend once, with `NEXT_PUBLIC_APP_ENV=feature`. There the mock gate holds pages back until the mocks start, so the build never reaches some of the code a deployed build renders. The test box builds with `staging`, where mocks are forced off. In #284 the front page read the URL without a Suspense boundary. CI passed, and the box's build stopped on `/`. #285 fixed the page.

## Now

_Frontend: checks and build_ builds a second time, as the test box does: `NEXT_PUBLIC_APP_ENV=staging`, `NEXT_PUBLIC_API_BASE_URL=/api/v1`, `NEXT_PUBLIC_API_MOCKING=disabled` and `API_PROXY_TARGET=http://polysil-api:8000`. These are the values in `backend/infra/frontend/Dockerfile`. A pull request that would break the box's build now fails CI first.

## Discussion

- The step needs no backend and no secrets. Nothing the build renders calls the API: `/` reads the site while it serves a request, not while it builds. The step's log has no connection to `polysil-api`.
- It adds one build, about as long as the feature build, to the job. It runs in the same job so it reuses the installed dependencies.
- If the Dockerfile's values change, this step should change with them. The comment on the step says where they come from.

## Files changed

- `.github/workflows/checks.yml`: the staging build step in _Frontend: checks and build_.
- `docs/CI-CD.md`: the job's commands, and why there are two builds.

## Tests

- With `.env.local` moved aside, as on CI: the same command as the new step, run on the front page as it was before #285, failed with "useSearchParams() should be wrapped in a suspense boundary at page "/"". On the current code it passes.
