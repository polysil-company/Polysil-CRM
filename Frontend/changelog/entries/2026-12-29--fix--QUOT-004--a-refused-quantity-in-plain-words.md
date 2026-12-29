---
date: 2026-12-29
type: fix
title: A refused quantity is said in plain words
dataIds:
  - QUOT-004
author: Claude
breaking: false
---

## Before

A quantity with more decimals than its unit takes showed "Quantity: nOS. takes 0 decimal places; 1.19 has more." The unit's first letter was changed, and the sentence was hard to follow.

## Now

It says "Quantity: NOS. takes whole numbers only, not 1.19." For a unit that takes some decimals: "MTR takes at most 3 decimals, not 1.2345." The same on quotations and sales orders.

## Discussion

- The first letter after a label is made small ("Rate: now 108.35"). A unit or a code now stays as it is written.
- The refusal itself is right: the item is in Products with the unit NOS. It is priced per hectare, so its unit must be Hectares. That is data, and is asked of the backend as BE-060, with a check on the subsidy application.
- `docs/Backend-Tasks.md`: BE-041 (a leaver's leads) is closed, as #294 and #296 did it. BE-061 records the client's wish to change a unit cost on a quotation, which waits on their answers.

## Files changed

- `src/features/quotations/lib/builder-lines.ts`: the words, and the letter kept.
- `src/mocks/handlers/quotations.ts`: the mock refuses in the backend's own words.
- `docs/Backend-Tasks.md`, `Docs/plan-13oct-2026.md`: the records.

## Tests

- `builder-lines.test.ts`: no decimals, one, several, and a quantity sold in packs.
- In the browser on mocks: a draft with 1.193 of an item sold in sets, on a phone and a desktop, in light and dark.
