---
date: 2026-12-20
type: feature
title: "The client's 19 Dec answers: GGRC price-list lines, named staff,
  handover, commission per lead, dispatch report"
dataIds:
  - SUBS-016
  - QUOT-014
  - CHNL-012
  - ADMN-006
  - SUBS-017
  - SUBS-022
  - LEAD-010
  - RPT-008
author: Claude
breaking: false
---

## Before

The client answered our open questions on 19 Dec. The backend built the answers as FS-110 in PR #294 (`fix/client-answers-19dec`), merged into `integration` on 21 Dec and deployed to staging, with a handover note (`backend/docs/handover/client-answers-19-dec.md`) and generated API docs. The frontend had none of it:

- Under GGRC, a designer could type any rate and unit on a subsidy line.
- Anyone with partner edit could change who looks after a partner, and anyone with quotation rights could quote for any dealer.
- Handing a leaver's work over moved every lead to one person, including leads a dealer was working.
- The dealer's commission % came from the rate table, transportation wasn't deducted, a commission could be paid the day it was approved, and a dealer couldn't see its own commissions.
- There was no dispatch report for material planning.

## Now

**Part A · GGRC lines come from the price list** (QUOT-014, SUBS-002, SUBS-005):

- Under GGRC each line is picked from the price list and priced through `POST /pricing/quote-lines`. The price date and list are the quotation's; when starting an application they come from the lead's accepted subsidised quotation, or else today in the lead's area.
- The rate and unit are read-only ("Pricing…" while it asks); only the quantity is typed. A notice explains this.
- An item the list doesn't price leaves the rate blank, with "Pick from the price list" on its line.
- The backend's `product_required`, `product_not_priced`, `uom_mismatch` and `rate_locked` land on the line they name.
- Revising a GGRC quotation on a new price date says its subsidy wasn't carried over (`subsidy_not_carried`).

**Part B · Who may change a dealer** (CHNL-012, QUOT-019):

- Only an administrator (partners edit at global scope) changes **Looked after by**. Others see the list read-only, and `employees_admin_only` lands on the field.
- The officer named on a dealer, without partner edit, gets **Edit contact**: the contact person, mobile, email and address only.
- Once a dealer has named staff, only they (or an administrator) quote for it or order for it. Others don't see **New quotation** there, and `not_dealer_employee` reads "Only the dealer's named staff can do this".

**Part C · Handover keeps dealers' leads** (ADMN-006):

- The handover dialog asks: **Hand them over too**, or **Keep them with the dealer**.
- Keeping them makes the person optional ("Hand the rest over to"). The backend's `to_user_id` refusal lands on that field when someone is still needed.
- The summary says how many leads stayed with their dealer, and warns when some of them are with a dealer nobody on staff looks after.

**Part D · Commission per lead** (LEAD-010, SUBS-016, SUBS-017, SUBS-022):

- **On the lead**: a **Dealer commission** item once a dealer is assigned. Staff who may edit leads **Set**, **Change** or **Clear** it (0 to 25, checked before sending; a won lead takes this change alone). The refusals `commission_pct_staff_only`, `commission_dealer_mismatch` and `commission_settled` read in plain words, and a 422 lands on the field. Partner users see the % read-only once it is set.
- **Recording stage 18**:
  - takes **Transportation** (deducted from the base) and an optional **Commission %**. Left empty, the lead's % applies; one typed here is kept as "Typed when recording";
  - with no % anywhere, the form asks for one, as the backend does (`commission_pct_missing`);
  - the recorded card shows the % with where it came from, and the payable-from date.
- **Accounts**:
  - pay is hidden before **Payable from** (full FP + a calendar month), and `not_yet_payable` explains it;
  - a new **Payable now** view (`?due=true`);
  - approving after the lead's % moved says to record it again (`commission_pct_changed`).
- **My commissions** (new menu item for dealer and distributor logins, `/my-commissions`, `GET /dealer-commissions/mine`):
  - two figures, **On the way** and **Paid**;
  - each commission with its farmer, where it stands in the dealer's words (Being checked, Being corrected, Approved, Paid) and when the money comes;
  - loading, empty and error states.

**Part E · Dispatch report** (RPT-008): **Reports → Dispatches** for staff with dispatch and sales orders.

- Each dispatch line in the window: product, dispatch number, day, dealer, quantity, order type and value.
- Or totals by product, category, dealer, district, state, office, month or order type.
- Quantities stay per unit ("120 MTR, 40 NOS"). Value is the taxable amount for the share dispatched.
- Extra filters: **Product**, **Category**, **Dealer**, **Office** and **Order type**, besides the window and areas.
- Products, dealers and offices are searched on the server, from a search box at the top of their pill, so a long catalogue or partner list is never cut at its first page. The pill keeps the chosen name once the search moves on. A value opened from a shared link shows the dealer's name, or "1 chosen" for a product or office.
- Excel, CSV and PDF as on every report, and a card on the reports home.

## Discussion

- **Contract checked against staging (21 Dec).** #294 merged and staging's `/openapi.json` serves `GET /dealer-commissions/mine`, `GET /reports/dispatches` (with `org_unit_id`), `commission_pct` on `PATCH /leads/{id}` and `dealer_leads` on the handover. Every field the frontend reads matches its schema there. The screens are not yet walked on staging with a real login.
- **Built before #294 merged.** The handover names a spec, `docs/specs/features/FS-110-client-answers-19-dec.md`, but it is in no commit on any branch. So this follows the handover, the generated API docs on that branch and the backend code (`api/services/rate_lock.py`, `reports.py`). Every new wire field is optional or defaulted (`transportation` "0.00", `commission_pct_source` "table", `payable_from` null), so the backend before #294 reads as before.
- **GGRC pricing** asks the same endpoint the quotation lines use, with `sales_type: subsidised` and the quotation's list and date, so the rate shown is the one the backend will check.
- **A seeded commission recorded before FS-110** keeps source "table" and no payable-from date, so it stays payable at once.
- **Office, product and dealer filters search on the server.** `SingleFilterPill` takes an optional `search` (a search box above its options, which scroll under it) and `selectedLabel` (the chosen value's name when the options don't hold it). Every other pill is unchanged. Offices come from `GET /org-units?is_open=true`, readable by anyone signed in.
- **My commissions has history in the mock.** Two older closed files of the demo dealer (Shah Agro Traders) carry an approved commission, payable now, and a paid one. They appear in the staff list too, with working links.
- **The commission % on the lead** is staff only on screen as well as in the backend. A partner sees it, read-only, once set.

## Files changed

- `src/features/subsidy/lib/rate-lock.ts` (new), `lib/calculator-draft.ts`, `hooks/use-subsidy-calculation.ts`, `components/calculator-inputs.tsx`, `boq-product-picker.tsx`, `subsidy-calculator.tsx`, `start-application.tsx` — the GGRC rate lock.
- `src/features/quotations/components/quotation-subsidy.tsx` — the price source, saved refusals and the not-carried notice.
- `src/lib/auth/permissions.ts`, `src/features/session/hooks/use-session.ts` — `canEverywhere` and `useCanEverywhere`.
- `src/lib/api/error-messages.ts` — `not_dealer_employee`, `employees_admin_only`.
- `src/features/partners/` — `you_look_after`, the read-only list, Edit contact, New quotation per dealer.
- `src/features/users/api/users.schemas.ts`, `components/person-dialogs.tsx` — keep dealers' leads.
- `src/features/commission/` — schemas, API, queries, labels, the % and transportation fields, payable-from, Payable now, and `components/my-commissions.tsx` (new).
- `src/features/leads/api/leads.schemas.ts`, `components/lead-commission-pct.tsx` (new), `lead-detail.tsx` — the commission % on the lead.
- `src/app/(app)/my-commissions/page.tsx` (new), `src/components/layout/navigation.ts` — My commissions for partners.
- `src/features/reports/` — the dispatch report: schema, API, catalogue, `components/dispatch-filters.tsx` (new, with searched Product, Dealer and Office pills), body, view and home card.
- `src/components/patterns/filter-pill.tsx` — optional `search` and `selectedLabel` on `SingleFilterPill`.
- `src/features/leads/components/lead-commission-pct.tsx` — takes `CommissionPctLead`, the five fields it reads.
- Stories: `src/components/patterns/filter-pill.stories.tsx` (searched and from-a-link), `src/features/reports/components/dispatch-filters.stories.tsx`, `src/features/commission/components/my-commissions.stories.tsx`, `src/features/leads/components/lead-commission-pct.stories.tsx` (new).
- `src/mocks/` — `handlers/rate-lock.ts` (new); the commission, leads, partners, quotations, orders, users, subsidy applications and reports mocks follow #294; `data/sessions.ts` exports `MOCK_DEMO_DEALER`, whose older closed files seed My commissions.
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md`, `Docs/Tested-Features.md`, `Docs/Plan.md` — SUBS-022 and RPT-008, the stories, §9.2.

## Tests

- `src/features/quotations/components/quotation-subsidy.test.tsx` — "[QUOT-014] GGRC lines come from the price list (FS-110)".
- `src/features/subsidy/api/subsidy-applications.test.ts` — the rate-lock refusals on applications.
- `src/features/quotations/api/quotations.dealer.test.ts` — "[QUOT-019] Only a dealer's named staff quote for it (FS-110)".
- `src/features/partners/components/partner-employees.test.tsx` — "[CHNL-012] Who may change a partner (FS-110)".
- `src/lib/auth/permissions.test.ts` — "[CHNL-012] canEverywhere".
- `src/features/users/components/users-ui.test.tsx` — "[ADMN-006] Handover keeps dealers' leads with the dealer (FS-110)".
- `src/features/commission/components/commission.test.tsx` — the lead's %, typed %, transportation, `commission_pct_missing`, `commission_pct_changed`, `not_yet_payable`, Payable now, `staff_only` and `dealer_only`, and "[SUBS-022] My commissions — the screen (FS-110)".
- `src/features/leads/components/lead-commission-pct.test.tsx` — "[LEAD-010] The dealer's commission on a lead (FS-110)".
- `src/components/layout/navigation.test.ts` — My commissions for partners only.
- `src/features/reports/components/reports.test.tsx` — "[RPT-008] The dispatch report (FS-110)": now also `org_unit_id` matching the office group, the product search keeping the picked name, and the Office pill.
- `src/components/patterns/filter-pill.test.tsx` — a searched pill and a chosen value the options don't hold.
- Stories render with no accessibility violations (`vitest --project storybook` on the four story files: 18 passed).
- By hand, on mocks, at 360px dark and 1440px light: as Admin, a subsidised GGRC quotation's subsidy step with an item picked (rate and unit read-only); a won lead's commission; Reports → Dispatches searched by product and filtered by office; the handover dialog keeping dealers' leads. As a dealer, My commissions with an approved and a paid commission. No horizontal overflow.
