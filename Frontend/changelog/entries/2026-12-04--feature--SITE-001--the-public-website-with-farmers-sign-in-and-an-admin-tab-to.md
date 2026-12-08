---
date: 2026-12-04
type: feature
title: The public website, with farmers' sign-in and an Admin tab to edit it
dataIds:
  - SITE-001
  - SITE-002
  - SITE-003
  - SITE-004
  - SITE-005
  - SITE-006
  - SITE-007
  - SITE-008
  - SITE-009
  - SITE-010
  - SITE-011
  - SITE-012
  - SITE-013
  - CMPL-004
  - RATE-002
  - LEAD-021
  - RWD-005
  - MKT-007
  - ADMN-010
  - QUOT-018
  - RPT-007
  - TGT-003
author: Claude
breaking: false
---

## Before

There was no website. `/` sent everyone to `/dashboard`, with a `TODO(SITE-001)` saying the public website would live there. Farmers had the portal page at `/portal` (FARM-001), but only farmers the CRM already knew could sign in. Nothing showed the company, its products or its team, and nothing could be edited.

## Now

The client's sheet _Customer relationship app flow_ (4 Dec 2026), built in this repo as route groups that reuse the CRM's tokens, logo and components.

- **The public front page at `/`** (SITE-001) is the only page anyone can see. It has a hero with the headline, a line under it, a 3:4 picture and the toll-free number, plus three promises. Below come **Who we are** with the six pages a visitor finds after signing in, **The range** with the products the admin marks for the front page (name, family and photo, no details), a teal **Already bought from Polysil?** band, and **Talk to us** with toll free, WhatsApp, email, address and social links. Every call to action opens **Sign in with mobile**. A visitor who is already signed in gets **My account** instead.
- **Sign in with mobile** (SITE-002) is a dialog on the front page (`/?sign-in=1`), so a link can open it. It takes a mobile number and a 6-digit code, with `purpose: website`. Any number may sign in: a new one becomes a farmer and a website lead. A signed-out visitor to a member page comes back here with `next` kept.
- **A newcomer gives a name and place once** (SITE-003): name, state, district, an optional taluka and village, crops and what they need. Until then their page asks only for that. A newcomer's empty name no longer breaks `GET /auth/me` (it was a contract error that left the splash spinning).
- **The signed-in website** (SITE-004), at `/portal` and its pages, each with its own heading and drip line:
  - **My page**: "Namaste, {name}", the admin's welcome message, then **What would you like to do?** (raise a complaint, ask for a quote, give feedback, call toll free). Then the farmer's record from FARM-001 (orders, quotations, complaints, enquiries) and **Get to know Polysil**. Staff and dealers who open it are told it is the farmers' view, with **Go to the main app**.
  - **About Polysil**: vision and mission, core values, milestones as a timeline, the brand story, and certifications that open in a lightbox.
  - **Products & services**: a family filter and product cards in 3:4. A product opens with its photos, description, sizes, features, benefits and advantages, then **Want to buy?** with **Ask for a quote** and **Call us**. Services follow.
  - **Our team**: groups as chips, with people under each group.
  - **Gallery & CSR**: albums with a "+N" tile, opening in a lightbox with arrow keys.
  - **Downloads**: grouped by category, with type and size.
  - **Contact us**: the contact tiles and the social channels' QR codes.
  - Every page has a skeleton, an error with retry, "Nothing here yet", and "The portal is closed" while Company settings has the farmers' portal off.
- **Farmers' actions** (SITE-005 … SITE-007) are dialogs that a link can open (`?action=complaint|request|feedback`). Each ends with the number to quote.
  - **Raise a complaint**: which order (or none), and what went wrong in up to 2,000 letters.
  - **Ask for a quote**: products to tick (preselected from a product), hectares and a note. A product or a note is needed.
  - **Give feedback**: 1 to 5 stars and a few words.
  - The backend's 422 messages land on the fields; a missing profile (409) asks for it first.
- **Aligned to the backend's FS-096 and FS-097 handovers (8 Dec, #280):**
  - **Refusals in words:** no district yet (`no_territory`), no one taking complaints there (`no_checker`), three sent today (`429 too_many`), an order that isn't theirs (on the order field), and the profile first (`profile_required`), on every form.
  - **A fourth request in a day** gets the latest one back (`created: false`): "We have your request…" with its number, not a new one.
  - Complaints and feedback need only one character, as the backend.
  - **Staff on the website** get no code: the code screen says so, with **Staff sign in on the CRM**.
  - **The share picture** goes through the Next.js optimiser at 1200 px wide, and the optimiser keeps pictures 50 minutes (`minimumCacheTTL: 3000`), under the media links' life.
  - **Complaint check (CMPL-004):** a website complaint has no owner, so **Return** asks who fills in its lines, DC and supply date; severity shows on **Approve** only, as the backend.
  - **Ratings (RATE-002):** a farmer's website feedback is a `general` rating. The ratings page lists it under **Website**, with the farmer's name and mobile; a dealer never sees it.
- **Admin · Public website** (`/public-website`, SITE-008 … SITE-012) is a new item under Admin for whoever holds the `website` module. Each tab is in the URL.
  - **Front page & SEO**: the welcome message; the hero headline, line and picture; the intro; the contact details; and search engines and sharing (title and description with counters and a Google preview, keywords, share picture, site address, Google verification). One **Save settings**.
  - One tab per website page. Each section (vision, products, team members…) lists its items with a thumbnail, **Hidden** and **On front page** badges, and buttons to move up and down, show or hide, edit and delete. On a phone the buttons take their own line.
  - **The editor** shows only the fields the section has. Product lists take one entry per line. Every picture field says the shape and size to upload (for example "Portrait 3:4 · 1200 × 1600 px · JPEG, PNG or WebP, up to 8 MB"). It previews each upload in that shape, warns "Cropped to fit" when a picture is another shape, and lets the admin reorder and remove pictures. Files over the limit or of the wrong type are refused before upload.
  - A warning says when farmers can't sign in because the portal is off, with a link to Company settings.
- **Search engines** (SITE-013): the front page has the admin's title, description, keywords, canonical address, Open Graph and Twitter cards, and Google verification, plus Organization JSON-LD with contact point, channels and products. `robots.txt` allows only the front page; `sitemap.xml` lists it once a site address is set.
- **Type:** Archivo, semi-expanded, for the website's headings only, loaded by its layouts so the CRM never downloads it. Body text stays Geist, and numbered overlines use Geist Mono. The teal drip line divides sections.
- Phone first, from 360px; light and dark; keyboard and screen reader names throughout.
- **The December screens (#280), checked in a browser and given stories (8 Dec):** each was opened on a 360 px phone and a desktop, light and dark, on the mock backend, and saved to `Docs/screenshots/` (the win-request banner, visits and km, the dealer rating, team targets, the price list, Reports to, item pictures, the deposit per state, points on an order, website feedback in Ratings, the front page and the staff link). That found two layout faults, now fixed:
  - **Ratings on a phone:** with the fifth kind, **Website**, the kind chips squeezed: "All kinds" broke onto two lines and **Website** was cut off. The chips now stay on one line and the row scrolls.
  - **Points on an order, on a phone:** the card's description sat beside "Expected points", squeezing the title onto two lines. It now sits under the title, as on every other card.
  - **Stories** for the components that had none: `Leads/WinRequestBanner`, `Rewards/OrderRewardPoints`, `Marketing/MaterialPicture`, `Users/ReportsToPicker`, `Quotations/PriceListPicker`, `Reports/VisitsKmPerson` and `Targets/TeamTargetsBody`, each with its states. For them, `TeamTargetsBody` and the measures it shows moved out of `targets-view.tsx` into their own files, `VisitsKmPerson` out of `report-bodies.tsx`, and the banner, the points box and the picture take only the fields they read.

## Discussion

- **Decided with the developer on 4 Dec:**
  - a route group in this app, not a separate site;
  - a public front door, with everything from the sheet behind sign-in (the client: "All the details which are added in sheet would be visible only after login");
  - a new number gives name and place after the code;
  - English now, with the copy in one place per page so languages can follow.
- **`/` is now the website.** Staff and dealers reach the CRM from **Staff and dealer sign-in** in the footer, `/sign-in` as before, or their bookmarks. The splash still reads "Opening your workspace…" on the website; a farmer-facing wording can follow.
- **Backend:** BE-049 (content, uploads, settings, public and signed-in reads), BE-050 (sign-in for any mobile, the profile, and `full_name: ""` until it is given) and BE-051 (complaint, request, feedback) in `docs/Backend-Tasks.md`. The backend shipped all three in #280 as FS-096 (sign-in and the farmer's actions) and FS-097 (content), and this branch was aligned to those handovers on 8 Dec.
- **Not served yet.** The website's handlers stay on `unbuiltHandlers`, so `partial` mocking keeps them mocked, until the dev API serves #280 (checked on 8 Dec: its `openapi.json` has no `/website` or `/portal/site` yet). Then they come off, and each screen is checked there before it is marked 🔌.
- **Left as is on purpose:** the profile's optional `inquiry_type` and `mis_system` (the backend defaults them), and the profile's place lists from the public lead form's lookups rather than `/portal/lookups` (the same lists).
- **Pictures** are optimised by Next.js only from `NEXT_PUBLIC_SITE_MEDIA_ORIGIN`. Mock uploads and the sample artwork in `public/website-samples/` are shown as they are.
- **Rejected:**
  - a CMS or a separate Next.js app: two deployments and two design systems for one company site;
  - a free-form page builder: the sheet lists fixed sections, and fixed shapes keep the site tidy whatever is uploaded;
  - a serif display face: the brief asked for a business face, and Archivo's width axis reads as engineering without being generic.
- **Follow-ups:** Gujarati and Hindi copy (once the client sends it); the splash wording; a real share picture and site address in the settings at go-live.

## Files changed

- `src/app/(site)/` — the front page's layout and page (metadata, JSON-LD).
- `src/app/(portal)/portal/` — the member layout (website shell, sign-in to the website) and the six pages.
- `src/app/(app)/public-website/page.tsx` — the admin tab's route.
- `src/app/robots.ts`, `src/app/sitemap.ts` — search engines.
- `src/app/page.tsx` — removed: `/` is the front page.
- `e2e/smoke.spec.ts` — the root URL test follows the website.
- `src/app/fonts.ts` — Archivo, the website's display face.
- `src/components/layout/website-shell.tsx` — new: the website's header, menus and footer; replaces `portal-shell.tsx` (removed).
- `src/components/layout/navigation.ts` — **Public website** under Admin.
- `src/features/website/` — new: schemas, API, queries, mutations and server read; the section definitions, defaults, links, SEO and helpers; the front page, sign-in dialog, member pages, profile form, farmer actions, lightbox and blocks; the admin tab (settings form, section cards, item editor, media field); tests and stories.
- `src/features/portal/components/portal-home.tsx` — `PortalRecord`, `PortalOff` and `placeLineOf` shared with the website.
- `src/features/auth/` — `purpose: website` on the code request and check; `AuthGate` can send a signed-out visitor to the website's sign-in.
- `src/features/session/api/session.schemas.ts` — an empty `full_name` is read, for a newcomer.
- `src/lib/auth/redirects.ts` — `/` and `/enquiry` open to all; member pages sign in on the website.
- `src/lib/api/server-read.ts` — new: a typed, logged read of a public endpoint from a Server Component.
- `src/lib/auth/permissions.ts` — the `website` module.
- `src/lib/env/client.ts`, `.env.example`, `next.config.ts` — `NEXT_PUBLIC_SITE_MEDIA_ORIGIN`.
- `src/hooks/use-has-session-hint.ts` — new: whether this browser has signed in.
- `src/styles/tokens.css` — the display font token and aspect ratios for the picture shapes.
- `src/mocks/` — the website's seed, its handlers on `unbuiltHandlers`, the website sign-in, newcomers, and the farmer's actions.
- `public/website-samples/` — sample artwork for the mock.
- `src/features/website/components/farmer-actions.tsx`, `api/website.schemas.ts`, `api/website.api.ts`, `lib/site-seo.ts` — the FS-096/097 alignment: refusals, `created`, the share picture.
- `src/features/auth/components/mobile-sign-in.tsx` — the staff link on the website's code screen.
- `src/features/complaints/components/complaint-actions.tsx`, `src/mocks/handlers/complaints.ts` — an owner on return for an ownerless complaint.
- `src/features/ratings/` (schemas, labels, form, `RatingRow`), `src/mocks/handlers/ratings.ts`, `src/mocks/data/ratings.ts` — the `general` target and its `customer`; `ratings-page.tsx` — the kind chips stay on one line.
- `src/features/rewards/components/order-reward-points.tsx` — the description under the title; takes only `points` and `partner`.
- `src/features/targets/components/team-targets-body.tsx`, `target-measures.tsx` — new: moved out of `targets-view.tsx`.
- `src/features/reports/components/visits-km-person.tsx` — new: moved out of `report-bodies.tsx`.
- `src/features/leads/components/win-request-banner.tsx`, `src/features/marketing/components/material-picture.tsx` — take only the fields they read.
- New stories: `win-request-banner`, `order-reward-points`, `material-picture`, `reports-to-picker`, `price-list-picker`, `visits-km-person`, `team-targets-body` (`*.stories.tsx` beside each).
- `Docs/screenshots/{leads,reports,targets,quotations,users,marketing,settings,sales-orders,ratings,website}/` — the browser checks.
- `.storybook/preview.tsx` — the display face in stories.
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md` — SITE-001 … SITE-013.
- `../docs/Backend-Tasks.md` — BE-049, BE-050, BE-051.
- `Docs/Design-System.md` — the website's type and picture shapes.
- `Docs/Plan.md`, `Docs/Tested-Features.md`, `Docs/screenshots/website/` — status, stories and screenshots.

## Tests

- `src/features/website/components/website.test.tsx`:
  - `[SITE-001] The public front page`: the admin's headline and front-page products; the sign-in opens.
  - `[SITE-005] A farmer raises a complaint from the website`: what went wrong is asked for, then the complaint number.
  - `[SITE-005] The website forms' refusals (FS-096)`: each refusal's words, a fourth complaint in a day refused, a fourth request answered with the latest.
  - `[SITE-006] A farmer asks for a quote from the website`: a product or a note is needed, then the inquiry number.
  - `[SITE-003] A farmer new to Polysil gives a name and place`: name and district are required.
  - `[SITE-009] A section of the website in the admin tab`: the order, hiding an item, read only without rights, and the editor's required fields.
- `src/features/website/components/admin/site-item-editor.test.ts` — `[SITE-009]`: each section's rules and the request sent.
- `src/features/website/components/admin/media-field.test.ts` — `[SITE-011]`: the "cropped to fit" tolerance and the file checks.
- `src/features/website/lib/site-seo.test.ts` — `[SITE-013]`: title, canonical, preview card, verification, JSON-LD that can't close its script tag, and the share picture through the optimiser.
- `src/features/complaints/components/complaints-ui.test.tsx` — `[CMPL-004]`: names an owner when returning a website complaint, which has none.
- `src/features/ratings/components/ratings.test.tsx` — `[RATE-002] Website feedback in the ratings (FS-096)`: a general rating with the farmer's name, on the page under **Website**, and not to a dealer.
- `src/features/website/lib/site-links.test.ts`, `member-items.test.ts` — links and ordering.
- `src/features/session/api/session.schemas.test.ts` — `[SITE-003]`: an empty name.
- `src/lib/auth/redirects.test.ts` — `[SITE-002]`: `/` is open; member pages sign in on the website, keeping `next`.
- `e2e/smoke.spec.ts` — `[APP-001]`: a signed-in staff member opening `/` gets the website, then **My account** and **Go to the main app** lead to the dashboard (it used to expect `/` to send them to the dashboard).
- `src/features/portal/components/portal.test.tsx` — staff on My page see the farmers' view and the way back.
- Stories: `Website/Blocks` (headings, picture shapes, divider, contact), and the seven new ones above, all rendered in Chromium with the accessibility check (`vitest --project storybook`: 25 passed).
- **By hand, 8 Dec:** the twelve screens listed under Now, on a 360 px phone and a 1440 px desktop, light and dark, on the mock backend (screenshots linked from `Docs/Tested-Features.md`). No screen scrolls sideways.
- **By hand** (screenshots in `Docs/screenshots/website/`):
  - the front page on a phone and a desktop, light and dark;
  - sign in as Hitesh (`6798273387`, code `123456`), then every page, a product, a complaint and a request;
  - a new number, which gets the name-and-place form;
  - as Admin (`polysil:mock-role` = `admin`), Public website: edit and reorder a product, on a phone and a desktop.
  - Farmers need **Company settings → Farmers' portal** on.
