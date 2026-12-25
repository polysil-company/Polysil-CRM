---
date: 2026-12-25
type: fix
title: The Sales type line says that saving calculates the subsidy
dataIds:
  - SUBS-023
  - QUOT-004
author: Claude
breaking: false
---

## Before

On a quotation made from a subsidy application, the line under **Sales type** still said "Save the draft, then calculate its subsidy on the quotation." Since BE-055 the save does that itself. The backend noticed it on the test box.

## Now

- From an application it says "Saving the draft calculates its subsidy from the application."
- The old line stays where it is still true: a subsidised quotation made without an application, or after the application was refused.
- The records say that BE-054 and BE-055 were checked on the test box on 25 December.

## Discussion

- The notice at the top already said that saving calculates the subsidy, so the two lines disagreed. The line now follows the same condition as the save.
- Needs nothing new from the backend.

## Files changed

- `src/features/quotations/components/quotation-builder.tsx`: the line follows whether the save sends the application.
- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`: the test box check.

## Tests

- `quotation-from-application.test.tsx`: the new line from an application, and the old one after a cancelled application is refused.
- In the browser on mocks, on a phone and a desktop, in light and dark.
