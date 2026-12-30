---
date: 2026-12-30
type: feature
title: Unit cost date on a subsidy, several files and RAR on an order, and a dealer's code
dataIds:
  - SUBS-027
  - SUBS-002
  - SUBS-004
  - QUOT-014
  - DOC-002
  - CHNL-003
author: Claude
breaking: false
---

## Before

- A subsidy always used the newest government unit cost table. A farmer whose case belongs to June's table could not get June's figures (BE-066).
- A sales order took one file at a time, and no RAR files (BE-065, BE-067).
- A dealer's code was locked on the edit form (BE-064).

## Now

- **Unit cost date** on the calculator, the application form and the quotation's subsidy step, wherever the government has more than one table. It starts on the newest. Choosing another works the subsidy out again; the item rates stay.
- A saved subsidy opens on its own date, so saving it again never moves it to a newer table. The quotation's Subsidy card and the figures name the date.
- On a sales order, **Attach files** takes several files with one type and note. Those that were attached leave the list; a refused one stays with its reason. RAR files are taken there, as a download.
- Staff with partner edit permission can change a dealer's **Code**.

## Discussion

- With one date or none, the select is hidden and nothing is sent, as the backend asks.
- If the dates can't be read, the screen says so and still calculates: on the saved date, or on the table in force. This also covers a frontend that goes out before its backend.
- If the table a subsidy was saved on is no longer offered, the select moves to the newest and says so.
- Each file has its own Idempotency-Key, kept for a retry, so a lost answer never attaches a file twice. The dialog stays open while files are being sent.
- Other records still take one file at a time. The client asked for sales orders only.
- After a code change every list and page is read again, because leads, quotations and orders show the code too.
- **The backend goes out first** (#339, #340 with migration 116, #341).

## Files changed

- `src/features/subsidy/components/unit-cost-date-field.tsx`: the select, with stories. `subsidy-calculator.tsx`, `use-subsidy-calculation.ts` and `calculator-draft.ts` use it.
- `src/features/subsidy/api/`, `src/features/quotations/api/quotations.schemas.ts`: the dates, and the date on a calculation, a design and a quotation.
- `src/features/quotations/components/quotation-subsidy.tsx`: the saved date.
- `src/features/documents/components/attach-form.tsx` (taken out of `record-documents.tsx`) and `chosen-files.tsx`, with stories; `lib/document-files.ts`, `lib/document-refusals.ts`.
- `src/features/partners/components/partner-form.tsx`, `api/partners.mutations.ts`.
- `src/mocks/`: the same rules as the backend, with BE-060's check of a quantity against its unit.
- The records: Backend-Tasks, Plan, Tested-Features and the Data ID registry.

## Tests

- Unit tests: the select's start, change, one date, dates that can't be read and a refused date; the saved date kept through another save; several files with one refused, a retry with the same key, a full record and RAR on orders only; a code changed, empty, in use, and never sent by a partner; 1.19 of an item sold by the piece refused on its row (BE-060).
- In the browser on mocks: all three flows on a phone and a desktop, in light and dark.
