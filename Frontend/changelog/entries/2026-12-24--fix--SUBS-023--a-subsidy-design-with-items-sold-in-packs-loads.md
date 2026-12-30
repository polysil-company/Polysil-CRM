---
date: 2026-12-24
type: fix
title: A subsidy design with items sold in packs loads, and a refused send says
  why on any screen
dataIds:
  - SUBS-023
  - SUBS-002
  - QUOT-006
  - QUOT-014
author: Claude
breaking: false
---

## Before

From a client's video of production:

- **Use the application's design** failed with "Some details need attention". The screens read an item's rate by pricing a quantity of 1, and the backend refuses 1 of a pipe sold by 6 metres. The subsidy couldn't be saved, so the quotation couldn't be sent. Picking such a pipe by hand failed the same way.
- **Send the quotation** showed "Not sent" on its button and nothing else. The reason was at the end of the dialog's scrolling part, below the fold on a short laptop screen or a small phone.

## Now

- The design fills the calculator, and a pipe can be picked by hand, whatever its pack size.
- The quotation's items are still held to whole packs: the builder marks a quantity that isn't, and so does the save.
- The reason for a refusal sits above the dialog's buttons and never scrolls away. This covers all five dialogs on a quotation: send, ask for approval, the customer's answer, revise and delete.

## Discussion

- The backend's `rates_only` on `POST /pricing/quote-lines` (BE-054, #307) skips the pack size and nothing else. It is sent only where a rate is read, never by the builder's or an order's live preview.
- Either side can be released first: an older backend ignores the field. The client sees the fix once both are out.
- The reason is placed outside the scrolling part rather than scrolled to, so it stays in view if the user scrolls.
- The calculator accepts 100 m of a pipe sold in sixes, and the quotation then needs 102 m. "The calculation's total differs from the quotation's lines" shows after that, correctly.

## Files changed

- `src/features/subsidy/lib/rate-lock.ts`, `src/features/quotations/api/quotations.schemas.ts`: `rates_only`.
- `src/features/quotations/components/quotation-action-dialog.tsx`: the reason above the buttons.
- `src/mocks/handlers/quotations.ts`, `src/mocks/data/products.ts`: pricing and saves hold a quantity to the product's pack size, except with `rates_only`.
- `Docs/`: the records, and BE-053 marked as shipped.

## Tests

- `quotation-from-application.test.tsx`: a design with an item sold in packs, through to the saved subsidy. It fails without the change.
- `quotation-subsidy.test.tsx`: the same item picked by hand. It fails without the change.
- `quotation-builder.test.tsx`: the live preview still refuses a quantity that isn't whole packs.
- `quotation-actions.test.tsx`: the reason is outside the part that scrolls.
- Checked in the browser on mocks: application, quotation, subsidy, sent, with an item sold in sixes (desktop light, phone dark); and the refused send at four screen sizes, light and dark.
- Not checked on the real backend: #307 isn't merged yet.
