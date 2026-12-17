---
date: 2026-12-08
type: feature
title: Dealer stock on the real backend, stock import, MD/CEO order limits, and the December client items (#280)
dataIds:
  - CHNL-010
  - CHNL-009
  - CHNL-011
  - MSTR-020
  - APPR-002
  - SO-014
  - RWD-005
  - RPT-002
  - MKT-007
  - ADMN-010
  - ADMN-011
  - QUOT-018
  - LEAD-021
  - RPT-007
  - TGT-003
  - APP-017
author: Claude
breaking: false
---

## Before

- **Dealer stock and invoices** (CHNL-009…011) were built on mocks while BE-046 was open, and sat on `unbuiltHandlers`. The backend shipped BE-046 in #275, with eight differences in its handover (`dealer-stock-and-invoices.md`). Among them: a refusal is stored against its `Idempotency-Key`, so a retry with the same key replays the `409`; a refusal names its line (`lines.N.qty`); `product_inactive` comes only when stock goes in; and movements carry `uom`.
- **Stock** (MSTR-014…016) could be recorded only by hand, one product at a time. The client's list item 10 asks for "Import from Excel in stock". The backend shipped it as `kind=stock` on the Excel import (FS-093, `stock-import.md`).
- **An order's PDF** was offered only once the order was approved, and staff had no internal copy, though the backend has served `?copy=internal` since FS-091. The client's list item 12 asks for a PDF at every stage; the backend shipped it as FS-095 in #280.
- **An order's reward points** were not shown on the order. The backend's FS-104 (#280) adds `points`: expected, then earned.
- **The Dealer Performance report** had no rating. The backend's FS-103 (#280) adds each dealer's rating and feedback to its rows.
- **Marketing items** had no pictures. The backend's FS-100 (#280) stores one per item.
- **A staff member's manager** was always worked out from their office and role. The backend's FS-099 (#280) lets an admin name one ("Reports to"). Approvals and complaint checks then go to that person and up their chain.
- **A quotation or order** always priced from the lists that applied; staff couldn't pick one. The backend's FS-098 (#280) lets staff choose one list for every line.
- **A new partner's deposit** was one amount for dealers and one for distributors, wherever they were. The backend's FS-102 (#280) adds an amount per state.
- **A partner's lead** was won as soon as staff marked it won, accepted its quotation or started its subsidy application. The backend's FS-105 (#280) makes it wait for the dealer or distributor to confirm.
- **Reports** had no report of field visits and distance. The backend's FS-106 (#280) adds `GET /reports/visits-km`, and writes each opening of it to the tracking view log.
- **Targets** listed you and everyone below you, one row per person, with no way to narrow it or see a team's sums. The backend's FS-107 (#280) adds `team_of`, `roles` and `group_by=team` to `GET /targets/achievement`.
- **The Android app's update check** (APP-017) was built on mocks while BE-048 was open. The backend's FS-101 (#280) serves `GET /app/android/latest`, and its handover asks the app never to wait on a `503` or `429`.
- **Approval limits:** a sales order climbed District, State and Regional Manager, then Accounts and Dispatch, and the Regional Manager had no ceiling. The backend's FS-094 (#278) puts Accounts first and adds the MD/CEO above the Regional Manager.

## Now

**Dealer stock and invoices, connected (BE-046):**

- **What you hold, beside each line.** Recording a sale or correction shows "You hold 250 MTR." under each product, read from `GET /partner-stock?product_id=`. An opening balance types only the difference.
- **Refusals on their line.** `negative_stock` and `product_inactive` put the backend's reason on the line's quantity, with a sentence above. `readRefusalFields` in `lib/api/errors.ts` reads `{fields}` from a refusal of any status; `readFieldErrors` is for 422 only.
- **A new key after a 409.** Recording, adding an invoice and voiding one each start a fresh `Idempotency-Key` after a `409`.
- **Units.** Movements show their unit ("−250 MTR").
- **The mocks follow the backend:**
  - a sale reads back negative;
  - `product_inactive` only for stock going in, on `lines.N.product_id`;
  - only commercial and industrial orders the partner bought (no lead) fill its stock;
  - a partner's invoice takes only Invoice and Other files, and any of the partner's users may remove one.
- **Off `unbuiltHandlers`**, so `partial` mocking sends it to the real API. Only APP-017 is still there.

**Stock import from Excel (MSTR-020, FS-093):**

- **Where.** **Import from Excel** sits beside **Record stock** for those who record stock. It reuses the import dialog.
- **What the sheet is**, below the column match:
  - **Add to stock** (the sheet lists what came in) or **Set to the count** (the sheet lists what the warehouse holds). There is no default, and the check waits for it.
  - The warehouse, with the default first.
  - A reference; blank writes "Import" and the file's name.
  - For a count, the **Count date**, today or earlier.
- **The review** says "2 changes, 1 unchanged, 1 goes down" and asks the question the button answers: "Set 3 products in Ahmedabad depot to the count of …?" or "Add 12 receipts to …?".
  - The preview shows the first 20 changes, the falls first, in red with a minus sign.
  - The backend's column warnings show as for other imports: a balance read as a delivery, receipts already saved under this reference, and products not in the file keeping their stock.
- **A stale check.** If the stock moved since the check, the commit's `409 import_wrong_state` sends it back to checking, with its options kept: "The stock or the catalogue changed since the check. Check again."
- **Done** says "412 movements written to Ahmedabad depot." and what was skipped. **See them in the ledger** opens the ledger on that warehouse, whose filter is now in the URL (`?warehouse=`).
- **Refusals land on their option** (`options.warehouse_id`, `stock_mode`, `as_of`). `warehouse_inactive` asks for another warehouse.
- **Data ID MSTR-020** is registered.

**Approval order (FS-094, APPR-002):**

- **Approval limits.** The sales-order ladder gains the **MD/CEO** row (`SALES_ORDER_LIMIT_ROLES`). Only the MD/CEO may have no limit. The screen adds "The MD/CEO approves only orders above the Regional Manager's limit." Refunds keep their three managers.
- **The mock follows the new chain.** A new sales order goes to Accounts, then the managers by value, the MD/CEO only above the Regional Manager's ₹25,00,000 stand-in, then Dispatch. A blank Regional Manager limit is refused on `max_amount`. Industrial orders are unchanged.
- **The screens already read the chain as sent.** The timeline, "Waiting on" and the queues follow `approval.steps` and the first undecided step, so they needed no change.

**Order PDF at every stage (SO-014, FS-095 and FS-091):**

- **A draft** offers **Download draft PDF**, and **a submitted order** offers **Download PDF (pending approval)**. Both are made on the click and marked as not approved. They key on `status`, because `pdf_state` stays `none` until approval.
- **After approval** the button says **Download PDF** and follows `pdf_state`, as before.
- **Staff** get **Download internal copy** (`?copy=internal`) beside it, at every stage. It carries the remarks and the approval rounds. It follows `pdf_internal_state` after approval ("Preparing internal copy…" while pending, hidden when it failed). A dealer reads `null` there, so it never shows.
- **New refusals:** `503 busy` says "Busy making other PDFs. Try again in a moment.", and `503 pdf_unavailable` says PDFs can't be made right now. They are in `PdfLinkButton`, so every document's PDF button reads them.
- **The mock** makes a draft or pending PDF (`…-draft.pdf`, `…-pending.pdf`, `order-draft-1a2b3c4d.pdf` before a number, `-internal` for staff's copy) and refuses the internal copy to a dealer with `403`.

**Points on the order (RWD-005, FS-104):**

- **An Expected points box** on a commercial or industrial order before it is fully dispatched: each holder (the dealer or distributor, and the salesperson) with their points, and "Final points are set when the order is fully dispatched or closed, on what was sent."
- **Points earned** after, with the date of the last dispatch.
- **Hidden** when `points` is null (a draft, a cancelled order, another type, no rewards access) or no holder is left for this reader.
- **The mock** gives a point per ₹1,000 of goods to the dealer and one per ₹5,000 to staff, as a stand-in. A dealer sees only its own.

**Dealer rating in the Dealer Performance report (RPT-002, FS-103):**

- **Three columns after Complaints:** **Rating (today)**, **Feedback avg** and **Feedback count**, the same figures as the dealer's card. A null is blank, not "Not available to you", because it can also mean no order counts yet.
- **A note under the table:** "Rating as of today: commercial and industrial orders in the last 365 days, in all territories." The rating doesn't follow the report's dates or territories.
- **The mock** reads the dealer card's figures (`dealerRatingOf`), for a reader who sees payments.

**Marketing item pictures (MKT-007, FS-100):**

- **In the catalogue**, an item's **Change** dialog has a **Picture** field. You can upload a picture or replace it, and **Remove picture** is there when it has one. Each acts at once, apart from the item's other fields. A new item gets its picture once saved.
- **Every picked file gets its own `Idempotency-Key`**, as the handover asks, and a `409` starts a new one.
- **Refusals:**
  - `413`: "Up to 10 MB.";
  - `422 attachment_type`: the backend's message;
  - `503 storage_unavailable`: "Pictures cannot be stored right now; try again later.";
  - `404`: "This item is gone, or you may not change it."
  - A file over 10 MB or not a JPEG, PNG or WebP (an iPhone HEIC included) is caught before it is sent.
- **Thumbnails** show in the catalogue list and on the order cards dealers and staff pick from. Each opens the full picture in a new tab, and a placeholder shows when there is none.
- **Expired links.** When a thumbnail fails to load (its hour is up, or the phone's clock drifted), the catalogue is fetched again for fresh links, once. A picture that fails twice stays a placeholder, so a broken store can't loop.
- **The backend's question about `img-src`:** the web app sets no Content-Security-Policy yet. The note for OBS-002 in `next.config.ts` now says the R2 host must be allowed when one comes.
- **The mock** keeps the picture inside a `data:` link and seeds one on the cap.

**Reports to (ADMN-010, FS-099):**

- **On the user form**, staff get a **Reports to** select beside Office. It is filled from `GET /users/reports-to-choices` for the form's current role and office (and the person, when editing), and asked again when either changes. Each choice shows the person, their role and office.
  - The empty choice is **Worked out from office**, as before.
  - A pick no longer offered is cleared, unless it is the one already saved, so editing a name never quietly changes someone's manager.
  - It is not on your own row.
- **It is sent** as `reports_to_user_id`: on create when picked, and on edit only when it changed (`null` clears it). `reports_to_invalid` lands on the field and `reports_to_broken` on Role or Office, each with the backend's message.
- **A person's page** says "Reports to: <name>", or "Worked out from office". When the named manager is inactive it says "<name> (inactive): requests go to the next manager up".
- **Approval steps** on orders, quotations and refunds read `waiting_on_person`:
  - the step waiting now says "Waiting on <name>";
  - a quotation's discount banner says "Waiting for <name> to approve the …";
  - in the inbox, a step named for you counts as yours whatever its role, and another's says "Waiting on <name>" instead of "<role>'s step";
  - the orders list's `waiting_on` stays a role code, as the handover says.
- **A submitted complaint** shows "Check by <name>" from `checker`.
- **The mock:**
  - offers active staff at a higher level, in the office or above, lowest first, never the person nor anyone below them in a named chain;
  - stores the pick and works out `reports_to_active`;
  - refuses yourself or a pick that doesn't fit (`reports_to_invalid`), and a role change that leaves someone who reports to them at or above them (`reports_to_broken`).

**Price list choice (QUOT-018, FS-098):**

- **A Price list select** sits on the quotation builder (under Sales type) and the order builder (above Party). **Automatic** comes first, then what `GET /pricing/price-list-choices` offers for the place, partner, price date and type, the document's own sale type first. A general list says "all sale types", and a list of another type says so.
  - The select is asked again whenever any of those change. Under it: the chosen list's scope, dates, item count and "indicative rates" when provisional.
  - **Only staff choose:** an empty list (or a 403) hides it, unless the document already has a choice.
  - A choice no longer offered stays listed as "· not offered here", with a hint to choose another.
  - On an order made from quotations it shows their list, fixed.
- **Sent as `chosen_price_list_id`:**
  - on every preview, so the figures are the save's;
  - on create when picked;
  - on a quotation's or order's header edit only when it changed (`null` is Automatic), which sends the lines again.
  - `price_list` from a response is never written back.
- **Revise** offers "Keep <list>" or "Automatic" when the quotation has a choice. Keeping it is checked again at today's date.
- **Pages:** quotation and order pages show "Price list: <name>". The approvals inbox row and the decision dialog show it too, for the approver.
- **Refusals:**
  - `product_not_priced` lands on its line;
  - `price_list_not_applicable` lands on the select (from the preview or a save);
  - `price_list_staff_only` shows above the form.
  - On send, submit and revise, where the request names no list, `price_list_not_applicable` and `product_not_priced` now say the backend's reason. `quotations_disagree` on the list names each quotation's list.
  - The `price_list_other_sale_type` warning shows with the other pricing notes.
- **The mock:**
  - seeds "Gujarat commercial, December" (commercial, Gujarat, 3 products at 92 %);
  - offers lists as the backend does (published, in force, state and tier, subsidised gets subsidy and general only, partners none);
  - prices every line from the chosen list, and refuses what doesn't apply;
  - stores the choice on quotations and orders, revises with it, and an order from quotations takes theirs.

**Deposit per state (ADMN-011, FS-102):**

- **Under Dealer and distributor applications**, Company settings has **A new dealer's deposit, by state** and the same for a distributor. Each is a table: a state, its amount in whole rupees, and **Remove**, with an **Add state** button.
  - The states are those in Masters → Territories that have a code. A state already listed isn't offered again, and **Add state** turns off when every state is listed.
  - With no row it says "No state listed: every state takes the amount for any other."
  - Read-only readers see "Gujarat ₹50,000 · Uttar Pradesh ₹10,000".
- **The old amounts are relabelled** "A new dealer's deposit, any other state, in rupees" (and for a distributor).
- **The whole map is sent**, as `{"GJ": 50000}`; an empty table sends `{}`. A blank or non-whole amount, a missing state, or a state twice is caught before sending.
- **The backend's messages** (`no state XX`, `a state is listed twice`, `GJ must be whole rupees, 0 to 10000000`, and any `values.<key>.*` field) show under that table.
- **A kind the screen doesn't know** is still shown as read-only text, never as a text field.
- **The mock** checks the map as the backend does, stores codes upper-case, and a new application's deposit reads its state's amount first, then the amount for any other state.
- **Territories:** a state a deposit map lists reads `code_locked`, so its code can't be edited. Masters → Territories now says "the code numbers its leads or a deposit setting lists it". If the backend refuses a code change for that reason, the dialog says "A deposit setting lists this state: remove it there first, in Company settings." It no longer shows the wrong "another territory has this code".

**A partner confirms a won lead (LEAD-021, FS-105):**

- **Staff marking won** on a dealer's or distributor's lead (not a dealership inquiry) now asks the partner. The Mark as won dialog says "<partner> is asked to confirm first", and the toast says "Sent to <partner> to confirm". The lead keeps its stage.
- **The lead page** shows a banner while it waits:
  - staff read "Waiting for <partner> to confirm the win", when, by whom and how (marked won, a quotation accepted, a subsidy application started), with **Withdraw**;
  - the partner reads "Waiting for you to confirm the win", never who asked, with **Confirm win** and **Not won**, which asks for a reason.
  - `requested_at` goes back exactly as read. A request that changed meanwhile says "The request has changed" and the page reloads it.
- **While it waits:** Mark as lost and Delete are hidden, and the duplicates notice says the lead can be merged once the partner answers. The backend's `win_request_open` (lost, delete, a change to a dealership inquiry) and `merge_win_pending` (on the duplicates page) say why in plain words.
- **The leads list** has an **Awaiting the partner** filter (`win_pending=true`, also on the Excel download), and a waiting lead shows "Awaiting the partner" under its stage.
- **The timeline** reads `lead.win_requested`, `lead.win_declined` (with the reason), `lead.win_withdrawn` (withdrawn, the partner changed, the partner won it, what it rested on was cancelled) and "confirmed the win" for `lead.stage_changed` with `via: win_confirmation`.
- **Notifications:** `lead_win_requested` and `lead_win_declined` have their own icons; both open the lead.
- **After accepting a quotation or starting a subsidy application** the lead is read again, as before, so the banner shows if it now waits.
- **The mock** asks the partner on all three paths, answers confirm, decline and withdraw with the backend's codes, clears the request when the partner changes, and seeds one of the demo dealer's leads as waiting.

**Visits and km report (RPT-007, FS-106):**

- **Reports → Visits and km:** per field person, days on duty, duty hours, visits (to leads, to partners, other, closed by the system), km, km per duty day (blank with no duty days) and days without km, with a Total line.
  - A person who used a fake-location app is marked "Fake location on N days"; a deactivated one reads "Deactivated" and still shows for the days they worked.
  - Today's km reads "today so far". The note under the table says "Km comes from the phone's GPS track. Days with no GPS show no km. Today's km is provisional."
  - A **Month** picker sets the window to that month's first and last day; From and to still take any range. Person, Team and Roles filters as on the other reports. Excel, CSV and PDF downloads, under RPT-007.
- **The Reports home** shows its card without asking for its figures, since the backend logs every opening; it shows only to staff who may track.
- **The tracking view log** reads the new `km_report` rows as "<name> opened the km report for <from> to <to>". A kind it doesn't know yet reads as "looked at something" instead of failing the whole log.
- **The mock** answers it for the tracked people (a field officer sees only themself), refuses partners and people without tracking, and logs the opening.

**Team targets (TGT-003, FS-107):**

- **Targets** has a **Team** picker (a person and everyone below them), **Roles**, and **By person / By team**, all in the URL. Only staff who see more than their own targets get them.
- **By team** shows your own row, a card per direct report's team (with its lead's role and head count) and an **Others** card, each with the four measures, then **All together**. A team's **By person** button opens that team by person, keeping the roles.
  - The note under it says "Someone who reports to two people counts in both teams, and once in the total. Teams are as they are today."
  - When only an Others row comes back, it asks to pick a team. When more people matched than were counted, both views say so.
- **The mock** keeps a fixed org chart (one person reports to two managers, one to no one), narrows by team and roles, refuses `user_id` with a team, roles or the grouping, refuses a partner, and answers `404 not_in_your_line` for someone outside your line.

**The app's update check (APP-017, FS-101):**

- **Checked against the backend's handover:** `{data: null}`, `503 releases_unavailable` and `429` all carry on with no banner and no block. A dropped connection is still tried once more, but a `503` or `429` is not (the backend says to ask later). The call now gives up after 5 seconds.
- **The mock stays** among the handlers that are off against a real backend, until the dev API serves #280. #280 merged into `integration` on 8 Dec; the dev API had not been redeployed with it when checked.

## Discussion

- **How the app calls the update check** (the handover's question): through the WebView, with the same API client as every screen. The app loads the live site, and the API sits at `/api/v1` on the same origin, so there is no cross-origin call and nothing to add to CORS.

- **Separate role lists.** `ORDER_LIMIT_ROLES` stays the three managers, because a complaint's refund ladder is unchanged. A new `SALES_ORDER_LIMIT_ROLES` adds the MD/CEO for sales orders only.
- **No second confirm.** The stock import's confirm text is shown on the review, above the button that answers it ("Yes, set to the count", "Yes, add 12 receipts"), rather than in a second dialog over the first.
- **The mock's count date.** The mock compares a count with today's stock; the backend compares with the stock at the end of `as_of`.
- **Both new order fields are optional** in the schema (`pdf_internal_state`, `points`), so a backend without #280 still reads. An older backend reads as "no internal copy, no points box".
- **Not yet checked on the real backend.** None of this has been walked on staging, so nothing is marked 🔌.

## Files changed

- **Dealer stock and invoices:**
  - `src/features/partner-stock/`: the schemas (`uom`), the queries (`partnerOnHandQueryOptions`), and the record, invoice and void forms;
  - `src/lib/api/errors.ts`: `readRefusalFields`;
  - `src/mocks/handlers/partner-stock.ts`, `src/mocks/data/partner-stock.ts` and `src/mocks/handlers/documents.ts`;
  - `src/mocks/handlers/index.ts` and its test.
- **Stock import:**
  - `src/features/imports/`: the schemas (`stock`, `StockImportOptions`, `unchanged`), the template name, the refusals (`options`, `stale`, `warehouse_inactive`) and the dialog;
  - `src/features/stock/components/stock-page.tsx` and `stock-ledger.tsx`;
  - `src/mocks/handlers/imports.ts` and `src/mocks/data/imports.ts`;
  - `src/lib/data-ids/registry.ts` and `Docs/Data-IDs.md`.
- **Approval order:**
  - `src/features/approvals/api/approvals.schemas.ts`, `lib/approval-limits.ts` and `components/approval-limits.tsx`;
  - `src/mocks/data/approvals.ts`, `src/mocks/data/orders.ts` and `src/mocks/handlers/approvals.ts`.
- **Order PDF and points:**
  - `src/features/orders/api/orders.schemas.ts` (`pdf_internal_state`, `points`), `orders.api.ts` (`copy`) and `components/order-actions.tsx`, `order-detail.tsx`;
  - `src/components/patterns/pdf-link-button.tsx` (`busy`, `pdf_unavailable`, `pendingLabel`);
  - `src/features/rewards/components/order-reward-points.tsx` (new);
  - `src/mocks/handlers/orders.ts`.
- **Dealer rating:** `src/features/reports/api/reports.schemas.ts`, `components/report-bodies.tsx`, `src/mocks/handlers/reports.ts` and `ratings.ts`.
- **Marketing pictures:**
  - `src/features/marketing/api/` (schemas, `uploadMaterialImage`, `removeMaterialImage`, mutations);
  - `components/material-picture.tsx` and `material-picture-field.tsx` (new), `catalogue-admin.tsx` and `order-material.tsx`;
  - `src/mocks/handlers/marketing.ts` and `src/mocks/data/marketing.ts`;
  - `next.config.ts` (the CSP note).
- **Reports to:**
  - `src/features/users/api/` (schemas, `listReportsToChoices`, `reportsToChoicesQueryOptions`);
  - `components/reports-to-picker.tsx` (new), `person-form.tsx`, `person-pages.tsx` and `person-detail.tsx`;
  - `waiting_on_person` in `orders.schemas.ts`, `quotations.schemas.ts`, `approvals.schemas.ts`, `order-approval.tsx`, `quotation-lifecycle.ts` and `approvals-inbox.tsx`;
  - `checker` in `complaints.schemas.ts` and `complaint-detail.tsx`;
  - `src/mocks/handlers/users.ts`.
- **Deposit per state:** `src/features/settings/api/settings.schemas.ts`, `components/company-settings.tsx`, `src/features/masters/components/territory-dialog.tsx` and `territories-panel.tsx`, and `src/mocks/handlers/settings.ts`, `dealer-applications.ts` and `territories.ts`.
- **Price list choice:**
  - `src/features/quotations/api/` (schemas, `listPriceListChoices`, `priceListChoicesQueryOptions`), `lib/builder-lines.ts`, `hooks/use-priced-lines.ts`;
  - `components/price-list-picker.tsx` (new), `quotation-builder.tsx`, `quotation-detail.tsx`, `quotation-action-dialog.tsx`, `lib/quotation-lifecycle.ts`;
  - `src/features/orders/` (`orders.schemas.ts`, `order-builder.tsx`, `order-detail.tsx`, `lib/order-lifecycle.ts`);
  - `src/features/approvals/` (schemas, `approvals-inbox.tsx`, `approval-decision-dialog.tsx`);
  - `src/mocks/handlers/price-list-choice.ts` (new), `quotations.ts`, `orders.ts`, `approvals.ts`, `index.ts`, and `src/mocks/data/products.ts` and `quotations.ts`.
- **Partner confirms a won lead:**
  - `src/features/leads/api/` (schemas `win_request`, `win_pending`, `WIN_REQUEST_VIAS`; `answerWinRequest`, `withdrawWinRequest`; `useAnswerWinRequest`, `useWithdrawWinRequest`; the `win_pending` filter);
  - `lib/win-request.ts` (new), `lib/lead-lifecycle.ts`, `lib/timeline-entries.ts`, `hooks/use-lead-list-params.ts`;
  - `components/win-request-banner.tsx` (new), `lead-detail.tsx`, `lead-stage-menu.tsx`, `lead-stage-dialog.tsx`, `lead-edit-dialog.tsx`, `duplicate-review.tsx`, `lead-timeline.tsx`, `leads-toolbar.tsx`, `leads-columns.tsx`;
  - `src/features/notifications/` (the two kinds and their icons);
  - `src/mocks/handlers/leads.ts`, `lead-events.ts` (`askPartnerToConfirmWin`), `quotations.ts`, `subsidy-applications.ts`, `src/mocks/data/partner-scope.ts` and `src/mocks/db.ts`.
- **Visits and km:**
  - `src/features/reports/api/` (`visits-km` schemas, `reportDataId`), `lib/report-catalogue.ts` (`month`, `logged`), `components/report-bodies.tsx`, `report-view.tsx` (the month picker) and `reports-home.tsx`;
  - `src/features/tracking/api/policy.schemas.ts` (`km_report`, `viewed_to`) and `components/tracking-settings.tsx`;
  - `src/mocks/handlers/reports.ts` and `policy.ts`.
- **Team targets:**
  - `src/features/targets/api/` (`AchievementParams`, `TARGET_MAX_ROLES`, the by-team schema, `truncated`; `getTeamAchievement`; `targetKeys.byPerson` and `byTeam`);
  - `components/targets-view.tsx` (the Team, Roles and grouping controls, and the by-team view);
  - `src/mocks/handlers/targets.ts`;
  - `src/lib/data-ids/registry.ts` and `Docs/Data-IDs.md`.
- **Update check:** `src/features/app-update/api/app-update.api.ts` (the 5-second timeout) and `app-update.queries.ts` (no retry on `503` or `429`).
- **Records:** `Docs/Plan.md` §9 (the #280 items on mocks), `Docs/Tested-Features.md` (a story for each #280 item) and `../docs/Backend-Tasks.md` (BE-046 picked up; a note on BE-048 answering the FS-101 handover).

## Tests

- **`partner-stock.test.tsx`:**
  - a refusal names its line;
  - a switched-off product can be sold but not added;
  - movements carry their product's unit;
  - the form shows what is held, puts "Only … on hand." on the line, and sends a new key on the retry.
- **`stock.test.tsx`:**
  - a count writes only the rows that change it, with "Imported from count.csv";
  - a future count date and a closed warehouse are refused;
  - a commit after the stock moved gets `import_wrong_state`;
  - staff without `stock.create` get 403;
  - in the dialog: the check waits for the mode, the counts and the question show, the fall is red, the done screen and the ledger link work, and a stale commit goes back to checking.
- **`approval-limits.test.ts` (both) and `orders.test.ts`:**
  - the MD/CEO row in the ladder and its limit;
  - a blank Regional Manager limit refused;
  - refunds still on three managers;
  - Accounts first on a sales order.
- **`order-pdf-and-points.test.tsx` (new):**
  - a draft's PDF opens as `…-draft.pdf`, with the internal copy beside it for staff;
  - the internal copy asks with `copy=internal`;
  - a dealer gets the customer copy only;
  - `503 busy` says to try again in a moment;
  - a cancelled order shows no PDF;
  - Expected points with each holder, Points earned after dispatch, and no box on a draft.
- **`reports.test.tsx`:** the rating columns, blanks for a null and the note; the mock gives the card's figures to Admin and nulls to a State Manager.
- **`marketing.test.tsx`:**
  - a picture is stored with an expiry and removed;
  - too big, HEIC and a dealer are refused;
  - the order card shows the cap's picture and placeholders;
  - the team uploads from the item's dialog, and a HEIC file is caught before sending.
- **Reports to:**
  - `users.test.ts`: the choices are higher levels, lowest first, and the pick saves, reads inactive once the manager leaves, and clears; yourself and a peer are refused;
  - `users-ui.test.tsx`: the edit form names a manager and sends only `reports_to_user_id`; it is hidden on your own row; a person's page says when the manager is inactive;
  - `approvals-inbox.test.tsx`: another's named step says "Waiting on <name>", and one named for you is yours;
  - `order-pdf-and-points.test.tsx`: the order's waiting step names the person;
  - `quotation-lifecycle.test.ts`: the discount banner names the person;
  - `complaint-pdf.test.tsx`: "Check by <name>" on a submitted complaint.
- **Deposit per state:**
  - `company-settings.test.tsx`: the map is checked (an unknown code, a state twice, a negative amount), codes are stored upper-case and `{}` clears it; a state is added and the whole map saved; the backend's message shows under the table, and removing the last row says none is listed;
  - `dealer-applications.test.tsx`: a new dealer in Gujarat takes Gujarat's amount, and a distributor with no Gujarat row takes the amount for any other state;
  - `territories-ui.test.tsx`: a listed state's code is locked and refused with the backend's reason, and is free again once the state is removed.
- **Price list choice:** `price-list-choice.test.tsx` (new):
  - staff get the lists in force, the sale type's own first;
  - a subsidised document gets general lists only, and a dealer none;
  - a chosen list prices the lines and refuses a product it lacks, and another type's list warns;
  - the choice is stored and Automatic clears it;
  - quotations from different lists can't make one order;
  - a refused send or submit says why;
  - the builder saves the picked list;
  - the select is hidden from a dealer, and fixed on an order from quotations.
- **Partner confirms a won lead:** `win-request.test.tsx` (new):
  - staff marking a partner's lead won ask the partner, and lost is refused while it waits;
  - `requested_at` goes back exactly; a stale one, a staff answer and a decline with no reason are refused; confirm wins it, and a second answer finds nothing waiting;
  - `win_pending=true` lists only the waiting lead;
  - staff see who it waits for, no Delete and no Mark as lost, and withdraw it;
  - the Mark as won dialog and toast say the partner is asked;
  - the dealer says not won with a reason, never sees who asked, and confirms a win;
  - a changed request tells the dealer to look again;
  - the list filter sends `win_pending=true` and marks the row.
- **Visits and km:** `visits-km.test.tsx` (new):
  - a manager gets each person's figures with the sums, a fake-location day and a leaver; a past month has nothing provisional;
  - a dealer is refused;
  - an opening is logged with its range, and the view log names it;
  - the month picker sends the month's first and last day;
  - the home card asks for nothing and is hidden from a dealer.
- **Team targets:** `targets.test.tsx`:
  - by team gives your own row, two teams (one person in both) and Others, with each person once in the total;
  - a team and a role narrow the people, and someone outside your line gets `404 not_in_your_line`;
  - the by-team view shows the overlap note, and a team's By person button opens it by person;
  - a field officer gets no team controls.
  - a team measure sent as `{}`, as in the handover's example, reads as nothing set, and a missing role as none.
- **Update check:** `app-update.test.tsx`: no release, `503` and `429` each ask once and show nothing.
- **`company-settings.test.tsx`:** the "Settings saved" waits allow 3 seconds, as they missed the default 1 second when the whole suite ran under load.
- **`orders-ui.test.tsx`:** an approved order's button reads "Download PDF".
- **`printed-sheets.test.tsx`:** the second Download PDF click waits for the button, which is still leaving "Preparing…" when the file is saved. Under the whole suite's load it was read too early.
- **`imports.test.ts`, `partners.test.ts` and `index.test.ts`** updated for `unchanged` on a commit and for dealer stock leaving `unbuiltHandlers`.
