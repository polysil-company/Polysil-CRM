---
date: 2026-12-16
type: fix
title: Download PDF shows only when the complaint's PDF is ready
dataIds:
  - CMPL-013
author: Claude
breaking: false
---

## Before

A complaint showed **Download PDF** whenever the backend sent a `pdf_state` other than `none`. That included `pending` and `failed`, where the button showed but was disabled. The backend now always sends `pdf_state` on a complaint and on its list rows. It said on 15 Dec to show the button on `ready` only, not merely when the field is present.

## Now

- **Download PDF** shows only when `pdf_state` is `ready`. That is once the complaint has a number and is not a draft.
- On a draft (`none`), or any other state, or with no field at all (an older backend), there is no button.
- The file still comes from `GET /complaints/{id}/pdf`, a ten-minute link opened in a new tab.

## Discussion

- The schema still accepts `pending` and `failed`, as on an order, so a future backend that renders ahead of time doesn't break the screen. Neither of them offers the button.
- On the test box, the file store returns `storage_unavailable` (15 Dec) until the backend fixes it. The button then shows the existing failure toast with a reference.

## Files changed

- `src/features/complaints/components/complaint-detail.tsx`: the button shows on `ready` only.
- `src/features/complaints/api/complaints.schemas.ts`: the `pdf_state` note now says what the backend sends.
- `src/features/complaints/components/complaint-pdf.test.tsx`: a new case for `pending`, which shows no button.
- `Docs/Tested-Features.md`: the CMPL-013 story now gives the rule.

## Tests

- `complaint-pdf.test.tsx`, `[CMPL-013] Download PDF on the complaint`:
  - a closed complaint opens its PDF;
  - a draft has no button;
  - `pending` has no button (new);
  - a missing `pdf_state` has no button.
- By hand with `npm run dev`: open a closed complaint, which shows Download PDF, and then a draft, which does not.
