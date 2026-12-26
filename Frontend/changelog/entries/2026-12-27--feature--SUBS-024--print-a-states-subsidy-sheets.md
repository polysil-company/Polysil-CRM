---
date: 2026-12-27
type: feature
title: Print the subsidy sheets of Gujarat, Uttar Pradesh and Rajasthan, and choose an item's section
dataIds:
  - SUBS-024
  - SUBS-025
author: Claude
breaking: false
---

## Before

- The office printed each state's Quotation Summary (with the subsidy and the farmer's share) and Quotation A (the head and field items) from its own Excel. The app had no print of either.
- Rajasthan's printed quotation lists its field items in three groups, each with a sub-total. The design had no place to say which group an item belongs to.

## Now

- **Print** on a subsidy application, and on a quotation with a subsidy, drafts too, for Gujarat (GGRC), Uttar Pradesh (UP) and Rajasthan (RJ). Not for another scheme, and not for dealers.
- Three choices: **Everything** (both sheets in one PDF), **Quotation Summary** and **Quotation A**. The button says "Preparing…" while the PDF is made, then the file is saved under the backend's name. When it can't be made, the backend's own reason shows.
- On a Rajasthan drip or mini sprinkler design, each field item takes a **Section**: Water carrier, Water distribution or Other.
- An item with a quantity and no section is marked, and a line says the printed quotation will list them all as one group until every item has one. The design can still be calculated and saved.
- A quotation filled from an application keeps each item's section. Lines from a BOQ template come without one, so the form asks.
- On a phone, the bin on an item's row is at the right again. It sat to the left of the item's name.

## Discussion

- The answer is the PDF itself, fetched with the sign-in token like the PIMS sheet, not a link. All three states print from one address, `subsidy-quotation.pdf`; the record's scheme picks the sheet.
- The backend prints the calculation saved with the record. It marks a draft, rejected, expired or replaced quotation and a cancelled application across the page.
- The section changes no figure, so a missing one is asked for, not refused. It is sent only under RJ, never on head unit items or a sprinkler.
- **Order of release:** the backend's #319, #320 and #321 first, no migration.
- Not yet checked on the test box.

## Files changed

- `src/features/subsidy/api/subsidy-print.api.ts`, `components/subsidy-print-menu.tsx`: the downloads and the menu.
- `application-actions.tsx`, `quotation-actions.tsx`: where the menu shows.
- `src/features/subsidy/lib/calculator-draft.ts`, `lib/application-design.ts`, `api/*.schemas.ts`: the section, from the form to the request and back.
- `src/features/subsidy/components/calculator-inputs.tsx`, `subsidy-calculator.tsx`: the choice on each row.
- `src/mocks/handlers`: the prints with their refusals, and the section.
- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`, `Docs/Data-IDs.md`, six screenshots. BE-049 and BE-056 now say they are in production.

## Tests

- `subsidy-print-menu.test.tsx`: each choice, the three states, who doesn't see it, the reasons on 422 and 503, and the wait.
- `field-sections.test.tsx`: when the section is sent, when it is asked for, and choosing it on the form.
- `application-design.test.ts`: a filled quotation keeps the sections.
- Stories for the menu and for the rows with and without sections.
- In the browser on mocks, on a phone and a desktop, in light and dark.
