---
date: 2026-12-09
type: fix
title: The front page builds with mocks off
dataIds:
  - SITE-001
  - SITE-002
author: Nakul Srivastava
breaking: false
---

## Before

Integration at 7bad1bf (#284) did not build on the test box. `next build` stopped on `/` with "useSearchParams() should be wrapped in a suspense boundary". The website's sign-in keeps its open state in the URL through nuqs (`?sign-in=1`). Four parts of the front page read it without a Suspense boundary: the header's "Sign in", the footer's "Sign in with mobile", the hero's sign-in buttons and the sign-in dialog.

CI passed because it builds with `NEXT_PUBLIC_APP_ENV=feature`. There the mock gate holds the page back until the mocks start, so the server never reached those parts. The test box builds with `staging`, and staging and production force mocks off.

## Now

- Each part that reads the URL sits behind its own `<Suspense>`. Until the URL is read, which only happens while the page loads, the same button shows without its click handler, so nothing shifts. The dialog shows nothing until then.
- The rest of `/` still renders on the server: the hero, about, products and contact, with the JSON-LD. `/` stays a dynamic route (ƒ).
- `next build` passes with `NEXT_PUBLIC_APP_ENV=staging` and with `production`, both with mocks off.

## Discussion

- Wrapping the whole page in one boundary would also have built, but the server would have sent an empty page. Search engines and slow phones would lose the front page's text.
- CI still builds only with `feature`, so a mistake like this can reach integration again. A second build with `NEXT_PUBLIC_APP_ENV=staging` in `checks.yml` would catch it. It is not in this pull request.

## Files changed

- `src/components/layout/website-shell.tsx`: the header's and footer's sign-in buttons behind Suspense, with the same button as the fallback.
- `src/features/website/components/site-front-page.tsx`: the hero's sign-in buttons and the sign-in dialog behind Suspense.
- `src/components/layout/website-shell.test.tsx`: new.

## Tests

- `src/components/layout/website-shell.test.tsx`: "[SITE-001] The website shell's sign-in buttons" opens the sign-in from the header and from the footer.
- `src/features/website/components/website.test.tsx`: "[SITE-001] The public front page" still opens the sign-in from the hero.
- `NEXT_PUBLIC_APP_ENV=staging NEXT_PUBLIC_API_MOCKING=disabled npx next build` and the same with `production`: both pass. Before the fix, the staging build failed on `/`.
