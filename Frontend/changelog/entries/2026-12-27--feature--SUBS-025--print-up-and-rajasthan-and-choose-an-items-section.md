---
date: 2026-12-27
type: feature
title: Print Uttar Pradesh's and Rajasthan's sheets, and choose an item's section on a Rajasthan design
dataIds:
  - SUBS-025
  - SUBS-024
author: Claude
breaking: false
---

## Before

- **Print** was for Gujarat (GGRC) only.
- Rajasthan's printed quotation lists its field items in three groups, each with a sub-total. The design had no place to say which group an item belongs to.

## Now

- **Print**, with Everything, Quotation Summary and Quotation A, also shows for Uttar Pradesh (UP) and Rajasthan (RJ), on a subsidy application and on a quotation with a subsidy. Still staff only.
- On a Rajasthan drip or mini sprinkler design, each field item takes a **Section**: Water carrier, Water distribution or Other.
- An item with a quantity and no section is marked, and a line says the printed quotation will list them all as one group until every item has one. The design can still be calculated and saved.
- A quotation filled from an application keeps each item's section. Lines from a BOQ template come without one, so the form asks.
- On a phone, the bin on an item's row is at the right again. It sat to the left of the item's name.

## Discussion

- All three states print from one address, `subsidy-quotation.pdf`; the record's scheme picks the sheet. `ggrc-quotation.pdf` still answers, but the app no longer calls it.
- The section changes no figure, so a missing one is asked for, not refused.
- It is sent only under RJ, never on head unit items or a sprinkler.
- **Order of release:** the backend's #320 and #321 first, no migration.
- Not yet checked on the test box.

## Files changed

- `src/features/subsidy/api/subsidy-print.api.ts`, `components/subsidy-print-menu.tsx`: renamed from `ggrc-print`, for the three states.
- `src/features/subsidy/lib/calculator-draft.ts`, `lib/application-design.ts`, `api/*.schemas.ts`: the section, from the form to the request and back.
- `src/features/subsidy/components/calculator-inputs.tsx`, `subsidy-calculator.tsx`: the choice on each row.
- `src/mocks/handlers`: the new address and the section.
- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`, `Docs/Data-IDs.md`, two screenshots.

## Tests

- `field-sections.test.tsx`: when the section is sent, when it is asked for, and choosing it on the form.
- `application-design.test.ts`: a filled quotation keeps the sections.
- `subsidy-print-menu.test.tsx`: UP and RJ print; a state without sheets has no menu.
- `lines-editor.stories.tsx`: the rows with and without sections.
- In the browser on mocks, on a phone and a desktop, in light and dark.
