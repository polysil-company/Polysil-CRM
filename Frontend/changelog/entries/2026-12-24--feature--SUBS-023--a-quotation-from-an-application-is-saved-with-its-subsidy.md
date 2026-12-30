---
date: 2026-12-24
type: feature
title: A quotation made from a subsidy application is saved with its subsidy
dataIds:
  - SUBS-023
  - QUOT-004
  - QUOT-014
author: Claude
breaking: false
---

## Before

The client: "Already calculated subsidy at the time of quotation then why ask for subsidy calculation again?" **Create quotation** on an application filled in the items, but after the save the subsidy step opened, to check and save a second time.

## Now

- **One save.** The quotation is saved with the application's design and category, calculated at the quotation's own prices, and opens ready to send.
- **The figures aren't the application's:** a notice above the items says so before anyone sends it.
- **The subsidy can't be calculated**, for example because an item was typed by hand or has no price: the draft is still saved, and the subsidy step opens with the reason and the design filled in. The reason also shows on the quotation until the subsidy is saved.
- **The application can't be used**, for example because it was cancelled meanwhile: nothing is saved, the message says why, and saving again keeps the quotation without it. Nothing typed is lost.
- "The calculation's total differs from the quotation's lines" now says that the calculation can include installation, inspection, insurance and training, because this shows often on these quotations.

## Discussion

- The backend's `subsidy_application_id` on `POST /quotations` (BE-055, FS-112, #309). **The backend goes out first:** an older one refuses the field. The screen treats that like any refused application, so the next save goes through without it.
- The backend sends its two warnings on the save's answer only. The screen keeps them apart from the quotation, or the next re-read would drop them while someone is reading. They are kept until the page is reloaded or the subsidy is saved.
- How the quotation should print when the two totals differ is still with the client.

## Files changed

- `src/features/quotations/components/quotation-builder.tsx`: sends the application, and opens the quotation or the subsidy step.
- `src/features/quotations/components/quotation-subsidy.tsx`, `quotation-detail.tsx`: the reason and the notice.
- `src/features/quotations/api/`, `lib/quotation-labels.ts`: the field, and the save's two warnings.
- `src/mocks/handlers/quotations.ts`: the save from an application, sharing one calculation with the subsidy step. `subsidy-applications.ts`: seeded items carry the price list's unit, and only some applications have a typed item.

## Tests

- `quotation-from-application.test.tsx`: saved with its subsidy; a typed item opens the step; the reason until the subsidy is saved; the notice after a re-read; a cancelled application, then saved without it.
- Checked in the browser on mocks, on a phone and a desktop, in light and dark: both paths, and the filled one through to sent.
- Checked against the backend's merged code (#309), not yet on a running backend: that check is on the test box.
