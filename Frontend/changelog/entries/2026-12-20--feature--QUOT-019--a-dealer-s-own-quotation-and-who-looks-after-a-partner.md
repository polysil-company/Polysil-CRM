---
date: 2026-12-20
type: feature
title: A dealer's own quotation, and who looks after a partner
dataIds:
  - QUOT-019
  - CHNL-012
  - SUBS-020
author: Claude
breaking: false
---

## Before

Every quotation was a farmer's: it started from a qualified lead, and there was no way to quote a dealer or distributor buying stock for itself. The client said "employees can't process existing dealers' and distributors' quotations" (BE-039). A partner also had no record of which staff look after it, so there was no "My dealers" (BE-040).

The backend built both as FS-109 in PR #293 (`fix/dealer-quotations-employees`). It is open and not yet merged into `integration`.

The nightly run of 17 Dec failed on a flaky test: `[SUBS-020] … asks to reload when someone else saved` timed out at 5 s.

## Now

**A dealer's own quotation** (QUOT-019):

- **New quotation** now sits on the Quotations list and on a dealer's page (for whoever may create quotations, on an open dealer with a territory).
- With no lead, New quotation asks **who it's for**:
  - **A farmer**: their quotation belongs to their lead, so it goes to the leads.
  - **A dealer or distributor**: picked by name, code or contact person. Staff can tick **Only the dealers I look after** (`GET /lookups/partners?mine=true`). **Start the quotation** opens `/quotations/new?partner=<id>`, so the address can be shared.
- The builder, titled **New quotation for a dealer**:
  - names the dealer's code and "Dealer buying stock, at their rates";
  - fills the party from the dealer record;
  - offers Commercial or Industrial only;
  - prices at the dealer's tier in its territory;
  - saves with `partner_id` and no `lead_id`.
- A dealer that is closed, has no territory, or isn't found shows an empty state with what to do next, not the form.
- The backend's refusals land in the builder:
  - `sales_type_needs_lead` on the sales type;
  - `lead_or_partner_required`, `partner_not_readable`, `partner_closed`, `buyer_fixed`, `no_office` and `territory_without_state_code` above the form, in plain words.
- On the quotation's page: "dealer's own purchase", with a link to the dealer instead of the lead, and **Buyer** in place of Channel partner. In the list, the number's subline shows **Dealer**. A new **Buyer** filter (Farmers or Dealers) sets `?buyer=`.
- Orders:
  - Place order never offers a dealer's purchase together with a farmer's quotation.
  - `buyer_mixed`, `buyer_not_you` and `partner_closed` each get a title and a next step.

**Who looks after a partner** (CHNL-012):

- On the partner form, staff see **Looked after by**:
  - up to ten colleagues, found by searching the staff directory;
  - **Add me** for the signed-in user, whom the directory leaves out;
  - each person can be taken off. Someone who has left stays on the list, marked "Has left", until taken off.
  - At ten, the search turns off and says so.
- The whole `employee_ids` list is sent on create (only when someone was chosen) and on edit (only when the set changed). The backend's `fields.employee_ids` refusal lands on the field.
- The partner's page lists them under **Looked after by**, marked "left" where it applies.
- Each row of the partner list says who looks after it ("With Aarav Desai +1"). **My dealers** (staff only, `?mine=true` in the URL) filters to the partners the signed-in user looks after, with `employee_id`.
- Partner users don't see the field, the names in the list or the filter.

**The flaky test**: it now pastes its two names instead of typing them, and has a 15 s budget like the other tests that wait out a button's failure flash.

## Discussion

- **Mocked until #293 merges.** The contracts follow #293 as described in its PR and handover notes. The spec it references, `docs/specs/features/FS-109-dealer-quotations-and-employees.md`, is in no commit on any branch. New wire fields are optional:
  - With no `buyer`, every quotation reads as a farmer's; with no `employees`, a partner reads as having nobody.
  - On a backend before #293, creating a dealer's quotation is refused (it needs `lead_id`), `mine=true` is ignored and `employee_ids` is dropped.
  - Check them on the dev API once #293 is deployed (Plan.md §9.2).
- **The start page, not a dialog.** `/quotations/new` with no lead used to say "Start from a lead". It now asks who the quotation is for. The dealer goes in the URL, so a refresh or a shared link opens the same builder.
- **Reused pickers.** The dealer search is the SO-012 `PartnerSearchField`, with `allowNone={false}` and `mine`. The colleague search is the `ChoicePicker` against `/staff-directory`, rather than the messages `PeoplePicker`: a form needs a compact field, not a ticked list.
- **No seeded dealer quotations in the mock.** Seeding one would shift the existing list and order counts that other tests rely on. The tests and screenshots make one through the UI or the API.
- **What the link grants** (BE-040 questions 2–5) is still the client's to decide. Today it only names people and filters "My dealers".

## Files changed

- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md` — QUOT-019 and CHNL-012.
- `src/features/quotations/api/quotations.schemas.ts` — `buyer` on quotations and list rows; `buyer` list param; the create request takes a lead or a dealer with `DEALER_SALES_TYPES`.
- `src/features/quotations/api/quotations.api.ts` — `buyer` sent on the list; QUOT-019 as the Data ID of a dealer's create.
- `src/features/quotations/hooks/use-quotation-list-params.ts` — `?buyer=`.
- `src/features/quotations/components/quotation-start.tsx` — new: who a quotation is for.
- `src/features/quotations/components/quotation-builder-pages.tsx` — `NewQuotation` takes `partnerId`; `NewDealerQuotation` with its empty states.
- `src/features/quotations/components/quotation-builder.tsx` — the `create-dealer` mode: header, party, sales types, save body, refusals.
- `src/features/quotations/components/quotation-detail.tsx`, `quotations-columns.tsx`, `quotations-toolbar.tsx` — the buyer on the page and the list, the Buyer filter and New quotation.
- `src/app/(app)/(sales)/quotations/new/page.tsx` — reads `?partner=`.
- `src/features/orders/lib/order-lifecycle.ts`, `src/features/orders/components/consolidate-quotations.tsx` — the buyer refusals; never gathering mixed buyers.
- `src/features/partners/api/partners.schemas.ts`, `partners.api.ts`, `partners.queries.ts` — `employees`, `employee_ids`, `employee_id`, `searchStaff`.
- `src/features/partners/components/partner-employees-field.tsx` (+ story) — new: Looked after by.
- `src/features/partners/components/partner-form.tsx` — the field on the form; create and patch requests.
- `src/features/partners/components/partner-detail.tsx` — Looked after by; New quotation.
- `src/features/partners/components/partners-list.tsx`, `src/features/partners/hooks/use-partner-list-params.ts` — who looks after each; My dealers.
- `src/features/leads/api/leads.api.ts`, `leads.queries.ts`, `src/features/leads/components/choice-picker.tsx` — `mine` and `allowNone` on the dealer search.
- `src/mocks/` — dealer quotations (create, list, revise, send, order refusals), partner employees, `mine=true`.
- `src/features/subsidy/components/boq-templates-ui.test.tsx` — the flaky test.
- `Docs/Tested-Features.md`, `Docs/Plan.md` — the stories and §9.2.
- `Docs/screenshots/quotations/dealer-*`, `Docs/screenshots/partners/employees-*` — new screens.

## Tests

- `src/features/quotations/api/quotations.dealer.test.ts` — `[QUOT-019] A dealer's own quotation`: a draft with no lead in the dealer's territory; `?buyer=`; a closed dealer and no buyer refused; `partner_closed` on send.
- `src/features/quotations/components/dealer-quotation.test.tsx`:
  - `[QUOT-019] Who a new quotation is for`: the leads link; picking a dealer opens its builder; only my dealers.
  - `[QUOT-019] NewQuotation for a dealer`: the party, Commercial and Industrial, and a save with no lead; a closed dealer; a missing one.
- `src/features/partners/components/partner-employees.test.tsx`:
  - `[CHNL-012] Who looks after a partner: the request`: unchanged sends nothing; a change sends the whole list; clearing sends `[]`; never for a partner user.
  - `[CHNL-012] … on screen`: the page with someone who left; My dealers; no filter for a partner user; Add me and Take off saved; a colleague from the directory saved; the refusal on the field.
- `src/features/orders/lib/order-lifecycle.test.ts` — `[QUOT-019] orderRefusal for a dealer's own quotations`.
- `src/features/quotations/components/quotation-builder.test.tsx` — the no-lead test now expects the start page.
- By hand, in the mock as Admin:
  - Quotations → New quotation → pick Shree Ganesh Agro Agency → add an item → Save draft. Then set Buyer to Dealers on the list.
  - Channel partners → Patel Agro Traders → Edit → take Meera Iyer off and Add me → Save. Then tick My dealers on the list.
