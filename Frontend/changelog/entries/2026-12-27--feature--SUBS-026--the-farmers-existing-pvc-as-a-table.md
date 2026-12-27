---
date: 2026-12-27
type: feature
title: Enter the PVC a Rajasthan farmer already has, by size
dataIds:
  - SUBS-026
  - SUBS-002
author: Claude
breaking: false
---

## Before

On a Rajasthan design, ticking **Farmer already has the PVC main line** always took the same standard amount off the unit cost, whatever pipe the farmer had. So the subsidy was wrong for most of them.

## Now

- The tick opens a table: **Size (mm)**, **Metres** and **Rate (₹/m)**, with each row's amount and the total. It starts with 63, 75 and 90 mm, and takes up to 20 rows.
- The total comes off the unit cost the scheme allows, and the figures beside the form follow it.
- Empty rows are left out. A row with metres and no rate, or the other way round, is marked.
- Nothing is calculated until at least one pipe is typed.
- A quotation made from an application keeps the farmer's pipes. A design saved before the table opens it empty, to be filled in.
- On a phone, the calculator's cards no longer run past the right edge once the figures show.

## Discussion

- The table shows where the scheme's config lists `pvc_existing`, not by state.
- The backend's notes ask for an empty list when nothing is typed, which it refuses. The form holds the request back instead, as it does for the scheme's other required inputs. Either way the tick is never sent without its table, which is what takes the standard amount off.
- Unticking keeps what was typed on the screen but doesn't send it.
- An application calculated with the standard amount says so in its warnings.
- **Order of release:** the backend's #324 first. An older backend refuses the new field.
- Not yet checked on the test box.

## Files changed

- `src/features/subsidy/components/existing-pvc-table.tsx`: the table.
- `src/features/subsidy/lib/calculator-draft.ts`, `lib/application-design.ts`, `api/*.schemas.ts`: the rows, from the form to the request and back.
- `calculator-inputs.tsx`, `subsidy-calculator.tsx`, `subsidy-labels.ts`: where the table shows, its errors and the warning's title.
- `calculator-results.tsx`: the results column can shrink, so the quotation summary scrolls in its own card on a phone.
- `src/mocks/handlers/subsidy.ts`: the deduction and the backend's refusals.
- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`, `Docs/Data-IDs.md`, two screenshots. The prints (BE-057) and the sections (BE-058) now say they were checked on the test box.

## Tests

- `existing-pvc-table.test.tsx`: what is sent and what isn't, each mistake at its row, the total, and the whole form on a Rajasthan design.
- `application-design.test.ts`: a design opened again keeps its pipes, or starts with an empty table.
- Three stories for the table.
- In the browser on mocks, on a phone and a desktop, in light and dark.
