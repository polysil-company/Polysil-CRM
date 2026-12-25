---
date: 2026-12-01
type: docs
title: "A walkthrough of the full release, screen by screen"
dataIds:
  - APP-001
author: Claude
breaking: false
---

## Before

`Docs/Demo-Guide.md` (10 Oct) and `Docs/Client-Feature-Walkthrough.md` (22 Oct) describe the app before the full release of 23 Nov. Nothing in plain words covered every screen production now shows, grouped as the menu is, for the team preparing the client's walkthrough.

## Now

`Docs/Full-Release-Walkthrough.md`, for the team preparing a client walkthrough:

- **Before the demo:** a checklist, and a suggested 45–60 minute order with the login for each step.
- **Getting around:** the menu, Ctrl + K, the bell, downloads, documents and the Android app.
- **Who sees what:** the sixteen roles.
- **Every screen in the menu,** section by section: where it is, its tabs, and what can be done there, with the buttons' names.
- **The pages outside the app:** the enquiry form, the quotation link, the dealer application and the farmers' portal.
- **What a dealer sees.**
- **Four flows from start to end:** enquiry to cash, Gujarat subsidy, complaint to refund, and recruiting a dealer.
- **Known gaps,** with the Gujarat subsidy tables that production's deploy doesn't load.

## Discussion

Written from `Docs/Tested-Features.md`, the menu in `navigation.ts` and the deploy script's `RELEASED_NAV`. It describes what the code releases; it was not walked through on production. The older guides are left as they are: they record the earlier demos.

## Files changed

- `Docs/Full-Release-Walkthrough.md` — new.

## Tests

None: documentation only.
