---
date: 2026-12-15
type: feature
title: The website opens on its sign-in, at farmer-friendly text sizes, with a
  drawn farm scene
dataIds:
  - SITE-001
author: Claude
breaking: false
---

## Before

- The website's address (`/`) opened on a landing page: a hero, "Who we are", the product range, a member band and contact details. Signing in was a dialog opened from its buttons (`/?sign-in=1`).
- The developer pointed out that the client asked for a login page, with every detail visible only after sign-in.
- The website used the CRM's dense type scale (13px card text), which is too small for farmers reading on a phone.
- The CRM's sign-in panel showed an abstract animation of drip lines and drops. The developer asked for a picture of the business instead.

## Now

- **`/` is the website's sign-in.**
  - The mobile number and code form comes first, with what a farmer gets after signing in and a toll-free number for trouble.
  - Beside the form on a desktop (below it on a phone) is a teal panel with the admin's headline and line and the products marked for the public page, by name. It shows over the admin's picture, or over a drawn farm scene when there is none (there is none on the live site today).
  - At the foot are the admin's paragraph about Polysil, the contact details, the social links and **Staff and dealer sign-in**.
  - A browser that signed in before is offered **Go to my page** or **Use another number**.
  - SEO is unchanged: server-rendered metadata, Open Graph and JSON-LD from `GET /public/site`.
- **Sign-in links:** a signed-out visitor to a member page goes to `/?next=/portal/…` and returns there after signing in. Old `/?sign-in=1` links still land on the sign-in.
- **Larger text on the website:** a new token utility, `type-reading`, raises every size up to `text-lg` by one step inside the website (on `/` and the `/portal` pages). The same `text-sm` class reads 15px there and 13px in the CRM, and body text is 16px.
- **The farm scene** (`FarmScene`, a shared pattern) replaces the drip animation on the CRM's sign-in panel too.
  - It shows a sunrise over the Polysil works on a hill, trees, and curved crop rows on tilled soil with a drip lateral along each row, watered by a mini sprinkler.
  - Natural colours come from new `--scene-*` tokens. They are the same in light and dark, as a photo would be.
  - Only the sprinkler's water moves, and nothing moves with reduced motion.
- **Admin wording:** "Front page" now reads "Sign-in page" (the settings group, the picture, the products toggle "Also named on the sign-in page", the tab "Sign-in page & SEO").
- **Mock:** the mock site has no hero picture, as on the live API, so it shows the farm scene. The unused sample `hero.svg` is removed.

## Discussion

- **This reverses locked decision 2 of 4 Dec**, which made `/` a public front door. `Docs/Decisions.md` records the change.
- The admin's words still have a place on the page. Search engines and strangers still learn what Polysil does, and nothing the admin edits goes unused.
- **Rejected: keeping the landing page with a bigger sign-in.** The client asked for a login page.
- **Rejected: scaling the whole site with the root font size.** That would also change control heights and spacing, which are set in `rem`. Overriding only the text tokens keeps layouts as designed.
- **Rejected: a stock photo for the scene.** We have no photos of the client's own, and a stock farm would not show their works. The drawing uses the brand's teal, sun and sand with natural greens and soil.
- **Follow-up:** when the client sends photos of the plant or a field, the admin uploads one as the sign-in page picture, and it replaces the drawing.

## Files changed

- `src/app/(site)/page.tsx`, `src/app/(site)/layout.tsx` — `/` renders the sign-in page and reads `next`. The layout carries the display face and `type-reading`.
- `src/features/website/components/site-sign-in-page.tsx` — new: the sign-in page (the form, the signed-in card, the brand panel, the contact foot).
- `src/features/website/components/site-front-page.tsx`, `website-sign-in-dialog.tsx` — removed.
- `src/components/patterns/farm-scene.tsx`, `farm-scene.stories.tsx` — new: the drawn farm scene and its stories.
- `src/features/auth/components/auth-frame.tsx` — the CRM's sign-in panel shows the farm scene. `drip-field.tsx` is removed.
- `src/components/layout/website-shell.tsx` — only the signed-in variant remains. The public header, footer sign-in and anchor links are gone.
- `src/app/(portal)/portal/layout.tsx` — `type-reading` on the member pages.
- `src/lib/auth/redirects.ts`, `src/features/auth/components/auth-gate.tsx` — `websiteSignInPath` gives `/` or `/?next=…`.
- `src/styles/tokens.css`, `Docs/Design-System.md` — the `type-reading` utility and the `--scene-*` colours, with their explanation.
- `src/features/website/components/admin/*`, `src/components/layout/navigation.ts`, `src/features/website/lib/site-sections.ts`, `src/features/website/api/website.schemas.ts` — wording from "front page" to "sign-in page".
- `src/mocks/data/website.ts`, `public/website-samples/hero.svg` — no hero picture in the mock, and the unused sample is removed.
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md`, `Docs/Decisions.md`, `Docs/Tested-Features.md` — SITE-001 described as the sign-in page.
- `e2e/smoke.spec.ts` — the `[APP-001]` journey goes from `/` through **Go to my page** (the signed-in card) instead of the old header's **My account**.
- `Docs/screenshots/website/sign-in-page-*`, `company-*`, `products-*`, `Docs/screenshots/auth/sign-in-sarthi-*` — new and retaken screenshots. `front-page-*` and `sign-in-dialog-*` are removed.

## Tests

- `src/features/website/components/website.test.tsx`, "[SITE-001] The website opens on its sign-in": the form comes first, beside the admin's headline and public product names (a hidden product is not listed), with the staff link.
- `src/components/layout/website-shell.test.tsx`, "[SITE-004] The website's frame for signed-in visitors": member links, the open page marked, sign-out, and the footer pages.
- `src/lib/auth/redirects.test.ts`, "[SITE-002] websiteSignInPath" and the proxy cases: `/` and `/?next=…`.
- `e2e/smoke.spec.ts`, "[APP-001] App shell": a signed-in visitor at `/` sees the sign-in page, goes on to My page, then back to the main app (desktop and phone).
- `src/components/patterns/farm-scene.stories.tsx`: renders the panel and the phone band, with accessibility checks.
- **By hand:**
  - Open `/` on a phone and a desktop, in light and dark: the form comes first, and the scene shows the works, rows and sprinkler.
  - Open `/portal/team` signed out: it lands on `/?next=%2Fportal%2Fteam`.
  - Open `/sign-in`: the CRM panel shows the same scene behind the chariot.
