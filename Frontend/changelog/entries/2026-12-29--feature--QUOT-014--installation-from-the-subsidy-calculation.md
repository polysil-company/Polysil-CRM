---
date: 2026-12-29
type: feature
title: Installation from the subsidy calculation, on the quotation and its order
dataIds:
  - QUOT-014
  - SUBS-023
  - SO-008
author: Claude
breaking: false
---

## Before

The backend puts the subsidy calculation's installation, with 5 % GST, on a subsidised quotation and its order (BE-062, #334). The totals showed the row, but not where it came from. The builder's total was lower than the saved one, with no reason given.

## Now

- The quotation's and the order's totals say "From the subsidy calculation" under **Installation charges (GST 5%)**.
- A quotation made from an application with installation says: "This total is without installation. It is added, with its GST, when the subsidy is saved."
- Editing a saved one, or its order, names the amount that is left out and says that saving keeps it.
- Sending an older draft, or asking for its discount approval, says "Save the quotation again first" and why.
- The notice on a calculation that differs from the quotation no longer names installation as a reason.

## Discussion

- The price preview never has the installation, because the calculation runs on the save. So the screen says so and adds nothing up itself.
- Nobody types it. A subsidised draft opens with empty charge boxes, so a change of sales type can't carry the amount over as a typed one.
- The new warnings use the backend's text. Only the answer of the save has them, so they go when the page is read again.
- **The backend goes out first**, with migration 115. On an older backend there is no installation row, and the builder's note would promise one.

## Files changed

- `src/features/quotations/lib/quotation-labels.ts`: the row's note and the builder's sentence.
- `quotation-detail.tsx`, `order-detail.tsx`: the note in the totals.
- `quotation-builder.tsx`, `builder-parts.tsx`, `order-builder.tsx`: the sentence under the summary.
- `quotation-lifecycle.ts`, `quotation-subsidy.tsx`: the refusal and the notice.
- `src/mocks/handlers/quotations.ts`, `src/mocks/handlers/orders.ts`: the mock follows the backend's rules.
- The records: Backend-Tasks, Plan, Tested-Features and the Data ID registry.

## Tests

- Unit tests: the row and its total, kept when the items change, a typed amount refused, an older draft refused until it is saved, the builder's two notes, and the order with and without it.
- In the browser on mocks: from an application to the draft order, on a phone and a desktop, in light and dark.
