---
date: 2026-12-03
type: feature
title: Dealers keep their own stock and invoices
dataIds:
  - CHNL-009
  - CHNL-010
  - CHNL-011
author: Claude
breaking: false
---

## Before

A dealer had no stock or invoices of its own on the portal. **Stock** is Polysil's warehouses only and refuses partner users. The DMS sheet asked for dealer inventory and dealer invoices, and Q51 (ISS-026) was open on how far that goes.

## Now

The client answered Q51 on 3 Dec: a partner keeps only its own books. It records stock movements and uploads invoices; there is no valued ledger and no GST invoicing.

- **My stock** (partner users, CHNL-009, CHNL-010). **Stock** shows what the partner holds of each product and when it last moved. **Movements** lists them newest first. Stock **received from Polysil** comes in by itself from each dispatch on an order placed through the partner, with the dispatch and order numbers, and a voided dispatch takes it back off. **Record a sale or correction** takes **Sold or used** or **Correction**, a reference, a note and up to 30 products. A minus correction takes stock off, and an opening balance is a correction referenced "Opening". Stock never goes below zero ("That is more than you hold of a product"). Both lists have Download Excel.
- **My invoices** (CHNL-011) lists the invoices the partner raised to its buyers, newest first. It searches by number, buyer or mobile and has **Show voided** and Download Excel. **Add invoice** asks for the number, a date that isn't after today, the amount, the buyer, the buyer's mobile (optional), a note and the PDF or a photo (required). The invoice is saved first, then its file is uploaded as a document on it. If the upload fails, the invoice shows **No file yet** and the file can be attached from the invoice. Opening an invoice shows its details and its file. **Void invoice** asks why, keeps the invoice on record and frees its number. A number used twice is refused on the field.
- **Stock and invoices** on a partner's page is read only, with Stock, Movements and Invoices tabs. Staff covering the partner see it, and so does its distributor. A role without the permissions doesn't see it.
- Every list has loading, empty and error states. The layouts are the same as Stock's, phone first.

## Discussion

- **Decided with the client on 3 Dec:**
  - stock comes in automatically from our dispatches; the dealer types only sales and corrections;
  - the dealer and its distributor see the books, and our staff see them read only;
  - an invoice is a file plus its key details;
  - spec now, frontend on mocks.
- **Backend:** BE-046 in `docs/Backend-Tasks.md` is the exact API: the `partner_stock` and `partner_invoices` modules, `/partner-stock*`, `/partner-invoices*` and the `partner_invoice` record type for documents.
- **Not served yet.** The handlers are on `unbuiltHandlers`, so `partial` mocking keeps them mocked. The invoice's file goes to the real `POST /documents`, which refuses it until BE-046 adds the record type.
- **Not released.** The menu items `dealer-stock` and `dealer-invoices` are not in `RELEASED_NAV`. They are added once BE-046 ships and the screens are checked on staging.
- **Only the partner's own users write its books.** Admin holds every permission, but the screens don't offer it writing, and the backend refuses it.
- **Rejected:**
  - a valued ledger and GST invoice generation: the client chose the narrow reading, and they would collide with the planned ERP;
  - letting the dealer type in receipts: dispatches already record them.

## Files changed

- `src/features/partner-stock/` — new: the schemas, API, queries and mutations; the labels; My stock and My invoices; the record and add-invoice forms; the movements, stock and invoice lists; the partner page card; tests.
- `src/app/(app)/my-stock/page.tsx`, `src/app/(app)/my-invoices/page.tsx` — the two routes.
- `src/components/layout/navigation.ts` — **My stock** and **My invoices** for partner users, under Sales after My ledger.
- `src/features/partners/components/partner-detail.tsx` — the Stock and invoices card.
- `src/features/documents/` — the `partner_invoice` record type and its label.
- `src/lib/auth/permissions.ts` — the `partner_stock` and `partner_invoices` modules.
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md` — CHNL-009, CHNL-010 and CHNL-011.
- `src/mocks/handlers/index.test.ts` — partial mode now mocks only this module.
- `src/mocks/` — the partner books seed, their handlers on `unbuiltHandlers`, invoices in the documents mock, and the grants: partners view and create on their subtree, staff who see partners view.
- `../docs/Backend-Tasks.md` — BE-046.
- `Docs/Open-Questions.md` — Q51 answered.
- `Docs/Issues.md` — ISS-026 resolved.
- `Docs/Plan.md` — §9.2.
- `Docs/Tested-Features.md` — two stories.
- `Docs/Full-Release-Walkthrough.md` — known gaps: this module, and PR #270's fix for the Gujarat tables.

## Tests

`src/features/partner-stock/components/partner-stock.test.tsx` has 12 tests.

- `[CHNL-009] A partner's stock (contract)`:
  - on hand is the sum of the movements, and receipts come from dispatches;
  - staff must name the partner;
  - a sub-dealer can't read its dealer's books.
- `[CHNL-010] Recording a partner's sale or correction (contract)`:
  - a sale takes stock off;
  - selling more than is held is refused (`negative_stock`);
  - staff get 403.
- `[CHNL-011] A partner's invoices (contract)`:
  - add, a duplicate number, a future date, void, voiding twice, and the voided one leaving the list;
  - the search by buyer finds the seeded invoice with its file.
- `[CHNL-009] MyStockPage`:
  - the record form asks for a product;
  - the movements show receipts and sales.
- `[CHNL-011] MyInvoicesPage`:
  - the form asks for the number and the file;
  - an invoice is added with its file.
- `[CHNL-009] PartnerBooksCard`:
  - staff read only;
  - hidden from Dispatch.

`src/mocks/handlers/index.test.ts`: `[APP-004] mock handler sets` used to require that partial mode mocks nothing. It now requires that partial mode mocks only the `/partner-stock` and `/partner-invoices` endpoints, until BE-046 ships. Every connected module still goes to the real API.

By hand: run `npm run dev`, switch the role to Dealer, and open My stock and My invoices.
