---
date: 2026-12-22
type: fix
title: The subsidy on the customer's link, how to get one in the builder, and
  every screen in the client's menu
dataIds:
  - QUOT-014
  - QUOT-012
  - APP-007
  - SITE-008
  - SUBS-022
author: Claude
breaking: false
---

## Before

The client said two things on 22 Dec: the admin has nowhere to edit the farmers' page, and the subsidy doesn't come in a quotation.

- **Public website** was built, but missing from `RELEASED_NAV`, the list of screens the client's site shows. The menu hid it and its address was refused, even for an administrator. **My commissions** was missing too.
- The test on that list stopped reading at the first ")" inside a comment, so it never checked the last ids.
- The customer's link (`/q/…`) showed a subsidised quotation's total and nothing about the subsidy, though the backend sends it.
- The builder offers **Subsidised** only for a lead whose inquiry type is Subsidised. For any other lead it left the choice out without saying why.

## Now

- **The client's menu** has every screen: `public-website` and `my-commissions` are added.
- **A test** fails when a screen is in neither the list nor the test's own list of screens held back on purpose. It drops the comments before reading the list.
- **The customer's link** shows the subsidy, with its scheme, and what the farmer pays. A quotation without a subsidy looks as before.
- **The builder** says "For a subsidy, first edit the lead and set its inquiry type to Subsidised." when the lead is another type.

## Discussion

- The backend also sends the farmer's category for the link. It stays off the page: it can name a caste, and a link gets forwarded.
- The user asked for every screen to be released, for the final handoff to the client.
- The PDF already prints the subsidy.
- We don't know yet which case the client met. Under GGRC an item that isn't on the price list can't be saved (FS-110), and production's list may not be loaded. BE-052 asks the backend to check that, and the lead's inquiry type.
- The menu changes on the client's site only after the backend releases this and runs `frontend-prod`.

## Files changed

- `../backend/scripts/deploy_staging.py`: two ids added to `RELEASED_NAV`.
- `src/components/layout/navigation.test.ts`: reads the whole list; no screen left out by accident.
- `src/features/quotations/api/quotations.schemas.ts`, `components/shared-quotation.tsx`, `src/mocks/handlers/quotations.ts`: the subsidy on the customer's link.
- `src/features/quotations/components/quotation-builder.tsx`: the hint.
- `../docs/Backend-Tasks.md`: BE-052, the production handoff.

## Tests

- `navigation.test.ts`: the new test failed on the old list and passes on the new one.
- `shared-quotation.test.tsx`: the subsidy and the farmer's share show, and are left out when there is none.
- `quotation-builder.test.tsx`: the hint shows for a commercial lead, with no Subsidised choice.
- Checked in the browser on mocks, on a phone and a desktop, in light and dark, with the client's menu list: the customer's link, the builder's hint, and Public website as an administrator.
- Not checked on the real backend or on the client's site.
