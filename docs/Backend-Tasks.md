# Backend tasks — asked by the frontend

The one place the frontend track writes down what it needs from the backend, and where the backend
track marks it done. Everything the frontend is waiting on is here; nothing lives only in a chat.

**Where it lives:** `docs/Backend-Tasks.md` on `integration`. Pull `integration`, work from it, and
update this file in the same pull request as the change.

## How to update a task

1. Tick its box in the **checklist** and change its **Status** in the details below.
2. Fill in **Done in** — the commit or pull request (`a1b2c3d`, `#21`).
3. Write what the frontend needs to know under **Backend notes**: the decision, the field names,
   anything that works differently from the ask. "Won't do" and "answered differently" are fine —
   say why.
4. Regenerate `backend/docs/api/*.md` if an endpoint changed, as usual.

The frontend reads this file after every merge into `integration` and picks up what is done.

**Status:** ⬜ Open · 🟡 In progress · ✅ Done · 💬 Answered (a decision, no code) · ❌ Won't do

**Adding a task (frontend):** the next free `BE-` number, a line in the checklist, and a details block
in the same shape. Never renumber or reuse a number.

---


> **From the backend, after the staging walk:** the frontend's open items (approve or return a discount, an Approvals link in the sidebar, the new name fields in the lead history, "Awaiting approval" in the quotation list) are in `backend/docs/handover/frontend-walk-findings.md`.

## Checklist

**Leads**

- [x] **BE-001** · Sorting on `GET /leads` · LEAD-001 · normal
- [x] **BE-002** · A next follow-up date on a lead · LEAD-001, LEAD-003, RPT-001 · high
- [x] **BE-003** · Crops and land (acres) on a lead · LEAD-003 · normal
- [x] **BE-004** · Win probability and weekly activity — or confirm they are replaced · LEAD-001, LEAD-003 · low
- [x] **BE-005** · Which territory levels a lead may sit in · LEAD-002 · normal
- [x] **BE-006** · Names in the `lead.assigned` timeline payload · LEAD-005 · low
- [x] **BE-007** · Lead counts by source and by inquiry type on `GET /leads/stats` · LEAD-004, RPT-001 · normal

**Modules the frontend still mocks**

- [x] **BE-008** · Dashboard figures · RPT-001 · high
- [x] **BE-009** · In-app notifications · NOTIF-001, NOTIF-002 · high
- [x] **BE-010** · Staff messages · MSG-001…MSG-005 · normal

**Repository and environments**

- [x] **BE-011** · Merge the tasks (FS-014) and complaints (FS-015) contracts into `integration` · TASK-001, CMPL-001 · normal
- [x] **BE-012** · Keep the dev API on the latest `integration`, and share the test password · OBS-002 · high
- [x] **BE-013** · Fix the pagination row in the API docs' conventions · OBS-002 · low
- [x] **BE-014** · Approval threshold amounts per role · APPR-001 · normal

**Quotations** — added as the quotation screens are built (QUOT-001…).

- [x] **BE-015** · Point quotation share links at the app: set `PUBLIC_WEB_URL` · QUOT-002 · high
- [x] **BE-016** · Say whether the dev API renders real PDFs · QUOT-003 · normal
- [x] **BE-017** · Name the quotation on its events in the lead's timeline · QUOT-010 · normal

**Approvals** — added as the approval screens are built (APPR-001…).

- [x] **BE-018** · Name the Accounts role code in the approval queue · APPR-001 · normal

**Sales orders** — added as the order screens are built (SO-001…, DISP-002).

- [x] **BE-019** · Find the order that carries a quotation: a `quotation_id` filter on `GET /orders` · SO-003 · low
- [x] **BE-020** · Name the order on its events in the lead's timeline · SO-002, LEAD-005 · normal
- [x] **BE-029** · List only the quotations still free to order: an `orderable` filter on `GET /quotations` · SO-011 · low

**Messages** — added as the message screens are connected (MSG-001…).

- [x] **BE-021** · Read one conversation: `GET /conversations/{id}` · MSG-002, MSG-004 · low

**Operations queues** — added as the Dispatch and Accounts screens are built (DISP-001, ACCT-001).

- [x] **BE-022** · An Accounts queue: orders waiting on the payment check, and what Accounts records · ACCT-001 · normal

**Subsidy** — added as the application screens are built (SUBS-004…).

- [x] **BE-023** · Find a lead's subsidy application: a `lead_id` filter on `GET /subsidy-applications` · SUBS-005 · normal

**Product master** — added as the catalogue and price-list screens are built (MSTR-004…006).

- [x] **BE-024** · List the product categories and units: `GET /lookups/product-categories`, `GET /lookups/uoms` · MSTR-004 · normal

**Documents** — added as the documents on records are built (DOC-001…003).

- [x] **BE-025** · Offer only the document types a record takes: `record_type` on `GET /documents/types` · DOC-002 · low

**Masters** — added as Admin → Masters is built (MSTR-009, MSTR-010).

- [x] **BE-026** · Show a list row's sort order, quality and kind: return them on `LookupItem` · MSTR-009 · low

**Schemes** — added as the schemes are built (SCHM-001…004).

- [x] **BE-027** · Name a scheme's targets, and list product categories with their ids · SCHM-001, SCHM-002 · normal

**Marketing material** — added as it is built (MKT-002…004).

- [x] **BE-028** · Say which roles may order, approve and send marketing material: default grants for `marketing_material` · MKT-002, MKT-003, MKT-004 · normal

**Partner portal** — added from the dealer portal walk (item 38).

- [x] **BE-030** · Say on `GET /auth/me` whether tasks are on for dealers (`tasks_for_dealers`) · TASK-009, AUTH-002 · low

**Complaints** — added as the complaint screens grow (CMPL-013).

- [x] **BE-031** · A complaint's PDF, like a quotation's or an order's: `pdf_state` and `GET /complaints/{id}/pdf` · CMPL-013 · normal

**Field tracking app** — added for the Android tracking app (TRK-008).

- [x] **BE-032** · A device token for the tracking app, so points upload while the app is closed · TRK-008 · high

**Leads** — added with the Deleted leads list (LEAD-019).

- [x] **BE-033** · Restore a deleted lead, and say when and by whom it was deleted · LEAD-019, LEAD-011 · normal

**From the live test of 22–23 Oct** (`Frontend/Docs/Live-Test-Report.md`, PR #200).

- [x] **BE-034** · Redeploy the API on the test box from `integration`: none of BE-023 to BE-030 is live · APP-009 · high
- [x] **BE-035** · Refuse a quotation with no items (`POST /quotations`, and sending an empty draft) · QUOT-004, QUOT-006 · normal
- [x] **BE-036** · The dashboard's overdue follow-ups say 0 while Tasks shows 1 overdue · RPT-001, TASK-001 · normal
- [x] **BE-037** · Decide: may a state manager delete leads? The test box grants it; RBAC.md and the mock don't · LEAD-011, LEAD-019 · normal
- [x] **BE-038** · Decide: may a dispatch take a warehouse's stock below zero? · DISP-002, MSTR-015 · normal

**Dealers and their employees** — the client's ask of 24 Oct. The questions are in the client document *Polysil CRM — Employees on dealers* (24 Oct); each item says whether it can start before the answers.

- [x] **BE-039** · A quotation for a dealer or distributor, with no farmer's lead · QUOT-004, QUOT-006 · high
- [x] **BE-040** · The employee(s) who look after a dealer or distributor · CHNL-001 · high · **the link is done; what it grants waits on the client**
- [x] **BE-041** · An employee's leads go to their dealer when the employee leaves · ADMN-006, LEAD-008 · normal

**From the 3 Nov pick-up** — what the frontend found while building the backend's changes of 23 Oct to 3 Nov.

- [x] **BE-042** · Say on a lead's `owner` whether that person is still active, so a restored lead can offer Assign · LEAD-020, LEAD-008 · low

**From the client's report of 6 Nov** — a field officer couldn't choose the distributor on a new sales order

- [x] **BE-043** · Which distributors a field officer can find when ordering · SO-012, SO-013 · high · **a decision**

**From the client's report of 17 Nov**: a quotation of about ₹15 crore couldn't be priced

- [x] **BE-044** · Raise the ₹10 crore ceiling on one line and on a document · QUOT-004, QUOT-017, SO-005 · high

**From the client's report of 28 Nov**: a GGRC drip quotation's items, installation and sump are typed, not taken from the price list

- [ ] **BE-045** · Subsidy quotation lines from the subsidised price list, with per-hectare items priced by area · SUBS-002, SUBS-004, QUOT-014 · high · **narrowed 17 Dec: three asks left, waiting on the client**

**From the client's decision of 3 Dec**: dealers keep their own stock and invoices (Q51)

- [x] **BE-046** · A dealer's own stock and invoices: stock in from our dispatches, sales and corrections typed in, invoices uploaded · CHNL-009, CHNL-010, CHNL-011 · high

**From the client's ask of 3 Dec**: a picture on each marketing material item

- [x] **BE-047** · Upload a picture for a marketing material item, and send it on the catalogue (`image_url`, GAP-329) · MKT-002, MKT-003 · normal
- [x] **BE-048** · Tell the Android app its latest release and the oldest version still allowed: `GET /app/android/latest` · APP-017 · high

**From the client's sheet of 4 Dec** (`Customer_relationship_app_flow.xlsx`): the Polysil website, edited from an Admin "Public Website" tab, with the details visible after a mobile sign-in

- [x] **BE-049** · The website's content: items for every section, uploads, settings and SEO; a public front page and a signed-in read · SITE-001, SITE-004, SITE-008 … SITE-012 · high · **can start now**
- [x] **BE-050** · Website sign-in for any mobile: a new number becomes a website lead and a farmer's account, who then gives a name and place · SITE-002, SITE-003 · high · **with decisions**
- [x] **BE-051** · A farmer raises a complaint, sends a new request and gives feedback from the website · SITE-005, SITE-006, SITE-007 · normal · **can start now**
- [x] **BE-052** · Production handoff: every screen in the client's menu, and the subsidy working in quotations · SITE-008, SUBS-022, APP-007, QUOT-014 · high
- [x] **BE-053** · The design a subsidy application was made from, so a quotation can be created from it · SUBS-023 · high
- [x] **BE-054** · Reading the price-list rate of an item sold in packs, so a subsidy design loads · SUBS-023, SUBS-002, QUOT-014 · high · checked on the test box 25 Dec
- [x] **BE-055** · A quotation made from a subsidy application is saved with its subsidy · SUBS-023, QUOT-004, QUOT-014 · high · checked on the test box 25 Dec
- [x] **BE-056** · Word and Excel files on a sales order · DOC-001, DOC-002 · high · checked on the test box 25 Dec
- [x] **BE-057** · Print Quotation A and the Quotation Summary (Gujarat, Uttar Pradesh, Rajasthan) · SUBS-024 · high · checked on the test box 27 Dec
- [x] **BE-058** · Pick the section of a field item on a Rajasthan design · SUBS-025 · medium · checked on the test box 27 Dec
- [x] **BE-059** · The farmer's existing PVC as a table on a Rajasthan design · SUBS-026 · high · checked on the test box 28 Dec
- [x] **BE-060** · Per-hectare items are sold per hectare, and a subsidy application checks the unit's decimals · QUOT-004, SUBS-005 · high · to check on the test box
- [ ] **BE-061** · Change an item's unit cost on a quotation made from a subsidy application · QUOT-004, SUBS-023 · normal · **waits on the client**
- [ ] **BE-062** · Installation with GST on a subsidised quotation and its order (Gujarat, Uttar Pradesh) · QUOT-014, SUBS-023 · high · screens built 29 Dec, to check on the test box
- [ ] **BE-063** · The sales order PDF prints its Totals row once, and the PDFs already made are made again · SO-002 · high · layout fixed 30 Dec, old PDFs to make again
- [ ] **BE-064** · Correct a dealer's code · CHNL-012 · high · form built 30 Dec, to check on the test box
- [ ] **BE-065** · Attach several files at once to a sales order · DOC-001, DOC-002 · high · built 30 Dec, to check on the test box
- [ ] **BE-066** · Choose the unit cost table by its date · SUBS-005, SUBS-023 · high · screens built 30 Dec, to check on the test box
- [ ] **BE-067** · Attach RAR files to a sales order · DOC-001, DOC-002 · high · picker built 30 Dec, to check on the test box

---

## Details

### BE-001 · Sorting on `GET /leads`

- **Status:** ✅ Done
- **Asked:** 22 Sep 2026 · LEAD-001 · Frontend-Scope §10 question 14
- **What:** accept `sort` = `created_at` | `farmer_name` | `estimated_value` and `order` = `asc` |
  `desc` on `GET /leads`, keeping keyset paging (the cursor carries the sort key).
- **Why:** the lead table's sort arrows already send these; today the list is always newest first,
  so clicking Customer or Value does nothing.
- **Done when:** the list comes back in the asked order, page after page, with no gaps or repeats.
- **Done in:** #30
- **Backend notes:** `GET /leads` takes `sort` = `created_at` | `farmer_name` | `estimated_value` and `order` = `asc` | `desc` (default `created_at`, `desc`).
  - `farmer_name` ignores case.
  - A lead with no `estimated_value` comes last in both orders.
  - Ties break by id, so pages never repeat or skip a row.
  - The cursor remembers its sort: sending it with a different `sort` or `order` is `422` on `cursor`, so reset the cursor when the user changes the sort.
  - The old cursor form keeps working for the default order.
  - Spec: `backend/docs/specs` is internal; the contract is `backend/docs/api/leads.md`.

### BE-002 · A next follow-up date on a lead

- **Status:** 💬 Answered
- **Asked:** 22 Sep 2026 · LEAD-001, LEAD-003, RPT-001 · Frontend-Scope §10 question 15
- **What:** a `next_follow_up_at` (ISO date-time, nullable) on `Lead`, settable when a note is added
  or by a small `PATCH`, and a filter `follow_up_due=today|overdue` on `GET /leads`.
- **Why:** the Follow-up column and field show "—"; the dashboard's "overdue follow-ups" figure and
  list cannot be real without it.
- **Done when:** a lead carries the date, it can be set and cleared, and the list can filter on it.
- **Done in:** #25 (merged into `integration` 28 Sep 2026)
- **Backend notes:** Follow-ups are **tasks**, not a field on the lead. A lead's own follow-ups are `GET /tasks?lead_id=`; `GET /leads/stats` counts `follow_ups_due_today` and `follow_ups_overdue` from open tasks (null for dealers). Contract: `backend/docs/handover/tasks-and-planner-contract.md`. _Recorded by the frontend from #25's description._

### BE-003 · Crops and land (acres) on a lead

- **Status:** ✅ Done
- **Asked:** 22 Sep 2026 · LEAD-003 · Frontend-Scope §10 question 16
- **What:** `crops` (codes from an admin list, several) and `land_acres` (decimal string, nullable)
  on `Lead`, in create and `PATCH`.
- **Why:** captured on field visits; the lead page shows "—" for both.
- **Done when:** both are on `Lead`, in `LeadCreate` and `LeadPatch`, with a `GET /lookups/crops`
  list (or say which existing list to use — `GET /subsidy/crops`?).
- **Done in:** #30
- **Backend notes:** `crops` and `land_acres` on `Lead`, `LeadCreate` and `LeadPatch`.
  - In a request, `crops` is a list of codes from the new `GET /lookups/crops` (78 crops, from the subsidy workbooks' list). At most 10. `[]` clears it; `null` is refused.
  - In `Lead`, each crop is `{ code, name, is_active }`, in the order sent.
  - A crop switched off later stays on the leads that have it (`is_active: false`, show it greyed). It may be re-sent with the record, but not added to a lead that lacks it.
  - `land_acres` is a decimal string: more than 0, at most 99999.99, two decimals; `null` clears it.
  - Admins add or switch off crops with `POST /lookups/crops` and `PATCH /lookups/crops/{id}` (`masters.edit`), like the other lead lists.
  - Not `GET /subsidy/crops`: that one is gated on `subsidy.view`, which dealers lack.

### BE-004 · Win probability and weekly activity — or confirm they are replaced

- **Status:** 💬 Answered
- **Asked:** 22 Sep 2026 · LEAD-001, LEAD-003 · Frontend-Scope §10 question 17
- **What:** either a `win_probability` (0–100) and a weekly interaction count on `Lead`, or a
  decision that `score` replaces win probability and the timeline replaces weekly activity.
- **Why:** the lead page has two cards and the table two columns that show "—". A decision is
  enough — the frontend removes them.
- **Done when:** decided (💬 is fine), with the fields if they stay.
- **Done in:** —
- **Backend notes:** No new fields. `score` (0 to 100) and `priority` (hot, warm, cold) replace win probability. The lead timeline replaces weekly activity. Remove the two cards and the two columns.

### BE-005 · Which territory levels a lead may sit in

- **Status:** ✅ Done
- **Asked:** 22 Sep 2026 · LEAD-002 · Frontend-Scope §10 question 18
- **What:** the docs say a lead sits in a taluka or district, but `GET /lookups/territories` also
  returns villages and the state. Either refuse the other levels on `POST /leads`, or filter them
  out of the search (a `levels=district,taluka` parameter would do).
- **Why:** the New lead form's territory picker offers what the search returns.
- **Done when:** the rule is decided and enforced in one place.
- **Done in:** #30
- **Backend notes:** A lead may sit in a **district, a taluka or a village**. A state is refused: `422` on `territory_id`.
  - Call `GET /lookups/territories?levels=district,taluka,village` for the New lead picker. `levels` is comma-separated; with `level` too, or with an unknown level, it is `422` on `levels`.
  - On `PATCH` the level is checked only when `territory_id` changes, so re-sending the whole record is fine.
  - Villages stay allowed because the seed and many existing leads use them; the client may narrow it later.
  - The public lead form stays at district or taluka, as before. A QR code's territory now refuses a state too.

### BE-006 · Names in the `lead.assigned` timeline payload

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · LEAD-005, LEAD-008
- **What:** add `owner_name` and `partner_name` next to `owner_user_id` and `assigned_partner_id`
  in the `lead.assigned` event's payload, as `actor_name` already is.
- **Why:** the lead's history can only say "changed the owner", not "assigned to Ravi Joshi": the
  payload carries ids, and most people cannot look users up.
- **Done when:** new `lead.assigned` events carry both names (null when cleared). Old events can
  stay as they are.
- **Done in:** #30
- **Backend notes:** Every `lead.assigned` event on `GET /leads/{id}/timeline` now carries a name key beside each person id: `owner_user_id` → `owner_name`, `assigned_partner_id` → `partner_name`, and on a handover `previous_owner_user_id` → `previous_owner_name`.
  - A name key is present whenever its id key is; null when the id is null (cleared).
  - Added when the timeline is read, so old events have them too.

### BE-007 · Lead counts by source and by inquiry type on `GET /leads/stats`

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · LEAD-004, RPT-001
- **What:** `by_source` (source code → count) and `by_inquiry_type` (type → count) in `LeadStats`,
  over the same scope and filters as today.
- **Why:** the old guessed `/leads/summary` had them and the dashboard's "Leads by source" chart
  needs them. With these, the dashboard can use `/leads/stats` instead of a mock for that chart.
- **Done when:** both maps are present, every known code included with 0 when empty.
- **Done in:** #25 (merged into `integration` 28 Sep 2026)
- **Backend notes:** `GET /leads/stats` gains `by_source`, `by_inquiry_type`, `follow_ups_due_today` and `follow_ups_overdue` (the last two null for dealers). _Recorded by the frontend from #25's description._

### BE-008 · Dashboard figures

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · RPT-001
- **What:** the dashboard is mocked as `GET /dashboard/overview` —
  `Frontend/src/features/dashboard/api/dashboard.schemas.ts` is the shape it draws:
  - `kpis` — pipeline value, new leads, conversion rate, overdue follow-ups; each with `value`,
    `delta_percent` against the previous period and a short `trend` series
  - `pipeline` — count and value per stage
  - `sources` — lead count per source
  - `follow_ups` — the next due follow-ups: lead, farmer, district, due at, owner
- **Why:** the first screen after sign-in shows invented numbers.
- **Done when:** either that endpoint (field names in snake_case are fine; the frontend adapts), or
  agreement that the dashboard composes `GET /leads/stats` (with BE-007), `GET /orders/stats` and a
  follow-up list (needs BE-002). Write which in the notes.
- **Done in:** #30
- **Backend notes:** `GET /dashboard/overview?days=7|30|90` (default 30), in the mock's shape, snake_case.
  - `kpis`: `pipeline_value`, `new_leads`, `conversion_rate` and `overdue_follow_ups`.
    - Each has `value`, `delta_percent` and `trend`, all decimal strings.
    - `pipeline_value` and `overdue_follow_ups` are snapshots of now: `delta_percent` is null and `trend` is empty.
    - `overdue_follow_ups.value` is null for a dealer.
  - `pipeline`: count and value per stage.
  - `sources`: leads per source in the period.
  - `follow_ups`: the next 10 open tasks on your leads, with `district`, `assigned_to` and `overdue`.
  - Every figure is in the caller's scope. A role with no lead permission gets zeros, never a 403.
  - Our definitions, to confirm with the client: conversion is the share of the period's new leads won now; pipeline value counts new to negotiation.
  - Contract: `backend/docs/api/dashboard.md`.

### BE-009 · In-app notifications

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · NOTIF-001, NOTIF-002
- **What:** `GET /notifications` (newest first, with the unread count) and `POST /notifications/read`
  (some ids, or all). The mocked shape is in
  `Frontend/src/features/notifications/api/notifications.schemas.ts`.
- **Why:** the bell in the top bar runs on the mock.
- **Done when:** both endpoints exist in the caller's scope; say which events create notifications.
- **Done in:** #31
- **Backend notes:** `GET /notifications?limit=&cursor=&unread=true` and `POST /notifications/read` with `{ "ids": [...] }` or `{ "all": true }`, in your proposed shape.
  - `meta.unread_count` counts all unread, not only the page.
  - Each notification has `kind`, `title`, `body`, `actor`, `resource {type, id, label}`, `created_at` and `read_at`.
  - Kinds:
    - `lead_assigned`, `task_assigned`, `lead_note`;
    - `approval_requested`, `complaint_to_check`, `complaint_to_qc`, `complaint_assigned`;
    - `order_approved`, `order_returned`, `discount_approved`, `discount_returned`;
    - `complaint_returned`, `complaint_qc_approved`, `complaint_qc_rejected`.
  - Nobody is notified of their own action. A dealer is never told who decided: `actor` is null for them on a decision.
  - No push: poll `?limit=1` for the count.
  - Contract: `backend/docs/api/notifications.md`.

### BE-010 · Staff messages

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · MSG-001…MSG-005
- **What:** conversations between staff, as mocked in
  `Frontend/src/features/messages/api/messages.schemas.ts`:
  - `GET /conversations` — with unread counts
  - `GET /conversations/{id}/messages` and `POST /conversations/{id}/messages` — a message may link a
    CRM record (a lead today)
  - `POST /conversations` — start one; `POST /conversations/{id}/read`
  - `GET /staff-directory` — search staff to message
- **Why:** Messages runs on the mock; "Share with a colleague" on a lead depends on it.
- **Done when:** the endpoints exist, or a decision to drop or defer the module.
- **Done in:** #31
- **Backend notes:** One-to-one staff conversations, in your proposed shape.
  - Endpoints:
    - `GET /staff-directory?q=`;
    - `GET /conversations` (with `meta.unread_total`);
    - `POST /conversations` with `{ "participant_id" }` (`201` new, `200` existing);
    - `GET /conversations/{id}/messages` (oldest first, `meta.next_cursor` for older);
    - `POST /conversations/{id}/messages` with `{ "body", "resource": { "type": "lead", "id" } | null }`;
    - `POST /conversations/{id}/read`.
  - **Mark read with `{ "up_to": "<newest message id on screen>" }`.** A message arriving meanwhile then stays unread. Leave it out only for "mark all read" from the inbox.
  - `participant.is_active` is false for a colleague who has left. The history stays readable; a new message is `422 participant_inactive`.
  - A lead link must be a lead the sender can see. The backend fills the label with its inquiry number.
  - Dealers get `403` everywhere. No push: poll.
  - Contract: `backend/docs/api/messages.md`.

### BE-011 · Merge the tasks and complaints contracts into `integration`

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · TASK-001, CMPL-001
- **What:** `backend-foundation` has two commits `integration` does not: "Tasks and planner
  contract (FS-014)" and "Complaints contract for the frontend track (FS-015)".
- **Why:** the frontend builds from `integration`; those contracts are not visible there yet.
- **Done when:** merged into `integration`.
- **Done in:** #25 (merged into `integration` 28 Sep 2026)
- **Backend notes:** Tasks and the planner (`/tasks`, `/planner`, `/planner/team`, `/minutes`, `/lookups/meeting-types`) and complaints to the quality check (`/complaints`, `/complaint-sla-policies`, `/lookups/complaint-types`) are on `integration`. Contracts: `backend/docs/handover/tasks-and-planner-contract.md`, `complaints-contract.md`. _Recorded by the frontend from #25's description._

### BE-012 · Keep the dev API on the latest `integration`, and share the test password

- **Status:** 💬 Answered
- **Asked:** 27 Sep 2026 · OBS-002
- **What:** deploy `https://polysil-api.pranayx.tech` from the latest `integration` after each
  backend merge, and share the test accounts' password with the frontend developer (not in the
  repository — `backend/docs/handover/dev-api-access.md` says to ask).
- **Why:** lead history, notes, stage changes and assignment (LEAD-005…008) are built on the
  contract and tested against the mock, but not yet checked by hand on the dev API.
- **Done when:** the dev API runs the latest `integration`, and the frontend has the password.
- **Done in:** —
- **Backend notes:** The dev API (`https://polysil-api.pranayx.tech`) is deployed from the same code that goes into `integration`, after each backend merge. The test password is shared directly, not in the repository.

### BE-013 · Fix the pagination row in the API docs' conventions

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · OBS-002
- **What:** `backend/docs/api/README.md` says "Pagination: `page`, `limit`, `sort`, `q`", but the
  lists page by cursor (`limit`, `cursor`, `meta.next_cursor`, `include_total`).
- **Why:** the README is the first thing anyone reads; it sent the frontend down page numbers once.
- **Done when:** the generator writes the cursor convention.
- **Done in:** #30
- **Backend notes:** The conventions table in `backend/docs/api/README.md` now says: paging by cursor, `limit`, `meta.next_cursor` → `cursor`, and `include_total=true` for a capped `meta.total`.

### BE-014 · Approval threshold amounts per role

- **Status:** ✅ Done
- **Asked:** 21 Sep 2026 · APPR-001 · Frontend-Scope §10 question 7
- **What:** the real discount and order-value limits per role — the seed has stand-in thresholds.
- **Why:** quotation discount approval and order approval depend on them; the screens show the
  backend's answer, but the demo should use the client's numbers.
- **Done when:** the client's figures are in the seed or configured, or the notes say who owes them.
- **Done in:** #75
- **Backend notes:** Nothing to build: `GET /approvals/thresholds` and `PUT` (Admin) already set the order and discount limits per role (`backend/docs/api/approvals.md`). The seed figures are stand-ins (1,00,000 and 5,00,000); the client owes the real ones, question 15.1, GAP-122. Handover: `backend/docs/handover/accounts-queue-order-names.md`.

### BE-015 · Point quotation share links at the app: set `PUBLIC_WEB_URL`

- **Status:** ✅ Done
- **Asked:** 27 Sep 2026 · QUOT-002, QUOT-003
- **What:** set `PUBLIC_WEB_URL` on the dev API (and later staging) to the frontend's origin for that
  environment. It defaults to `http://localhost:3000`, and `share_url` on every sent quotation is built
  from it.
- **Why:** the quotation page shows the customer link with a Copy button, and the WhatsApp message
  carries it. With the default, every link sent from the dev API points at localhost. The public page
  `/q/{token}` is being built on the frontend (QUOT, a later slice).
- **Done when:** a quotation sent on the dev API has a `share_url` on the frontend's dev origin. Write
  the origin in the notes.
- **Done in:** the dev API's configuration
- **Backend notes:** `PUBLIC_WEB_URL` is `https://polysil.pranayx.tech` on the dev API, so `share_url` points at the frontend.

### BE-016 · Say whether the dev API renders real PDFs

- **Status:** 💬 Answered
- **Asked:** 27 Sep 2026 · QUOT-003
- **What:** `pdf_renderer` can be `html` on a box without WeasyPrint, storing the rendered HTML as the
  document. Say which the dev API uses, and switch it to `weasyprint` if it can.
- **Why:** **Open PDF** opens the signed link in a new tab; if the dev API serves HTML, what the
  frontend developer checks there is not what the farmer receives.
- **Done when:** decided and noted (💬 is fine).
- **Done in:** —
- **Backend notes:** The dev API renders real PDFs with WeasyPrint (`pdf_renderer` must be `weasyprint` outside a local box; the API refuses to start otherwise). PDFs still fail on the dev API until its file storage (R2) is configured: until then a sent quotation shows its render error.

### BE-017 · Name the quotation on its events in the lead's timeline

- **Status:** ✅ Done
- **Asked:** 28 Sep 2026 · QUOT-010, LEAD-005
- **What:** on every `quotation.*` event that `GET /leads/{id}/timeline` returns, add `quotation_id`,
  `quote_no` (null on a draft) and `version` to the payload. The contract lists `from`, `to`, `remark`
  and `actor_name` only.
- **Why:** a lead's history shows "Quotation sent", "Quotation accepted" and so on, but cannot say
  which quotation or link to it when a lead has more than one (a revision, or a second unit).
- **Done when:** the payloads carry the three fields; say in the notes if a dealer should not see
  any of them.
- **Done in:** #30
- **Backend notes:** Every `quotation.*` event on `GET /leads/{id}/timeline` now carries `quotation_id`, `quote_no` (null on a draft) and `version`.
  - Always present on the quotation events that reach the reader: the timeline already hides a quotation the reader cannot see.
  - A dealer sees all three on the events it sees; they are on a quotation the dealer can already open.
  - Added when read, so old events have them too.

### BE-018 · Name the Accounts role code in the approval queue

- **Status:** 💬 Answered
- **Asked:** 28 Sep 2026 · APPR-001
- **What:** say which `role` value a `GET /approvals/pending` row carries for an Accounts step (and
  for QA and Dispatch, if they appear there), and confirm that a remark is required on every
  Accounts decision, approve included.
- **Why:** the decision dialog asks for a remark when the backend will require one. Today it treats
  any role containing "account" as Accounts (`TODO(APPR-001)` in
  `Frontend/src/features/approvals/lib/approval-labels.ts`), and the role's name on screen comes
  from the frontend's role list — an unknown code shows humanised.
- **Done when:** the codes are in the notes (or `backend/docs/api/approvals.md`).
- **Done in:** —
- **Backend notes:** `GET /approvals/pending` rows carry the role **code** in `role`:
  - order steps: `district_manager`, `state_manager`, `regional_manager`, then `account_manager` (Accounts) and `dispatch_manager` (Dispatch);
  - quotation discount steps: `district_manager`, `state_manager`, `regional_manager`, `admin_sales`.
  - QA (`qc_manager`) never appears there: complaints have their own queue, `GET /complaints?awaiting=me`.
  - `decided_role` is set when a higher manager decided a step in place of its own role.
  - A remark is required on every `reject`, and on **every** Accounts decision, approve included.

### BE-019 · Find the order that carries a quotation: a `quotation_id` filter on `GET /orders`

- **Status:** ✅ Done
- **Asked:** 29 Sep 2026 · SO-003
- **What:** accept `quotation_id` on `GET /orders` (orders whose `quotations` include it), or add
  `quotation_ids` to `OrderSummary`.
- **Why:** an accepted quotation's page offers "Place order", or "Open order" when a live order
  already carries it — `POST /orders` answers `409 quotation_on_order` otherwise. The list rows
  carry no quotation ids, so today the page lists the lead's orders and reads each live one
  (up to ten) to find the match. One filtered call would do.
- **Done when:** `GET /orders?quotation_id=…` returns the order(s) carrying that quotation, in the
  caller's scope.
- **Done in:** #36 (commit c284913)
- **Backend notes:** `quotation_id` on `GET /orders` lists the orders this quotation is or was on.
  A cancelled order released it, so add `status` to find the live one
  (`backend/docs/api/orders.md`). Ticked by the frontend after reading the contract; the
  frontend uses it since the backend pick-ups pull request (`place-order.tsx`).

### BE-020 · Name the order on its events in the lead's timeline

- **Status:** ✅ Done
- **Asked:** 2 Oct 2026 · SO-002, LEAD-005 (demo walk, D-6)
- **What:** on every `order.*` and `dispatch.*` event that `GET /leads/{id}/timeline` returns, add
  `order_id` and `order_no` (null on a never-submitted draft) to the payload, as BE-017 did for
  quotations (`quotation_id`, `quote_no`, `version`). Several of these events carry `{}` today
  (`order.approved`, `order.returned`, `order.closed_short`, `order.deleted`).
- **Why:** the lead's history says "Sales order submitted" or "Dispatch recorded" but cannot
  say which order or link to it. The frontend already reads `order_id` and `order_no` when they
  are there (`timeline-entries.ts`), so nothing else changes on its side.
- **Done when:** the order events on a lead's timeline carry both fields, added when read so old
  events have them too.
- **Done in:** #75
- **Backend notes:** Every event about an order on the lead timeline (`order.*`, `dispatch.*`, `approval.decided`, `payment.*`) carries `order_id` and `order_no`, added when read so old events have them too. `order_no` is null until submitted.

### BE-021 · Read one conversation: `GET /conversations/{id}`

- **Status:** ✅ Done
- **Asked:** 2 Oct 2026 · MSG-002, MSG-004
- **What:** `GET /conversations/{conversation_id}` answering the `Conversation` (participant,
  last message, unread count), `404` when it is not the caller's. Or: list a conversation the
  caller opened even before anyone writes in it.
- **Why:** a new conversation is not listed until someone writes in it, and nothing else reads
  one. The thread names the colleague from the `POST /conversations` answer, but after a reload,
  or from a shared link, an empty conversation's header can only say "Conversation" and the box
  cannot say whom it writes to.
- **Done when:** the thread can name the colleague of any conversation the caller is in, written
  in or not.
- **Done in:** #75
- **Backend notes:** `GET /conversations/{conversation_id}` answers the `Conversation`, written in or not. `404` when it is not yours, `422` for a bad id, `403` for a dealer.

### BE-022 · An Accounts queue: orders waiting on the payment check, and what Accounts records

- **Status:** ✅ Done
- **Asked:** 4 Oct 2026 · ACCT-001
- **What:** two things, in this order:
  1. A filter on `GET /orders` (and `/orders/stats`, `/orders/export`) for **whose approval is
     next**: `waiting_on=account_manager` (any role code), matching the row's
     `approval_waiting_on`. Paged and counted like the other filters.
  2. Is there anything Accounts records **besides** the approval remark, such as a payment
     received, its mode and reference, or an advance against the order? RBAC.md §6 lists a
     `payments` module (Accounts `V:global CEA`), but no endpoint serves it. If payments are
     planned, the contract for them; if not, say so and the queue stays the approval step alone.
- **Why:** the plan gives Accounts its own working screen. Today Accounts' steps arrive in
  the Approvals inbox (APPR-001), which works. But a queue of "orders at the payment check",
  showing what each is waiting for, can't be built: `GET /orders` can't filter on
  `approval_waiting_on`, and filtering on the screen would break paging and the count. The
  sidebar's "Accounts queue" stays "Soon" until then.
- **Done when:** `GET /orders?waiting_on=account_manager` returns only the orders whose next
  step is Accounts, with `include_total`. And there is a decision on payments: either a
  contract, or "none planned".
- **Done in:** #75
- **Backend notes:** `waiting_on=<role code>` on `GET /orders`, `/orders/stats` and `/orders/export`: same rule as the row's `approval_waiting_on`. An unknown code is an empty page; a malformed one is `422`. For the badge, call stats without it and read `waiting_on.account_manager`. Part 2: payments are built (FS-022, handover `payments-contract.md`): `GET/POST /payments`, and `payments` on `GET /orders/{id}`. No new contract.

### BE-023 · Find a lead's subsidy application: a `lead_id` filter on `GET /subsidy-applications`

- **Status:** ✅ Done
- **Asked:** 9 Oct 2026 · SUBS-005
- **What:** `GET /subsidy-applications?lead_id=` — the applications of one lead, newest first,
  in the caller's scope. The same filter on `/subsidy-applications/export` is welcome but not
  needed.
- **Why:** the handover asks for "a tab on the lead: its application, if any", and the lead
  page needs it to decide whether to offer "Start subsidy application" (a lead with a live
  application gets `422 already_forwarded`). Today nothing finds a lead's application:
  `q` matches the application number, the Reg. No. and the farmer's name (not the lead), and the
  lead's timeline events (`subsidy.created` …) don't carry the application's id. The frontend
  already sends `lead_id` and keeps only the rows whose `lead.id` matches, so until the filter
  exists the lead's card may miss an application that isn't on the first page.
- **Done when:** `GET /subsidy-applications?lead_id=<uuid>` returns only that lead's
  applications.
- **Done in:** #190
- **Backend notes:** `GET /subsidy-applications?lead_id=<uuid>`, on `/export` too. That lead only, in your scope; leads merged into it are not followed. Empty means none you can see, not none exists: an application keeps the owner it was forwarded with, so a lead's later owner may get `[]` and Forward still answers 422 `already_forwarded` (GAP-512). Keep handling that.


### BE-024 · List the product categories and units: `GET /lookups/product-categories`, `GET /lookups/uoms`

- **Status:** ✅ Done
- **Asked:** 11 Oct 2026 · MSTR-004
- **What:** two lookups the product form can offer as choices:
  - `GET /lookups/product-categories`: every category code (migration 010's seeds: DRIP
    COMPONENTS, HDPE PIPES, … Marketing) with its label and whether it is active.
  - `GET /lookups/uoms`: every unit code with its `decimals` (NOS. 0, MTR 3, Set. 0, ML 0).
  Same shape as the other lookups (`{ data: [{ code, name, is_active, … }] }`).
- **Why:** `POST /products` refuses a `product_category` or `uom` that isn't a code, but nothing
  lists the codes. Until then the product form offers the categories and units the catalogue
  already uses, read from every page of `GET /products` (active and switched off). That works,
  but a category with no product yet can't be chosen, and it costs a few calls each time the
  form opens.
- **Done when:** both endpoints answer for anyone who may view `products`, and the form offers
  every code, used or not.
- **Done in:** #190
- **Backend notes:** `GET /lookups/product-categories` → `{id, code, name, sort_order, is_active}`; `GET /lookups/uoms` → `{id, code, name, decimals, is_active}`. Both need `products.view` (403 otherwise). Switched-off rows are listed, soft-deleted ones are not. `POST /products` does not refuse an inactive code, so hiding it is the form's job.


### BE-025 · Offer only the document types a record takes: `record_type` on `GET /documents/types`

- **Status:** ✅ Done
- **Asked:** 13 Oct 2026 · DOC-002
- **What:** `GET /documents/types?record_type=lead` (and the other record types) answers only the
  types that belong on that record. Without the filter, the answer stays as today: every type.
- **Why:** the list has 15 types. The last five (GST certificate, PAN card, cancelled cheque, shop
  photo, shop licence, FS-051) are a dealer application's. They show in the type picker on a lead,
  a quotation, an order and a dispatch, where nobody should choose them. The frontend builds the
  picker from this list as the handover says, and won't hard-code which types to hide.
- **Done when:** the filter answers the record's types only. The frontend will send the record's
  type and drop nothing itself.
- **Done in:** #190
- **Backend notes:** `GET /documents/types?record_type=lead|quotation|sales_order|dispatch|payment|dealer_application`. A dealer application answers its five types and `other`; every other record the ten general types. Omitted: every type, as before. Unknown: 422. The upload itself still accepts any type (GAP-516).


### BE-026 · Show a list row's sort order, quality and kind: return them on `LookupItem`

- **Status:** ✅ Done
- **Asked:** 15 Oct 2026 · MSTR-009
- **What:** `GET /lookups/{list}` (and the `POST`/`PATCH` answers) carry each row's `sort_order`
  for sources and reasons, `quality` for sources, and `kind` for reasons, as `LookupCreate` takes
  them. Null where a list has none.
- **Why:** Masters sets them when a row is added, and `PATCH` can change `sort_order` and
  `quality`, but the list answers only `id`, `code`, `name` and `is_active`. So the screen can't
  show a source's quality or a row's place, and changing one would be blind. For now Masters asks
  for them only when adding a row.
- **Done when:** the three fields come back on every list row. The frontend will show them and
  offer to change sort order and quality in place.
- **Done in:** #190
- **Backend notes:** Every row of the lookup lists, and the POST/PATCH answers, carry `sort_order`, `quality`, `kind` (null where the list has none). `quality` is shown only to `masters.edit`, null for everyone else. `kind` on lost-reasons is always `lost`: won reasons are listed nowhere yet (GAP-513). `sort_order` is bounded to ±1,000,000. Answers show stored values: `quality` 0.555 comes back `"0.56"`.


### BE-027 · Name a scheme's targets, and list product categories with their ids

- **Status:** ✅ Done
- **Asked:** 16 Oct 2026 · SCHM-001, SCHM-002
- **What:**
  - Each entry of a scheme's `targets` gains `name`: the territory's, partner's, product's or
    category's name (for `partner_type`, the type itself is enough).
  - `GET /lookups/product-categories` (BE-024) answers each category's `id` beside its code,
    since a `product_category` target takes the id.
- **Why:** a scheme answers its targets as `{ type, id }` only. The frontend reads each name from
  its own record (`GET /territories/{id}`, `/partners/{id}`, `/products/{id}`): one call per target,
  and each needs access to that record. Someone who may view schemes but not masters sees "Territory
  1a2b…" instead of "Rajkot". No endpoint lists category ids, so the scheme form can't offer a
  product category at all.
- **Done when:** targets come with their names, and the categories come with their ids. The
  frontend then drops the per-target calls and offers categories in the form.
- **Done in:** #190
- **Backend notes:** Each target on every scheme read carries `name` (for `partner_type`, the type). Null outside your scope; a partner user never sees `partner` targets. Category ids: `GET /lookups/product-categories` (BE-024). `name` is accepted and ignored on input, so echoing targets is fine, but send `targets` on PATCH only when they changed: on a used scheme any `targets` key answers 409 `scheme_in_use`.


### BE-028 · Say which roles may order, approve and send marketing material: default grants for `marketing_material`

- **Status:** ✅ Done
- **Asked:** 17 Oct 2026 · MKT-002, MKT-003, MKT-004
- **What:**
  - Migration 038 checks `marketing_material` (view, create, approve, edit, delete) but seeds no
    role grants, so on a fresh database nobody but a role edited by hand can open the screens.
  - Seed the defaults the handover describes, or say who gets what: dealers and field staff order
    (view, create); the District Manager over the office approves (approve); the marketing team
    keeps the catalogue and records dispatch (edit); Admin everything.
  - Add the `marketing` role's grants, since it is a functional role in `/roles`.
- **Why:** the frontend gates the menu item and every button on these permissions. The mock grants
  them as above for now; without seeded grants the page is hidden for everyone on staging.
- **Done when:** `GET /auth/me` returns `marketing_material` for those roles on a fresh database.
  The frontend then checks the mock against the seeded grants.
- **Done in:** #190
- **Backend notes:** Nothing to build: RBAC.md already grants `marketing_material` (dealers and field staff view+create; DM, SM approve; RM view+approve; marketing, admin, MD everything; board view), and the seeds carry it. Staging's `GET /auth/me` returns it for those roles. Please check the mock against staging.


### BE-029 · List only the quotations still free to order: an `orderable` filter on `GET /quotations`

- **Status:** ✅ Done
- **Asked:** 18 Oct 2026 · SO-011
- **What:**
  - Place order now offers the dealer's other accepted quotations, to make one consolidated
    order (`POST /orders` with several `quotation_ids`). The list comes from
    `GET /quotations?status=accepted&partner_id=…`.
  - That list can't tell which of them are already on a live order. Add `orderable=true`
    (accepted, current, and not on a live order), or an `order` reference on each row.
- **Why:** today a quotation already on an order shows as a choice. The frontend learns it only
  when `POST /orders` answers `409 quotation_on_order`; it then unticks and marks that quotation.
- **Done when:** the filter (or the field) is in `quotations.md`. The frontend then lists only the
  free ones.
- **Done in:** #190
- **Backend notes:** `GET /quotations?orderable=true`: accepted, current, not deleted, on no live order (a draft, the caller's own included, or an order returned by an approver holds it; cancel or delete releases it). Combine with `partner_id` or `lead_id`. It narrows, it does not promise: an order you cannot see may hold a listed quotation, so keep handling 409 `quotation_on_order`.


### BE-030 · Say on `GET /auth/me` whether tasks are on for dealers (`tasks_for_dealers`)

- **Status:** ✅ Done
- **Asked:** 18 Oct 2026 · TASK-009, AUTH-002
- **What:**
  - A partner user can't read `GET /settings`. To learn whether `tasks_for_dealers` is on, the
    frontend asks for the user's open tasks and reads a `403` as "off".
  - Return the switch with the session instead, for example `features: { tasks_for_dealers: true }`
    on `GET /auth/me`, or leave the `tasks` grant out of a partner user's permissions while it is off.
- **Why:** while the switch is off, every page a dealer, distributor or sub-dealer opens makes one
  refused `GET /tasks` call. The browser logs that as an error, which hides real ones in a walk.
- **Done when:** `GET /auth/me` says whether tasks are on, or the grant follows the switch. The
  frontend then drops the probe.
- **Done in:** #190
- **Backend notes:** `GET /auth/me` → `features: { tasks_for_dealers: bool }`, true when the setting is `on`. `permissions` still lists `tasks` for portal roles, so check both. Read once per session: after the admin flips the switch, a `/tasks` call can still answer 403.


### BE-031 · A complaint's PDF, like a quotation's or an order's: `pdf_state` and `GET /complaints/{id}/pdf`

- **Status:** ✅ Done
- **Asked:** 21 Oct 2026 · CMPL-013 · the user's decision on F-12 (20 Oct)
- **What:**
  - Once the QC verdict is in, files on a complaint stay locked, as today. The user wants a
    **Download PDF** on the complaint instead, like the quotation and the sales order.
  - Proposed, in the order's shape so the same button works:
    - `pdf_state` on the complaint: `none` for a draft, then `pending`, `ready` or `failed`. Render
      again when the complaint changes (a verdict, a remedy, closing, reopening).
    - `GET /complaints/{id}/pdf` returning `PdfLink` (`url`, `expires_at`, `filename`), a link that
      lasts ten minutes. `404` for a draft, `409 pdf_pending` and `409 pdf_failed` as on orders.
  - What the PDF holds is the backend's call. A suggestion: the number, status and severity; the
    contact, place, partner, lead and order; the lines with quantities; the check, the QC verdict
    and the remedy; and the history.
- **Why:** the complaint page has no printable copy to send or file. Quotations and orders have one.
- **Done when:** both are in `complaints.md`. The frontend already shows the button when
  `pdf_state` arrives, and the mock follows the shape above.
- **Done in:** #206
- **Backend notes:** `GET /complaints/{id}/pdf` answers `{ data: { url, expires_at, filename } }`; `503 busy` means try again in a few seconds. `pdf_state` is on complaints. Made from what the caller can see: a dealer never sees an escalation. Picked up: the frontend was already built to this (CMPL-013).

### BE-032 · A device token for the tracking app, so points upload while the app is closed

- **Status:** ✅ Done
- **Asked:** 21 Oct 2026 · TRK-008 · the Android tracking app (`Frontend/Docs/handoff-mobile-app.md`)
- **What:**
  - The app's background part is native code that runs while the app's screens are closed. It
    can't use the web session:
    - the access token lives only in the page's memory and lasts 15 minutes;
    - the refresh cookie rotates. If both the web screens and the native part refreshed, one of
      them would reuse a used token, and `refresh_reused` signs the person out everywhere.
  - Proposed:
    - `POST /tracking/device-token` with `{ device_id }`, signed in as usual. It returns a
      long-lived token that is good **only** for `POST /locations/batch`,
      `POST /tracking/duty/end` and `GET /me/tracking-config`, for that user and that device.
    - It stops working when the person signs out, is deactivated or signed out everywhere, or
      withdraws consent. A new call for the same device replaces the old token.
    - The lifetime is the backend's call. A suggestion: 30 days, renewed whenever the app opens.
- **Why:** without it, points wait on the phone until the person next opens the app. Nothing is
  lost, since points are kept up to the retention period. But the team map shows field staff as
  "stale" all day, and the day's km appear only after the app is opened.
- **Done when:** it is in `tracking.md`, and in the contract's sequence in
  `handover/field-tracking-contract.md`.
- **Done in:** #206
- **Backend notes:** `POST /tracking/device-token {device_id}` (migration 079): a `pdt_` token good only on `POST /locations/batch`, `POST /tracking/duty/end` and `GET /me/tracking-config`; 30 days, and it dies with the sign-in it came from. One person per phone (client question 9.5). On `401` or any `403`, stop and keep the points. Picked up in TRK-009.

### BE-033 · Restore a deleted lead, and say when and by whom it was deleted

- **Status:** ✅ Done
- **Asked:** 22 Oct 2026 · LEAD-019 · the Deleted leads list
- **What:**
  - `GET /leads?deleted=true` lists deleted leads "to restore one", but nothing restores one. Proposed:
    `POST /leads/{id}/restore`, needing `leads.delete`. It clears `deleted_at` and adds a
    `lead.restored` event to the timeline. A lead that isn't deleted answers `200` unchanged.
  - Say on each row of `GET /leads?deleted=true`: `deleted_at`, and `deleted_by` as
    `{ id, full_name }`. The list could then show when and by whom, and sort by it.
  - Say whether `GET /leads/{id}` opens a deleted lead for a `leads.delete` holder. Until then the
    list doesn't link to it: the page would offer edits and stage changes on a lead nobody else
    can see.
  - What a restore does to the duplicate pairs the delete closed is the backend's call.
- **Why:** a lead deleted by mistake can be found but not brought back. Today only a database edit
  undoes it.
- **Done when:** it is in `leads.md`. The frontend adds a **Restore** button to each row, the dates,
  and a link to the lead if it opens.
- **Done in:** #206
- **Backend notes:** `POST /leads/{id}/restore` (migration 080); `deleted_at` and `deleted_by` on leads; a deleted lead is read only (`409 lead_deleted` on lead routes, `422` on tasks; key on the code). A restore reopens the duplicate pairs the delete closed.

### BE-034 · Redeploy the API on the test box from `integration`: none of BE-023 to BE-030 is live

- **Status:** ✅ Done
- **Asked:** 23 Oct 2026 · APP-009 · live test issue 1 (`Frontend/Docs/Live-Test-Report.md`)
- **What:**
  - `https://polysil-api.pranayx.tech/openapi.json` (296 paths) lacks every change from #190, though
    BE-023 to BE-030 are ticked Done:
    - `GET /lookups/product-categories` and `GET /lookups/uoms` → 404;
    - `lead_id` on `GET /subsidy-applications`;
    - `orderable` on `GET /quotations`;
    - `record_type` on `GET /documents/types`;
    - `sort_order`, `quality` and `kind` on lookup rows;
    - `tasks_for_dealers` on `GET /auth/me`.
  - Please redeploy that API from the current `integration` (BE-019 says it follows `integration`), and
    say on this item when it is done.
- **Why:**
  - New products can't be added: the Category and Unit pickers are empty.
  - Masters show "—" for order and quality. Saving a lead source there may blank its quality score
    (not tried).
  - A lead is offered dealer document types.
  - "Place order" can't filter to quotations free to order.
- **Done when:** `/openapi.json` has the paths and fields above. The frontend then re-runs cases
  V-02, V-04, V-05 and Y-10 to Y-15 of the live test plan.
- **Done in:** #206
- **Backend notes:** Done on 23 Oct: the test box runs 077 with BE-023 to BE-030. Migrations 078 to 080 need the next deploy.

### BE-035 · Refuse a quotation with no items (`POST /quotations`, and sending an empty draft)

- **Status:** ✅ Done
- **Asked:** 23 Oct 2026 · QUOT-004, QUOT-006 · live test issue 2 (I-03)
- **What:**
  - `POST /api/v1/quotations` with `"lines": []` answers `201` and makes a ₹0 draft
    (x-request-id `a19a01ac-ff47-458e-a246-4beb63247116`). That draft can then be sent.
  - The frontend now keeps Save off until there is an item (APP-009). The API should refuse it too, as
    any other client could still send it. Proposed: `422 lines_required` (`fields.lines`) on create,
    on `PUT /quotations/{id}/lines` with no lines, and on send for a draft with none.
- **Why:** a ₹0 quotation with no items reached the Send button on the test box.
- **Done when:** it is in `quotations.md`. The frontend shows the error on the items.
- **Done in:** #206
- **Backend notes:** `POST /quotations` and `PUT /quotations/{id}/lines` refuse an empty basket with `422 no_lines`, the same code as send. The builder already blocks it (APP-009).

### BE-036 · The dashboard's overdue follow-ups say 0 while Tasks shows 1 overdue

- **Status:** ✅ Done
- **Asked:** 23 Oct 2026 · RPT-001, TASK-001 · live test issue 6 (C-01)
- **What:**
  - As `ravi@polysil.in`:
    - `GET /api/v1/dashboard/overview` gives **0** for "Overdue follow-ups" ("Open tasks past their due
      date");
    - Tasks → My day shows **1** overdue: *TEST walk 10oct task for ravi*, a Follow-up due 10 Oct
      6 pm, given by Asha Patel;
    - Asha's Team view counts it too.
  - Either the overview's count misses it (a follow-up given by someone else? one due before this
    month?), or the card counts something narrower. If narrower, say what, and the frontend will
    relabel the card.
- **Why:** the same person sees two different numbers for the same thing.
- **Done when:** the two agree, or `dashboard.md` says what the card counts.
- **Done in:** #206
- **Backend notes:** No code change. The dashboard's overdue card counts follow-ups **on leads** only; label it "Overdue follow-ups on leads".

### BE-037 · Decide: may a state manager delete leads? The test box grants it; RBAC.md and the mock don't

- **Status:** ✅ Done
- **Asked:** 23 Oct 2026 · LEAD-011, LEAD-019 · live test issue 10 (Y-09)
- **What:**
  - On the test box, `GET /auth/me` for `gujarat@polysil.in` (state manager) has `leads` `delete`
    (org_subtree), so that user sees **Delete** on a lead and the **Deleted leads** list.
  - The frontend's mock, following RBAC.md, gives `leads.delete` to Admin only.
  - The screens follow whatever `/auth/me` says, so nothing changes in the frontend either way.
- **Why:** a state manager can delete any lead in the state. That may be intended, or a seed left
  over.
- **Done when:** RBAC.md and the seed agree, and the frontend's mock is set to match.
- **Done in:** #206
- **Backend notes:** No change. RBAC.md §6.1 gives the state manager `leads` delete (`V:org CED`); the mock should too.

### BE-038 · Decide: may a dispatch take a warehouse's stock below zero?

- **Status:** ✅ Done
- **Asked:** 23 Oct 2026 · DISP-002, MSTR-015 · live test issue 7 (N-04, O-02)
- **What:**
  - Dispatch D/SO/GJ/2026-27/00013/1 (200 MTR) was recorded from "Main warehouse", which had no
    stock (`POST /orders/…/dispatches` → 201, x-request-id
    `90ab8736-453a-46a2-9931-acc818b08e4b`). Its stock went to −500 MTR.
  - An order's shortfall warning never blocks the order, by design. Whether a **dispatch** may go
    out without stock is a business rule for the client.
  - The frontend now words the shortfall as "Warehouse short by 500 MTR" instead of "-500 MTR
    available" (APP-009).
- **Why:** stock below zero means the books and the warehouse disagree.
- **Done when:** the rule is decided. If dispatches must not take stock below zero:
  `409 insufficient_stock` on the dispatch, and the frontend shows it.
- **Done in:** #206
- **Backend notes:** A client question (35.1). Until it is answered, a dispatch may still take stock below zero (GAP-217).


### BE-039 · A quotation for a dealer or distributor, with no farmer's lead

- **Status:** ✅ Done
- **Asked:** 24 Oct 2026 · QUOT-004, QUOT-006 · the client: "employees can't process existing dealers' and distributors' quotations"
- **What:**
  - Today `POST /quotations` needs a `lead_id`: every quotation is a farmer's. The client needs quotations where **the dealer is the buyer**, buying stock, with no farmer involved.
  - Proposed: `lead_id` optional on `POST /quotations` when `partner_id` is given, for staff with `quotations.create`.
    - The party defaults from the partner record (name, mobile, address, GSTIN), and the place of supply from its territory. Both can be overridden, as today.
    - Priced at the partner's tier, as today with `partner_id`.
  - Send (`channel: whatsapp`), PDF, approval and "Place order" behave as for a lead's quotation. The order from it has the dealer as the party, as SO-011 does.
  - Lists and filters (`GET /quotations?partner_id=`) need to work without a lead; the lead column is empty.
- **Why it can start now:** the client's open questions 6 and 7 (approvals, delivery address) only change defaults. The defaults above match how orders already work.
- **Done when:** it is in `quotations.md`. The frontend then adds "New quotation for a dealer", reusing the dealer picker built for SO-012.
- **Done in:** #293
- **Backend notes:** shipped as FS-109 Part A (migration 106; `backend/docs/handover/dealer-quotations-and-employees.md`; `docs/api/quotations.md`).
  - `POST /quotations` without `lead_id` and with `partner_id`: the dealer is the buyer. Party, place of supply and territory default from the dealer's record; priced at its tier; `sales_type` commercial (default) or industrial.
  - New `buyer` (`"farmer"` / `"partner"`) on every quotation and list row, and the list filter `?buyer=`. `lead` is null on a dealer's quotation.
  - Pick the dealer with `GET /lookups/partners` (not `for=order`: its supplier rows are refused with `partner_not_readable`).
  - New codes: `lead_or_partner_required`, `partner_not_readable`, `sales_type_needs_lead`, `buyer_fixed` (the dealer cannot change on the draft), `partner_closed`, `no_office`; on the order, `buyer_mixed` (with a farmer's quotation) and `buyer_not_you` (a dealer login ordering another dealer's).
  - Approval and delivery follow the dealer sales order defaults (your Q5, Q6).

### BE-040 · The employee(s) who look after a dealer or distributor

- **Status:** ✅ Done (the link) · what it grants waits on the client
- **Asked:** 24 Oct 2026 · CHNL-001 · the client: "there is no employee selection in dealer, need to add employees in dealer"
- **What:**
  - **Can start now:**
    - Store which staff users look after each partner, allowing **several per partner**. That covers either answer to question 1.
    - Read it on `GET /partners/{id}` and the list, and set it on `POST` and `PATCH /partners`.
    - Filter `GET /partners?employee_id=` and `GET /lookups/partners?mine=true`, for "my dealers".
  - **Waits on the client** (questions 2–5): whether a sub-dealer follows its dealer's employee; who may set it (Admin only, or managers too); what it grants (the dealer's orders, payments, ledger and credit); and whether only the assigned employee may make the dealer's quotations and orders.
- **Done when:** the link is in `partners.md`. The frontend adds the field to the partner form and "My dealers". The rules follow the client's answers.
- **Done in:** #293
- **Backend notes:** shipped as FS-109 Part B (migration 106; `backend/docs/handover/dealer-quotations-and-employees.md`; `docs/api/partners.md`).
  - `employees: [{id, full_name, is_active}]` on every partner (list, get, and the create, patch, close and reopen answers). A dealer's own login sees it too.
  - `employee_ids` on `POST` and `PATCH /partners`: the **whole** list (`[]` clears, omit keeps). At most 10. A new id must be an active staff user, from any office; someone already on the list who has since left does not block the save. A patch with only `employee_ids` is fine. A dealer's login sending it: 422 "set by staff only".
  - "My dealers": `GET /partners?employee_id=<id>` (also on the export) and `GET /lookups/partners?mine=true` (staff only; with `for=order` the supplier rows drop out).
  - The partner export gains an Employees column; the partner's history gets `partner.employees_changed`.
  - Staff picker: `GET /staff-directory`, which leaves out the caller, so nobody can add themselves yet.
  - The link grants nothing and restricts nothing; a sub-dealer does not inherit. These wait on the client (your questions 4 to 7).

### BE-041 · An employee's leads go to their dealer when the employee leaves

- **Status:** ✅ Done
- **Asked:** 24 Oct 2026 · ADMN-004, LEAD-008 · agreed with the client earlier; questions 8–11 of the client document
- **What:**
  - Today `POST /users/{id}/handover` moves a leaver's open leads to another **employee**.
  - The client wants them to go to **the leaver's dealer** (BE-040), who then handles them.
  - Open:
    - which dealer, when the employee had several (the lead's own partner, one the admin picks, or one in the lead's area);
    - leads with no dealer to go to: the manager?
    - does the dealer become the owner, or do the leads wait for a new employee;
    - automatic on deactivation, or the admin's choice each time.
- **Done when:** the client answers, and the rule is in `users.md`.
- **Done in:** #294 (backend), #296 (frontend)
- **Backend notes:** the client's answers of 19 Dec (FS-110 Part C, `backend/docs/handover/client-answers-19-dec.md`). At a handover the admin chooses each time: `dealer_leads: "keep_with_dealer"` leaves every lead that has a working dealer with that same dealer, with no staff owner; the rest, and open tasks, go to the employee chosen. Nothing moves by itself when a person is only deactivated.

### BE-042 · Say on a lead's `owner` whether that person is still active, so a restored lead can offer Assign

- **Status:** ✅ Done
- **Asked:** 4 Nov 2026 · LEAD-020 · `leads.md`, `POST /leads/{id}/restore`
- **What:**
  - The restore's notes say: "The owner is kept, even one who has since left: offer Assign when `owner` is inactive."
  - But a lead's `owner` is a `UserRef` (`id`, `full_name`), with nothing saying whether that person is still active. The frontend can't tell who has left without guessing from `GET /leads/assignees`, which only lists the people the caller may assign to.
  - Proposed: `is_active` on the lead's `owner`, at least on the restore's answer and `GET /leads/{id}`.
- **Why:** a lead restored to someone who has left sits with nobody working it. The frontend already reads `owner.is_active` when it comes, and then says on the restore "Its owner, …, has left: open it and assign it to someone."
- **Done when:** it is in `leads.md`.
- **Done in:** branch `fix/be-042-owner-active`, stacked on #241 (migration 086)
- **Backend notes:**
  - `owner.is_active` on `GET /leads/{id}` and on the restore's answer. `false` when the owner is switched off or deleted.
  - Null on `GET /leads`, the list: it is set only where the restore's screen needs it.
  - Only `owner` carries it (a new `OwnerRef`). `created_by`, `deleted_by` and the timeline's actors are unchanged.
  - The value comes from `lead_people()`, a definer, so a manager who can't read the owner's user row still gets it.

### BE-043 · Which distributors a field officer can find when ordering

- **Status:** ✅ Done
- **Asked:** 6 Nov 2026 · SO-012, SO-013 · the client reported that a field officer couldn't choose a distributor on a new sales order
- **What:**
  - The order screens search `GET /lookups/partners`, which lists only the partners in the caller's own scope (`channel_partner`'s row policies; RBAC.md §6.1 gives a field officer `partners V:org`).
  - A distributor usually serves a wider area than one field officer's office, for example a whole state. If its territory is above the office's districts, the field officer never finds it.
  - The frontend now offers the picker on orders from a lead as well (SO-013), but it can only list what this endpoint returns.
  - Please decide, with the client if needed, which partners a field officer may order through:
    - the partners whose own area overlaps the officer's;
    - also the distributors above the dealers in that area;
    - or every active distributor.
  - Then make `/lookups/partners`, or a variant for orders such as `?for=order`, return them.
- **Why:** a field officer selling to a farmer must be able to route the order through the distributor who will supply it.
- **Done when:** a field officer can find the distributors the rule allows, and the rule is in `lookups.md`.
- **Done in:** branch `fix/fs-084-order-distributors` (FS-084, migration 087), stacked on BE-042
- **Backend notes:**
  - **Decided:** option 2, the distributors above the dealers in your area.
  - **Most of the 6 Nov report is ISS-233, not this.** On prod every field officer is in "Polysil HQ", which covers no area, so they see no partners at all. The office loader (FS-085) fixes that.
  - A distributor registered **above** the officer's office, for example at state level, was already in the list.
  - **Call `GET /lookups/partners?for=order`** on the order and quotation screens. It returns your area's partners plus the distributors above any dealer or sub-dealer under your area. Each row has `supplies_your_area`: `true` on those added distributors, so give them a quiet label such as "Supplies your area".
  - **Without `for`,** the list is the same as before. Keep it for lead assignment.
  - **Permission:** `for=order` needs `sales_orders.create` or `quotations.create`. A dealer login gets `403`.
  - **Pricing and saving:** a quotation or order with one of these distributors prices at its tier and saves. Its name shows on the document as usual.
  - **What doesn't work:**
    - A consolidated order (several leads) through such a distributor is refused, `partner_not_readable`, as before.
    - A distributor whose only dealers are registered for a whole state is not added (GAP-568, client question 38.1).
  - Field names are in `backend/docs/api/lookups.md`.

### BE-044 · Raise the ₹10 crore ceiling on one line and on a document

- **Status:** ✅ Done
- **Asked:** 17 Nov 2026 · QUOT-004, QUOT-017, SO-005 · the client's screenshot of quotation POL/GJ/2026-27/00013
- **What:**
  - `backend/api/domain/pricing/tax.py` sets `MAX_LINE_TOTAL` and `MAX_DOCUMENT_TOTAL` to `99999999.99`, just under ₹10 crore. A line's gross, or a document's total, above it is `422 line_total_too_large` or `document_total_too_large`.
  - The client quoted 42,800 m of HDPE PE100 PN6 SDR21 DN315 at ₹3,472.95: **₹14,86,42,260** on one line before discount, with two more lines after it. The preview refuses it, so the quotation can't be saved at all.
  - The comment calls these "Rule 11", a guard against overflow. The money columns are `numeric(14,2)`, which holds twelve digits before the point (up to ₹99,999 crore). So the guard, not the database, is what stops this quotation.
  - Proposed: raise both to a figure the business can reach and the columns still hold with room for tax, such as `9999999999.99` (₹999 crore). Check every sum that adds a document's lines, taxes and charges, including order totals from several quotations and reports, against `numeric(14,2)`.
  - Keep `MAX_QTY` (1,000,000) as it is, unless the client needs more.
- **Why:** industrial and large project quotations run above ₹10 crore. Today the only way round is splitting one order into several documents.
- **Done when:** a ₹15 crore line and a ₹50 crore document price, save, submit and print. The new ceilings are in `pricing.md`, `quotations.md` and `orders.md`.
- **Done in:** branch `fix/be-044-ceiling` (FS-090, migration 091)
- **Backend notes:**
  - **Both ceilings are now 9,999,999,999.99** (just under ₹1,000 crore): `line_total_too_large`, `document_total_too_large`, and the charge codes (`freight_amount_invalid`, `charge_amount_invalid`). Same codes, same fields.
  - **Please update QUOT-017's copy**, which states ₹9,99,99,999.99. Better: read the figure from the error message.
  - The line ceiling is on gross, before tax. One line of ₹900 crore at 18 % is a legal line but a ₹1,062 crore document, so it returns `document_total_too_large` on `lines`.
  - `MAX_QTY` stays 1,000,000.
  - No pricing migration: the columns already held it. Migration 091 caps order reward points, which could overflow on a very large order and stop the dispatch.
  - Both figures are our assumption (client question 44.1).
- **Frontend meanwhile (QUOT-017):** a refused line clears its old figures and says its value and the ceiling in rupees. A refused document says so above the totals.

### BE-045 · Subsidy quotation lines from the subsidised price list, with per-hectare items priced by area

- **Status:** ⬜ Open · **narrowed 17 Dec**: three asks left, waiting on the client
- **Asked:** 28 Nov 2026 · SUBS-002, SUBS-004, QUOT-014 · the client's screenshot of *Start a subsidy application* (GGRC, Drip, POL/GJ/2026-27/00015)
- **What the client said:**
  - "Product and price not linked."
  - "Installation rate from the price list, with auto multiplication by the crop group's area."
  - "Sump auto-selected from the price list."
  - "GGRC > Drip / Mini Sprinkler quotation > in the field unit, secondary transportation and PVC/HDPE fitting rates come from the price list, but the quantity is automatic from the crop group's area."
  - "No product and rate, so checking is pending."
- **What happens today:**
  - `POST /subsidy/calculate`, the application's create and `PUT /quotations/{id}/subsidy` take each field-unit and head-unit `Line` as typed: `description`, `uom`, `rate`, `qty`.
  - `product_id` is optional and only checks the block and subsidy eligibility. The rate always comes from the request.
  - `installation_rate_per_ha` and `sump.rate_per_ha` are typed rupees.
  - `backend/api/schemas/subsidy.py` says why: "GAP-080: keyed on the description and carrying its own rate, because there is no product master with item codes yet. When module F lands, this becomes a `product_id` and the rate comes from the price list in force." Module F has landed.
- **What is asked:**
  1. **Lines from the price list:** a `Line` with `product_id` takes its description, unit and rate from the **subsidised** price list in force (FS-061 `sales_type: subsidised`), the way a quotation's lines do, with the preview's ids and `rate_changed`. The typed rate stays only for a line with no product, if the client still wants that (decision 3).
  2. **Per-hectare items:** installation, sump, secondary transportation and PVC/HDPE fittings become price-list products priced per hectare. The backend fills their quantity from the area (decision 1). Installation replaces `installation_rate_per_ha`, and the sump `sump.rate_per_ha`. The calculation, the application and the quotation's subsidy all use the same figures.
  3. **Sump selection:** pick the sump automatically by the rule the client gives (decision 2).
  4. **The data:** the product master has no real prices (`load_product_master.py` loads stand-ins, GAP-089). A subsidised price list needs the GGRC rates, including the four per-hectare items. Say who loads it and from which file.
- **Decisions needed (from the client, through the user):**
  1. **Area:** is "crop group area" the **group's total area** (`group_total_area`, e.g. 4.00 Ha) or **each crop block's area** (e.g. 1.61 Ha)?
  2. **Sump:** what is the selection rule? By area range, by system, or one sump item?
  3. **Rates:** may a designer still change a price-list rate by hand on a subsidy quotation, or is it locked?
- **Why:** the designer can't cost a GGRC quotation without the rates, so the subsidy shows only what was typed (on 28 Nov, ₹1,000 of farmer education).
- **Done when:**
  - a field-unit or head-unit line priced from the subsidised list, and the four per-hectare items with their area quantity, calculate, save and print;
  - the request and response shapes are in `subsidy.md`, `subsidy-applications.md` and `quotations.md`.
- **Done in:** —
- **Backend notes (17 Dec, narrowing):** the BOQ templates (FS-108, #288) cover asks 1 and 2 for templated lines: a template row takes its product, unit and rate from the subsidised price list in force, and a per-Ha row its quantity from the crop's own area (decision 1 answered: each crop block's area, as the client's workbook does). Ask 4 (the GGRC list): loaded on the test box from the 13 June workbook; prod waits on the client confirming it. **What is left:**
  1. `installation_rate_per_ha` and `sump.rate_per_ha` are still typed rupees per Ha.
  2. Choosing the sump automatically (decision 2, client question 1 of 17 Dec).
  3. Locking price-list rates (decision 3, client question 2): today the rate is editable; lock it on the screen if the client says so.
  A product row added by hand outside a template still takes a typed rate; say if you need a price lookup there.
- **Frontend then (plan item 52, waiting on this):**
  - a product search in each field-unit and head-unit row, filling the unit and rate;
  - automatic rows for the per-hectare items, showing their quantity from the area;
  - no rate typed for a priced item.

### BE-046 · A dealer's own stock and invoices: stock in from our dispatches, sales and corrections typed in, invoices uploaded

- **Status:** ✅ Done
- **Asked:** 3 Dec 2026 · CHNL-009, CHNL-010, CHNL-011 · the client's answer to Q51 (`Frontend/Docs/Open-Questions.md`), ISS-026
- **The client decided (3 Dec, through the user):**
  - Each distributor, dealer and sub-dealer keeps **only its own** stock and invoices in the app.
  - **Recording only.** Stock is a count of movements by product. Invoices are files with a few details. No valued stock, no GST invoicing: that stays with the ERP.
  - **Stock in is automatic.** What Polysil dispatches on an order placed through the partner (`sales_orders.partner_id`) comes into its stock by itself. The partner types in only what goes out ("sold or used") and corrections.
  - **Who sees it:**
    - the partner's own users;
    - a distributor, for the dealers under it (read only);
    - Polysil staff who see the partner (`partners` view scope), read only.
  - **Invoices carry details:** the number, the date, the amount, the buyer, and the file.
- **What is asked:**
  1. **Two modules for the permission matrix.**
     - `partner_stock`: **view** for every partner role (`partner_subtree`) and for staff roles that view partners (their partner scope); **create** for distributor, dealer and sub-dealer only.
     - `partner_invoices`: the same grants.

     Admin reads both. Staff never record: a partner's books are the partner's.
  2. **Stock movements.** One table, a signed quantity per product per partner. Kinds:
     - `receipt`: Polysil's dispatch, written by the dispatch itself, positive;
     - `receipt_void`: that dispatch voided, the same quantity negative;
     - `sale`: typed in by the partner, negative;
     - `adjustment`: typed in by the partner, either sign, not 0. An opening balance is an adjustment referenced "Opening".

     A dispatch on an order with a `partner_id` writes one `receipt` row per line, in the partner's stock. Voiding it writes `receipt_void`. An order without a partner (a direct sale) writes nothing. The ledger rows carry the dispatch and order numbers.
  3. **`GET /partner-stock`** (CHNL-009) `?partner_id=&product_id=&limit=&cursor=`. One row per product the partner has ever held:
     ```json
     { "data": [{ "partner": {"id": "…", "name": "Shah Agro Traders"},
                  "product": {"id": "…", "code": "DL-16", "name": "Drip lateral 16 mm"},
                  "on_hand": "1250", "uom": "MTR",
                  "last_movement_at": "2026-12-01T10:00:00+05:30" }],
       "meta": {"limit": 50, "next_cursor": null} }
     ```
     - `partner_id` is required for staff. A partner user may leave it out, which means its own.
     - A partner outside the caller's scope gives `404`.
  4. **`GET /partner-stock/movements`** (CHNL-009) `?partner_id=&product_id=&kind=&limit=&cursor=`, newest first. Each row:
     - `id`, `partner`, `product`, `qty` (signed decimal string), `kind`;
     - `reference`, `note`, `dispatch_no`, `order` (the order number);
     - `created_by` (`{id, full_name}`, null for the system), `created_at`.
  5. **`POST /partner-stock/movements`** (CHNL-010), with an `Idempotency-Key`, the partner's own users only:
     ```json
     { "kind": "sale", "reference": "INV-221", "note": "Sold to Ramesh Patel",
       "lines": [{ "product_id": "…", "qty": "250" }] }
     ```
     - `kind`: `sale` or `adjustment`.
     - For a `sale`, `qty` is how many went out, more than 0; the movement is stored negative.
     - For an `adjustment`, `qty` is signed and not 0.
     - 1 to 30 lines, each product once. Up to 3 decimals, and none for a whole-unit product: `422 qty_precision` on `lines.N.qty`.
     - Answers `201` with `{"data": {"movements": [{id, product_id, qty, on_hand_after}]}}`.
     - Refusals:
       - `409 negative_stock`, naming the line: stock may not go below zero;
       - `409 product_inactive`;
       - `403` for staff and for a distributor writing a dealer's stock.
  6. **Invoices** (CHNL-011): a `partner_invoice` record.
     - Fields: `invoice_no`, `invoice_date`, `amount` (rupees, GST included), `buyer_name`, `buyer_mobile` (optional), `note` (optional).
     - **The file goes through `POST /documents`** with `record_type=partner_invoice` and `doc_type=invoice`, as on any record. `GET /documents/types?record_type=partner_invoice` offers `invoice` (and `other`). The usual 10 MB and type checks apply.
     - **`GET /partner-invoices`** `?partner_id=&q=&from=&to=&include_voided=&limit=&cursor=`. Newest invoice date first. `q` searches the number, the buyer's name and the mobile. Each row:
       - its fields;
       - `partner`, `status` (`active` or `voided`), `void_reason`;
       - `file`: the first `invoice` document's `{id, filename, content_type}`, or null;
       - `created_by`, `created_at`.
     - **`POST /partner-invoices`**, the partner's own users only.
       - Refusals: `409 invoice_no_taken` on `invoice_no` (the same number already active for this partner, ignoring case); `422` for a date after today or an amount of 0 or less.
       - Answers `201` with the row.
     - **`POST /partner-invoices/{id}/void`** `{"reason": "…"}` (1 to 300 characters), the partner's own users only. The invoice stays on record, marked voided. A second void gives `409 already_voided`.
  7. **Downloads** (FS-081 shape):
     - `GET /partner-stock/export`, `GET /partner-stock/movements/export` and `GET /partner-invoices/export`;
     - each takes the list's filters and `format=xlsx|csv`.
  8. **The menu.** Add `dealer-stock` and `dealer-invoices` to `RELEASED_NAV` in `backend/scripts/deploy_staging.py` once this is on the box (APP-007). Until then the screens stay out of the client's menu.
- **Why:** the client's DMS list asks for "Inventory Add" and "Invoices of Dealer", and dealers today keep these on paper. Taking stock in from our own dispatches keeps their figures matched to what we sent.
- **Done when:**
  - a dispatch on a dealer's order shows in that dealer's stock, and voiding it takes it back out;
  - a dealer records a sale and a correction, and is refused below zero;
  - a dealer adds an invoice with its file, finds it and voids it;
  - its distributor and the staff who see it read both, and record nothing;
  - the shapes are in `backend/docs/api/partner-stock.md` and `partner-invoices.md`.
- **Done in:** branch `fix/be-046-partner-stock` (FS-092, migration 093)
- **Backend notes:**
  - **Read `backend/docs/handover/dealer-stock-and-invoices.md`.** It lists the eight places the backend differs from this ask. The ones your screens must handle:
    - a `sale` is sent positive, and every `qty` read back is signed (a sale of 250 reads `"-250"`);
    - `product_inactive` comes only when stock goes in; a switched-off product can still be sold off;
    - a quantity of 0, or a negative sale, is `422 validation_error` on `lines.N.qty`;
    - after a `409`, retry with a new `Idempotency-Key`: the same key replays the refusal;
    - staff send `partner_id` on all three lists and exports, or get `422`.
  - **One API doc.** Both modules are in `backend/docs/api/partner-stock.md`; there is no separate `partner-invoices.md`.
  - **Which dispatches fill a dealer's stock.** Only a commercial or industrial order the dealer bought (`partner_id` set, no `lead_id`). A farmer's order naming the dealer, a replacement, a sample and an export add nothing. This is our assumption, sent to the client as question 46.1.
  - **No backfill.** Past dispatches are not added. Each partner types its opening balance once, as an `adjustment` referenced "Opening".
  - **Menu.** `dealer-stock` and `dealer-invoices` are in `RELEASED_NAV`. They reach the client's menu when this is deployed.
- **Frontend then:** already built to this shape on the mock (CHNL-009 to CHNL-011, `Frontend/src/features/partner-stock/`):
  - **My stock** and **My invoices** for partner users;
  - a **Stock and invoices** card on a partner's page.

  It is connected when the endpoints land. Tell us of any difference in names or codes.
- **Picked up (8 Dec 2026):** connected, and the mocks follow the handover. A refusal lands on its line (`lines.N.qty`, `lines.N.product_id`); after a `409` the next try goes with a new `Idempotency-Key` (records and invoice voids); movements show their `uom`; `product_inactive` is said only for stock going in; the Opening form shows what the partner holds beside each line (`GET /partner-stock?product_id=`). Off `unbuiltHandlers`, so `partial` mocking sends it to the real API.

### BE-047 · Upload a picture for a marketing material item, and send it on the catalogue

- **Status:** ✅ Done
- **Asked:** 3 Dec 2026 · MKT-002, MKT-003 · the client's ask: "uploading image and showing it appropriately in preview with each item"
- **What happens today:**
  - `Material.image_url` is in `backend/api/schemas/marketing.py` and `marketing-material.md`, described as "Not built yet (GAP-329)". It is always `null`.
  - `POST /marketing-materials` and `PATCH /marketing-materials/{id}` take JSON only. Nothing accepts a file for an item.
  - `POST /documents` takes files, but only for a lead, quotation, sales order, dispatch or payment (`RecordType`), so it can't hold an item's picture.
- **What is asked:**
  1. **Upload:** `PUT /marketing-materials/{id}/image` (multipart, one `file`), for those with `marketing_material` `edit`, with an `Idempotency-Key` like the other writes. JPEG, PNG or WebP, judged by content (the sniffing in `domain/complaints.py`), up to 10 MB (`MAX_UPLOAD_BYTES`). It replaces the item's picture and answers the `Material`. Stored in R2 like the documents.
  2. **Remove:** `DELETE /marketing-materials/{id}/image` → `204`, for the same roles.
  3. **Show:** `image_url` on every `Material` from `GET /marketing-materials` and the create and patch answers: a link the browser can load directly in an `<img>` (a presigned GET is fine). Say how long it lasts, so the frontend knows when a list needs re-fetching. Dealers and field staff ordering see it too (`view`).
  4. **A smaller copy for the list (optional, say if not):** a thumbnail of about 400 px, `image_thumb_url`, so a catalogue of 30 items doesn't load 30 full photos on a phone. If you'd rather not resize, say so and the frontend shows the full picture scaled down.
  5. **On an order (optional):** `image_url` on each order line's material, so the order and its approval show the picture too. Say if this should wait.
- **Errors the frontend will show:** `413` over 10 MB; `422 attachment_type` for a file that isn't JPEG, PNG or WebP (HEIC: say if you convert it or refuse it, since iPhone photos are HEIC); `404` for an item not in scope; `403` without `edit`.
- **Why:** the client wants each item's picture in the catalogue and when ordering, so a dealer or field officer sees what they are ordering (a banner, a leaflet, a cap) instead of only its name.
- **Done when:** an item uploaded with a picture returns a loadable `image_url` on `GET /marketing-materials`, for an admin and for a dealer; removing it returns `null`; `marketing-material.md` has the endpoints and fields.
- **Done in:** #280 (merged into `integration` 8 Dec 2026)
- **Backend notes:** shipped as FS-100 (`backend/docs/handover/marketing-pictures.md`). Ticked late, 17 Dec.
- **Frontend then:** an image picker on the catalogue item (Admin and Marketing: add, replace, remove, with a preview before saving), the picture as a thumbnail on each item in the catalogue and in the order dialog, tap to see it full size, and a neat placeholder for an item without one. The schema already reads `image_url`.

### BE-048 · Tell the Android app its latest release and the oldest version still allowed

- **Status:** ✅ Done
- **Asked:** 3 Dec 2026 · APP-017 · the client's ask: the app should say when an update is out, update when the user taps Install, and be able to make an update required
- **What happens today:** nothing tells the app a new APK exists. Staff learn of one by word of mouth and install it by hand from GitHub Releases.
- **How a release is described (frontend side, PR #274):** the Android APK workflow now asks, every time it is run, whether the release is **optional** or **required**, and for a line of notes for staff. Next to each APK on the GitHub Release (`android-v<version>`, public repo) it publishes `polysil-tracking-<version>-<host>.json`:
  ```json
  {
    "version_code": 5,
    "version_name": "0.1.4",
    "host": "crm.polysilirrigation.com",
    "apk_url": "https://github.com/polysil-company/Polysil-CRM/releases/download/android-v0.1.4/polysil-tracking-0.1.4-crm.polysilirrigation.com.apk",
    "sha256": "<64 hex>",
    "size_bytes": 9876543,
    "required": false,
    "notes": "Download Excel works in the app.",
    "published_at": "2026-12-03T10:00:00Z"
  }
  ```
  `host` is the web app the APK opens (`staging` for the test site), so each backend serves only its own site's releases.
- **What is asked:** `GET /api/v1/app/android/latest`, **no sign-in needed** (a required update must show even on the sign-in screen), answering:
  ```json
  { "data": {
      "version_code": 5, "version_name": "0.1.4",
      "apk_url": "https://…", "sha256": "<64 hex>", "size_bytes": 9876543,
      "notes": "Download Excel works in the app.", "published_at": "2026-12-03T10:00:00Z",
      "min_version_code": 4 } }
  ```
  - the newest release for this backend's own site;
  - `min_version_code`: the highest `version_code` of any release for this site marked `required`, or `0` when none is. Below it the app shows only "Update to continue";
  - `{ "data": null }` when no release exists for the site;
  - `apk_url` must be `https` and load without a sign-in. GitHub's download link is fine. If you'd rather copy the APK to R2, use a long-lived public link, not a 10-minute presigned one, since an APK of about 10 MB on a slow connection can take longer;
  - read the GitHub Releases API server-side and cache it for about 10 minutes, so phones never call GitHub themselves (GitHub allows 60 unauthenticated calls an hour per IP; one office's Wi-Fi would hit that). A `GITHUB_TOKEN` setting raises the limit if you want one;
  - the app sends its own `?version_code=4`. Log it if useful (who still runs old versions); it must not change the answer.
- **Why not hard-code it:** a required release must take effect the moment it's published, without a backend deploy.
- **Done when:** with the 0.1.4 release published for `crm.polysilirrigation.com`, `GET /app/android/latest` on production answers it, without a token; marking a release required raises `min_version_code`; `docs/api/` has the endpoint.
- **Frontend note (8 Dec 2026, PR #282):** read against the FS-101 handover (#280). The app calls it from the WebView through the same API client as every screen. The WebView loads the live site and the API is at `/api/v1` on the same origin, so it isn't a cross-origin call and CORS needs nothing. `{data: null}`, `503` and `429` carry on, and a `503` or `429` isn't retried. The call gives up after 5 seconds. The frontend keeps its mock on until #280 is deployed; tick this box once it is.
- **Done in:** #280 (merged into `integration` 8 Dec 2026)
- **Backend notes:** shipped as FS-101 (`backend/docs/handover/android-update-check.md`). Ticked late, 17 Dec.
- **Frontend then:** connect APP-017 (built on mocks in PR #274: the launch check, banner, menu, bell entry and the "Update to continue" screen) and move it out of the mocks-only list.

### BE-049 · The website's content: items for every section, uploads, settings and SEO

- **Status:** ✅ Done
- **Asked:** 4 Dec 2026 · SITE-001, SITE-004, SITE-008 … SITE-012 · the client's sheet: every section "add multiple times", "all edit/delete require", managed by Admin; "all the details visible only after login"
- **What happens today:** nothing stores website content. `GET /public/*` serves the enquiry form, territories and shared quotations only.
- **The frontend's contract** (`Frontend/src/features/website/api/website.schemas.ts`, mocked in `Frontend/src/mocks/handlers/website.ts`; section rules in `features/website/lib/site-sections.ts`):
  1. **One item table for every section.** `kind` is one of `vision`, `mission`, `core_value`, `milestone`, `brand_story`, `certification`, `team_group`, `team_member`, `service`, `product`, `gallery`, `download`, `csr`, `social`. Fields: `id`, `kind`, `visible`, `position` (from 0, per kind), `title`, `subtitle` (role, year, product family, download category code, social platform code), `body`, `group_id` (a team member's `team_group`), `url` (a social link), `media` (ordered list of media objects), `lists` (`sizes`, `features`, `benefits`, `advantages`: string arrays, empty outside products), `on_front_page` (products only), `updated_at`.
  2. **Media:** `POST /website/media` (multipart `file` + `purpose` = `image` | `file`, `Idempotency-Key`). Images: JPEG, PNG, WebP up to 8 MB, judged by content; files: PDF (or an image) up to 20 MB. Answers `{id, url, kind, content_type, name, size_bytes, width, height, alt}`. **`url` must be public and cacheable** (an R2 public bucket or CDN path, not a ten-minute presigned link): the front page is cached for five minutes and shared on WhatsApp. `413 file_too_large`, `415 unsupported_type`. Width and height for images, please: the website reserves the space before the picture loads.
  3. **Items:** `POST /website/items` `{kind, title, subtitle, body, group_id, url, media_ids[], lists, visible, on_front_page}` → the item (`201`); `PATCH /website/items/{id}` with any of those but `kind`; `DELETE /website/items/{id}` → `204` (`409 group_has_members` for a team group still used; `404` once gone); `PUT /website/items/order` `{kind, ids[]}` → that kind's items in their new order (`409 order_out_of_date` when the ids aren't exactly that kind's). `422` with `fields` for the section's rules: required title, length limits, a valid category or platform code, a `group_id` that is a `team_group`, the number of media (min and max per section, as in `site-sections.ts`).
  4. **Settings, one row:** `welcome_message`, `hero_headline`, `hero_subline`, `hero_image` (media), `intro`, `contact {toll_free, phone, whatsapp, email, address, map_url}`, `seo {title ≤ 70, description ≤ 170, keywords[] ≤ 20, share_image (media), site_url, google_verification}`, `updated_at`. `PATCH /website/settings` takes any of them, images as `hero_image_id` and `seo.share_image_id` (null removes). Seed `contact` from the sheet: toll free `+91 9033210996`, `info@polysilirrigation.com`, "Survey No-340/1, At-Post-Raniya, Sakarda-Bhadrava Road, Ta-Savli, Dist-Vadodara 391780, Gujarat"; and `welcome_message`: "Welcome to Polysil Irrigation Systems Limited, Leading Industrial and Farm Water Management Company in India".
  5. **Reads:**
     - `GET /website/content` → `{settings, items[]}` with hidden items, for module `website` `view`.
     - `GET /public/site`, **no token**: `{hero_headline, hero_subline, hero_image, intro, contact, seo, products[], socials[], updated_at}`, where `products` are visible products with `on_front_page` (`id`, `title`, `subtitle`, first image only) and `socials` are visible social items (`id`, `platform`, `title`, `url`). Nothing else from the sheet: the client wants the rest behind sign-in.
     - `GET /portal/site` → `{welcome_message, contact, items[]}`, visible items only, ordered by kind then `position`. For **any signed-in user** (staff preview it too). A farmer gets it only while `consumer_portal` is on (`403 portal_off`), like the rest of `/portal`.
  6. **Permissions:** a new module `website` (`view`, `create`, `edit`, `delete`), granted to Admin. The frontend already gates on it.
- **Why:** the client manages the website themselves from the CRM, and farmers see the company's details after signing in.
- **Done when:** an admin can add a product with photos, hide it, reorder products, delete it; `GET /public/site` answers without a token; `GET /portal/site` answers a farmer and a staff member; `docs/api/website.md` and `public.md` have the endpoints.
- **Done in:** #280 (merged into `integration` 8 Dec 2026)
- **Backend notes:** shipped as FS-097 (`backend/docs/handover/website-content.md`, migration 098, `docs/api/website.md`). The `website` module is granted to admin_sales and is in `seed_prod`'s released list. **Frontend (8 Dec, this PR):** aligned to the handover: the share picture goes through the Next.js image optimiser at 1200 px, and the optimiser keeps pictures 50 minutes (`minimumCacheTTL: 3000`) so it doesn't outlive the media links. The website stays on `unbuiltHandlers` until the dev API serves #280.
- **Frontend then:** remove `websiteHandlers` from `unbuiltHandlers`, check the admin tab and both reads on staging, and set `SITE_MEDIA_ORIGIN` (`NEXT_PUBLIC_SITE_MEDIA_ORIGIN`) to the media host so the website serves optimised images.
- **Checked 25 Dec:** uploaded pictures load on production, at full size (up to 8 MB). With `NEXT_PUBLIC_SITE_MEDIA_ORIGIN` set, the test box serves them at 60 to 350 KB. It is set at build time and when the server runs, in `backend/infra/frontend/Dockerfile` and `deploy_staging.py` (#317), each site with its own public address. Production serves the pictures at 62 to 350 KB since #318.

### BE-050 · Website sign-in for any mobile: a new number becomes a website lead

- **Status:** ✅ Done
- **Asked:** 4 Dec 2026 · SITE-002, SITE-003 · the client's sheet: "If mobile number is new then lead add automatically in CRM, and the user uses the web app"
- **What happens today:** `POST /auth/otp/verify` signs in only dealers and farmers who already have an account; a farmer gets one once an enquiry is qualified (`consumer-portal.md`).
- **What is asked:**
  1. `POST /auth/otp/request` and `POST /auth/otp/verify` take an optional `purpose: "website"`. With it, a code goes to **any** valid Indian mobile (same limits, still always `202`).
  2. On verify with `purpose: "website"`:
     - a dealer or staff number signs in as itself (the website sends them to the CRM);
     - a known farmer signs in as today;
     - an **unknown number** gets a consumer account **and a lead** (source `website`, no name yet, unassigned or routed to a website queue), then the usual tokens.
  3. `GET /portal/me` adds `profile_complete` (false until the name is given). Until then `GET /auth/me` sends `full_name: ""` (a string, never null: the frontend reads it as a string).
  4. `POST /portal/profile` `{name, territory_id, village, crops[], note}` (`Idempotency-Key`) completes the account and the lead, routes the lead by territory like a public enquiry, and answers `GET /portal/me`'s shape. `409 profile_complete` once done; `422` with fields.
- **Decisions for the backend (say which):**
  - Is a lead with only a mobile acceptable until the profile is given, or should the lead wait for the profile (the mock creates it at the profile step)?
  - The cost: every sign-in sends a paid WhatsApp code. Keep `portal_otp_hourly_cap` for website codes too?
- **Why:** farmers who are new to Polysil sign in on the website and must reach an officer without filling a long form.
- **Done when:** a new number signs in with `purpose: website`, `profile_complete` is false, `POST /portal/profile` makes the lead visible in the CRM with source Website, and signing in again goes straight in.
- **Done in:** #280 (merged into `integration` 8 Dec 2026)
- **Backend notes:** shipped as FS-096 (`backend/docs/handover/website-sign-in.md`, migration 097). Staff numbers get no code on the website. **Frontend (8 Dec, this PR):** the code screen tells staff to sign in on the CRM, with a link.
- **Frontend then:** check the sign-in and the "Tell us about you" step on staging.

### BE-051 · A farmer raises a complaint, sends a new request and gives feedback from the website

- **Status:** ✅ Done
- **Asked:** 4 Dec 2026 · SITE-005, SITE-006, SITE-007 · the client's sheet: an existing customer can "check existing order detail, make complain and give feedback"; anyone can raise a new request
- **What is asked** (all for a signed-in farmer, `Idempotency-Key`, same refusals as `/portal`):
  1. `POST /portal/complaints` `{order_no | null, description}` → `{complaint_no, status, raised_at}` (`201`), a submitted complaint with the farmer as contact, linked to the order (`422 order_not_yours` when it isn't theirs). Type: a "Raised on the website" type or the team sets it at check (say which).
  2. `POST /portal/enquiries` `{product_ids[], land_hectares | null, note | null}` → `{inquiry_no, status, created_at}` (`201`), a new lead (source `website`) for the farmer, with the chosen website products named in its first note. `409 profile_required` before `POST /portal/profile`.
  3. `POST /portal/feedback` `{score 1–5, message}` → `{id, created_at}`, stored for the Ratings screen (a `general` rating target, or a list of its own, say which).
- **Why:** the sheet's "Complain any", "Feedback" and "create a new lead" for the farmer.
- **Done when:** each answers as above and the complaint and the lead appear in the CRM.
- **Done in:** #280 (merged into `integration` 8 Dec 2026)
- **Backend notes:** shipped as FS-096. Complaints and feedback need at least one character; three of each a day per farmer, then `429 too_many`; a fourth request that day answers `200` with the latest one and `created: false`; refusals `profile_required`, `no_territory`, `no_checker`, `order_not_yours`. A website complaint has no owner, so the checker names one on **return** too. Feedback is a `general` rating with `customer` (name, mobile). **Frontend (8 Dec, this PR):** every refusal in words, the repeat request says it already has one, the complaint check's owner picker shows on return for an ownerless complaint (CMPL-004), and Ratings lists website feedback under **Website** with the farmer's name and mobile (RATE-002).
- **Frontend then:** check the three forms on staging.

### BE-052 · Production handoff: every screen in the client's menu, and the subsidy working in quotations

- **Status:** ✅ Done
- **Asked:** 22 Dec 2026 · SITE-008, SUBS-022, APP-007, QUOT-014 · the client: "detail for customers and farmers page is not available on admin", and "subsidy is not coming in quotation"
- **What happens today:**
  - `RELEASED_NAV` left out `public-website`, so production hides the screen and refuses its address, even for an administrator. The test box has no such list and isn't affected.
  - On 22 Dec production answered `/api/v1/reports/dispatches` and `/api/v1/subsidy/boq-templates` with a 401 (an unknown path answers 404), so its API seems to run #294 already. #294 refuses a GGRC line the price list doesn't price (`product_not_priced`), and BE-045 says production's GGRC list waits on the client. Nobody has checked yet whether this is what the client met.
- **What is asked:**
  1. Release the code that holds this change, then rebuild production's menu with `frontend-prod`. `RELEASED_NAV` now has every screen.
  2. If `seed-prod` hasn't run on production since #280, run it: it grants the `website` module. It also puts the built-in roles' permissions back to the matrix, so check first that nobody changed them by hand.
  3. Say whether production has a **subsidised price list in force with the GGRC items**. If not, load it once the client confirms the rates.
  4. Say which schemes production has loaded. `load-states` covers AP, CG, RJ and UP, and `seed-prod` covers GGRC. A lead in a state with no scheme is refused (`no_scheme_for_state`).
  5. Look up the client's failing quotation in the log: the `422` code on `PUT /quotations/{id}/subsidy`, and the lead's `inquiry_type`.
  6. Say whether `consumer_portal` is on in production. While it is off, farmers can't sign in to the website.
- **Why:** the client can't change their own website, and a subsidised quotation can't be sent without its subsidy.
- **Done when:** on `crm.polysilirrigation.com` an administrator opens Admin → Public website and saves a change, a GGRC quotation saves its subsidy and prints it, and 3 to 6 are answered here.
- **Done in:** #299 (released in #301), production deployed 22 Dec 2026
- **Backend notes (22 Dec, production on release #300):**
  - **Menu (1, 2):** both screens are in production's menu. `seed-prod` wasn't needed: Admin already holds the `website` permission, and nobody changed permissions by hand.
  - **Versions:** production's frontend and API come from the same `staging` commit, with #294 and #296.
  - **Price lists (3):** the GGRC subsidised list (13 June 2026, 327 items) is in force, and so is UP's.
  - **Schemes (4):** GGRC, AP, CG, RJ and UP are loaded.
  - **The client's quotation (5):** the log has no refusal, because nobody has saved a subsidy on a production quotation yet. Production's subsidised leads are mostly in Maharashtra (6) and MP (1), which have no scheme (`no_scheme_for_state`). Both states' subsidy is **out of scope** (27 Dec): the client didn't ask for it and has no data for it.
  - **Farmers' portal (6):** `consumer_portal` is on.
- **Done 22 Dec:** `frontend-prod` from `staging` (#301); production now has #299's screens.
- **Closed 22 Dec:**
  - **Public website:** changes were saved on production.
  - **GGRC subsidy:** checked on the test box, not on production, because production holds real customers. There, **Create quotation** on SA/GJ/2026-27/00004 and **Save the subsidy** gave the application's own figures. Production runs the same release (#305), and the first real quotation will be the first subsidy saved there.
  - **Waiting on the client:** how the quotation prints when the items' total and the subsidy's cost differ (BE-053). The subsidy for Maharashtra and MP is out of scope (27 Dec).

### BE-053 · The design a subsidy application was made from

- **Status:** ✅ Done
- **Asked:** 22 Dec 2026 · SUBS-023 · the client calculates a subsidy in an application and expects it in the quotation
- **What happens today:** `subsidy_application.calculation_request` keeps the whole design (crops, areas, items, quantities), but no endpoint returns it. `GET /subsidy-applications/{id}/calculation` returns only the results. So a quotation for the same lead is typed again from nothing.
- **What is asked:** one read-only endpoint, no migration: `GET /subsidy-applications/{id}/calculation-request` → `200`

  ```json
  {
    "data": {
      "application_no": "SA/GJ/2026-27/00001",
      "lead_id": "…",
      "category_code": "small_farmer",
      "calculation": { "scheme": "GGRC", "system_type": "drip", "crops": [], "head_lines": [] }
    }
  }
  ```

  1. `calculation` is the stored `calculation_request` as it is: the `CalculateRequest` shape, decimals as strings, `product_id` on the lines that have one, `scheme` always present.
  2. Permission `subsidy.view`, with the same visibility and the same `404` as `GET /subsidy-applications/{id}`.
  3. Any status may be read, cancelled too.
  4. Nothing is recalculated or priced. The frontend prices the items afresh with `POST /pricing/quote-lines`, because GGRC takes only the price list's rates on the quotation's price date (FS-110).
- **Also say:** how many of production's applications have lines without a `product_id`. Those lines were typed by hand, so the user has to pick each one again.
- **Why:** the user types the same design twice, and the two can differ.
- **Done when:** on the test box, **Create quotation** on a GGRC drip application opens a quotation with its items, and after the save the subsidy step has the design and the category filled in.
- **Done in:** #304 (released in #305, on production since 22 Dec 2026)
- **Checked on the test box (22 Dec):** items, design and category filled in from the screen; the saved subsidy equals the application's.
- **Backend notes (22 Dec):** built as asked, `docs/api/subsidy-applications.md`. **Production:** 1 application, 24 lines, none without a `product_id`, so nothing there needs picking by hand. **Watch the totals:** in a group, the subsidy counts only the farmer's share of the head unit and adds installation, inspection, insurance and training. The items carry the whole head unit and none of those. On production's application that is ₹87,683 against ₹89,707, so the subsidy and the farmer's share do not add up to the quotation's total. The client is being asked how it should print.
- **Frontend then:** already built on mocks (SUBS-023). Until this ships, the button opens a quotation for the same lead with no items, and says so. No frontend release is needed afterwards.

### BE-054 · Reading the price-list rate of an item sold in packs

- **Status:** ✅ Done, and checked on the test box on 25 Dec with a pack size of 6. On staging since #310; production is next.
- **Done in:** #307, screens in #308
- **Asked:** 24 Dec 2026 · a client video from production
- **What happens today:** on a subsidised quotation, **Use the application's design** shows "Some details need attention" (`QUOT-005`), so the subsidy can't be saved and the quotation can't be sent. `priceRequestOf` (`src/features/subsidy/lib/rate-lock.ts`) asks `POST /pricing/quote-lines` for a quantity of 1 of each item. Some items are sold only in multiples: PVC PIPE 90MM/4KG and 75MM/4KG go by 6 metres. A quantity of 1 is a 422 on `lines[i].qty`, and `readListPrices` only handles a refusal on `lines[i].product_id`. Both applications on production use these two pipes. Picking either pipe by hand in the calculator fails the same way.
- **Backend notes:** `POST /pricing/quote-lines` takes a new optional `rates_only` (default `false`). With `true`, the pack size isn't checked. Every other rule still applies: an item with no price is still `product_not_priced`. A saved quotation is still held to the pack size, whatever is sent. `docs/api/pricing.md`.
- **Frontend then:**
  1. Send `rates_only: true` in `priceRequestOf`. Both callers use it: the application's design (`subsidy-applications.queries.ts`) and picking an item in the calculator (`calculator-inputs.tsx`).
  2. Don't send it from the quotation builder's live preview. There the pack-size refusal is right.
  3. In the **Send the quotation** dialog, "Not sent" showed on the button but the reason wasn't visible in the video. Bring the refusal into view.
- **Order of release:** any. An older backend ignores the field, so nothing breaks, but the fix works only when both are out.
- **Done when:** on the test box, with one of the application's items set to a pack size of 6, **Use the application's design** fills the calculator, the subsidy saves and the quotation sends.
- **Also worth knowing:** the calculator accepts 100 m of a pipe sold in sixes, and the quotation then needs 102 m. "The calculation's total differs from the quotation's lines" shows after that, correctly.

### BE-055 · A quotation made from a subsidy application is saved with its subsidy

- **Status:** ✅ Done on the backend (#309) and on the screens (#311), and checked on the test box on 25 Dec: the quotation opened with its subsidy, the same figures as the application, and was sent. On staging since #310; production is next, the backend first.
- **Asked:** 24 Dec 2026 · the client: "Already calculated subsidy at the time of quotation then why ask for subsidy calculation again?"
- **What happens today:** **Create quotation** on an application fills in the items, and after the save the subsidy step opens filled in. The user still has to check it and save again.
- **Backend notes:** `POST /quotations` takes an optional `subsidy_application_id`. The quotation is saved with the application's design and category, calculated on the quotation's own price date, place, partner and price list. No second request. `docs/api/quotations.md`.

  | In the answer | Meaning |
  |---|---|
  | `subsidy` filled in | saved, and the quotation can be sent |
  | `subsidy` null, and a warning `subsidy_not_filled: <reason>` | the draft is saved without it. The reason is one plain sentence, for example "PVC PIPE 90MM/4KG: No price on 2026-12-24 in the price list." |
  | warning `subsidy_differs_from_application: …` | saved, but the figures are not the application's: a price moved, or the dealer has other prices |

  Both warnings are on this answer only. A later `GET` does not repeat them.

  Refused with `422` on `subsidy_application_id`, nothing saved: `not_subsidised`, `application_not_readable`, `application_of_another_lead`, `application_cancelled`.
- **Frontend then:**
  1. Send `subsidy_application_id` when the builder was opened from an application.
  2. `subsidy` filled in: open the quotation, not the subsidy step. Show the warnings there before **Send**.
  3. `subsidy` null: open the subsidy step as today, with the reason shown.
- **Order of release:** the backend first. An older backend refuses the unknown field with a `422`.
- **Expect this warning often:** `calculation_total_differs`. The application's cost has installation, insurance and training in it, and the quotation's items don't. The client is being asked how that should print.
- **Done when:** on the test box, **Create quotation** on an application, then **Save**, opens a quotation that already has its subsidy and can be sent.

### BE-056 · Word and Excel files on a sales order

- **Status:** ✅ Done on the backend. The screens are in #315. Checked on the test box on 25 Dec: both kinds attach to an order and download from it and from its lead, and a file with macros is refused with the reason shown. In production since #318.
- **Asked:** 25 Dec 2026 · attach Word and Excel files to a sales order. A buyer's purchase order often arrives as one.
- **Backend notes:** `POST /documents` with `record_type=sales_order` also takes `.docx` and `.xlsx`. Every other record keeps today's list. `docs/api/documents.md`.

  | `422` code | When |
  |---|---|
  | `attachment_macros` (new) | the file has macros |
  | `attachment_type` | anything else that isn't taken: an old `.doc` or `.xls`, a password, a damaged file |

  The `message` says what the user should do, for example "Open it, use Save As, choose .docx or .xlsx".

  These files answer `preview: false`, and their link is a download.
- **Frontend then** (`src/features/documents`):
  1. Add the two types to the picker and to `acceptedType`, only when `recordType` is `sales_order`. A dispatch on the order page stays as today:
     - `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
     - `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
  2. Judge by the extension when `file.type` is empty. A PC without Office often gives none.
  3. On a sales order, show the backend's `message` for both codes. Today `document-refusals.ts` writes its own text for `attachment_type`.
  4. Change the dialog's line on a sales order: "JPEG, PNG, WebP, HEIC, PDF, Word (.docx) or Excel (.xlsx), up to 10 MB."
  5. `preview: false` already shows **Download**. Check it on the order and on the lead's document list.
- **Order of release:** the backend first, with its migration (113). An older backend refuses these files with `attachment_type`.
- **Done when:** on the test box, a `.docx` and an `.xlsx` attach to a sales order and download from it, and a file with macros is refused with the reason shown.

### BE-057 · Print Quotation A and the Quotation Summary (Gujarat, Uttar Pradesh, Rajasthan)

- **Status:** ✅ Done on the backend. The Print menu is built (SUBS-024). Checked on the test box on 27 Dec.
- **Asked:** 24 and 25 Dec 2026 · the client: print Quotation A (head and field entry), the Quotation Summary, and the subsidy and farmer share details, as their GGRC Excel does. 27 Dec: Uttar Pradesh too, with its own two sheets. Rajasthan too, in its own form.
- **Backend notes:** two routes, one PDF. `docs/api/subsidy-applications.md`, `docs/api/quotations.md`.

  | From | Route |
  |---|---|
  | a subsidy application | `GET /subsidy-applications/{id}/subsidy-quotation.pdf` |
  | a quotation | `GET /quotations/{id}/subsidy-quotation.pdf` |

  One address for every state: the record's scheme picks the sheet. (`ggrc-quotation.pdf`, the first name, still answers the same. Use the new one.)

  `?part=summary` or `?part=quotation-a` gives one sheet. Without it, both. Rajasthan's drip and mini sprinkler: `quotation-a` is the itemised quotation, `summary` the subsidy and farmer share page. The same three menu items work.

  The answer is the PDF itself, not a link. Fetch it with the bearer token and save the blob, as the PIMS sheet. The file name is in `Content-Disposition`.

  | Status | `code` | When |
  |---|---|---|
  | 403 | `insufficient_permission` | a dealer |
  | 422 | `print_not_for_scheme` | the state has no print yet: today every scheme except GGRC, UP and RJ |
  | 422 | `subsidy_missing` | the quotation has no subsidy saved |
  | 422 | `calculation_incomplete` | an old calculation that cannot be printed: calculate again |
  | 503 | `busy` | two PDFs are being made already: try again in a moment |
  | 503 | `pdf_unavailable` | the PDF maker is not there |

  A draft, rejected, expired or replaced quotation and a cancelled application print with that word across the page.
- **Frontend then:**
  1. On a subsidy application with `scheme` GGRC, UP or RJ: a **Print** menu with Everything, Quotation Summary, Quotation A. Beside the PIMS download.
  2. On a quotation whose `subsidy.scheme` is GGRC, UP or RJ: the same menu, beside the quotation PDF. A draft can print too.
  3. Hide it for every other scheme, and for dealers.
  4. Show the backend's `message` on 422 and 503. Disable the button while the file is being made: it takes a few seconds.
- **Order of release:** the backend first. No migration.
- **Done when:** on the test box, each menu item saves a PDF from an application and from a quotation, for GGRC, UP and RJ, and the menu is not shown to a dealer.

### BE-058 · Pick the section of a field item on a Rajasthan design

- **Status:** ✅ Done on the backend. The field is on the design form (SUBS-025). Checked on the test box on 27 Dec.
- **Asked:** 27 Dec 2026 · the client's Rajasthan sheet lists the field items in three groups, each with its own sub-total. The record had no place for the group.
- **Backend notes:** one optional field on a line of `crops[].lines`: `section`.

  | Value | Group on the printed sheet |
  |---|---|
  | `carrier` | B. Water carrier system |
  | `distribution` | C. Water distribution system |
  | `other` | D. Other: fittings and accessories |

  Accepted by `POST /subsidy/calculate`, by a subsidy application and by a quotation's subsidy. It changes no figure. Any other value is a 422.
- **Frontend then:**
  1. On a design with scheme RJ and system drip or mini sprinkler: a **Section** choice on each field item. Not on head unit items, and not for another state.
  2. Send it on every field item that has a quantity. If one is missing, the sheet prints all of them as one group.
  3. When a form is filled from `GET .../calculation-request`, keep the `section` of each line and send it back.
  4. A line that comes from a BOQ template has no section yet: ask for it.
- **Order of release:** the backend first. No migration.
- **Done when:** on the test box, a Rajasthan drip design with a section on every item prints with sub-totals A, B, C and D.

### BE-059 · The farmer's existing PVC as a table on a Rajasthan design

- **Status:** ✅ Done on the backend. The table is on the design form (SUBS-026). Checked on the test box on 28 Dec: the calculator, the application, the quotation and the print. In production since #332.
- **Asked:** 12 Oct 2026 · the client: when "PVC existing" is Yes, a table opens to enter it. Their sheet says "enter qty and rate". Today Yes always takes the same standard amount off, so the subsidy is wrong for most farmers.
- **Backend notes:** one optional field on the calculation request: `existing_pvc`.

  ```json
  "pvc_existing": true,
  "existing_pvc": [
    {"size_mm": 63, "qty": "45", "rate": "85.50"},
    {"size_mm": 90, "qty": "120", "rate": "160"}
  ]
  ```

  | Field | Rule |
  |---|---|
  | `size_mm` | whole number, 16 to 500. It prints; it changes no figure. A size may repeat |
  | `qty` | metres, at most 2 decimals |
  | `rate` | rupees per metre, at most 2 decimals |

  Metres x rate of every row comes off the unit cost. Up to 20 rows. Accepted by `POST /subsidy/calculate`, by a subsidy application and by a quotation's subsidy. The total is in `crops[].jantri.deductions`, with the head unit's.

  | What is sent | Answer |
  |---|---|
  | the switch on, `[]` or only empty rows | 422 on `existing_pvc` |
  | a row with metres and no rate, or a rate and no metres | 422 on `existing_pvc[1].rate` or `existing_pvc[1].qty` |
  | three decimals, or below 0 | 422 on `existing_pvc.1.qty` |
  | rows with the switch off, or on another system | 422 on `existing_pvc` |
  | the switch on and no `existing_pvc` at all | the old standard amount, with the warning `existing_pvc_standard` |

  The row number counts the rows sent, from 0. On an application or a quotation, a malformed cell has `calculation.` in front.
- **Frontend then:**
  1. On a design whose `inputs` has `pvc_existing`: when the switch "Farmer already has the PVC main line" is on, show a table: Size (mm), Metres, Rate per metre, and the total. Start with 63, 75 and 90. Allow more rows.
  2. Switch on: always send `existing_pvc`, `[]` when nothing is typed. Switch off: leave it out.
  3. Show the errors at the row. `PLACED_PATH` in `subsidy-calculator.tsx` needs the new paths.
  4. Read it back: `designSchema` in `subsidy-applications.schemas.ts` drops a field it does not list. Without it, a design opened and saved again loses its table and takes the standard amount.
  5. A design saved before this opens with an empty table to fill in.
- **Order of release:** the backend first. Today's screen keeps working, with the warning. No migration.
- **Done when:** on the test box, a Rajasthan drip design with two pipes shows their total in the deductions, a quotation made from its application shows the same, and the print lists the pipes.

### BE-060 · Per-hectare items are sold per hectare, and a subsidy application checks the unit's decimals

- **Status:** ✅ Done, to check on the test box
- **Asked:** 29 Dec 2026 · the client's screenshot of a new quotation: item 24, SECONDARY TRANSPORTATION (GGRC/UPMIP), quantity 1.19, refused with "NOS. takes 0 decimal places". The client reports the same for PVC / HDPE FITTINGS.
- **What happens today:** the item's unit is `NOS.`, which takes whole numbers. Its quantity is the area in hectares. A subsidy application takes 1.19 of it, and the quotation made from that application refuses it.
- **What is asked:**
  1. **The data, on production and the test box:** give every item priced per hectare the unit `HA` (three decimals), as `boq-templates.md` says: secondary transportation, PVC / HDPE fittings, and installation and sump if they are items. Check that each rate is per hectare. An admin can also do this in **Products & prices**.
  2. **The check:** `POST /subsidy-applications` and `PUT /quotations/{id}/subsidy` refuse a line with a `product_id` whose quantity has more decimals than its unit takes, on `...lines[i].qty`, as a quotation does. Then the user learns it on the design, not on the quotation.
- **To know:** a GGRC design saved with the old unit is refused with `uom_mismatch` when a quotation takes its subsidy. The draft is still saved, and the subsidy step opens with the list's unit, to be checked and saved there.
- **Done when:** on the test box, a design with 1.19 of both items becomes a quotation with its subsidy.
- **Done in:** this list's pull request of 30 Dec
- **Backend notes:**
  1. The data is right on both. Production: an admin set the four items to `HA` on 29 Dec. The test box had them so already.
  2. Both saves refuse it with 422 `validation_failed` on `calculation.crops[i].lines[j].qty` or `calculation.head_lines[i].qty`, in the same words as a quotation: "NOS. takes 0 decimal places; 1.19 has more." Every scheme. A line with no item, or in another unit than the item's own, is not checked. The calculator page saves nothing, so it does not check.

### BE-061 · Change an item's unit cost on a quotation made from a subsidy application

- **Status:** ⬜ Open · **waits on the client**
- **Read BE-066 first:** the client wrote on 30 Dec "Unit cost effective date selection pending". This is probably the same request.
- **Asked:** 29 Dec 2026 · the client: "Unit cost change option in quotation while creating the quotation from subsidy application".
- **What happens today:** a quotation line takes no rate (`QuotationLineIn`): it always comes from the price list. On a GGRC design a rate other than the list's is `422 rate_locked`, from the client's answers of 19 Dec (FS-110 Part A). The scheme's own unit cost comes from its table (Subsidy masters).
- **Decisions needed (from the client, through the user):**
  1. Which figure: the rate of an item, or the scheme's unit cost per hectare?
  2. For Gujarat (GGRC) too? That undoes the answer of 19 Dec.
  3. Who may change it, and does a changed rate need approval?
  4. Does the subsidy use the changed rate, or only the quotation?
- **Done when:** the client answers, and the contract is written here.
- **Done in:** —
- **Backend notes:** —

### BE-062 · Installation with GST on a subsidised quotation and its order

- **Status:** ✅ Done on the backend (#334). The screens are built (29 Dec, on mocks), to check on the test box.
- **Asked:** 28 Dec 2026 · the client: "Add installation charges (& its GST) in GGRC/UP Quotation format for Sales order and dispatch purpose".
- **Backend notes:** a subsidised quotation now carries its subsidy calculation's installation as the **Installation Charges** row, at 5 % GST. The order made from it has the same row. No new field and no new endpoint: `installation` and `totals.installation`, which commercial documents already have, are filled. The PDFs, the farmer's link and the exports show it without a change.

  | Rule | |
  |---|---|
  | Nobody types it | an amount sent on a subsidised quotation or order is 422 `charge_not_allowed`. `null` is ignored |
  | When it changes | on every save of the subsidy and of the draft, so read `installation` and `totals` from the answer |
  | `POST /pricing/quote-lines` | never has it: the calculation runs on the save |
  | Freight and fittings | still refused on a subsidised document |

  | New code | Where | What to show |
  |---|---|---|
  | 422 `installation_not_current` | send, and a discount approval request, on a draft from before this change | the message; any save of the draft fixes it |
  | warning `discount_approval_cancelled` | `PUT /quotations/{id}/subsidy` | the total changed: ask for the approval again |
  | warning `installation_added` | a revision of a quotation from before this change | its total went up by the installation |
  | warning `installation_gst_differs` | a subsidy save, a revision | the GST here and in the calculation are not the same |
  | warning `installation_not_on_quotation` | an order from a quotation accepted before this change | the order has no installation |

  Each warning is `code: text`, as the others are.
- **Frontend then:**
  1. Subsidised quotation and order: the totals should already show "Installation charges (GST 5%)", as `chargeTotalRows` reads the same fields. Check it, and add "From the subsidy calculation".
  2. The builder, for a subsidised quotation made from an application: say that installation is added on the save, or its total looks too low.
  3. Show the texts of the new codes.
  4. The notice in `quotation-subsidy.tsx` ("It can include installation, inspection, insurance and training, which the lines don't"): take installation out.
- **Built (29 Dec):** all four. The order's edit form has the same note as the builder. The warnings show the backend's own text, on the answer of the save that made them.
- **Not in this:** the head unit split by area on the quotation and the order. It waits on the client.
- **Order of release:** the backend first. Today's screens keep working. One migration (115).
- **Done when:** on the test box, a Gujarat drip application with an installation rate becomes a quotation with the row, and the order from it has the same row and total.

### BE-063 · The sales order PDF prints its Totals row once

- **Status:** 🟡 The layout is fixed. The PDFs already made are the backend's to make again.
- **Asked:** 30 Dec 2026 · SO-002 · the client's screenshot of an internal copy: Totals under item 5 on the first page, then again after item 8
- **What:**
  1. The Totals row once, after the last item. It was in a `<tfoot>`, which is printed again on every page. The figures were right: each was the whole order's total. The customer's copy had it too.
  2. Make the PDFs of approved orders again where the items run over one page. An approved order's PDF is stored, so it keeps the extra row until then. Drafts and orders waiting for approval are made on each open, so they are right after the deploy.
- **Fixed by the frontend (30 Dec):** `worker/templates/order.html` has the totals in a `<tbody class="totals">` that stays with the last item, as `quotation.html` does. The two golden files follow, and a test prints long orders in both copies.
- **Done when:** an approved order with items on two pages has Totals on the last of them only.
- **Backend notes (30 Dec):** the deploy step `requeue-pdfs --remake-orders N` makes the PDFs of ready orders with N items or more again. It sends no message, and the figures stay as stored. For some seconds the order says its PDF is being made. `--dry-run` lists the orders. `--restore-orders` puts the old file back if a remake fails. To run after the deploy that has the new layout.

### BE-064 · Correct a dealer's code

- **Status:** ✅ Done on the backend. The form is built (30 Dec, on mocks), to check on the test box.
- **Asked:** 30 Dec 2026 · the client, on Kriti Enterprises (POLYSIL-MH-208, in Lalitpur, Uttar Pradesh): "POLYSIL-UP-9 please change dealer code".
- **Backend notes:** `PATCH /partners/{id}` takes `code`, 1 to 32 characters, from staff with partner edit permission. In use already: 422 on `code`, "already in use". A dealer sending it is refused. Every list, lead, quotation and order shows the new code. A code that starts with `DLR-` or `DIST-` is saved in capitals.
- **Frontend then:** open the Code field on the edit form for staff with edit permission, and change the help text "The code never changes."
- **Done when:** on the test box, an admin changes a dealer's code and the lead's page shows the new one.

### BE-065 · Attach several files at once to a sales order

- **Status:** ✅ Built (30 Dec, on mocks), to check on the test box
- **Asked:** 30 Dec 2026 · the client: "Sales order.. RaA file, ms office files (excel, word) and multiple file upload ... require"
- **What works today:** Word and Excel on a sales order (BE-056, in production since 25 Dec). One file at a time, up to 50 on a record, 10 MB each.
- **Frontend then:** let the picker take several files, with one type and note for all. Send one `POST /documents` for each, one after another, each with its own `Idempotency-Key`. Say which files were refused and why; the others stay attached.
- **Built (30 Dec):** on sales orders only. Attached files leave the dialog and refused ones stay with their reason, to be left out or tried again.
- **RAR:** the client did mean RAR files. See BE-067; both can go in one change.

### BE-066 · Choose the unit cost table by its date

- **Status:** ✅ Done on the backend. The screens are built (30 Dec, on mocks), to check on the test box.
- **Asked:** 30 Dec 2026 · the client: "Price list selection option done but Unit cost effective date selection pending". Settled the same day: staff choose the government's table by its date, and every employee may choose. BE-061 is probably the same request.
- **Why it matters:** on 29 Dec production got new Gujarat 7-year tables ("PDMC 04-Dec-2026"), so every new calculation uses them. A farmer whose case belongs to June's table needs June's.
- **Backend notes:**
  1. `GET /subsidy/unit-cost-dates?scheme=GGRC&system_type=drip` lists the dates, newest first: `date`, `current`, and the `tables` that start on it, each with `variant` and `source`.
  2. Send the chosen `date` as `calculation.unit_cost_as_of` to `POST /subsidy/calculate`, `POST /subsidy-applications` and `PUT /quotations/{id}/subsidy`. Left out, nothing changes from today.
  3. `masters.unit_cost_as_of` on a calculation and `subsidy.unit_cost_as_of` on a quotation name the date used, always one from the list. Older quotations have it too.
  4. Refused with 422 on that field: a future date, a date with no table, or a system with no table.
  5. A quotation made from an application keeps the date chosen there. The state's printed sheet names it.
- **Frontend then:** a "Unit cost date" select beside the price list, on the calculator, the application form and the quotation's subsidy step.
  - A new design starts on the first row. **A saved one must start on its own `unit_cost_as_of`**, or the next save moves it to the newest table.
  - Hide it when the list has fewer than two dates, and send nothing.
  - Changing it calculates again. The item rates do not move.
- **Built (30 Dec):** all three places. The quotation's saved date wins over the application's when the subsidy step is filled from an application.
- **To know:** a design saved without a date (before this change, or where there was one table) has none in `calculation-request`. A quotation made from it after a new table arrives uses the new one, in the backend and on the step alike. `masters.unit_cost_as_of` on the application's calculation has the date, if the backend wants to keep it.
- **Done when:** on the test box, the same design on two dates gives two subsidies with the same item rates, and the saved quotation shows the chosen date again.

### BE-067 · Attach RAR files to a sales order

- **Status:** ✅ Done on the backend. The picker is built (30 Dec, on mocks), to check on the test box.
- **Asked:** 30 Dec 2026 · the client: "Sales order.. RaA file, ms office files (excel, word) and multiple file upload ... require". Confirmed as RAR.
- **Backend notes:** `POST /documents` takes a RAR when `record_type` is `sales_order`. The answer has `content_type` `application/vnd.rar` and `preview: false`, and the link is a download. The content decides, not the name. Every other record refuses it. ZIP and 7z stay refused. Limits stay: 10 MB a file, 50 on a record.
- **Frontend then:** offer `.rar` on a sales order only, beside `.docx` and `.xlsx`. Judge it by the extension, since browsers often name no type for it. Offer `.rar` only, not `.r00` or `.r01`. Add RAR to the dialog's line of accepted files. Show **Download**, not a preview.
- **Done when:** on the test box, a RAR is attached to a sales order, downloads with its name, and shows on the lead's documents.
