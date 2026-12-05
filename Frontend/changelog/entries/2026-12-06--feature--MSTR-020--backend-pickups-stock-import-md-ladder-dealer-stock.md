---
date: 2026-12-06
type: feature
title: "Backend pick-ups: stock import from Excel, the MD on the sales order
  ladder, and dealer stock live"
dataIds:
  - MSTR-020
  - APPR-002
  - SO-004
  - CHNL-009
  - CHNL-010
  - CHNL-011
author: Claude
breaking: false
---

## Before

Three backend changes had reached `integration` (#276 to #278) that the frontend did not use:

- **BE-046** served a partner's own stock and invoices. The screens built for it (CHNL-009…011) were still mocked even against a live backend, on `unbuiltHandlers`.
- **FS-094** changed a sales order's approval order to Accounts first, then the managers by value, with the MD / CEO only above the Regional Manager's limit. The limits screen, the submit dialog and the mock still put the managers first and treated the Regional Manager as the top of the ladder.
- **FS-093** added a stock import from Excel (`kind=stock`). Staff could only type stock in line by line.

## Now

- **Sales order approvals (FS-094; APPR-002, SO-004).**
  - Approval limits shows the sales order ladder as District, State and Regional Manager, then the MD / CEO. Only the MD / CEO may have no limit; the Regional Manager's bounds are now "Above … and under …".
  - The explanation reads: Accounts checks every order first, the managers approve by value, the MD / CEO only above the Regional Manager's limit, then Dispatch.
  - Submit says "Accounts checks it first, then managers approve it by value, then Dispatch." An industrial order keeps "Managers approve it by value, then Accounts, then Dispatch."
  - The refund ladder keeps its three managers.
- **A partner's own stock and invoices (BE-046; CHNL-009…011).**
  - Off `unbuiltHandlers`, so `partial` mocking sends them to the real `/partner-stock*` and `/partner-invoices*`.
  - The record form says what the partner holds of each product now ("You hold 40 NOS now"), with a skeleton while it loads and nothing if it fails.
  - The opening-balance hint says to type only the difference, since our dispatches are already counted.
  - A refused sale (409 or 422) is retried with a new Idempotency-Key, as the contract asks.
  - Errors on `lines.N.product_id` land on that line, as well as `lines.N.qty`.
- **Stock import from Excel (FS-093; MSTR-020).**
  - **Import from Excel** sits beside **Record stock** for `stock.create` (Dispatch, Admin, MD). It opens the existing three-step import with `kind=stock` and its template (`stock-import-template.xlsx`).
  - Matching adds **The stock it changes**:
    - the warehouse, the default chosen;
    - **Add to stock** or **Set to the count**, with no default;
    - a reference (blank: "Import <file>");
    - a **Count date** in count mode only, today or earlier.
  - The screen refuses a missing choice itself. The backend's `options.*` refusals and `warehouse_inactive` land on the option.
  - Review shows the warehouse code and "412 changes, 37 unchanged, 51 go down", and the column warnings beside their column. The changes are listed falls first: the sheet's figure, now, the change (red and "down" for screen readers when negative) and after.
  - The question the save answers: "Set 449 products in MAIN to the count of 30 Nov?" or "Add 12 receipts to MAIN?". The save button reads **Set to the count** or **Add to stock**, and is locked when nothing changes.
  - Done: "412 movements written to MAIN.", "3 rows skipped; those products keep their stock.", and **See them in the ledger**, which opens the ledger at that warehouse.
  - At commit, `409 import_wrong_state` means the stock or the catalogue changed since the check. It shows that message and a **Check again** button rather than ending the import. A `422 import_has_errors` at commit also offers Check again.
- The ledger's warehouse filter is in the URL (`?warehouse=`), so a link can open it filtered.
- Every new state works on a phone and a desktop, in light and dark.

## Discussion

- **One branch from `integration`.** The website branch is based on staging, which equals #275. These pick-ups need #277 and #278, which are on `integration` only. Keeping them apart keeps both reviews small. The website branch needs `integration` merged in before its pull request.
- **The FS-094 ladder follows `approvals.py` `_SALES_LEVEL`.** The MD / CEO is a level of its own on sales orders, so "No limit" moved from the Regional Manager to the MD / CEO there. The mock's Regional Manager limit is ₹25,00,000, a stand-in; the real one comes from `GET /approvals/thresholds`.
- **Stock options live in the match step only.** Changing an option means going back from review, which drops the check: "changing any option clears the check result" holds by construction, and the commit always uses the options of the last check.
- **`import_wrong_state` depends on the step and kind.** It still means "finished, upload again" everywhere else, and for a stock import's check. Only a stock import's commit reads it as "changed since the check" (`importRefusal(error, kind, "commit")`).
- **The check returns its batch with its result,** so a re-check from review needs no stale step state.
- **MSTR-020 is new.** MSTR-017 was already warranty periods.
- **The mock** reads a stock sheet and refuses options as the backend does. It compares a count with the stock now, whatever the count date, and answers a changed fingerprint at commit with 409. The real backend compares with the end of the count date.
- **Not done:** My stock and My invoices are still out of `RELEASED_NAV` until checked on staging. No screen is marked 🔌 yet.

## Files changed

- `src/features/approvals/api/approvals.schemas.ts` — `SALES_ORDER_LIMIT_ROLES` with the MD / CEO.
- `src/features/approvals/lib/approval-limits.ts` — the sales order ladder; the refund ladder keeps three managers.
- `src/features/approvals/components/approval-limits.tsx` — the sales order explanation.
- `src/features/orders/components/order-action-dialog.tsx` — the submit wording by order type.
- `src/features/orders/components/order-approval.tsx` — doc comment.
- `src/mocks/data/approvals.ts` — a Regional Manager limit and the MD / CEO with none.
- `src/mocks/data/orders.ts` — the chain: Accounts first for a sales order.
- `src/mocks/handlers/approvals.ts` — only the MD / CEO may have no limit.
- `src/features/partner-stock/components/record-partner-movement-form.tsx` — what is held, a new key after a refusal, product errors on their line.
- `src/mocks/handlers/index.ts` — partner stock off `unbuiltHandlers`.
- `src/features/imports/api/imports.schemas.ts` — the `stock` kind, its options and its summary.
- `src/features/imports/api/imports.api.ts` — the stock template's file name.
- `src/features/imports/lib/import-refusals.ts` — option errors, `warehouse_inactive`, and a re-check for stock commits.
- `src/features/imports/components/import-dialog.tsx` — stock options, check and commit, Check again, the stock done screen.
- `src/features/imports/components/stock-import-parts.tsx` — new: the options, the summary line, the preview, the question and the done screen.
- `src/features/stock/components/stock-page.tsx` — Import from Excel.
- `src/features/stock/components/stock-ledger.tsx` — the warehouse filter in the URL.
- `src/mocks/data/imports.ts`, `src/mocks/handlers/imports.ts` — the stock fields, a sample sheet, options, the summary, the fingerprint and the commit.
- `src/mocks/handlers/stock.ts` — `stockOnHand` for the import mock.
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md` — MSTR-020; the SO-004 and APPR-001 notes.
- `Docs/Plan.md` — §9: CHNL-009…011 connected, FS-094 and MSTR-020.
- `Docs/Tested-Features.md` — the stories and screenshots.
- `Docs/screenshots/stock/stock-import-*`, `Docs/screenshots/approvals/sales-order-limits-fs094-*` — new.

## Tests

- `src/features/approvals/api/approval-limits.test.ts`, `src/features/approvals/lib/approval-limits.test.ts` — the sales order ladder with the MD / CEO, bounds, "No limit" only at the top, the refund ladder unchanged.
- `src/mocks/data/orders.test.ts` — `[SO-004] The mock's approval chain (FS-094)`: Accounts first, the MD / CEO only above ₹25,00,000, industrial unchanged.
- `src/features/orders/api/orders.test.ts` — a submitted order's chain starts with Accounts.
- `src/features/partner-stock/components/partner-stock.test.tsx` — what is held beside a product, and a refused sale retried with a different key.
- `src/mocks/handlers/index.test.ts` — partial mode mocks only the app's update check.
- `src/features/imports/components/stock-import.test.tsx`:
  - `[MSTR-020] Stock import (contract)`: options required, a closed warehouse, counts and falls first, movements written, a stale check, dealers refused.
  - `[MSTR-020] Stock import on the Stock page`: a count end to end, Check again, no button for a reader.
- By hand: Operations → Stock as Dispatch → Import from Excel with a CSV of item codes and quantities. Try both modes, a closed warehouse, and the ledger link. Walked through in light on a desktop and dark on a phone.
