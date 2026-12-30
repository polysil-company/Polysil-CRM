# Plan — Polysil Irrigation CRM, Dealer Portal & Field Sales App

> **Status:** DRAFT v0.2 — revised for a 6.5-week window and a test-gated (not review-gated) delivery model.
> **Owner:** Nakul Srivastava (architect)
> **Window:** 6.5 weeks ≈ 32 working days, plus a parallel Week 0 dependency track.

**Changed in v0.3 (2026-08-14):** ERP confirmed as *planned, not live* -> [ADR-019](Docs/Decisions.md) seams, schedule risk drops from +1-1.5 weeks to ~1 day - WhatsApp moves to the client's BSP behind a provider port ([ADR-020](Docs/Decisions.md)), removing Meta verification from the critical path - scale confirmed at 700-800 users / 100+ concurrent -> [ADR-021](Docs/Decisions.md) and a new load-test gate.

**Where the build stands now:** see [§9 Integration status](#9-integration-status--frontend--backend) — updated with every integration pull request.

**Changed in v0.2:** window extended 5 → 6.5 weeks · code review replaced by test gating ([ADR-016](Docs/Decisions.md)) · Field Sales confirmed as a **native app**, moving from Phase 2 into scope · application count fixed at 3 · Meta Lead Ads and rewards pulled back into scope.

---

## 1. Can it be done in 6.5 weeks?

**Yes — for all 62 P1 requirements plus most of what was previously the cut-line — conditional on four things.** That is a real yes, not a hedged one, and here is the arithmetic behind it.

**What changed in our favour:**

| Change | Effect |
|---|---|
| 5 → 6.5 weeks | +30% calendar |
| Line-by-line review dropped | Removes the single largest bottleneck. Review capacity was capping throughput at ~60k reviewed lines; test-gating removes that ceiling |
| Review narrowed to the contract layer | ~2–3k lines still reviewed, not 130k — and it's the 2–3k where tests structurally cannot reach |
| Testing moved onto the models | GPT runs suites on every change; the human cost of verification collapses |

Combined, throughput rises well beyond +30%. **6.5 weeks is the first version of this plan I'd defend without caveats about quality.**

**What it costs.** The saving is not free — it is *transferred*, into work that must actually happen:

- **Acceptance criteria before implementation, for all 73 requirements.** This is now the highest-value artefact in the project. Under a test-gated model, an unwritten acceptance criterion is an untested behaviour. That is roughly 3 days of upfront work in Week 0/1.
- **Adversarial test authorship** — a different model tests than builds ([ISS-012](Docs/Issues.md)). Roughly +25% agent time per feature. Worth every minute: without it, a misunderstood requirement produces a wrong implementation *and* a test confirming it, and nothing catches it.
- **Mutation testing** on business logic, to prove the tests actually detect breakage rather than merely executing code.
- **Generated RBAC test matrix** — ~1,400 role × table × operation assertions including the negative cases, which no human writes by hand.

### The four conditions

The 6.5-week date holds if and only if:

1. **The seven kickoff questions are answered before Day 1** — see [Open-Questions.md §Z](Docs/Open-Questions.md). Especially #4 (permissions for the five undefined roles), which has no safe working assumption and blocks Week 1 outright.
2. ~~Q9 resolves to "CRM is the source of truth."~~ **RESOLVED 2026-08-14 — and in our favour.** The ERP is *planned*, not live, so there is nothing to sync with in Phase 1. We build seams rather than a connector ([ADR-019](Docs/Decisions.md)): about **1 day**, not 1–1.5 weeks. The residual condition is narrower — the **system-of-record ownership table must be signed off before the Week 1 schema freeze** ([Q39](Docs/Open-Questions.md)). If that slips past Day 2, schema freeze slips with it.
3. **Week 0 external dependencies start immediately** — now shorter, because the client's existing WhatsApp BSP removes Meta Business verification (3–15 days) from the critical path. What replaces it is smaller but still blocking: BSP API access and confirmation that **inbound webhooks** exist on their plan ([Q36](Docs/Open-Questions.md)). Without inbound, REQ-601 cannot be built as specified. Still on the calendar-time list: DLT template registration for SMS, and app distribution setup.
4. **Field app is Android-first with internal distribution.** Android + iOS + public store review is a different project on the mobile track — see [ISS-011](Docs/Issues.md).

### Condition 5 — new: scale is designed in, not tuned in later

Confirmed load is **700–800 named users, 100+ concurrent**, against a seasonal business. That is not a large system, but two failure modes at this scale are invisible to every functional test we have: connection exhaustion under serverless fan-out, and RLS policies whose per-row cost is negligible at 50 rows and fatal at 500k ([ISS-018](Docs/Issues.md)).

Neither can be retrofitted cheaply — transaction-mode pooling compatibility and RLS shape are properties of the frozen contract layer. So both land in **Week 1**, where they cost about a day, rather than Week 6 where they cost a rewrite ([ADR-021](Docs/Decisions.md)).

Added to the plan as a consequence:

| Where | What | Cost |
|---|---|---|
| W1 D2 | Supavisor transaction mode; no session state anywhere | in-line |
| W1 D2 | RLS written to the performance discipline; every policy column indexed | in-line |
| W1 D2 | Sync seams — `external_id` / `source_system` / `sync_outbox` / idempotency keys | ~1 day |
| W1 D5 | `scale` seed profile promoted from Week 6 to Week 1 | ~0.5 day |
| Nightly from W2 | k6 load test at **300 concurrent**; RLS `EXPLAIN ANALYZE` assertions | setup ~0.5 day |
| W6 D28 | Dedicated load & soak day at seasonal peak volume | 1 day |

Net effect on the 6.5-week window: roughly **+2 days of new work, offset by ~5 days removed** (no ERP connector, no Meta verification wait). The date holds, with slightly more slack than v0.2 had.

**If any condition fails**, the honest response is to move the cut-line, not the quality bar. Designated cut-line for 6.5 weeks: Sales Forecast Report (REQ-1204), Campaign Performance Report (REQ-1209), Material Planning (REQ-1102), Improvement Insight (REQ-903). Everything else is committed.

---

## 2. What we are building — three applications, one domain model

| # | Application | Type | Users |
|---|---|---|---|
| **1** | **Internal CRM** | Web | Management · Regional/Area Manager · Sales Manager · Sales Executive · Marketing · Accounts · Quality · Support · Admin |
| **2** | **Dealer / Customer Portal** | Web | Distributor · Dealer · Sub-dealer · Agent · Customer/Farmer |
| **3** | **Field Sales App** | Native mobile (Expo) | Sales Executive · Sales Manager — *one app, role-based screens* |

**Apps 1 and 2 are route groups in one Next.js codebase** ([ADR-001](Docs/Decisions.md)) — identical domain model, one deploy, one contract surface. They are separate *applications* to users and separate *route groups* to us; that is the right seam.

**App 3 is one Expo app, not two** ([ADR-017](Docs/Decisions.md)). A Sales Manager gets additional screens and wider data scope through the same role system that already governs the web — not a second binary. One codebase, one build pipeline, one distribution channel, and managers are field-active anyway. The manager-only analytics screens are lazy-loaded so an executive never pays for them.

**Note on Customer/Farmer in App 2:** a farmer and a distributor share almost nothing in navigation, vocabulary or data. Shared codebase is right; shared *interface* is not. Scoped as a distinct lightweight OTP experience inside the same app — pending [Q31](Docs/Open-Questions.md) ([ISS-006](Docs/Issues.md)).

---

## 3. Method — contract-first, test-gated

Two mechanisms carry this project. Neither works without the other.

**Contract-first** — freeze the interfaces before parallel work starts, so four models cannot produce four architectures:

```
1. Requirements register    → Requirements.md, REQ-IDs           [Week 0]
2. Acceptance criteria      → Acceptance-Criteria.md             [Week 0-1]  ← now load-bearing
3. Domain glossary + ERD    → Architecture.md, Glossary.md       [W1 D1]
4. RBAC matrix              → RBAC.md                            [W1 D1]
5. Database schema + RLS    → supabase/migrations/*.sql          [W1 D2]
6. Zod contracts + types    → src/contracts/**                   [W1 D2-3]
7. Service signatures       → src/server/services/**             [W1 D3]
8. API contract (/api/v1)   → for the mobile app                 [W1 D3]
9. Design system            → src/components/ui/**               [W1 D4]
10. Feature implementation  → everything else                    [W2-W6]
```

Layers 3–9 are **⛔ FROZEN** ([AGENTS.md §3](Docs/AGENTS.md)). A model that finds a frozen contract inadequate stops and reports — it does not work around it. Working around it is how a second architecture is born.

**Test-gated** — a requirement ships when its acceptance suite passes, not when someone has read the diff. Full strategy in [Testing.md](Docs/Testing.md). The three rules that make it trustworthy:

1. Acceptance criteria are written **from the requirement, before implementation** — never from the code.
2. **A different model writes the tests** than writes the feature.
3. **Mutation testing** proves the tests detect breakage rather than merely executing lines.

**One hand-built reference vertical slice (Leads)** in Week 1 becomes the template every other module is cloned from. Ten near-identical modules from one proven template is what makes this timeline arithmetic work at all.

---

## 4. Week 0 — starts now, runs in parallel

Not our engineering week. The client-dependency week, and the difference between shipping and slipping.

| # | Action | Owner | Lead time |
|---|---|---|---|
| 0.1 | Answers to the seven kickoff questions ([§Z](Docs/Open-Questions.md)) | Client | 3 days |
| 0.2 | **Full RBAC matrix for all 9 CRM + 5 portal roles** signed off | Client | 3 days |
| 0.3 | Meta Business Manager verification (GST cert + utility bill) | Client | 3–15 working days |
| 0.4 | Dedicated WhatsApp number — must NOT be on consumer WhatsApp | Client | 1 day |
| 0.5 | 12 WhatsApp templates drafted and submitted for approval | Loopify → Meta | 1–3 days each |
| 0.6 | TRAI DLT registration + SMS sender ID + template registration | Client | 5–15 working days |
| 0.7 | **App distribution decision + Play Console / MDM access** | Client | 2–15 working days |
| 0.8 | Product master — SKU, HSN, GST slab, UoM, MRP | Client | 2 days |
| 0.9 | Price lists per channel tier | Client | 2 days |
| 0.10 | Dealer + distributor master with hierarchy mapping | Client | 3 days |
| 0.11 | Brand kit — logo, colours, typography, tone | Client | 2 days |
| 0.12 | Domain, DNS access, email sending domain | Client | 1 day |
| 0.13 | Named client SPOC with decision authority + daily 20-min slot | Client | immediate |
| 0.14 | **Acceptance criteria authored for all 73 requirements** | Opus 5 + Nakul | 3 days |
| 0.15 | Repo ✅, Supabase (ap-south-1), Vercel, Sentry, CI, Expo project | Loopify | 1 day |

> **Gate:** if 0.1, 0.2, 0.8, 0.9 and 0.13 aren't complete by end of Week 1, the date is no longer defensible — and we say so in writing that day, not in Week 5.

---

## 5. The 6.5 weeks

Two tracks run in parallel from Week 3: **web** and **mobile**. Each week ends with a demoable exit criterion. Friday is client demo + UAT feedback, every week, no exceptions — weekly demos are what stop a long build from discovering a misunderstanding at the end.

### Week 1 — Contracts & the reference slice
*No features this week. This is the foundation everything else is generated from.*

| Day | Work | Model |
|---|---|---|
| D1 | Glossary, full ERD, **RBAC matrix → `Docs/RBAC.md`**, module inventory | Opus 5 + Nakul |
| D2 | Postgres schema + migrations, RLS policies, audit trigger, soft-delete convention, closure table | Opus 5 |
| D3 | `src/contracts/**` Zod schemas, generated DB types, service signatures, `/api/v1` contract for mobile, auth (email + OTP) | Opus 5 |
| D4 | Design system, shadcn setup, app shell, role-aware nav, data-table primitive, form primitives, all UI states, i18n scaffolding | Nakul + Sonnet 5 |
| D5 | CI with all gates, Vercel + Supabase envs, Sentry, **generated RBAC test matrix**, both seed profiles, **reference vertical slice: Leads** | Opus 5 + GPT 5.6 Sol |

**Exit:** schema frozen · CI green with the full RBAC matrix passing · Leads working on staging with RBAC + audit + timeline + its complete test suite · every other module now has a template.

### Week 2 — Sales Core
*The internal sales team can run their actual day on the system.*

REQ-101/103/105/106/107/108/109 (leads complete, web-form intake, scoring, dedupe + merge, won/lost) · REQ-301/302/304 (tasks, planner, MOMs) · REQ-006/305 (approval engine) · REQ-007 (notification engine; WhatsApp behind a mock) · REQ-202 (3-way pipeline) · REQ-1301/1302/1303 (RBAC + audit enforced across everything built so far)

**Exit:** a Sales Executive works a full day — leads arrive from a live website form, run through a planner, get a logged visit and MOM, and close won/lost — with a manager seeing only their own team's data, proven by the generated permission suite.

### Week 3 — Quote-to-Order & Channel · *mobile track opens*
*Money starts moving.*

**Web:** REQ-004/005 (product, SKU, HSN, tiered price lists) · REQ-203/204/205/206 (GST engine, instant quote, PDF, lifecycle) · REQ-201 (geo-scoped schemes auto-applied) · REQ-1101/1103/1104/1105/1109/1111 (dealer portal: OTP login, sales order, approval, dispatch status, agent management, promo visibility) · REQ-001 (channel hierarchy end-to-end)

**Mobile:** Expo project, auth against `/api/v1`, app shell, role-based navigation, offline-capable local store, internal distribution pipeline proven end-to-end on a real device

**Exit:** a real dealer logs in on a phone, sees tier pricing with the active Gujarat scheme applied, places an order · a sales exec issues a GST-correct PDF quote · a signed build installs on a real Android device.

### Week 4 — Service, Money & Communication · *mobile: field flows*
*The loop closes.*

**Web:** REQ-801..806 (complaints, SLA timers, QA routing, refund approval, warranty, replacement, ratings) · REQ-1106 (dealer ledger, NEFT/UPI/cheque) · REQ-501/502/503 (subsidy + farmer payment ledger) · REQ-601..605 (WhatsApp Cloud API live — 12 templates, send pipeline, inbound webhook, unified dashboard, consent records) · REQ-403

**Mobile:** REQ-701 (check-in/check-out with GPS + photo) · REQ-702 (background location + route history) · visit logging, task list, lead capture in the field, offline queue with sync

**Exit:** a farmer complaint routes dealer → QA → refund approval with a visible SLA, and WhatsApp confirms each step · a field exec logs a visit offline and it syncs on reconnect.

### Week 5 — Insight & the rest of scope · *mobile: manager*
REQ-901/902 (360° timeline, drop-off identification) · REQ-1001 (role dashboards) · REQ-1201..1211 (reports + exports) · REQ-401/402/1107 (rewards & gifting) · REQ-102/104 (Meta Lead Ads + Google Ads intake, if App Review has cleared) · REQ-1112 (consumer portal) · REQ-1002 (Hindi + Gujarati content loaded)

**Mobile:** REQ-703 (manager screens — team map, visit compliance, performance)

**Exit:** every committed requirement is functionally complete on staging.

### Week 6 — Hardening
*No new features after Wednesday. This is where quality is either present or absent.*

| Day | Work |
|---|---|
| D26–27 | Full scenario suites from [Testing.md §5](Docs/Testing.md) — data shapes, lifecycle, permissions, integration failures, environment, money |
| D28 | Performance at scale seed (500k+ rows), report query budgets, low-end Android profiling, 3G dealer-portal budget |
| D29 | Mutation testing pass, gap closure, RLS penetration testing, a11y (WCAG 2.2 AA) sweep, Gujarati typography at 360px |
| D30 | Security review, Sentry triage, error-state audit, manual checklist, **data migration dry run** |

### Week 6.5 — UAT & cutover
| Day | Work |
|---|---|
| D31 | Client UAT with real users — a real sales exec, a real dealer |
| D32 | UAT burn-down |
| D33 | Production data migration, cutover, training session, handover docs, 30-day support plan |

**Exit:** production live on the client's domain, real data migrated, field app distributed, UAT signed off, team trained.

---

## 6. Cadence & quality gates

**Daily**
- 09:30 — Nakul sets the day's contract: REQ-IDs, assigned model, paired test-author model. Written before any agent runs.
- One REQ-ID per branch, one PR per REQ-ID.
- CI runs on every push. **Merge is blocked on green, not on approval.**
- 17:00 — merge window. Nakul merges anything green whose Definition of Done is complete, and reviews only contract-layer changes.

**Nightly on `main`:** full Playwright suite · mutation testing · performance at scale · visual regression. **A red nightly stops new feature merges until green** — the rule that keeps a suite from rotting into decoration.

**Definition of Done** — 13 items, in [AGENTS.md §6](Docs/AGENTS.md). The first three matter most now: every acceptance criterion has a passing test · the tests were written by the paired model from the criteria, not from the code · scenario coverage applied.

**Weekly:** Friday 15:00 client demo on staging with realistic Gujarat data. Feedback becomes REQ rows, never verbal scope. Friday 17:00 retro into [Learning.md](Docs/Learning.md); risk register re-scored.

---

## 7. Risk register

| # | Risk | Impact | Mitigation | Owner |
|---|---|---|---|---|
| R1 | **Q9 resolves to two-way ERP sync** | +1–1.5 weeks; order/stock/ledger rebuild | Force the answer in Week 0. Largest remaining schedule risk | Client |
| R2 | **Play Store background-location review** exceeds the window | Field app undeliverable | Internal distribution — signed APK / Managed Play. Bypasses store review entirely ([ISS-011](Docs/Issues.md)) | Client + Nakul |
| R3 | **AI tests validate AI misunderstandings** | Green suite, broken product | Adversarial pairing + criteria-first + mutation testing ([ISS-012](Docs/Issues.md)) | Nakul |
| R4 | Meta/WhatsApp verification slips past Week 4 | REQ-601..604 unshippable | Started Day 1; built behind a mock provider so it's demoable regardless; SMS + email fallback | Client |
| R5 | The 5 undefined CRM roles stay undefined | Week 1 foundation blocked | No safe assumption exists. Escalate immediately if not answered by Day 3 | Client |
| R6 | Business rules answered late | Rework, guessed logic | Nothing `SPEC` enters a sprint; the register makes it visible daily | Client SPOC |
| R7 | Scope creep at weekly demos | Silent timeline loss | Every demo request becomes a REQ row with a tier before it becomes code | Nakul |
| R8 | **Schema mistake invisible to functional tests** | Rebuild in month 3 | Contract layer is the one thing still human-reviewed — ~2–3k lines ([ISS-013](Docs/Issues.md)) | Opus 5 + Nakul |
| R9 | Performance collapses at real data volume | Reports time out post-launch | `scale` seed profile in CI from Week 1; explicit query budgets ([ISS-014](Docs/Issues.md)) | GPT 5.6 Sol |
| R10 | Hindi/Gujarati content not supplied | Ships English-only | Keys wired Week 1; content is a named client deliverable, due Week 4 | Client |
| R11 | Four models drift into four architectures | Unmaintainable codebase | Frozen layers + reference slice + [AGENTS.md](Docs/AGENTS.md) | Nakul |
| R12 | DPDP exposure — farmer PII, employee tracking | Regulatory | ap-south-1, consent records, retention policy, PII scrubbing, employment policy basis | Nakul + client legal |
| R13 | Mobile track starves the web track | Both slip | Mobile is a dedicated model from Week 3 against a frozen `/api/v1`; the tracks don't share files | Nakul |

---

## 8. Practices adopted

| # | Practice | Status |
|---|---|---|
| 1 | Requirements register with REQ-IDs | ✅ [Requirements.md](Docs/Requirements.md) |
| 2 | Open questions with named owners | ✅ [Open-Questions.md](Docs/Open-Questions.md) |
| 3 | Issues log | ✅ [Issues.md](Docs/Issues.md) |
| 4 | Testing strategy | ✅ [Testing.md](Docs/Testing.md) |
| 5 | Acceptance criteria per requirement | 🔨 [Acceptance-Criteria.md](Docs/Acceptance-Criteria.md) — format set, authoring in Week 0 |
| 6 | ADR discipline | ✅ [Decisions.md](Docs/Decisions.md) |
| 7 | Private git repo, protected `main` | ✅ |
| 8 | `Docs/RBAC.md` — full role × module matrix | ⬜ Week 1 D1, blocked on Q32 |
| 9 | `Docs/Glossary.md` — domain terms | ⬜ Week 1 D1 |
| 10 | `Docs/Integrations.md` | ⬜ Week 1 |
| 11 | `Docs/Security.md` — RLS model, PII inventory, DPDP | ⬜ Week 2 |
| 12 | `Docs/Runbook.md` — envs, deploy, rollback, on-call | ⬜ Week 6 |
| 13 | `Docs/UAT.md` — client-signed acceptance per REQ-ID | ⬜ Week 5 |
| 14 | CI as a hard merge gate | ⬜ Week 1 D5 |
| 15 | Feature flags | ⬜ Week 1 |
| 16 | Two seed profiles (`demo`, `scale`) | ⬜ Week 1 D5 |
| 17 | Per-PR preview deploys | ⬜ Week 1 D5 |
| 18 | Mutation testing on business logic | ⬜ Week 2 |
| 19 | Generated RBAC test matrix | ⬜ Week 1 D5 |

---

## 9. Integration status — frontend ↔ backend

> **Living section.** Update it in the same pull request that connects or disconnects a screen. Last updated **30 December 2026**: the unit cost date on a subsidy, several files and RAR on a sales order, and a dealer's code (SUBS-027, DOC-002, CHNL-003; BE-064 to BE-067, §9.2), built on mocks to the backend's contract. 29 December: installation, with its GST, on a subsidised quotation and its order, from the subsidy calculation (QUOT-014, BE-062, §9.2), built on mocks to the backend's #334. Before that, **27 December 2026**: a **Print** menu for the Quotation Summary and Quotation A of Gujarat, Uttar Pradesh and Rajasthan, on a subsidy application and quotation (SUBS-024, BE-057, §9.2), and a section on each field item of a Rajasthan design (SUBS-025, BE-058), built to the backend's #319, #320 and #321 and checked on the test box on 27 December. The farmer's existing PVC as a table on a Rajasthan design (SUBS-026, BE-059), built on mocks to #324. Before that, **25 December 2026**: a sales order takes Word and Excel files (DOC-002, BE-056, #314 and #315), checked on the test box. The same day, the backend checked a quotation made from a subsidy application on the test box (SUBS-023, BE-054 and BE-055, §9.2), and both are in production since the same day (#310). Before that, **24 December 2026**: it is saved with its subsidy. The same day, a subsidy design with an item sold in packs loads (SUBS-023, BE-054, §9.2); it needs the backend's #307 too. Before that, **22 December 2026**: **Create quotation** on a subsidy application (SUBS-023), on the backend's BE-053 (#304) since the same day. Before that, **21 December 2026**: the backend's #293 (FS-109) and #294 (FS-110) are merged into `integration`, and staging's API serves both. FS-110's contract was checked against staging's `/openapi.json`; the screens stay in §9.2 until they are walked there with a real login. The dispatch report gained an Office filter and searched Product and Dealer filters. Before that, **20 December 2026**: the client's 19 Dec answers (FS-110, parts A to E), built on mocks to the backend's PR #294 (§9.2). Earlier the same day, a dealer's own quotation (QUOT-019) and the staff who look after a partner (CHNL-012), FS-109, built on mocks to the backend's PR #293 (§9.2). Before that, **15 December 2026**: BOQ templates (SUBS-020, SUBS-021, FS-108, backend #288): head office keeps named product lists per system in Subsidy masters, and "Start from template" fills the calculator's lines on the calculator, Start a subsidy application and a quotation's subsidy step, on mocks to the handover; the dev API now serves #280 and #288, so the app's update check (APP-017) and the website (SITE-001…012) leave `unbuiltHandlers`, which is empty. Before that, **8 December 2026**: the backend's December client items (#280, merged into `integration` on 8 December; the dev API doesn't serve it yet) built on the frontend to their handovers, with mocks: the order PDF at every stage with an internal copy and points on the order (FS-095, FS-091, FS-104), the dealer rating in Dealer Performance (FS-103), marketing item pictures (MKT-007, FS-100), Reports to (ADMN-010, FS-099), the deposit per state (ADMN-011, FS-102), the price list choice (QUOT-018, FS-098), the partner confirming a won lead (LEAD-021, FS-105), the visits and km report (RPT-007, FS-106) and team targets (TGT-003, FS-107); the app's update check was checked against FS-101. Also on 8 December, a partner's own stock and invoices (CHNL-009…011) connected to the backend's BE-046 (#275), with what a partner holds shown beside each line it records; the stock import from Excel (MSTR-020, FS-093); and the MD/CEO row on sales-order limits, with Accounts first in a sales order's approval (FS-094, #278). Before that, **3 December 2026**: a partner's own stock and invoices (CHNL-009…011), built on mocks while BE-046 was open, and the Android app's update check (APP-017), mocked until BE-048 (§9.2). Before that, **13 November 2026**: installation and fittings charges on quotations and orders (QUOT-016, FS-088) and the industrial order approval ladder (APPR-003, FS-089), both on the real backend's contract. Before that, **5 November 2026**: Download Excel on 24 more lists (APP-012); team and role filters on the reports (RPT-006), and the setup check (ADMN-009). Before that, **4 November 2026**: the org chart (ADMN-008); and **17 October 2026**: sales orders (#34) and approval limits (#35) merged into `integration`. The demo walk's fixes connect the dashboard to the backend's real shape (RPT-001), fix the customer link's PDF path, and pick up crops and land (BE-003) and the end of win probability (BE-004). The backend pick-ups follow: lead list sorting (BE-001), the territory levels a lead may sit in (BE-005), names on assignment events (BE-006), "Awaiting approval" in quotation lists, and one call to find a quotation's order (BE-019). Then notifications and messages connect to the backend (BE-009, BE-010): nothing on screen is mocked against a live backend any more, and `partial` mocking mocks nothing. Backend #49 and #50 are picked up: the Area filter on the lead list, the salesperson's reason in the approvals inbox, and finding a dealer by its contact person. Tasks follow (TASK-001…008): My day, Team, a lead's tasks and minutes, editing, and All tasks with an Excel export. Then the Dispatch queue (DISP-001); the Accounts queue waits on BE-022. Complaints follow (CMPL-001…005): the list and its queue, raising and editing a draft, submit, the manager's check, the QC verdict, cancel and delete. Then the rest of complaints (CMPL-006…009): files, the remedy with refunds in the approvals inbox, the targets, the export, and the complaints on a lead and an order; complaint types move to the admin masters. Then direct orders (SO-005) and the lead, quotation and order exports. Then editing and deleting a lead, and the duplicates queue with merge (LEAD-010…012). Then lead QR codes and the public enquiry page (LEAD-013, LEAD-014). Then the subsidy calculator (SUBS-002, SUBS-003), then subsidy applications (SUBS-004…008): starting one from a lead, the worklist, stages, documents, the PIMS sheet and cancel; a lead's application waits on a `lead_id` filter (BE-023). Then the subsidy reports (SUBS-009…011): ageing, stages and supply. Then the subsidy masters and state schemes (SUBS-012…014): each scheme's tables revised from a date, its matrices, what a new state's scheme still lacks, and setting one up. Then the product master (MSTR-004…006), so the client can add products, their tax and their prices before quoting: the categories and units it offers wait on BE-024. Then the go-live fixes from the 10 Oct staging walk (PR #109): route guards for pages outside a user's menu (APP-006), partner users without scores or duplicate review, stalled approval steps from `approval.steps[].stalled`, the inquiry numbers in timeline payloads, the whole-number score, and land in hectares (`land_hectares`, FS-052) on the lead forms. Then the Excel import (PR #111; MSTR-007, FS-062, `/imports`): rates into a draft price list, and items into a quotation or order. Price lists by sale type (MSTR-008, FS-061) come with it, with `sales_type` on price previews. Built to the backend's contract and not yet checked on staging. Then Channel partners (PR #112; CHNL-001…005, `/partners`): the list with its export, a partner's page, adding a distributor or a dealer or sub-dealer under one, edit, close and reopen, and the partner Excel import. Staff only for now; also not yet checked on staging. Then documents on records (PR #113; DOC-001…003, `/documents`, FS-050): a Documents card on the lead (with everything made from it), the quotation and the order, and on each dispatch; attach, open through a ten-minute link, and remove. Also not yet checked on staging; BE-025 asks for the type list by record. Then amending an approved order (SO-007, FS-036, `POST /orders/{id}/amend`): staff take an approved order with nothing shipped back to draft under its number, with a reason; a banner shows the total it was approved at, and the old chain is titled "Approval before the amend". Not yet checked on staging. Then the import polish (MSTR-013, 17 Oct): **Download the template** in every import, upload refusals on the file, sheet and column-names row, and **Import from Excel** beside **New price list**, which starts a draft and opens its import. Then payments (ACCT-002…005, 17 Oct): the order's Payments card and instalments, recording a payment, Operations → Receipts, and the dealer ledger and credit standing, with My ledger for partner users. Built to `payments-contract.md` and not yet checked on staging. Then marketing material (MKT-002…004, 17 Oct): ordering from the catalogue with both shares, the District Manager's approval, the marketing team's dispatch and catalogue. Built to `marketing-material-contract.md`; the role grants wait on BE-028. Then campaigns (MKT-005, MKT-006, 17 Oct): the list and summary for Marketing, and a campaign on leads and QR codes. Built to `campaigns.md`. Then stock (MSTR-014…016, 17 Oct): the stock list, the ledger, recording stock, and the warehouses; then the order side (DISP-003): Order to, availability per line, and the dispatch's warehouse. Then warranty (SO-009, CMPL-011, MSTR-017, 17 Oct): the order's Warranty card, the chip on complaint lines, and Masters → Warranty periods. Built to `warranty.md`; only categories that already have a period can be given one until the category list lands (BE-024). Then the seller GSTINs and their LUTs (MSTR-018, 18 Oct), the first part of export and sample orders (`export-sample-orders-contract.md`). Then export and sample orders themselves (SO-010, 18 Oct): Export and Sample on the order form, Export on quotations, the preview's tax treatment, and the tax, country, LUT and free sample on their pages. Then tasks for dealers (TASK-009, 18 Oct): a Dealers group in New task, and a dealer's own Tasks page while `tasks_for_dealers` is on. Then holidays in Masters (MSTR-019) and complaint escalation (CMPL-012, 18 Oct). Then the customer record (LEAD-016…018, 18 Oct): Sales → Customers to find one by name, mobile or area, a customer's page with its leads, quotations, orders and timeline, Edit and consent, and the Customer link on a lead. Then ratings (RATE-001…004, 18 Oct): rating an installation, a shipped product or a closed complaint's service, the Ratings page with the low ones and the summary, and the dealer rating on a partner and in a partner user's ledger. Then the farmers' portal (FARM-001…003, 18 Oct): off by default; a farmer signs in by mobile and sees their own orders with dispatches, quotations, complaints and enquiries, switches their consent, and rates an installation or a service. Then the team map and a day's route (TRK-001, TRK-002, 18 Oct): where the field team was last seen, refreshed every minute, and one person's path, stops, visits and duty on any day, on Leaflet and OpenStreetMap. Then visits on the web (TRK-003…005, 18 Oct): check in at a lead, a dealer or a place with the browser's location and the consent first, photos, check out with an outcome, and My visits; the location permission header now allows this site. Then tracking settings and the view log (TRK-006, TRK-007, 18 Oct): the policy in force, a new version from a date, and who looked at whose location. Then the in-app assistant (BOT-001, BOT-002, 18 Oct): the Ctrl+K search finds actions the user may take and, from 3 characters, leads, customers, quotations, orders and complaints by number, mobile or name; Overview → Help lists everything the user may do. Then a consolidated order (SO-011, 18 Oct): Place order on a dealer's quotation offers the dealer's other accepted quotations, and one order is made of all those ticked; which of them are already on an order waits on BE-029. Then the dealer portal walk (APP-008, 18 Oct): a dealer, a distributor and a sub-dealer walked every screen. The mock now scopes their leads, orders, complaints and dashboard to their own, as the backend does; no screen changed its calls. Then sub-dealers from the portal (CHNL-002, 21 Oct, decided by the client on 20 Oct): a dealer adds its own sub-dealers and a distributor its dealers, under Channel partners, which now opens to partner users who may view partners. Then the phone's device token (TRK-009, 25 Oct, BE-032 from #206): the Android app uploads the route with a token of its own, so points go up while the app is closed.

**How the two sides meet.** The browser calls `/api/v1` on the app's own origin; `next.config.ts` forwards it to `API_PROXY_TARGET`. Every call goes through `apiRequest` (`src/lib/api/client.ts`): Zod-validated responses, `x-request-id` / `x-data-id`, `Idempotency-Key` on mutations, one refresh-and-retry on a 401. The backend's contract is `backend/docs/api/*.md` (generated) and the dev API's `/openapi.json`. `NEXT_PUBLIC_API_MOCKING=partial` sends everything to the dev API except the modules listed in `unbuiltHandlers` (`src/mocks/handlers/index.ts`).

### 9.1 Connected to the real backend

| Area | Data IDs | Endpoints |
|---|---|---|
| People (Admin → Users & roles) — the list with search, type, role and status filters and an Excel export; a person's sign-in state, role, office or partner and territories; add a staff member with a temporary password or a partner user; edit; set a temporary password, sign out everywhere, unlock; hand a leaver's leads and tasks over in batches, deactivate or reactivate, delete | ADMN-001…006 | `/users*`, `GET /lookups/roles`, `GET /org-units` |
| Download Excel, with Download CSV beside it, on 24 more lists — products, tax rates, price lists and a list's rates, seller GSTINs, customers, stock, the stock ledger, warehouses, receipts, warranty periods, offices, territories, holidays, dealer applications, campaigns, schemes and their credits, the points history, gift requests, earning rules, gifts, subsidy schemes, ratings; each with the filters on screen | APP-012 | `GET <list>/export?format=` on each (FS-081) |
| Setup check (Dashboard, administrators) — what is set up wrong: field staff in an office with no area, area roles with no area, staff with no manager one level up, staff on the System office, partners with no area; each with its count, why it matters and who to fix. And the user form's `office_has_no_area` refusal | ADMN-009 | `GET /users/setup-check`; `422 office_has_no_area` on `POST /users`, `PATCH /users/{id}` (FS-082) |
| Company settings (Admin → Company settings) — every setting the backend lists, drawn from its kind (a choice, a whole number in its range, role codes, four rising bands), in sections for orders, complaints, dealers and customers; the replacement approval chain kept in order; several saved at once (PR #148) | ADMN-007 | `GET`/`PATCH /settings` |
| Org chart (Overview → Org chart) — whom I report to, nearest first, and everyone below me as a tree with counts by role; someone below me (`?user=`); the whole company for a `users.view` global holder (`?view=company`) | ADMN-008 | `GET /users/org-chart` |
| Change your password; the forced change while a temporary password is in force (any `403 password_change_required` switches to it) | AUTH-007 | `POST /auth/password`, `must_change_password` on `GET /auth/me` |
| Email preferences (account menu → Email) — unseen updates and the morning summary on or off, shown only while `email_available` is true | AUTH-008 | `PUT /me/email-preferences`, `email_preferences` and `email_available` on `GET /auth/me` |
| Sign-in, session, refresh, sign-out | AUTH-001…006 | `/auth/login`, `/auth/otp/*`, `/auth/refresh`, `/auth/logout`, `/auth/me` |
| Lead list — cursor paging in the URL, stage / source / type / area filters, search, sorting by customer or value (BE-001); the Area pill drills from districts to talukas, with lead counts | LEAD-001 | `GET /leads?territory_id=`, `GET /leads/areas` |
| New lead — territory picker (district, taluka or village: BE-005), crops and land, admin lookups, safe retries, field errors | LEAD-002 | `POST /leads`, `GET /lookups/territories?levels=` |
| Lead page — the real record and possible duplicates | LEAD-003 | `GET /leads/{id}` |
| Lead count — sidebar badge and Sales tab, exact | LEAD-004 | `GET /leads/stats` |
| Lookups — sources, irrigation systems, lost reasons, territories | MSTR-002 | `/lookups/*`, `/territories` |
| Lead history and notes — the Activity card on the lead page; assignments name the people (BE-006) | LEAD-005, LEAD-006 | `GET /leads/{id}/timeline`, `POST /leads/{id}/notes` |
| Stage change and reopen — Update stage menu, lost reason, won and reopen dialogs; a dormant lead's banner, reopened to where it stood or marked lost (PR #139) | LEAD-007 | `POST /leads/{id}/transition`, `POST /leads/{id}/reopen`, `dormant_from_stage` |
| Assign owner and channel partner | LEAD-008 | `POST /leads/{id}/assign`, `GET /leads/assignees`, `GET /lookups/partners` |
| Channel partners (Channel → Channel partners) — the list with search, type, status and parent filters and an Excel export; a partner's page; add a distributor, or a dealer or sub-dealer under one; correct; close and reopen; import from Excel; the GST record's names for a GSTIN (CHNL-006, PR #132) | CHNL-001…006 | `GET/POST /partners`, `GET /partners/export`, `GET/PATCH /partners/{id}`, `POST /partners/{id}/close`, `/reopen`, `/imports` with `kind=partners`, `GET /gstin/{gstin}` |
| Dealer applications (Channel partners → Dealer applications) — the list, start one with its link, fill it in for the applicant, submit, a new link, withdraw, and decide (approve under a distributor with a code, return or reject) (PR #145) | CHNL-007 | `/dealer-applications`, `…/submit`, `…/withdraw`, `…/link`, `…/decision`, `/documents` (`dealer_application`) |
| The dealer applicant's page (`/dealer-apply/<token>`, public) — verify the mobile by WhatsApp code, fill in the firm's details with Check GSTIN, upload and remove documents, submit; a returned one's remark (PR #146) | CHNL-008 | `/public/dealer-apply/{token}`, `…/verify`, `…/verify/check`, `…/gstin/{gstin}`, `…/documents`, `…/submit` |
| Quotations list — the Quotations page and a lead's quotations; drafts waiting on a manager read "Awaiting approval" | QUOT-001 | `GET /quotations` |
| Quotation detail — the document as printed, with its notices | QUOT-002 | `GET /quotations/{id}` |
| Open a quotation's PDF | QUOT-003 | `GET /quotations/{id}/pdf` |
| Quotation builder — a new draft from a lead, editing a draft's header and items | QUOT-004 | `POST /quotations`, `PATCH /quotations/{id}`, `PUT /quotations/{id}/lines` |
| Subsidised quotation — Subsidised in the builder for a subsidised lead; the subsidy step (the calculator for the lead's scheme and system, then the farmer's category) and the Subsidy card on the quotation with the full calculation (PR #141; not go-live) | QUOT-014 | `PUT /quotations/{id}/subsidy`, `GET /quotations/{id}/subsidy/calculation` |
| Subsidised order — Place order on an accepted subsidised quotation makes a subsidised order with its subsidy; the order's Subsidy card (material, scheme, farmer, leads) and editing a draft's amounts (PR #142; not go-live) | SO-008 | `POST /orders` (`order_type: subsidised`), `PUT /orders/{id}/subsidy` |
| Subsidised order typed in — Subsidised on New order for staff, with the leads (1 to 50, the first the order's lead), the material, the subsidy and the farmer payable; adding and removing a draft's leads (PR #143; not go-live) | SO-008 | `POST /orders` (`order_type: subsidised`, `subsidy`), `PUT /orders/{id}/subsidy` |
| Subsidy completion — a subsidised order's payable as the farmer's share; a file's Dispatched on and stage 7's supply date taken from it; the six subsidy bells opening the file; Sprinkler areas between table steps (PR #144; not go-live) | SUBS-006, SUBS-002, NOTIF-001, SO-008 | `GET /orders/{id}` `payable`, `GET /subsidy-applications` `dispatched_on`, `GET /notifications` subsidy kinds, `POST /subsidy/calculate` |
| Live pricing while items are entered | QUOT-005 | `POST /pricing/quote-lines` |
| Product picker | MSTR-003 | `GET /products` |
| Send a quotation | QUOT-006 | `POST /quotations/{id}/send` |
| Ask for discount approval | QUOT-007 | `POST /quotations/{id}/request-approval` |
| Record the customer's answer | QUOT-008 | `POST /quotations/{id}/transition` |
| Revise, and versions | QUOT-009 | `POST /quotations/{id}/revise`, `GET /quotations/{id}/versions` |
| A quotation's history | QUOT-010 | `GET /quotations/{id}/timeline` |
| Delete a draft | QUOT-011 | `DELETE /quotations/{id}` |
| The customer's quotation page `/q/{token}` (no sign-in) | QUOT-012 | `GET /public/q/{token}`, `GET /public/q/{token}/pdf` |
| Approvals inbox — quotation discounts and sales orders, the salesperson's reason for asking, approve or reject with a reason, sidebar count | APPR-001 | `GET /approvals/pending`, `POST /approvals/steps/{id}/decision` |
| Tasks — My day (overdue on top, then the day by time), Team (due, done, overdue per person), a person's day, a lead's tasks and meetings; new task, done, cancel, reopen | TASK-001…005 | `GET /planner`, `GET /planner/team`, `GET /tasks?lead_id=`, `POST /tasks`, `GET /tasks/assignees`, `GET /lookups/meeting-types`, `POST /tasks/{id}/complete`, `/cancel`, `/reopen` |
| Sales orders list — status, whom it waits on, how much has shipped; filters and "only mine" in the URL; Area (the territory tree, each with everything under it) and, for staff, Office (with the offices under it), also on the export | SO-001 | `GET /orders` (`territory_id`, `owner_org_unit_id`), `GET /lookups/territories?parent_id=`, `GET /org-units` |
| The Accounts queue — submitted orders whose next step is Accounts' payment check, each sent to Approvals; its Excel; the sidebar badge from the order counts (BE-022) | ACCT-001 | `GET /orders?waiting_on=account_manager`, `GET /orders/stats`, `GET /orders/export` |
| Tasks — edit or reassign; meeting minutes with action items on a lead, and one set on its own page from "From meeting minutes" (PR #138); All tasks with filters and Excel export (the first list export, through `apiDownload`) | TASK-006…008 | `PATCH /tasks/{id}`, `GET /minutes?lead_id=`, `GET /minutes/{id}`, `POST /minutes`, `GET /tasks` filters, `GET /tasks/export` |
| Sales orders list — status, whom it waits on, how much has shipped; filters and "only mine" in the URL | SO-001 | `GET /orders` |
| Order page — lines with sent, short and open; the approval chain; notices; history; PDF | SO-002 | `GET /orders/{id}`, `GET /orders/{id}/timeline`, `GET /orders/{id}/pdf` |
| Place an order from an accepted quotation, or open the live order that carries it (BE-019); a draft's delivery, terms and remarks; delete a never-submitted draft | SO-003 | `POST /orders`, `GET /orders?quotation_id=`, `PATCH /orders/{id}`, `DELETE /orders/{id}` |
| A consolidated order — Place order on a dealer's quotation lists the dealer's other accepted, current quotations to tick; one draft is made of them all, the dealer as party when they span several leads; a quotation already on an order is unticked and marked; a mismatch names the field | SO-011 | `GET /quotations?status=accepted&partner_id=`, `POST /orders` with several `quotation_ids` |
| Submit for approval (again, after a return); cancel with a reason | SO-004 | `POST /orders/{id}/submit`, `POST /orders/{id}/cancel` |
| Amend an approved order: back to draft under its number, with a reason, before anything ships or is paid; the approved total in a banner; the type fixed after | SO-007 | `POST /orders/{id}/amend` |
| Dashboard — key figures, pipeline by stage, lead sources, the next follow-ups, in the backend's shape (decimal strings); area by irrigation system and orders against target (`area_by_system`, `targets_by_month`, FS-052; PR #128, not yet checked on staging) | RPT-001 | `GET /dashboard/overview` |
| Dashboard — key figures, pipeline by stage, lead sources, the next follow-ups, in the backend's shape (decimal strings) | RPT-001 | `GET /dashboard/overview` |
| Schemes (Channel → Schemes) — the list with status, type and search; a scheme's terms and who it's for; create and edit, a used scheme only its end date; switch off and on; a period scheme's standing; credits, a dealer's own or staff's by partner (PR #155; target names wait on BE-027) | SCHM-001…004 | `GET`/`POST /schemes`, `GET`/`PATCH /schemes/{id}`, `GET /schemes/{id}/standing`, `GET /scheme-entitlements` |
| Scheme benefits on an order — a draft's preview (discounts and credits submit would take off, points or a credit earned on delivery, To pay), and after submit the benefits applied or reversed with To pay | SCHM-005 | `GET /orders/{id}/schemes`, `benefits` and `payable` on `GET /orders/{id}` |
| Reward points — a balance and its history (a manager or Admin looks up a dealer's), the gifts with Ask for it for dealers and their requests, the gift desk (mark sent, refuse), earning rules, point value and limit, gifts and adjustments for Admin; points on a dealer's draft order, taken off To pay at submit | RWD-001…004 | `/rewards/*`, `/gifts`, `/reward-rules`, `/reward-settings`, `/orders/{id}/reward-redemption` |
| Payments — an order's Payments card (to pay, received, balance, instalments with the overdue one, its receipts), Record payment spread over a dealer's orders, planning up to five instalments; Operations → Receipts with a dealer filter, voided on request, Put the rest on orders and Void; a dealer's ledger and credit standing on its partner page, and My ledger for partner users | ACCT-002…005 | `POST /payments`, `GET /payments`, `GET /payments/{id}`, `/payments/{id}/allocations`, `/payments/{id}/void`, `PUT /orders/{id}/payment-schedule`, `GET /partners/{id}/ledger`, `GET /partners/{id}/credit` |
| Marketing material (Channel → Marketing material) — the catalogue with Add and quantities, the basket's value, company and dealer shares, staff ordering for a dealer or the office; orders by Mine, To approve, To send and All with their Excel; an order's dialog with Approve, Refuse, Cancel and Record dispatch from `can`; the catalogue for the marketing team (add, change, switch off) | MKT-002…004 | `GET`/`POST /marketing-materials`, `PATCH /marketing-materials/{id}`, `GET`/`POST /marketing-orders`, `/marketing-orders/export`, `/marketing-orders/{id}`, `/approve`, `/reject`, `/cancel`, `/dispatch` |
| Campaigns (Channel → Campaigns) — the list with leads and cost, filters in the URL; a campaign's summary (leads, won, lost, open, sales, cost per lead and win); add, change, switch off, delete or switch off instead; a campaign on a lead (picker, name, list filter) and on a QR code | MKT-005, MKT-006 | `GET`/`POST /campaigns`, `GET`/`PATCH`/`DELETE /campaigns/{id}`, `campaign_id` on `/leads` and `/lead-qr-codes` |
| Stock (Operations → Stock) — on hand, committed and available by warehouse and product, short in red, filters; the ledger of every movement; Record stock (received or a correction) for Dispatch; Warehouses for Admin (add, change, default, switch off) | MSTR-014…016 | `GET /stock`, `GET`/`POST /stock/movements`, `GET`/`POST /warehouses`, `PATCH /warehouses/{id}` |
| Stock import from Excel (Operations → Stock, for those who record stock) — a sheet of what came in (each row a receipt) or a count of what a warehouse holds (each row that differs an adjustment); the warehouse, a reference and the count date; "412 changes, 37 unchanged, 51 go down", the falls first in red, the question naming the warehouse and date; a stock change since the check sends it back to checking; the done screen opens the ledger on that warehouse | MSTR-020 | `POST /imports` (`kind=stock`), `POST /imports/{id}/check` (`options.warehouse_id`, `stock_mode`, `reference`, `as_of`), `POST /imports/{id}/commit`, `GET /imports/template?kind=stock` |
| Stock on orders — Order to on the order form for staff, availability per line (short in amber, never blocking), the order's warehouse and each open line's stock on the order page, and Left from on a dispatch (stock out, back on void) | DISP-003 | `GET /stock/availability`, `warehouse_id` on `POST`/`PATCH /orders` and `POST /orders/{id}/dispatches` |
| Tasks for dealers — a Dealers group in New task's For while `tasks_for_dealers` is on, and a dealer's own Tasks page (To do and Done, Done only) shown only while the backend serves it | TASK-009 | `GET /tasks/assignees?include_partners=true`, `GET /tasks?assigned_to=me`, `POST /tasks/{id}/complete` |
| Holidays (Masters → Holidays) — a year's holidays, add one ahead, remove one still ahead | MSTR-019 | `GET /holidays?year=`, `POST /holidays`, `DELETE /holidays/{day}` |
| Complaint escalation — "Response/Resolution target missed" on the complaint with when it was escalated, the `complaint.escalated` history line and the `complaint_escalated` bell kind | CMPL-012 | `response_escalated_at`, `resolution_escalated_at` on `GET /complaints/{id}`; the `complaint_escalation` setting |
| The customer record — Sales → Customers (search by name or mobile from three characters, an area filter), a customer's page (leads with source and campaign, quotations, orders, the timeline across them), Edit and Record/Withdraw consent for staff with leads edit, and the Customer link on a lead | LEAD-016…018 | `GET /customers?q=&territory_id=`, `GET /customers/{id}`, `GET /customers/{id}/timeline`, `PATCH /customers/{id}`, `customer_id` on a lead |
| Ratings — the Ratings card on a shipped order (installation, each shipped product) and a closed complaint (service) with 1 to 5 stars and a comment; Service → Ratings with kind and 1-or-2-star filters and the summary by dealer, product or kind; the dealer rating on a partner's page and in a partner user's ledger | RATE-001…004 | `POST /ratings`, `GET /ratings`, `GET /ratings/summary`, `GET /partners/{id}/dealer-rating` |
| The farmers' portal (`/portal`) — a farmer signs in by mobile and OTP and sees their orders with dispatches, quotations (with their link), complaints and enquiries; consent; rating an installation or a service; a farmer in the staff app is sent to the portal; the setting's cost warning | FARM-001…003 | `GET /portal/me`, `PATCH /portal/me`, `GET /portal/enquiries`, `/portal/quotations`, `/portal/orders`, `/portal/complaints`, `GET` and `POST /portal/ratings` |
| Team map (`/team-map`) and route of a day (`/team-map/{person}?date=`) — each person's state, last seen, battery, open visit and a faked location, in words and on the map, every minute; a day's path, stops, visits, duty, distance and points left out | TRK-001, TRK-002 | `GET /tracking/team/latest`, `GET /tracking/users/{id}/route?date=` |
| Visits (`/visits`) — check in at a lead, dealer or place with the browser's location (consent first), the open visit with up to three photos and check-out with an outcome, and the day's visits | TRK-003…005 | `GET /me/tracking-config`, `POST /tracking/consent`, `POST /visits`, `POST /visits/{id}/check-out`, `POST /visits/{id}/photos`, `GET /visits/{id}/photos/{photo_id}`, `GET /visits?user_id=me&date=`, `GET /visits/{id}` |
| Duty in the Android app (`/duty`, app only) — go on and off duty, the native tracker started with the server's duty id, and points uploaded natively in batches with the phone's device token | TRK-008, TRK-009 | `POST /tracking/duty/start`, `POST /tracking/duty/end`, `GET /me/tracking-config` (`on_duty`, intervals), `POST /tracking/device-token`; `POST /locations/batch` from the app's Kotlin code |
| Tracking settings (`/tracking-settings`) — the policy in force in words, a new version from a date (masters edit), and who looked at whose route, visits or the team map (Admin and MD) | TRK-006, TRK-007 | `GET /tracking/policy`, `PUT /tracking/policy`, `GET /tracking/view-log?subject_user_id=` |
| Search and help — the Ctrl+K menu with Actions (a starter set before typing) and Records from 3 characters, opening each on its page; Overview → Help (`/help`) with every action by module and a filter | BOT-001, BOT-002 | `GET /assistant?q=&limit=8`, `GET /assistant/actions` |
| Warranty — a Warranty card on a shipped order for those who see orders and dispatches (each line's status from its latest-ending dispatch, each dispatch's period from its DC date, the complaints on the product); a warranty chip on each complaint line (in or out, until when, from the dispatch or the supply date); Masters → Warranty periods (the default and each listed category, set from tomorrow, closing the one in force) | SO-009, CMPL-011, MSTR-017 | `GET /orders/{id}/warranty`, `warranty` on complaint lines, `GET`/`POST /warranty-terms` |
| Seller GSTINs (Products & prices → Seller GSTINs) — our registrations with their LUTs by financial year, Current and On a document; Add LUT and remove one not in use for `products.edit`; a warning on a registration with no LUT for today | MSTR-018 | `GET /seller-gstins`, `POST /seller-gstins/{id}/luts`, `DELETE /seller-gstins/{id}/luts/{lut_id}` |
| Export and sample orders — Export and Sample on the order form for staff (the buyer's country, no GSTIN; a free or charged sample within the limit), Export on a new quotation, the preview's tax treatment, the tax, country, LUT and "Free sample" on the order and quotation pages, and export quotations making export orders | SO-010 | `export_country`, `tax_treatment`, `lut_arn`, `sample_pricing` on `/orders` and `/quotations`; `tax_treatment` on `POST /pricing/quote-lines` |
| Reports (Admin → Reports) — a card per report the user may open (403s hidden), each with its window, areas, person and grouping in the URL, a table with totals, figures the user may not see as a dash, the sale setting used, and the same rows as Excel; a lead's 360° tiles and the leads on its mobile (PR #149) | RPT-002, RPT-003 | `GET /reports/{lead-conversion,salesperson-performance,lost-leads,follow-ups,dealer-performance,campaign-performance,territory-performance,complaints}`, `GET /leads/{id}/360` |
| Sales forecast and insights (Reports) — the open pipeline weighted by each stage's win rate, by person, territory or source and by month, with the rates shown and "not enough history" said rather than zeros; plain sentences about the window against the one before, each linking its report | RPT-004, RPT-005 | `GET /reports/sales-forecast`, `GET /reports/insights` |
| Team and role filters (Reports) — **Team** (a person and everyone below them on the org chart) and **Roles** on every report that takes a person, the forecast and insights included; salesperson performance lists every team member with role and office, zeros too | RPT-006 | `team_of`, `roles` on `GET /reports/*` (FS-082) |
| Targets (Sales → Targets) — your month's four measures against their targets, live; a card per person below you, with or without a target, and their total; Set targets for those you may set, with the month's history; a past month closed except to administrators (PR #150) | TGT-001, TGT-002 | `GET /targets/achievement`, `GET /targets`, `PUT /targets` |
| Record a dispatch, void one, close the rest short | DISP-002 | `POST /orders/{id}/dispatches`, `POST /dispatches/{id}/void`, `POST /orders/{id}/close-short` |
| Dispatch queue — approved orders to ship (Record a dispatch opens the order with the form open) and the dispatch log by day | DISP-001 | `GET /orders?status=approved,partially_dispatched`, `GET /dispatches` |
| Complaints — the list (filters, counts, "Waiting on me"), raise and edit a draft with its products, submit, the manager's check (approve to QC or return, severity, owner), the QC verdict, cancel, delete, the history | CMPL-001…005 | `GET /complaints`, `/complaints/stats`, `POST /complaints`, `PATCH /complaints/{id}`, `PUT …/lines`, `…/submit`, `…/check`, `…/assignees`, `…/qc`, `…/cancel`, `DELETE /complaints/{id}`, `…/timeline` |
| Complaints — reopen a closed or QC-rejected complaint with a reason, "Reopened N times" (PR #136) | CMPL-010 | `POST /complaints/{id}/reopen` |
| Complaints — photos and documents (upload, thumbnails, remove), the remedy (a refund through the managers and Accounts in the Approvals inbox, a replacement order, or none; withdraw), the response and resolution targets (admin), the Excel export, a lead's and an order's complaints | CMPL-006…009, APPR-001 | `…/attachments`, `…/attachments/{id}`, `…/remedy`, `…/remedy/withdraw`, `GET/POST /complaint-sla-policies`, `/complaints/export`, `/approvals/pending` (refund rows) |
| Documents on records — a Documents card on the lead (with everything made from it, each naming its record), the quotation and the order, and on each dispatch; attach with a type and a name for Other (a sales order also takes Word and Excel, BE-056), open through a ten-minute link (HEIC, Word and Excel as a download), remove | DOC-001…003 | `GET/POST /documents`, `GET /leads/{id}/documents`, `GET /documents/types`, `GET /documents/{id}/link`, `DELETE /documents/{id}` |
| Sales orders — a direct order typed in line by line (from a qualified lead, or afresh with the place of supply), editing a draft's items and header; Download Excel on the lead, quotation and order lists | SO-005, SO-006, LEAD-009, QUOT-013 | `POST /orders` with `lines`, `PUT /orders/{id}/lines`, `PATCH /orders/{id}` (party, type), `POST /pricing/quote-lines`, `GET /orders/export`, `/leads/export`, `/quotations/export` |
| Leads — edit a lead's own fields, delete (leads.delete), the possible-duplicates queue: dismiss a pair or merge one lead into the other | LEAD-010…012 | `PATCH`/`DELETE /leads/{id}`, `GET /leads/duplicates`, `POST /leads/duplicates/{linkId}/dismiss`, `POST /leads/{id}/merge` |
| Dealership enquiries — `inquiry_type: dealership`, won straight from qualified; the winning answer's dealer application link, shown once with Copy and Share on WhatsApp (FS-053, PR #132) | LEAD-015 | `POST /leads/{id}/transition` |
| Lead QR codes (make, download to print, copy the link, rename, re-point, switch off) and the public enquiry page `/enquiry` (with or without a code; mobile checked with a WhatsApp code) | LEAD-013, LEAD-014 | `GET`/`POST /lead-qr-codes`, `PATCH /lead-qr-codes/{id}`, `GET /public/lead-form`, `GET /public/territories`, `POST /public/leads/verify`, `POST /public/leads` |
| Subsidy calculator — Drip, Mini Sprinkler and Sprinkler shaped by the scheme's config: crop blocks with crop and inter-crop, area, spacing and field-unit lines; the head unit; installation, sump, a group's area and the nozzle; each scheme's own inputs from its config (CG, RJ, UP and AP: set size, spacing label, filters, existing equipment, AP's guided cost and fittings amount; PR #140); the backend's blocks, unit cost, eight categories and warnings, recalculated as the designer types | SUBS-002, SUBS-003 | `POST /subsidy/calculate`, `GET /subsidy/config`, `GET /subsidy/crops`, `GET /subsidy/categories` |
| Subsidy applications — start from a subsidised lead (the calculator plus the farmer's category), the worklist with status, stage and search and its Excel export, the application with its stored figures and calculation, stages recorded from the scheme's stage list, cancel, the document checklist with uploads, the PIMS sheet, and the lead's application card | SUBS-004…008 | `/subsidy-applications*`, `/subsidy-stages` |
| Subsidy applications — reopen a closed file with a reason (`subsidy.approve`); the document checklist under Subsidy masters → Documents (PR #137) | SUBS-015, SUBS-007 | `POST /subsidy-applications/{id}/reopen`, `GET /subsidy-document-types` |
| Dealer commission and TOD (subsidy stage 18) — on a fully paid application the co-ordinator records the fittings and the commission is worked out at the rate in force; Accounts approves (never their own), returns or cancels with a remark, and records the payment (Operations → Dealer commissions, with Excel); the admin adds rates by scheme, system, partner type or partner, from a date | SUBS-016, SUBS-017, SUBS-018 | `/subsidy-applications/{id}/commission*`, `/dealer-commissions*`, `/commission-rates` |
| Subsidy reports — the client's six ageing figures per application (filters, paging), applications and money by stage, supplied and not supplied by district; each downloads as Excel | SUBS-009…011 | `GET /subsidy-reports/{ageing,stages,supply}` and their `/export` |
| Masters (Admin → Masters) — the lists behind the pickers (lead sources, irrigation systems, lost reasons, crops, meeting types, complaint types): add a row, switch one off or on; and the lead score's weights, caps and bands (PR #134; sort order and quality wait on BE-026) | MSTR-001, MSTR-009, MSTR-010 | `POST /lookups/{list}`, `PATCH /lookups/{list}/{id}`, `GET`/`PATCH /lookups/scoring` |
| Offices (Masters → Offices) — the office tree, open, closed or all, with each office's place, territory, level and people; add, rename, move, re-cover, close (refused while people work from it) and reopen (PR #135) | MSTR-011 | `GET`/`POST /org-units`, `GET`/`PATCH /org-units/{id}`, `POST /org-units/{id}/close`, `/reopen` |
| Territories (Masters → Territories) — the state, district, taluka and village tree by level, search and drill-down; add one under the level above, rename it, set its code (a state's code locks once a lead is numbered) (PR #147) | MSTR-012 | `GET /territories`, `POST /territories`, `PATCH /territories/{id}` |
| Subsidy masters and schemes — per scheme: categories, parameters, component rates and crop spacings revised or added from a date; unit-cost and quantity matrices copied and pasted as grids; a scheme's readiness with each gap linked to its table, stage rename, switch off, a new state's scheme and linking a scheme to its state; the calculator's scheme picker | SUBS-012…014 | `/subsidy-masters/{kind}`, `/revisions`, `/matrices`, `/subsidy-schemes*` |
| Approval limits — order value and discount per role, company-wide and per territory; administrators change one level at a time. A sales order's ladder ends with the MD/CEO, who approves only orders above the Regional Manager's limit and alone may have none (FS-094); Accounts approves a sales order first | APPR-002 | `GET /approvals/thresholds`, `PUT /approvals/thresholds` |
| A partner's own stock and invoices (CHNL-009…011) — **My stock** (stock, movements with their unit, record a sale or correction with what is held beside each line) and **My invoices** (add with its file, search, void, Download Excel) for partner users; a read-only **Stock and invoices** card on a partner's page for staff and its distributor. A refusal lands on its line (`lines.N.qty`, `lines.N.product_id`), and a retry after a `409` goes with a new key | CHNL-009, CHNL-010, CHNL-011 | `/partner-stock`, `/partner-stock/movements`, `/partner-invoices`, `/partner-invoices/{id}/void`, their exports, `POST /documents` with `record_type=partner_invoice` |
| Notification bell — the unread count polled with `limit=1`, the latest read when it opens, links to leads, quotations and sales orders; mark one or all read | NOTIF-001, NOTIF-002 | `GET /notifications`, `POST /notifications/read` |
| Staff messages — conversations, the thread, send with a linked lead, the directory, read up to the newest message shown (`up_to`); a colleague who has left stays readable; one conversation read on its own, so an empty one names its colleague after a reload (BE-021, PR #131); group chats: make a group, each sender named, group info with add, leave, and for the manager rename and remove (MSG-006, FS-048, PR #133) | MSG-001…006 | `/conversations*`, `/conversations/groups`, `/conversations/{id}/members`, `/staff-directory` |

**Permissions follow the backend's module codes** (`backend/docs/architecture/RBAC.md` §6): orders are `sales_orders`, dispatch is `dispatch`, and there is no `approvals` module — whoever holds `sales_orders.approve` or `quotations.approve` sees Approvals. Before this, the frontend asked for `orders` and `approvals`, so on the real backend Sales orders and Approvals would have stayed hidden.

LEAD-005…008, QUOT-001…012, APPR-001…002, TASK-001…008, SO-001…004, DISP-001…002, CMPL-001…005, NOTIF-001…002, MSG-001…006, SUBS-002…014 and MSTR-003 are built on the backend's contract and tested against the mock backend, which follows its rules. They go to the dev API in `partial` mode but have **not yet been checked there by hand** — do that before they reach staging.

**`/leads/summary` is gone.** It was a guessed contract the backend never served. The count first moved to `GET /leads?limit=1&include_total=true` (PR #8), then to `GET /leads/stats` (PR #18). The stats are not a one-to-one replacement:
| Products & prices — the catalogue (search, category, block and status filters, add, correct, switch off; stand-in figures shown per field), each product's HSN code from a date, GST slabs by HSN code, price lists (new, copy, fill a draft's rates, publish with or without every product priced, close from a date). Categories and units come from the catalogue until BE-024 | MSTR-004, MSTR-005, MSTR-006 | `GET/POST /products`, `GET/PATCH /products/{id}`, `GET/PUT /products/{id}/hsn`, `GET /tax-rates`, `PUT /tax-rates/{hsn}`, `GET/POST /price-lists`, `GET/PATCH /price-lists/{id}`, `GET/PUT /price-lists/{id}/items`, `POST /price-lists/{id}/publish` |
| Excel import with column matching — rates into a draft price list (replace or merge), items into a quotation or order; upload, match, check, import good rows only or all | MSTR-007 | `POST /imports`, `POST /imports/{id}/check`, `POST /imports/{id}/commit`, `DELETE /imports/{id}` |
| Import polish — **Download the template** in every import, upload refusals on the file, sheet and column-names row, and **Import from Excel** beside **New price list** (a draft, then its import, opened by `?import=rates`) | MSTR-013 | `GET /imports/template`, `POST /imports`, `POST /price-lists` |
| Price lists by sale type — the field, the filter and the label; the quotation's sale type and the order's type on price previews | MSTR-008 | `sales_type` on `GET/POST /price-lists` and `POST /pricing/quote-lines` |
| A GST slab per item and freight on commercial and industrial quotations and orders — the dropdown, the freight, the totals, the "Changed from" mark, "GST changed on n lines" on approvals, and the slabs setting | QUOT-015 | `GET /pricing/gst-slabs`; `gst_slab` and `freight` on `POST /pricing/quote-lines`, `POST /quotations`, `PUT /quotations/{id}/lines`, `POST /orders`, `PUT /orders/{id}/lines`; `gst_changed_lines` on `/approvals/pending`; the `slabs` kind on `/settings` |
| The backend's answers to BE-023 to BE-030 — a lead's subsidy application, the product form's category and unit pickers, scheme target names and category targets, document types by record, Masters order, quality and kind, quotations free to order, and the dealers' tasks switch | SUBS-005, MSTR-004, SCHM-002, DOC-001, MSTR-009, SO-011, TASK-009 | `lead_id` on `GET /subsidy-applications`; `GET /lookups/product-categories`, `/lookups/uoms`; `name` on scheme targets; `record_type` on `GET /documents/types`; `sort_order`, `quality`, `kind` on `/lookups/{list}`; `orderable` on `GET /quotations`; `features` on `GET /auth/me` |

| Old `/leads/summary` (guessed) | `GET /leads/stats` (real) |
|---|---|
| `total` | `total` — exact, never capped |
| `byStatus` | `by_stage` — the backend's nine stages |
| `bySource`, `byType` | not served |
| `followUpsDueToday` | not served — the backend records no follow-up date yet |
| — | `by_priority`, `unassigned` (new) |

### 9.2 Still mocked — the backend serves them now, the frontend connects next

- **A complaint's PDF** (CMPL-013, 21 Oct): **Download PDF** on a complaint, built to the shape asked in BE-031 (`pdf_state`, `GET /complaints/{id}/pdf`). The dev API lists `GET /complaints/{id}/pdf` since its #280 deploy (seen 15 Dec); the button shows once `pdf_state` arrives on a complaint. Check it on a real complaint next.

- **Print a state's sheets** (SUBS-024, 27 Dec): **Print** on a GGRC, UP or RJ subsidy application, and on a quotation with a subsidy under one of them, saves the Quotation Summary, Quotation A or both as a PDF (`GET /subsidy-applications/{id}/subsidy-quotation.pdf`, `GET /quotations/{id}/subsidy-quotation.pdf`, BE-057, #319 to #321). Staff only. The backend checked it on the test box on 27 Dec. **Next:** the production release.
- **The section of a Rajasthan field item** (SUBS-025, 27 Dec): Water carrier, Water distribution or Other, sent as `section` on the line (BE-058, #321). The backend checked it on the test box on 27 Dec. **Next:** the production release.
- **The farmer's existing PVC** (SUBS-026, 27 Dec): a table of size, metres and rate on a Rajasthan design, sent as `existing_pvc` (BE-059, #324). The backend checked it on the test box on 28 Dec, and it is in production since #332.
- **Installation on a subsidised quotation** (QUOT-014, 29 Dec): the quotation and the order made from it show the calculation's installation at 5 % GST, "From the subsidy calculation" (BE-062, #334). The builder says its total is without it, as the preview never has it. **The backend goes out first**, with migration 115. **Next:** the test box, from a Gujarat drip application with an installation rate to the order.
- **The unit cost date** (SUBS-027, 30 Dec): the calculator, the application form and the subsidy step choose the government's table by its date (BE-066, #341). **Several files and RAR** on a sales order (DOC-002; BE-065, BE-067, #340), and **a dealer's code** staff can correct (CHNL-003; BE-064, #339). Built on mocks; to check on the test box.
- **A quotation from a subsidy application** (SUBS-023, 22 Dec): **Create quotation** on an application opens the builder with the application's items, then the subsidy step with its design and category. The backend shipped BE-053 (`GET /subsidy-applications/{id}/calculation-request`, #304) and checked the flow on the test box on 22 Dec. On production, a design with a pipe sold by 6 metres didn't load (BE-054): the screens now send `rates_only` when they read a rate. The backend checked it on the test box on 25 Dec, with a pack size of 6. **BE-055** (24 Dec): the save sends `subsidy_application_id`, so the quotation has its subsidy at once and the subsidy step opens only when it can't be calculated. **The backend goes out first:** an older one refuses the field with a 422; the screen then says so and saves without it on the next try. The backend checked it on the test box on 25 Dec, from **Create quotation** to sent. **Next:** the production release.

- **The client's 19 Dec answers** (FS-110, 20 Dec; backend PR #294, merged into `integration` and deployed to staging on 21 Dec, handover `client-answers-19-dec.md`): built on mocks to the handover and the generated API docs (the spec it names, `FS-110-client-answers-19-dec.md`, wasn't in any branch). On 21 Dec every field the frontend reads was checked against staging's `/openapi.json`, and matches. **Next:** walk each part on staging with a real login, then move it to §9.1.
  - Part A: GGRC lines from the price list, read-only rate and unit, and the rate-lock refusals (QUOT-014, SUBS-002, SUBS-005).
  - Part B: only an administrator changes who looks after a partner; the named officer's contact-only edit; a dealer's quotations and orders kept to its named staff (`not_dealer_employee`) (CHNL-012, QUOT-019).
  - Part C: the leaver handover keeps dealers' leads with the dealer (`dealer_leads`, optional `to_user_id`) (ADMN-006).
  - Part D: the commission % on the lead (`commission_pct` on `PATCH /leads/{id}`), transportation, the typed %, payable-from, Payable now (`?due=true`), and the dealer's My commissions (`GET /dealer-commissions/mine`) (LEAD-010, SUBS-016, SUBS-017, SUBS-022).
  - Part E: the dispatch report (`GET /reports/dispatches`, with `product_id`, `category_id`, `partner_id`, `org_unit_id` and `order_type`) (RPT-008).

- **Dealer quotations and who looks after a partner** (QUOT-019, CHNL-012, 20 Dec; FS-109, backend PR #293, BE-039 and BE-040): **New quotation** with no lead for a dealer buying stock (`POST /quotations` with `partner_id`, `buyer` on quotations and list rows, `?buyer=`, the order refusals `buyer_mixed`, `buyer_not_you`, `partner_closed`), and **Looked after by** on partners (`employees`, `employee_ids`, `GET /partners?employee_id=`, `GET /lookups/partners?mine=true`, `GET /staff-directory`). Built on mocks. #293 merged into `integration` on 20 Dec, and staging's API serves it (`employees` and `you_look_after` on partners). **Next:** walk a dealer's quotation and Looked after by on staging with a real login, then move them to §9.1.

- **BOQ templates** (SUBS-020, SUBS-021, 15 Dec; FS-108, backend #288, handover `boq-templates.md` rev 3): **Subsidy masters → BOQ templates** for `masters.edit` (the list, Show retired, the editor with Head unit and Field unit rows, reorder, retire and restore), and **Start from a BOQ template** above the calculator's lines on the calculator (the chosen scheme's state), Start a subsidy application (the lead's area) and a subsidised quotation's subsidy step (`quotation_id`). Lines now send `product_id`, and a line's rate takes four decimals. Built on mocks; the dev API serves all six endpoints (seen in `/openapi.json` on 15 Dec), so they are connected in `partial` mode but not yet checked signed in.

- **The Android app's update check** (APP-017, 3 Dec, PR #274): the launch check, the update banner, the version in the menu, the bell entry and "Update to continue", built to the shape asked in BE-048 (`GET /app/android/latest`). The backend shipped it in #280 (FS-101), and the frontend was checked against its handover on 8 Dec: no release, `503` and `429` never block. The dev API serves it since its #280 deploy (seen 15 Dec), so it left `unbuiltHandlers` on 15 Dec; not yet checked with a real release.

- **The backend's December client items** (#280, 8 Dec, PR #282): built to the handovers in `backend/docs/handover/`, on mocks. The dev API serves #280 since its redeploy (its endpoints and fields are in `/openapi.json` on 15 Dec); not yet walked signed in on a real backend. New wire fields are optional, so an older backend reads as before.
  - Orders: a PDF at every stage, the internal copy, and expected or earned points (FS-095, FS-091, FS-104).
  - Reports: the dealer rating in Dealer Performance (FS-103), and Visits and km (RPT-007, FS-106).
  - Marketing item pictures (MKT-007, FS-100); Reports to on a staff member (ADMN-010, FS-099); the deposit per state (ADMN-011, FS-102).
  - The price list choice on quotations and orders (QUOT-018, FS-098).
  - The partner confirming a won lead (LEAD-021, FS-105).
  - Team targets: Team, Roles and By team (TGT-003, FS-107).

- **The public website** (SITE-001…013, 4 Dec; the client's sheet *Customer relationship app flow*): the front page at `/`, sign-in with any mobile (`purpose: website`), a newcomer's name and place, the signed-in pages under `/portal`, a farmer's complaint, request and feedback, and **Admin → Public website** with uploads, reorder and SEO. Built to the shape asked in BE-049 (content, `/website/*`, `/public/site`, `/portal/site`), BE-050 (sign-in for any number, `POST /portal/profile`) and BE-051 (`/portal/complaints`, `/portal/enquiries`, `/portal/feedback`). The backend shipped it as FS-096 and FS-097 in #280; on 8 Dec it was aligned to those handovers (PR #284).
  On 15 Dec the test box (`polysil-test.pranayx.tech`, built as staging) serves the front page against the real API, whose `/public/site` returns the site's content; its handlers left `unbuiltHandlers` that day. Not yet walked signed in end to end.

A module built before its endpoints exist goes on `unbuiltHandlers` in `src/mocks/handlers/index.ts` until it is connected; today it is empty (APP-017 and the website left it on 15 Dec).

Picked up from the backend's finished asks: crops and land on a lead (BE-003: the new-lead form, the lead page and the list), win probability and weekly activity removed (BE-004), quotation numbers with links in a lead's history (BE-017), sorting on `GET /leads` (BE-001), the territory levels filter (BE-005), names on assignment events (BE-006), `awaiting_approval` on quotation list rows, and the `quotation_id` filter on `GET /orders` (BE-019); from #49, `request_remark` on approval rows and partner search by contact person; from #50, `GET /leads/areas` and the `territory_id` list filter. Nothing the backend marked done is left to pick up. Order events in a lead's history need the order's id and number from the backend (BE-020).

### 9.3 Served by the backend, not yet built on the frontend

Measured on 13 October 2026: 183 of the backend's 379 endpoints have no frontend yet. The build order for all of them is [plan-13oct-2026.md](plan-13oct-2026.md), and the full list is in [Frontend-Handover.md §12](Frontend-Handover.md). The table below keeps the earlier notes.

| Area | Endpoints | Contract | Order |
|---|---|---|---|
| A **consolidated** order from several quotations on leads of one dealer (choosing several quotations at once) | `POST /orders` with several `quotation_ids` | `backend/docs/api/orders.md` | **1** |
| The subsidy masters: categories, parameters, component rates, crop spacings, and the unit-cost and quantity matrices, with their revisions | `/subsidy-masters/*` | `subsidy-reports-and-masters.md` | **2** |
| Territories (admin); offices are in Masters (PR #135), partners in PR #112 | `/territories` | `backend/docs/api/*.md` | 6 |


Tasks and complaints reached `integration` in #25 (BE-011), with `GET /leads/stats` gaining `by_source`, `by_inquiry_type`, `follow_ups_due_today` and `follow_ups_overdue` (BE-007) — the dashboard's source breakdown and follow-up tiles can use them once it is connected (BE-008).

### 9.4 Asked of the backend

Every open ask — sorting, a follow-up date, crops and land, win probability, territory levels, names in assignment events, stats by source, the dashboard, notifications and messages endpoints, the dev API — is a task with a checkbox in **[`docs/Backend-Tasks.md`](../../docs/Backend-Tasks.md)** (BE-001…). The backend developer ticks it and writes the commit and any notes there; the frontend reads it after each merge.

### 9.5 Housekeeping

- Dependabot PRs #13–#17 target `integration`. Three are major upgrades — ESLint 10, `@vitest/browser` 5, jsdom 30 — and need a look before they merge.
- PR #11, `integration` → `staging`, is open for the staging check ([Environments.md](Environments.md)).
- Consider generating the Zod contracts from `/openapi.json`, as the backend handover suggests, so a contract change fails the type check rather than a screen.

---

*Next revision after: side-by-side comparison with Loopify's internal week plan + client answers to [§Z](Docs/Open-Questions.md).*
