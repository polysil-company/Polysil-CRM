---
date: 2026-12-27
type: feature
title: Print the GGRC Quotation Summary and Quotation A
dataIds:
  - SUBS-024
author: Claude
breaking: false
---

## Before

The office printed Gujarat's Quotation Summary (with the subsidy and the farmer's share) and Quotation A (the head and field items) from its own Excel. The app had no print of either.

## Now

- **Print** on a GGRC subsidy application, beside the PIMS sheet, and on a quotation with a GGRC subsidy, beside its PDF. A draft quotation prints too.
- Three choices: **Everything** (both sheets in one PDF), **Quotation Summary** and **Quotation A**.
- The button says "Preparing…" while the PDF is made, then the file is saved under the backend's name.
- When it can't be made, the backend's own reason shows, for example "The stored calculation cannot be printed. Calculate it again."
- Not shown for another scheme, on a quotation without a subsidy, or to dealers.

## Discussion

- The answer is the PDF itself, fetched with the sign-in token like the PIMS sheet, not a link.
- The backend prints the calculation saved with the record. It marks a draft, rejected, expired or replaced quotation and a cancelled application across the page.
- **Order of release:** the backend's #319 first, no migration. An older backend answers 404.
- Not yet checked on the test box.

## Files changed

- `src/features/subsidy/api/ggrc-print.api.ts`: the two downloads.
- `src/features/subsidy/components/ggrc-print-menu.tsx` and its stories: the menu.
- `application-actions.tsx`, `quotation-actions.tsx`: where it shows.
- `src/mocks/handlers`: both routes with their refusals; `mockPdf` moved to `shared.ts`.
- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`, `Docs/Data-IDs.md`, four screenshots. BE-049 and BE-056 now say they are in production.

## Tests

- `ggrc-print-menu.test.tsx`: each choice from an application, a draft quotation, who doesn't see it, the reasons on 422 and 503, and the wait.
- In the browser on mocks, on a phone and a desktop, in light and dark: all three choices from an application and from a draft quotation.
