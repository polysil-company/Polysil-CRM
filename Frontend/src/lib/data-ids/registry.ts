/**
 * Data ID registry — the shared vocabulary between frontend and backend.
 *
 * A Data ID names ONE functionality: an API operation, a screen action, or a
 * cross-cutting capability. The identical ID is used by the backend for the
 * matching endpoint, so any log line, error or bug report can be traced to a
 * single functionality on both sides in seconds.
 *
 * Where a Data ID appears:
 *  - `x-data-id` header on every API request (the backend logs it too)
 *  - every log line written through `@/lib/logger`
 *  - error references shown to users: "LEAD-001 · 3f2a9c1e-…"
 *  - test names:        describe("[LEAD-001] …")
 *  - changelog entries: `dataIds: [LEAD-001]`
 *  - branches/commits:  `feature/LEAD-001-leads-table`, `feat(LEAD-001): …`
 *
 * Rules (full version in Docs/Data-IDs.md):
 *  1. Register the ID here BEFORE writing the feature or integration.
 *  2. IDs are never reused or renumbered. Retired IDs stay, marked "deprecated".
 *  3. Format is DOMAIN-NNN, where DOMAIN is a key of `DATA_ID_DOMAINS`.
 */

export const DATA_ID_PATTERN = /^([A-Z]{2,6})-(\d{3})$/;

export const DATA_ID_DOMAINS = {
  APP: "Application shell, navigation, theming, route transitions",
  OBS: "Observability — logging, API tracing, error reporting",
  DS: "Design system — tokens and component library",
  AUTH: "Authentication, session and permissions",
  LEAD: "Lead generation and management",
  QUOT: "Quotations",
  SO: "Sales orders",
  APPR: "Approvals — amount-based auto-escalation",
  CMPL: "Complaints and QA review",
  DOC: "Documents on records — purchase orders, payment slips, invoices, photos",
  TASK: "Tasks and daily work",
  CHNL: "Channel partners — distributor, dealer, sub-dealer",
  TGT: "Sales targets and achievement",
  MKT: "Marketing and promotional offers",
  SCHM: "Schemes",
  RWD: "Reward points — balances, gifts, rules and points on an order",
  MSTR: "Masters — products, stock, price lists, territories",
  RPT: "Reports and dashboards",
  SUBS: "Subsidy forms and case status",
  ACCT: "Accounts — payments, ledgers, financial approval queue",
  DISP: "Dispatch — stock, dispatch and delivery queue",
  ADMN: "Administration — users, roles, thresholds, handover",
  NOTIF: "Notifications — in-app bell, WhatsApp and email templates and history",
  MSG: "Messages — direct conversations between staff",
  BOT: "AI assistant",
  FARM: "The farmers' portal — a customer's own record, consent and ratings",
  TRK: "Field tracking — duty, locations, visits, the team map and routes",
  RATE: "Ratings — customers' and dealers' feedback, and the dealer rating",
  SITE: "Public website",
  REPO: "Repository tooling — changelog, lint rules, git hooks, CI",
} as const;

export type DataIdDomain = keyof typeof DATA_ID_DOMAINS;

/** Who implements the functionality. `shared` = frontend UI + backend endpoint. */
export type DataIdOwner = "frontend" | "backend" | "shared";

/**
 * Lifecycle of a functionality.
 * - planned:     registered, not started
 * - in-progress: being built
 * - mocked:      frontend complete against MSW mocks, waiting for the real endpoint
 * - integrated:  running against the real backend in staging
 * - deprecated:  retired; the ID must not be reused
 */
export type DataIdStatus = "planned" | "in-progress" | "mocked" | "integrated" | "deprecated";

export interface DataIdDefinition {
  readonly domain: DataIdDomain;
  readonly title: string;
  readonly owner: DataIdOwner;
  readonly status: DataIdStatus;
  /** Backend operations in `METHOD /path` form, when the functionality calls the API. */
  readonly endpoints?: readonly string[];
  readonly notes?: string;
}

export const DATA_IDS = {
  "APP-001": {
    domain: "APP",
    title: "App shell — sidebar, header, role-filtered navigation, command menu",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-002": {
    domain: "APP",
    title: "Theme — light, dark and system preference",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-003": {
    domain: "APP",
    title: "Route transitions, page skeletons and route-level error boundaries",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-004": {
    domain: "APP",
    title: "Mock scenarios for previewing loading, empty, error and contract states",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-005": {
    domain: "APP",
    title: "Collapsible desktop sidebar and page titles in the top bar",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-006": {
    domain: "APP",
    title: "Route guards — a page the user may not open shows access denied, not the page",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-007": {
    domain: "APP",
    title: "Release menu — a deployment shows and opens only the screens it releases",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-008": {
    domain: "APP",
    title:
      "Partner portal — what a dealer, distributor or sub-dealer sees: their own leads and dashboard, and no staff screens",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-009": {
    domain: "APP",
    title: "Fixes from the live test of 22–23 Oct — the frontend's share of Live-Test-Report.md",
    owner: "frontend",
    status: "in-progress",
  },
  "APP-010": {
    domain: "APP",
    title:
      "Polysil's logo everywhere: sign-in, sidebar, portal, public pages, browser tab, Android icon and splash",
    owner: "frontend",
    status: "in-progress",
    notes:
      "From the logo on the quotation PDFs (backend/worker/templates/assets/polysil-logo.png); mobile/scripts/make-brand-assets.mjs redraws every size.",
  },
  "APP-011": {
    domain: "APP",
    title: "Downloads as Excel, CSV or PDF — every list's file in CSV too, and a report as PDF",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /…/export?format=", "GET /reports/{name}?format="],
    notes:
      "FS-077. A list asked for PDF is 422 format_not_available; a busy PDF maker is 503 busy.",
  },
  "APP-012": {
    domain: "APP",
    title: "Downloads on 24 more lists — masters, stock, payments, schemes, rewards and the rest",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /products/export", "GET /stock/export", "GET /{list}/export"],
    notes:
      "FS-081. The same Download Excel button and filters as the list; more than 5,000 rows is 422 export_too_large.",
  },
  "APP-013": {
    domain: "APP",
    title:
      "The software's name, Polysil Sarthi · Your Digital Business Partner, and the client's vision on sign-in",
    owner: "frontend",
    status: "in-progress",
    notes:
      "Client ask, 13 Nov 2026. src/lib/brand.ts holds the words; the Android launcher reads Polysil Sarthi too.",
  },
  "APP-014": {
    domain: "APP",
    title: "A nudge on Schemes and Rewards in the menu: a passing light, and the gift opening",
    owner: "frontend",
    status: "in-progress",
    notes:
      "Client ask, 3 Dec 2026. Every 7 seconds while not on that page; paused on hover, off under reduced motion.",
  },
  "APP-015": {
    domain: "APP",
    title: "The app's panes keep their scrolling: nothing bounces past the end of the page",
    owner: "frontend",
    status: "in-progress",
    notes:
      "Client report, 3 Dec 2026: the dashboard and menu scrolled on into empty space on a desktop.",
  },
  "APP-016": {
    domain: "APP",
    title:
      "Downloads in the Android app: Download Excel and every exported report save to the phone",
    owner: "frontend",
    status: "in-progress",
    notes:
      "Client report, 3 Dec 2026: export did nothing in the app. The page hands the file to the app, which saves it to Downloads and offers to open or share it.",
  },
  "APP-017": {
    domain: "APP",
    title:
      "Android app updates: a check on launch, an update banner, the version in the menu, and a required update when a release says so (`GET /app/android/latest`)",
    owner: "shared",
    status: "in-progress",
    notes:
      "Client ask, 3 Dec 2026. BE-048 serves the latest release; the app downloads it only when the user taps Install, never during a duty.",
  },
  "OBS-001": {
    domain: "OBS",
    title: "Logger utility with runtime log level",
    owner: "frontend",
    status: "in-progress",
  },
  "OBS-002": {
    domain: "OBS",
    title: "API client — request IDs, error normalisation, response contract validation",
    owner: "shared",
    status: "in-progress",
    notes: "Backend must accept x-request-id / x-data-id headers and log them.",
  },
  "DS-001": {
    domain: "DS",
    title: "Design tokens (src/styles/tokens.css) and component library",
    owner: "frontend",
    status: "in-progress",
  },
  "AUTH-001": {
    domain: "AUTH",
    title: "Mobile sign-in with a one-time code — channel partners",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /auth/otp/request", "POST /auth/otp/verify"],
    notes: "Contract: backend/docs/api/auth.md. Also owns the /api/v1 same-origin rewrite.",
  },
  "AUTH-002": {
    domain: "AUTH",
    title: "Current session — user, role, organisation unit, partner and permissions",
    owner: "shared",
    status: "mocked",
    endpoints: ["GET /auth/me"],
  },
  "AUTH-003": {
    domain: "AUTH",
    title: "Email and password sign-in — Polysil staff",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /auth/login"],
  },
  "AUTH-004": {
    domain: "AUTH",
    title: "Keep signed in — rotate the access token with the refresh cookie",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /auth/refresh"],
  },
  "AUTH-005": {
    domain: "AUTH",
    title: "Sign out",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /auth/logout"],
  },
  "AUTH-006": {
    domain: "AUTH",
    title: "Signed-in routing — sign-in redirects, return path and session end",
    owner: "frontend",
    status: "in-progress",
  },
  "AUTH-007": {
    domain: "AUTH",
    title: "Change your own password — forced while a temporary password is in force",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /auth/password"],
  },
  "AUTH-008": {
    domain: "AUTH",
    title: "Email preferences — unseen updates and the morning summary by email",
    owner: "shared",
    status: "in-progress",
    endpoints: ["PUT /me/email-preferences"],
    notes: "FS-078. Shown only while `email_available` on GET /auth/me is true.",
  },
  "LEAD-001": {
    domain: "LEAD",
    title: "List leads with filters, sorting and pagination",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads", "GET /leads/areas"],
    notes:
      "Connected to the dev API: cursor paging with include_total; sorting by customer or value since BE-001 (a sort change starts from the first page); the Area filter (state, district, taluka; at most 20) since backend #50.",
  },
  "LEAD-002": {
    domain: "LEAD",
    title: "Create lead",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /leads"],
    notes: "Connected to the dev API. Duplicates are flagged on the new lead, never refused.",
  },
  "LEAD-003": {
    domain: "LEAD",
    title: "Lead detail",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads/{leadId}"],
    notes: "Connected to the dev API.",
  },
  "LEAD-004": {
    domain: "LEAD",
    title: "Lead stats — navigation badge and sales tab",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads/stats"],
    notes:
      "Connected to the dev API. An exact count, by stage and priority, with the unassigned total; the badge and the tab show the total.",
  },
  "LEAD-005": {
    domain: "LEAD",
    title: "Lead timeline — the lead's history, newest first",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads/{leadId}/timeline"],
    notes: "Cursor-paged; includes the events of leads merged into this one.",
  },
  "LEAD-006": {
    domain: "LEAD",
    title: "Add a note to a lead",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /leads/{leadId}/notes"],
    notes: "The note becomes a timeline entry and bumps the lead's last activity.",
  },
  "LEAD-007": {
    domain: "LEAD",
    title: "Move a lead's stage — contact, qualify, mark lost, reopen",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /leads/{leadId}/transition", "POST /leads/{leadId}/reopen"],
    notes:
      "Quoted and negotiation are reached through a quotation; won needs an accepted quotation. Lost needs a lost reason.",
  },
  "LEAD-008": {
    domain: "LEAD",
    title: "Assign a lead — owner and channel partner",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /leads/{leadId}/assign", "GET /leads/assignees", "GET /lookups/partners"],
    notes:
      "Only what changed is sent. Owners come from GET /leads/assignees, which is empty for roles that may not set one; a closed lead cannot be reassigned.",
  },
  "LEAD-009": {
    domain: "LEAD",
    title: "Export the lead list to Excel",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads/export"],
    notes: "The list's filters, every page, up to 5,000 rows (422 export_too_large beyond).",
  },
  "LEAD-010": {
    domain: "LEAD",
    title: "Edit a lead's own fields",
    owner: "shared",
    status: "in-progress",
    endpoints: ["PATCH /leads/{leadId}"],
    notes: "Only what changes. A closed lead (won, lost, merged) is 422 stage_terminal.",
  },
  "LEAD-011": {
    domain: "LEAD",
    title: "Delete a lead",
    owner: "shared",
    status: "in-progress",
    endpoints: ["DELETE /leads/{leadId}"],
    notes: "Soft delete, leads.delete only; its pending duplicate pairs close.",
  },
  "LEAD-012": {
    domain: "LEAD",
    title: "Duplicate review — dismiss a pair, or merge one lead into the other",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /leads/duplicates",
      "POST /leads/duplicates/{linkId}/dismiss",
      "POST /leads/{leadId}/merge",
    ],
    notes: "Neither lead may be won, lost or merged (merge_terminal); never into itself.",
  },
  "LEAD-013": {
    domain: "LEAD",
    title: "Lead QR codes — make, print, rename or switch off",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /lead-qr-codes", "POST /lead-qr-codes", "PATCH /lead-qr-codes/{qrId}"],
    notes:
      "The code and its URL never change, so printed codes keep working. The QR is drawn here.",
  },
  "LEAD-014": {
    domain: "LEAD",
    title: "The public enquiry page — /enquiry, with or without a QR code",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /public/lead-form",
      "GET /public/territories",
      "POST /public/leads/verify",
      "POST /public/leads",
    ],
    notes:
      "No sign-in. The mobile is checked with a six-digit WhatsApp code before the lead is made.",
  },
  "LEAD-015": {
    domain: "LEAD",
    title: "Dealership enquiries — won from qualified, starting a dealer application",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /leads/{id}/transition"],
    notes: "FS-053: `inquiry_type: dealership`; the winning answer carries `dealer_application`.",
  },
  "LEAD-016": {
    domain: "LEAD",
    title: "Customers — find one by name or mobile, with an area filter (`GET /customers`)",
    owner: "shared",
    status: "in-progress",
  },
  "LEAD-017": {
    domain: "LEAD",
    title:
      "A customer's page — details, its leads, quotations and orders, and the timeline across them (`GET /customers/{id}`, `/timeline`)",
    owner: "shared",
    status: "in-progress",
  },
  "LEAD-018": {
    domain: "LEAD",
    title:
      "Edit a customer and record or withdraw consent — staff with leads edit (`PATCH /customers/{id}`)",
    owner: "shared",
    status: "in-progress",
  },
  "LEAD-019": {
    domain: "LEAD",
    title: "Deleted leads — the list of soft-deleted leads, for leads.delete holders",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads?deleted=true", "GET /leads/export?deleted=true"],
    notes: "Restore on each row is LEAD-020 (BE-033).",
  },
  "LEAD-020": {
    domain: "LEAD",
    title:
      "Restore a deleted lead, and say when and by whom it was deleted (`POST /leads/{id}/restore`)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /leads/{id}/restore"],
    notes:
      "BE-033, FS-073. On Deleted leads, for people who may delete and edit leads. The owner is kept; the duplicate check runs again.",
  },
  "LEAD-021": {
    domain: "LEAD",
    title:
      "A partner confirms a won lead — staff ask, the dealer or distributor confirms or says not won",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /leads/{id}/win-confirmation",
      "DELETE /leads/{id}/win-request",
      "GET /leads?win_pending=true",
    ],
    notes:
      "FS-105. A partner's lead marked won by staff (stage change, accepted quotation or subsidy application) waits for the partner. Lost, delete and merge wait too.",
  },
  "RPT-001": {
    domain: "RPT",
    title: "Dashboard overview — KPIs, pipeline, follow-ups, area by system, targets",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /dashboard/overview"],
    notes:
      "The backend's shape since BE-008: snake_case, every figure a decimal string. Area by system and targets by month since FS-052.",
  },
  "QUOT-001": {
    domain: "QUOT",
    title: "Quotations list — the Quotations page and a lead's quotations",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /quotations"],
    notes: "Cursor paging with include_total; current versions only unless asked.",
  },
  "QUOT-002": {
    domain: "QUOT",
    title: "Quotation detail — the document as the backend prints it",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /quotations/{quotationId}"],
    notes: "Every figure comes from the backend; the screen never computes a total.",
  },
  "QUOT-003": {
    domain: "QUOT",
    title: "Open a quotation's PDF",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /quotations/{quotationId}/pdf"],
    notes: "A signed URL valid for ten minutes, opened in a new tab; never fetched with the token.",
  },
  "QUOT-004": {
    domain: "QUOT",
    title: "Quotation builder — create and edit a draft",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /quotations",
      "PATCH /quotations/{quotationId}",
      "PUT /quotations/{quotationId}/lines",
    ],
    notes:
      "Saves what the preview priced; 409 rate_changed names the lines whose rate or slab moved, and the builder re-prices.",
  },
  "QUOT-005": {
    domain: "QUOT",
    title: "Live pricing — the quotation preview",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /pricing/quote-lines"],
    notes: "Stores nothing; called on every change, debounced. Every printed figure comes back.",
  },
  "QUOT-006": {
    domain: "QUOT",
    title: "Send a quotation — number it, share the link, render the PDF",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /quotations/{quotationId}/send"],
    notes:
      "Sends only when discount.send_gate allows; WhatsApp waits for the PDF. The lead moves to quoted.",
  },
  "QUOT-007": {
    domain: "QUOT",
    title: "Ask a manager to approve a quotation's discount",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /quotations/{quotationId}/request-approval"],
    notes: "Any save or delete of the draft cancels a pending request.",
  },
  "QUOT-008": {
    domain: "QUOT",
    title: "Record the customer's answer — accepted, rejected or negotiation",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /quotations/{quotationId}/transition"],
    notes: "Accepted moves the lead to won, negotiation to negotiation; rejected moves nothing.",
  },
  "QUOT-009": {
    domain: "QUOT",
    title: "Revise a quotation, and its versions",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /quotations/{quotationId}/revise", "GET /quotations/{quotationId}/versions"],
    notes: "A new draft of the same number at today's prices; one open revision per number.",
  },
  "QUOT-010": {
    domain: "QUOT",
    title: "A quotation's history",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /quotations/{quotationId}/timeline"],
  },
  "QUOT-011": {
    domain: "QUOT",
    title: "Delete a draft quotation",
    owner: "shared",
    status: "in-progress",
    endpoints: ["DELETE /quotations/{quotationId}"],
    notes: "Drafts only, with quotations.delete. A sent quotation is never deleted.",
  },
  "QUOT-012": {
    domain: "QUOT",
    title: "The customer's quotation page — /q/{token}",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /public/q/{token}", "GET /public/q/{token}/pdf"],
    notes:
      "No sign-in. Shows the number, seller, validity and total only; the PDF opens from the button, never on load, so a link preview is not a view.",
  },
  "QUOT-013": {
    domain: "QUOT",
    title: "Export the quotation list to Excel",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /quotations/export"],
    notes: "The list's filters, every page, up to 5,000 rows (422 export_too_large beyond).",
  },
  "QUOT-014": {
    domain: "QUOT",
    title: "A subsidised quotation's subsidy, for one farmer category",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "PUT /quotations/{quotationId}/subsidy",
      "GET /quotations/{quotationId}/subsidy/calculation",
    ],
    notes:
      "FS-057, subsidised-quotations.md. A draft only; sending needs it (422 subsidy_missing). Not part of go-live (13 Oct). The calculation's installation is a charge at 5% on the quotation and its order, never typed or previewed (BE-062, 422 installation_not_current).",
  },
  "QUOT-015": {
    domain: "QUOT",
    title: "A GST slab per line, and freight, on a quotation or an order",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /pricing/gst-slabs"],
    notes:
      "FS-069. Commercial and industrial only. Each line presets to its hsn_slab; gst_slab is sent only when picked. Freight without a slab takes the highest line slab; taxable and total include it, gross and discount don't.",
  },
  "QUOT-016": {
    domain: "QUOT",
    title:
      "Installation and fittings material charges, each with its GST, on a commercial or industrial quotation or order",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /pricing/quote-lines", "POST /quotations", "POST /orders"],
    notes:
      "FS-088. Like freight (QUOT-015), printed as Transportation: installation defaults to 18%, fittings to the highest line slab. Codes charge_not_allowed, charge_without_lines, charge_amount_invalid.",
  },
  "QUOT-017": {
    domain: "QUOT",
    title:
      "An item or a document over the backend's money ceiling, said in rupees, with no figures left from before",
    owner: "frontend",
    status: "in-progress",
    endpoints: ["POST /pricing/quote-lines"],
    notes:
      "line_total_too_large on the row, document_total_too_large above the totals. The ceiling itself is BE-044.",
  },
  "QUOT-018": {
    domain: "QUOT",
    title: "A price list chosen on a quotation or an order — every line prices from it",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /pricing/price-list-choices",
      "POST /pricing/quote-lines",
      "POST /quotations",
      "PATCH /quotations/{id}",
      "POST /quotations/{id}/revise",
      "POST /orders",
      "PATCH /orders/{id}",
    ],
    notes:
      "FS-098. chosen_price_list_id on the preview and saves (null: Automatic); chosen_price_list {id, name} on reads and the approvals inbox. Empty choices for partners: hide the select. 422 product_not_priced, price_list_not_applicable, quotations_disagree; 403 price_list_staff_only; warning price_list_other_sale_type.",
  },
  "QUOT-019": {
    domain: "QUOT",
    title:
      "A quotation for a dealer or distributor as the buyer, with no farmer's lead: made, listed, sent and ordered (`POST /quotations` with `partner_id`, `buyer`)",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /lookups/partners",
      "GET /partners/{partnerId}",
      "POST /quotations",
      "GET /quotations",
      "POST /orders",
    ],
    notes:
      "FS-109 / BE-039 (#293). buyer farmer|partner on every quotation and row, ?buyer= filter; lead null on a dealer's. Commercial or industrial only. 422 lead_or_partner_required, partner_not_readable, sales_type_needs_lead, buyer_fixed, partner_closed, no_office, territory_without_state_code; on the order buyer_mixed, buyer_not_you.",
  },
  "SO-001": {
    domain: "SO",
    title: "Sales orders list",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders"],
    notes:
      "Cursor paging with include_total; each row carries dispatched_pct and approval_waiting_on.",
  },
  "SO-002": {
    domain: "SO",
    title: "A sales order — the document, its approval chain, PDF and history",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /orders/{orderId}",
      "GET /orders/{orderId}/pdf",
      "GET /orders/{orderId}/timeline",
    ],
    notes: "Every figure comes from the backend. Blocks the caller may not see come back null.",
  },
  "SO-003": {
    domain: "SO",
    title: "New order from accepted quotations, and a draft's header",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /orders", "PATCH /orders/{orderId}", "DELETE /orders/{orderId}"],
    notes:
      "Quotations must agree on partner, place of supply, seller, price date, office and territory.",
  },
  "SO-004": {
    domain: "SO",
    title: "Submit an order for approval, and cancel it",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /orders/{orderId}/submit", "POST /orders/{orderId}/cancel"],
    notes:
      "Submit numbers the order and builds the chain by value: managers, then Accounts, then Dispatch.",
  },
  "SO-005": {
    domain: "SO",
    title: "A direct order typed in line by line, and a draft's lines",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /orders", "PUT /orders/{orderId}/lines", "POST /pricing/quote-lines"],
    notes:
      "Party, place of supply and lines as on a quotation, priced by the backend; a lead is optional.",
  },
  "SO-006": {
    domain: "SO",
    title: "Export the order list to Excel",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders/export"],
    notes: "The list's filters, every page, up to 5,000 rows (422 export_too_large beyond).",
  },
  "SO-007": {
    domain: "SO",
    title: "Amend an approved order",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /orders/{orderId}/amend"],
    notes:
      "Staff only, before anything ships or is paid: back to draft under its number, with a remark (FS-036).",
  },
  "SO-008": {
    domain: "SO",
    title: "A subsidised order — from a subsidised quotation, its subsidy block and editing it",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /orders", "PUT /orders/{orderId}/subsidy"],
    notes:
      "FS-054, FS-057; subsidised-orders-and-small-changes.md. Staff only. Not part of go-live (13 Oct).",
  },
  "SO-009": {
    domain: "SO",
    title:
      "Warranty on an order — each line's dispatches with start, end and status, and the claims raised (`GET /orders/{id}/warranty`)",
    owner: "shared",
    status: "in-progress",
  },
  "SO-010": {
    domain: "SO",
    title:
      "Export and sample orders — the buyer's country, the tax treatment and LUT, and free or charged samples, on orders and quotations (FS-042)",
    owner: "shared",
    status: "in-progress",
  },
  "SO-011": {
    domain: "SO",
    title:
      "A consolidated order: one draft from several accepted quotations of one dealer (`POST /orders` with several `quotation_ids`)",
    owner: "shared",
    status: "in-progress",
    notes:
      "422 `quotations_disagree` names the field; 409 `quotation_on_order` names the quotation.",
  },
  "SO-012": {
    domain: "SO",
    title:
      "An order for a dealer or distributor, typed in by staff: the dealer picked, their rates and details (`POST /orders` with `partner_id`)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /lookups/partners", "GET /partners/{partnerId}", "POST /orders"],
  },
  "SO-013": {
    domain: "SO",
    title:
      "An order from a lead goes through the dealer or distributor staff pick: it starts at the lead's channel partner (`POST /orders` with `lead_id` and `partner_id`)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /lookups/partners", "POST /orders"],
    notes:
      "The farmer stays the party; only the rates follow the partner. Who can be found is BE-043.",
  },
  "SO-014": {
    domain: "SO",
    title:
      "An order's PDF at every stage — draft and pending approval made on the click — and staff's internal copy with the approval trail (`GET /orders/{id}/pdf?copy=internal`)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders/{id}/pdf"],
    notes:
      "FS-095 and FS-091. Draft and submitted key on status (pdf_state stays none until approval); the internal copy follows pdf_internal_state, null for a dealer (403). 503 busy and pdf_unavailable on a draft or pending PDF.",
  },
  "APPR-001": {
    domain: "APPR",
    title: "Approval inbox — amount-based escalation",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /approvals/pending", "POST /approvals/steps/{stepId}/decision"],
    notes:
      "Quotation discounts and sales orders side by side, with the asker's reason (request_remark, backend #49). An order's chain is its managers by value, then Accounts, then Dispatch.",
  },
  "APPR-002": {
    domain: "APPR",
    title: "Approval limits — order value and discount per role",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /approvals/thresholds", "PUT /approvals/thresholds"],
    notes:
      "Anyone signed in reads them; masters.edit changes them. Each level stays above the one below.",
  },
  "APPR-003": {
    domain: "APPR",
    title:
      "Industrial orders' own approval ladder: State Manager, Regional Manager, then the MD / CEO",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /approvals/thresholds",
      "PUT /approvals/thresholds",
      "POST /orders/{orderId}/submit",
    ],
    notes:
      "FS-089. doc_type industrial_order; only the MD may have no limit; 422 no_approver when nobody can take the MD step.",
  },
  "CMPL-001": {
    domain: "CMPL",
    title: "Complaints list — filters, waiting on me, counts",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /complaints", "GET /complaints/stats"],
  },
  "CMPL-002": {
    domain: "CMPL",
    title: "Complaint detail and history",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /complaints/{id}", "GET /complaints/{id}/timeline"],
  },
  "CMPL-003": {
    domain: "CMPL",
    title: "Raise a complaint — draft, edit, products, submit, cancel, delete",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /complaints",
      "PATCH /complaints/{id}",
      "PUT /complaints/{id}/lines",
      "POST /complaints/{id}/submit",
      "POST /complaints/{id}/cancel",
      "DELETE /complaints/{id}",
    ],
  },
  "CMPL-004": {
    domain: "CMPL",
    title: "Manager's check — approve or return, severity and owner",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /complaints/{id}/check", "GET /complaints/{id}/assignees"],
  },
  "CMPL-005": {
    domain: "CMPL",
    title: "QC verdict",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /complaints/{id}/qc"],
  },
  "CMPL-006": {
    domain: "CMPL",
    title: "Complaint attachments — photos and documents",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /complaints/{id}/attachments",
      "GET /complaints/{id}/attachments/{attachmentId}",
      "DELETE /complaints/{id}/attachments/{attachmentId}",
    ],
  },
  "CMPL-007": {
    domain: "CMPL",
    title: "Complaint remedy — refund, replacement or none; withdraw",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /complaints/{id}/remedy", "POST /complaints/{id}/remedy/withdraw"],
  },
  "CMPL-008": {
    domain: "CMPL",
    title: "Complaint targets (SLA policies) and complaint types",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /complaint-sla-policies",
      "POST /complaint-sla-policies",
      "GET /lookups/complaint-types",
      "POST /lookups/complaint-types",
    ],
  },
  "CMPL-009": {
    domain: "CMPL",
    title: "Export complaints to Excel",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /complaints/export"],
  },
  "CMPL-010": {
    domain: "CMPL",
    title: "Reopen a closed or QC-rejected complaint, with a reason",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /complaints/{id}/reopen"],
    notes:
      "The raiser reopens a closed one; the complaint_reopen_roles setting's roles reopen either, within complaint_reopen_days and under complaint_reopen_max.",
  },
  "CMPL-011": {
    domain: "CMPL",
    title:
      "Warranty on a complaint line — in warranty, out, none or unknown, from the dispatch or the supply date (`warranty` on `GET /complaints/{id}`)",
    owner: "shared",
    status: "in-progress",
  },
  "CMPL-012": {
    domain: "CMPL",
    title:
      "Complaint escalation — a missed response or resolution target rings the bell; the complaint shows the miss (FS-028)",
    owner: "shared",
    status: "in-progress",
  },
  "CMPL-013": {
    domain: "CMPL",
    title:
      "Download a complaint as PDF, like a quotation or an order (`GET /complaints/{id}/pdf`, `pdf_state`)",
    owner: "shared",
    status: "in-progress",
    notes: "Asked as BE-031 (21 Oct). The button shows only once the backend sends `pdf_state`.",
  },

  "TASK-001": {
    domain: "TASK",
    title: "My day — one person's tasks due that day and overdue",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /planner"],
    notes: "The Tasks page. A manager can open the day of someone below them (?user=).",
  },
  "TASK-002": {
    domain: "TASK",
    title: "Team day — due, done and overdue per person below a manager",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /planner/team"],
  },
  "TASK-003": {
    domain: "TASK",
    title: "List tasks — a lead's tasks, and every task with filters",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /tasks", "GET /tasks/{id}"],
  },
  "TASK-004": {
    domain: "TASK",
    title: "Create a task — call, visit, meeting, follow-up",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /tasks", "GET /tasks/assignees", "GET /lookups/meeting-types"],
  },
  "TASK-005": {
    domain: "TASK",
    title: "Complete, cancel or reopen a task",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /tasks/{id}/complete", "POST /tasks/{id}/cancel", "POST /tasks/{id}/reopen"],
  },
  "TASK-006": {
    domain: "TASK",
    title: "Edit or reassign an open task",
    owner: "shared",
    status: "in-progress",
    endpoints: ["PATCH /tasks/{id}"],
  },
  "TASK-007": {
    domain: "TASK",
    title: "Meeting minutes with action items",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /minutes", "GET /minutes", "GET /minutes/{id}"],
  },
  "TASK-008": {
    domain: "TASK",
    title: "Export the task list to Excel",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /tasks/export"],
  },
  "TASK-009": {
    domain: "TASK",
    title:
      "Tasks for dealers — dealer users in the assignee picker, and a dealer's own tasks with Done only, while `tasks_for_dealers` is on (FS-037)",
    owner: "shared",
    status: "in-progress",
  },

  "CHNL-001": {
    domain: "CHNL",
    title: "Channel partners list and detail, with the Excel export",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /partners", "GET /partners/{id}", "GET /partners/export"],
  },
  "CHNL-002": {
    domain: "CHNL",
    title: "Add a channel partner — a distributor, or a dealer or sub-dealer under one",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /partners"],
  },
  "CHNL-003": {
    domain: "CHNL",
    title: "Correct a channel partner's details and credit terms",
    owner: "shared",
    status: "in-progress",
    endpoints: ["PATCH /partners/{id}"],
  },
  "CHNL-004": {
    domain: "CHNL",
    title: "Close or reopen a channel partner",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /partners/{id}/close", "POST /partners/{id}/reopen"],
  },
  "CHNL-005": {
    domain: "CHNL",
    title: "Import channel partners from Excel",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /imports", "POST /imports/{id}/check", "POST /imports/{id}/commit"],
  },
  "CHNL-006": {
    domain: "CHNL",
    title: "GSTIN details — fill a partner's names from the GST record",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /gstin/{gstin}"],
    notes: "`lookup` is unavailable until the backend has a GST data provider key (GAP-292).",
  },
  "CHNL-007": {
    domain: "CHNL",
    title: "Dealer applications — start one, fill it for the applicant, and decide",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /dealer-applications",
      "POST /dealer-applications",
      "GET /dealer-applications/{id}",
      "PATCH /dealer-applications/{id}",
      "POST /dealer-applications/{id}/submit",
      "POST /dealer-applications/{id}/withdraw",
      "POST /dealer-applications/{id}/link",
      "POST /dealer-applications/{id}/decision",
    ],
  },
  "CHNL-008": {
    domain: "CHNL",
    title: "The dealer applicant's own page — verify the mobile, fill in, upload, submit",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /public/dealer-apply/{token}",
      "POST /public/dealer-apply/{token}/verify",
      "POST /public/dealer-apply/{token}/verify/check",
      "PATCH /public/dealer-apply/{token}",
      "GET /public/dealer-apply/{token}/gstin/{gstin}",
      "POST /public/dealer-apply/{token}/documents",
      "DELETE /public/dealer-apply/{token}/documents/{id}",
      "POST /public/dealer-apply/{token}/submit",
    ],
  },
  "CHNL-009": {
    domain: "CHNL",
    title:
      "A partner's own stock — on hand by product, and its movements: in from our dispatches, sales and corrections",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /partner-stock",
      "GET /partner-stock/movements",
      "GET /partner-stock/export",
      "GET /partner-stock/movements/export",
    ],
    notes: "BE-046, the client's answer to Q51 (3 Dec): recording only, no valued stock.",
  },
  "CHNL-010": {
    domain: "CHNL",
    title: "Record a partner's stock going out — a sale or use, or a correction",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /partner-stock/movements"],
    notes: "BE-046. Only the partner's own users record; staff and a distributor read.",
  },
  "CHNL-011": {
    domain: "CHNL",
    title: "A partner's own invoices — number, date, amount, buyer and the file; add, find, void",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /partner-invoices",
      "POST /partner-invoices",
      "POST /partner-invoices/{id}/void",
      "GET /partner-invoices/export",
    ],
    notes: "BE-046. The file is a document on the invoice (`record_type=partner_invoice`).",
  },
  "CHNL-012": {
    domain: "CHNL",
    title:
      "The employees who look after a dealer or distributor, and My dealers (`employees`, `employee_ids`, `?employee_id=`, `mine=true`)",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /partners",
      "GET /partners/{id}",
      "POST /partners",
      "PATCH /partners/{id}",
      "GET /lookups/partners",
      "GET /staff-directory",
    ],
    notes:
      "FS-109 / BE-040 (#293). employee_ids is the whole list ([] clears, omit keeps), at most 10, staff only. FS-110 (#294): only an administrator changes it (403 employees_admin_only); the people named see the dealer from any area, alone quote and order for it (403 not_dealer_employee), and correct its contact (Partner.you_look_after).",
  },
  "MKT-001": {
    domain: "MKT",
    title: "Marketing offers — set by Admin, visible to channel partners only",
    owner: "shared",
    status: "planned",
  },
  "MKT-002": {
    domain: "MKT",
    title:
      "Marketing material catalogue — today's price and company share; Admin adds, changes and switches off items (`/marketing-materials`)",
    owner: "shared",
    status: "in-progress",
  },
  "MKT-003": {
    domain: "MKT",
    title:
      "Marketing material orders — order with company and dealer shares, the lists and their Excel (`/marketing-orders`)",
    owner: "shared",
    status: "in-progress",
  },
  "MKT-004": {
    domain: "MKT",
    title:
      "Marketing material order decisions — approve, reject, cancel, dispatch (`/marketing-orders/{id}/approve`, `/reject`, `/cancel`, `/dispatch`)",
    owner: "shared",
    status: "in-progress",
  },
  "MKT-005": {
    domain: "MKT",
    title:
      "Campaigns — the list with lead counts and cost, a campaign's summary; Marketing adds, changes, switches off and deletes (`/campaigns`)",
    owner: "shared",
    status: "in-progress",
  },
  "MKT-006": {
    domain: "MKT",
    title:
      "A campaign on a lead and a QR code — the picker, the name on the lead, the lead list's campaign filter (`campaign_id`)",
    owner: "shared",
    status: "in-progress",
  },
  "MKT-007": {
    domain: "MKT",
    title:
      "A marketing item's picture — upload, replace and remove it in the catalogue; the thumbnail in the list and the order dialog",
    owner: "shared",
    status: "in-progress",
    endpoints: ["PUT /marketing-materials/{id}/image", "DELETE /marketing-materials/{id}/image"],
    notes:
      "FS-100. JPEG, PNG or WebP up to 10 MB; a new Idempotency-Key per file. Links signed for an hour: an <img> that fails refetches the catalogue once. 413 attachment_too_large, 422 attachment_type, 503 storage_unavailable.",
  },
  "SCHM-001": {
    domain: "SCHM",
    title: "Schemes — the list and a scheme, for staff and the dealers they're aimed at",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /schemes", "GET /schemes/{id}"],
    notes: "A partner user sees only the active schemes aimed at it, and never partner targets.",
  },
  "SCHM-002": {
    domain: "SCHM",
    title: "Create and change a scheme",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /schemes", "PATCH /schemes/{id}"],
    notes:
      "Once a scheme has given a benefit, only its end date (earlier) and the active switch change: 409 scheme_in_use.",
  },
  "SCHM-003": {
    domain: "SCHM",
    title: "A period scheme's standing — progress against the target this month or quarter",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /schemes/{id}/standing"],
  },
  "SCHM-004": {
    domain: "SCHM",
    title: "Scheme credits — earned now, used on a later order",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /scheme-entitlements"],
  },
  "SCHM-005": {
    domain: "SCHM",
    title:
      "Scheme benefits on an order — the preview on a draft, the benefits and To pay after submit",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders/{id}/schemes", "GET /orders/{id}"],
    notes:
      "A benefit lowers payable, never the invoice. The preview is draft only (409 order_not_draft); a reversed benefit shows struck through.",
  },
  "RWD-001": {
    domain: "RWD",
    title: "Reward points — a balance and its history, the gift catalogue, and asking for a gift",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /rewards/balance",
      "GET /rewards/ledger",
      "GET /gifts",
      "GET /rewards/gift-redemptions",
      "POST /rewards/gift-redemptions",
      "POST /rewards/gift-redemptions/{id}/withdraw",
      "GET /reward-settings",
    ],
    notes:
      "rewards.create redeems: every partner user holds it (GAP-043); staff below Admin can't redeem yet (GAP-336). A field officer sees only their own points.",
  },
  "RWD-002": {
    domain: "RWD",
    title: "The gift desk — fulfil or reject the gifts dealers asked for",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /rewards/gift-redemptions?status=pending",
      "POST /rewards/gift-redemptions/{id}/fulfil",
      "POST /rewards/gift-redemptions/{id}/reject",
    ],
    notes: "rewards.approve; not the requester. A reject needs a remark and gives the points back.",
  },
  "RWD-003": {
    domain: "RWD",
    title: "Reward admin — earning rules, point settings, the gift catalogue and adjustments",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /reward-rules",
      "POST /reward-rules",
      "PATCH /reward-rules/{id}",
      "PUT /reward-settings",
      "POST /gifts",
      "PATCH /gifts/{id}",
      "POST /rewards/adjustments",
    ],
    notes:
      "rewards.edit. A rule that has awarded points changes only its end date and active flag (409 rule_in_use); settings change once a day (409 settings_changed_today).",
  },
  "RWD-004": {
    domain: "RWD",
    title: "Reward points on a dealer's draft order — held now, taken off To pay at submit",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /orders/{id}/reward-redemption", "DELETE /orders/{id}/reward-redemption"],
    notes:
      "The dealer's own user, on its draft. At most max_redeem_pct of the order total; whole points only; points not needed go back. 422 insufficient_points, over_redeem_limit; 409 points_on_order.",
  },
  "RWD-005": {
    domain: "RWD",
    title: "Reward points on a sales order — expected before it is fully dispatched, earned after",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders/{id}"],
    notes:
      "FS-104: order.points, commercial and industrial only; only the holders the reader may see. Null on a draft, a cancelled order, other types and without rewards.view.",
  },
  "MSTR-001": {
    domain: "MSTR",
    title: "Masters — the Admin → Masters area: lists, lead scoring and offices",
    owner: "shared",
    status: "in-progress",
    notes: "The page at /masters. Products and prices are MSTR-004…008; territories stay seeded.",
  },
  "MSTR-003": {
    domain: "MSTR",
    title: "Product picker — search the catalogue",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /products"],
    notes:
      "Active products by description; the rate is not here — it comes from the pricing preview.",
  },
  "MSTR-004": {
    domain: "MSTR",
    title: "Product catalogue — browse, add and correct products",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /products",
      "POST /products",
      "GET /products/{id}",
      "PATCH /products/{id}",
      "GET /lookups/product-categories",
      "GET /lookups/uoms",
    ],
  },
  "MSTR-005": {
    domain: "MSTR",
    title: "Tax classification — a product's HSN code and each code's GST slab, from a date",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /products/{id}/hsn",
      "PUT /products/{id}/hsn",
      "GET /tax-rates",
      "PUT /tax-rates/{hsn_code}",
    ],
  },
  "MSTR-006": {
    domain: "MSTR",
    title: "Price lists — draft, fill the rate sheet, publish, close",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /price-lists",
      "POST /price-lists",
      "GET /price-lists/{id}",
      "PATCH /price-lists/{id}",
      "GET /price-lists/{id}/items",
      "PUT /price-lists/{id}/items",
      "POST /price-lists/{id}/publish",
    ],
  },
  "MSTR-007": {
    domain: "MSTR",
    title:
      "Excel import with column matching — price list rates, partners, order and quotation lines",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /imports",
      "GET /imports/{id}",
      "POST /imports/{id}/check",
      "POST /imports/{id}/commit",
      "DELETE /imports/{id}",
    ],
  },
  "DOC-001": {
    domain: "DOC",
    title:
      "Documents on a lead, quotation, order or dispatch — the list, the types and opening one",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /documents",
      "GET /leads/{id}/documents",
      "GET /documents/types",
      "GET /documents/{id}/link",
    ],
  },
  "DOC-002": {
    domain: "DOC",
    title: "Attach a document to a record",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /documents"],
  },
  "DOC-003": {
    domain: "DOC",
    title: "Remove a document",
    owner: "shared",
    status: "in-progress",
    endpoints: ["DELETE /documents/{id}"],
  },
  "MSTR-008": {
    domain: "MSTR",
    title: "Price lists by sale type — commercial, industrial or subsidised",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /price-lists", "POST /price-lists", "POST /pricing/quote-lines"],
  },
  "MSTR-009": {
    domain: "MSTR",
    title: "Masters lists — add a row, switch it on or off",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /lookups/{list}", "PATCH /lookups/{list}/{id}"],
    notes:
      "Lead sources, irrigation systems, lost reasons, crops, meeting types and complaint types (CMPL-008). Rows are never renamed or deleted (ADR-033).",
  },
  "MSTR-010": {
    domain: "MSTR",
    title: "Lead scoring — the weights, caps and thresholds behind a lead's score",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /lookups/scoring", "PATCH /lookups/scoring"],
  },
  "MSTR-011": {
    domain: "MSTR",
    title: "Offices — the office tree: add, rename, move, close and reopen",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /org-units",
      "POST /org-units",
      "GET /org-units/{id}",
      "PATCH /org-units/{id}",
      "POST /org-units/{id}/close",
      "POST /org-units/{id}/reopen",
    ],
    notes: "An office with active people anchored on it can't be closed (`422 fields.id`).",
  },
  "MSTR-012": {
    domain: "MSTR",
    title: "Territories — the state, district, taluka and village tree: add, rename, set codes",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /territories", "POST /territories", "PATCH /territories/{id}"],
    notes: "A state's code numbers its leads and locks once a lead is numbered under it.",
  },
  "MSTR-013": {
    domain: "MSTR",
    title:
      "Import polish — the blank template, upload errors on their fields, and a price list started from Excel",
    owner: "frontend",
    status: "in-progress",
    endpoints: ["GET /imports/template", "POST /imports", "POST /price-lists"],
    notes: "FS-068 (excel-import.md); the shortcut starts a draft, then imports into it.",
  },
  "MSTR-014": {
    domain: "MSTR",
    title:
      "Stock — on hand, committed and available by warehouse and product, and the stock ledger (`GET /stock`, `GET /stock/movements`)",
    owner: "shared",
    status: "in-progress",
  },
  "MSTR-015": {
    domain: "MSTR",
    title: "Record stock — a receipt or a correction, by warehouse (`POST /stock/movements`)",
    owner: "shared",
    status: "in-progress",
  },
  "MSTR-016": {
    domain: "MSTR",
    title: "Warehouses — add, change, switch off, and the default (`/warehouses`)",
    owner: "shared",
    status: "in-progress",
  },
  "MSTR-017": {
    domain: "MSTR",
    title:
      "Warranty periods — the default and each category's months, from a date (`GET`/`POST /warranty-terms`)",
    owner: "shared",
    status: "in-progress",
  },
  "MSTR-018": {
    domain: "MSTR",
    title:
      "Seller GSTINs and LUTs — our registrations, and each one's LUT by financial year (`/seller-gstins`)",
    owner: "shared",
    status: "in-progress",
  },
  "MSTR-019": {
    domain: "MSTR",
    title:
      "Holidays — the days complaint targets skip, by year; add one ahead, remove a future one (`/holidays`)",
    owner: "shared",
    status: "in-progress",
  },
  "MSTR-020": {
    domain: "MSTR",
    title:
      "Stock import — a warehouse's stock from Excel: add what came in, or set it to a count (`POST /imports` kind=stock)",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /imports",
      "POST /imports/{id}/check",
      "POST /imports/{id}/commit",
      "GET /imports/template",
    ],
    notes:
      "FS-093 (stock-import.md); the MSTR-007 import with warehouse, mode, reference and count date.",
  },

  "MSTR-002": {
    domain: "MSTR",
    title: "Lead lookups — sources, irrigation systems, lost reasons and the territory picker",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /lookups/lead-sources",
      "GET /lookups/mis-systems",
      "GET /lookups/lost-reasons",
      "GET /lookups/territories",
    ],
    notes: "Admin-edited lists: the frontend never hard-codes their codes or names.",
  },
  "TGT-001": {
    domain: "TGT",
    title: "Targets — the month's achievement, yours and your team's",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /targets/achievement"],
    notes:
      "Achieved is null for a measure the user may not see; pct is null without a target. Sales follow the company's sale setting.",
  },
  "TGT-002": {
    domain: "TGT",
    title: "Set a person's monthly targets, with their history",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /targets", "PUT /targets"],
    notes:
      "Only for people below you in office and rank (admin and MD: anyone). 0 clears a target. A past month is closed except to global scope.",
  },
  "TGT-003": {
    domain: "TGT",
    title: "Team targets — achievement narrowed to a team or roles, and grouped by team",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /targets/achievement?team_of=&roles=&group_by=team"],
    notes:
      "FS-107. Staff only. Team rows can overlap; the totals count each person once. A team row opens by person with team_of set to its lead.",
  },
  "RPT-002": {
    domain: "RPT",
    title:
      "Reports — conversion, people, lost leads, follow-ups, dealers, campaigns, areas, complaints",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /reports/lead-conversion",
      "GET /reports/salesperson-performance",
      "GET /reports/lost-leads",
      "GET /reports/follow-ups",
      "GET /reports/dealer-performance",
      "GET /reports/campaign-performance",
      "GET /reports/territory-performance",
      "GET /reports/complaints",
    ],
    notes:
      "A figure the user may not see is null, shown as not available. A report that answers 403 is hidden. format=xlsx downloads the same rows.",
  },
  "RPT-003": {
    domain: "RPT",
    title: "A lead's 360° view — tiles and leads on the same mobile",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /leads/{id}/360"],
    notes: "Needs leads.view and reports.view. The timeline below it is LEAD-005's.",
  },
  "RPT-004": {
    domain: "RPT",
    title: "Sales forecast — the open pipeline weighted by each stage's win rate, by month",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /reports/sales-forecast"],
    notes: "FS-079. Staff only. With too little history the weighted figures are null, never 0.",
  },
  "RPT-005": {
    domain: "RPT",
    title: "Insights — plain sentences about the period against the one before",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /reports/insights"],
    notes: "FS-079. Staff only. A missing row means too little data, not a problem.",
  },
  "RPT-006": {
    domain: "RPT",
    title: "Team and role filters on the reports, and every team member on salesperson performance",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /reports/{name}"],
    notes:
      "FS-082. team_of is a person and everyone below them; 404 not_in_your_line outside the caller's line. Not with owner_id.",
  },
  "RPT-007": {
    domain: "RPT",
    title: "Visits and km — per field person: days on duty, duty hours, visits and GPS km",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /reports/visits-km", "GET /tracking/view-log"],
    notes:
      "FS-106. Staff who may track; a field officer sees themself. Opening it is written to the tracking view log (`what: km_report`), so the reports home does not ask for it.",
  },
  "RPT-008": {
    domain: "RPT",
    title: "Dispatch report — what left, by product, category, dealer, place, month or order type",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /reports/dispatches", "GET /reports/dispatches?format=xlsx"],
    notes:
      "FS-110 Part E (#294). Staff with reports, dispatch and orders view. Ungrouped: one row per dispatch line, the first 1,000. Grouped rows carry qty_by_uom (a row can mix units); value is the taxable amount before GST.",
  },
  "SUBS-001": {
    domain: "SUBS",
    title: "Subsidy forms and case status",
    owner: "shared",
    status: "planned",
    notes: "Calculation is owned by the backend; the frontend captures and displays.",
  },
  "SUBS-002": {
    domain: "SUBS",
    title: "Subsidy calculator — the scheme's cost blocks and every farmer category's share",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /subsidy/calculate"],
    notes: "A preview: nothing is stored. The backend calculates; the screen prints its figures.",
  },
  "SUBS-003": {
    domain: "SUBS",
    title: "Subsidy scheme lookups — what each system accepts, the crops and the categories",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy/config", "GET /subsidy/crops", "GET /subsidy/categories"],
  },
  "SUBS-004": {
    domain: "SUBS",
    title: "Start a subsidy application from a lead — the calculation and the farmer's category",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /subsidy-applications", "GET /subsidy-schemes/for-lead/{leadId}"],
  },
  "SUBS-005": {
    domain: "SUBS",
    title: "Subsidy applications worklist, with its Excel export",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-applications", "GET /subsidy-applications/export"],
  },
  "SUBS-006": {
    domain: "SUBS",
    title: "A subsidy application — its figures, stored calculation, stages and cancel",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy-applications/{id}",
      "GET /subsidy-applications/{id}/calculation",
      "GET /subsidy-applications/{id}/stages",
      "POST /subsidy-applications/{id}/stages",
      "POST /subsidy-applications/{id}/cancel",
      "GET /subsidy-stages",
    ],
  },
  "SUBS-007": {
    domain: "SUBS",
    title: "A subsidy application's document checklist and uploads",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy-applications/{id}/documents",
      "POST /subsidy-applications/{id}/documents",
      "GET /subsidy-applications/{id}/documents/{docId}",
      "GET /subsidy-document-types",
    ],
  },
  "SUBS-008": {
    domain: "SUBS",
    title: "Download a subsidy application's PIMS sheet",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-applications/{id}/pims.xlsx"],
  },
  "SUBS-009": {
    domain: "SUBS",
    title: "Subsidy ageing — the client's six ageing figures per application, with its export",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-reports/ageing", "GET /subsidy-reports/ageing/export"],
  },
  "SUBS-010": {
    domain: "SUBS",
    title: "Subsidy stage report — applications and money in each stage, with its export",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-reports/stages", "GET /subsidy-reports/stages/export"],
  },
  "SUBS-011": {
    domain: "SUBS",
    title: "Subsidy supply report — supplied and not supplied by district, with its export",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-reports/supply", "GET /subsidy-reports/supply/export"],
  },
  "SUBS-012": {
    domain: "SUBS",
    title:
      "Subsidy masters — categories, parameters, component rates and crop spacings, revised from a date",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-masters/{kind}", "POST /subsidy-masters/{kind}/revisions"],
  },
  "SUBS-013": {
    domain: "SUBS",
    title:
      "Subsidy matrices — the unit-cost and quantity matrices in force, and a new one from a date",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-masters/{kind}/matrices", "POST /subsidy-masters/{kind}/matrices"],
  },
  "SUBS-014": {
    domain: "SUBS",
    title:
      "Subsidy schemes — a state's scheme set up, its readiness, stage names and switching off",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy-schemes",
      "POST /subsidy-schemes",
      "GET /subsidy-schemes/{code}",
      "PATCH /subsidy-schemes/{code}",
      "PATCH /subsidy-schemes/{code}/stages/{stageCode}",
    ],
  },
  "SUBS-015": {
    domain: "SUBS",
    title: "Reopen a closed subsidy application, with a reason",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /subsidy-applications/{id}/reopen"],
    notes:
      "subsidy.approve only. Refused while the dealer's commission on it is approved or paid. It closes again on a stage-16 amount or a stage-17 date.",
  },
  "SUBS-016": {
    domain: "SUBS",
    title: "Dealer commission and TOD on an application — subsidy stage 18, recorded after full FP",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy-applications/{id}/commission/preview",
      "GET /subsidy-applications/{id}/commission",
      "POST /subsidy-applications/{id}/commission",
    ],
    notes:
      "subsidy.edit records. The server works out the base (cost before GST less the fittings and installation), both amounts and the total.",
  },
  "SUBS-017": {
    domain: "SUBS",
    title: "Dealer commissions for Accounts — approve, return, cancel, pay, and the Excel report",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /dealer-commissions",
      "GET /dealer-commissions/export",
      "POST /dealer-commissions/{id}/approve",
      "POST /dealer-commissions/{id}/return",
      "POST /dealer-commissions/{id}/cancel",
      "POST /dealer-commissions/{id}/pay",
    ],
    notes:
      "payments.approve approves and returns, never on one you recorded (403 own_decision); payments.edit pays. Dealers don't see commissions yet (GAP-330).",
  },
  "SUBS-019": {
    domain: "SUBS",
    title:
      "The subsidy shows no figures left from other inputs: a mistake or a missing field clears them",
    owner: "frontend",
    status: "in-progress",
    endpoints: ["POST /subsidy/calculate"],
    notes:
      "Client report, 28 Nov. On the calculator, Start a subsidy application and a quotation's subsidy. Rates from the price list are BE-045.",
  },
  "SUBS-018": {
    domain: "SUBS",
    title: "Commission rates — per scheme, by system, partner type or partner, from a date",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /commission-rates", "POST /commission-rates"],
    notes: "masters.edit adds. Rates are never edited: a later one supersedes, a 0% one retires.",
  },
  "SUBS-020": {
    domain: "SUBS",
    title:
      "BOQ templates — head office's named product lists per system, for the calculator (FS-108)",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy/boq-templates",
      "GET /subsidy/boq-templates/{id}",
      "POST /subsidy/boq-templates",
      "PUT /subsidy/boq-templates/{id}",
      "POST /subsidy/boq-templates/{id}/retire",
      "POST /subsidy/boq-templates/{id}/restore",
    ],
    notes:
      "masters.edit writes and sees retired ones; subsidy.view reads. A tab in Subsidy masters.",
  },
  "SUBS-021": {
    domain: "SUBS",
    title: "Start from template — fill a BOQ template into the calculator's lines (FS-108)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /subsidy/boq-templates/{id}/fill"],
    notes:
      "On the calculator, Start a subsidy application and a quotation's subsidy step. A null rate or quantity stays blank, never 0.",
  },
  "SUBS-022": {
    domain: "SUBS",
    title: "My commissions — a dealer's or distributor's own commissions, for its login (FS-110)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /dealer-commissions/mine"],
    notes:
      "FS-110 Part D (#294). Dealer logins only (staff get 403 dealer_only); no remarks; not its sub-dealers'. The staff list, export and detail refuse dealer logins (403 staff_only).",
  },
  "SUBS-023": {
    domain: "SUBS",
    title:
      "Create a quotation from a subsidy application: its items, design and category filled in",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /subsidy-applications/{id}/calculation-request", "POST /quotations"],
    notes:
      "BE-053 (#304): a 404 opens the builder empty and says so. Under GGRC the rates are read again from the price list on the quotation's price date, with `rates_only` so items sold in packs aren't refused (BE-054); typed lines are named for the user to pick. The save sends `subsidy_application_id` (BE-055, FS-112): the answer has the subsidy, or a `subsidy_not_filled` warning that opens the subsidy step with the reason.",
  },
  "SUBS-024": {
    domain: "SUBS",
    title:
      "Print a state's Quotation Summary and Quotation A (GGRC, UP, RJ), from a subsidy application or a quotation",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy-applications/{id}/subsidy-quotation.pdf",
      "GET /quotations/{id}/subsidy-quotation.pdf",
    ],
    notes:
      "FS-114…116 / BE-057 (#319, #320, #321). One address; the record's scheme picks the sheet. ?part=summary|quotation-a, both without it. The PDF itself, not a link: fetched with the token and saved. Staff only (403). 422 print_not_for_scheme, subsidy_missing, calculation_incomplete; 503 busy, pdf_unavailable: show the message.",
  },
  "SUBS-025": {
    domain: "SUBS",
    title: "The section of each field item on a Rajasthan drip or mini sprinkler design",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /subsidy/calculate",
      "POST /subsidy-applications",
      "PUT /quotations/{id}/subsidy",
    ],
    notes:
      "FS-116 / BE-058 (#321). `section` carrier|distribution|other on crops[].lines; changes no figure. One item with a quantity and no section prints them all as one group. Kept when a design fills a quotation; a BOQ template's lines come without one.",
  },
  "SUBS-026": {
    domain: "SUBS",
    title: "The PVC pipes the farmer already has, as a table on a Rajasthan design",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /subsidy/calculate",
      "POST /subsidy-applications",
      "PUT /quotations/{id}/subsidy",
      "GET /subsidy-applications/{id}/calculation-request",
    ],
    notes:
      "FS-117 / BE-059 (#324). `existing_pvc` [{size_mm, qty, rate}] with `pvc_existing` on; metres x rate comes off the unit cost (jantri.deductions). The switch without the table takes a standard amount off, with the warning existing_pvc_standard, so the form never sends that. Shown where the config's inputs list pvc_existing.",
  },
  "SUBS-027": {
    domain: "SUBS",
    title: "Choose the government's unit cost table by its date",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /subsidy/unit-cost-dates",
      "POST /subsidy/calculate",
      "POST /subsidy-applications",
      "PUT /quotations/{id}/subsidy",
    ],
    notes:
      "FS-119 / BE-066 (#341). The chosen `date` goes as calculation.unit_cost_as_of; item rates stay on the price date. A new design starts on the newest table, a saved subsidy on its own (`subsidy.unit_cost_as_of`). Hidden, and nothing sent, with fewer than two dates.",
  },

  "REPO-001": {
    domain: "REPO",
    title: "Changelog system — one entry per change, generated CHANGELOG.md",
    owner: "frontend",
    status: "in-progress",
  },
  "REPO-002": {
    domain: "REPO",
    title: "Quality gates — lint rules, git hooks, CI pipeline",
    owner: "frontend",
    status: "in-progress",
  },
  "ACCT-001": {
    domain: "ACCT",
    title: "Accounts work queue",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /orders?waiting_on=account_manager",
      "GET /orders/stats",
      "GET /orders/export",
    ],
    notes:
      "BE-022: submitted orders whose next step is Accounts', decided in Approvals; the badge is stats waiting_on.account_manager. Recording payments comes with the payments screens.",
  },
  "ACCT-002": {
    domain: "ACCT",
    title:
      "Record a payment — a receipt from a dealer (or for a direct order), spread over its orders",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /payments", "GET /orders?partner_id="],
    notes:
      "payments.create. A reference for NEFT, UPI and cheque; a direct order's receipt is allocated in full; what isn't allocated stays on the dealer's account.",
  },
  "ACCT-003": {
    domain: "ACCT",
    title: "Receipts — the list for Accounts, allocate what is left, void a mistake",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /payments",
      "GET /payments/{id}",
      "POST /payments/{id}/allocations",
      "POST /payments/{id}/void",
    ],
    notes: "A receipt is voided and re-entered, never edited (409 already_void).",
  },
  "ACCT-004": {
    domain: "ACCT",
    title: "An order's payments — payable, received, balance, instalments and receipts",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders/{id}", "PUT /orders/{id}/payment-schedule"],
    notes:
      "`payments` is null for a reader who may not see payments (a field officer): the section is hidden. Up to five instalments.",
  },
  "ACCT-005": {
    domain: "ACCT",
    title: "A dealer's ledger and credit standing",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /partners/{id}/ledger", "GET /partners/{id}/credit"],
    notes:
      "Positive balance: the dealer owes. Credit is never shown to partners or field officers (403).",
  },
  "DISP-002": {
    domain: "DISP",
    title: "Record a dispatch on an order, void it, close the rest short",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /orders/{orderId}/dispatches",
      "POST /dispatches/{dispatchId}/void",
      "POST /orders/{orderId}/close-short",
    ],
    notes:
      "Line by line, at most the open quantity, in the unit's precision; the system records invoices, never issues them.",
  },
  "DISP-003": {
    domain: "DISP",
    title:
      "Stock on orders — Order to, availability per line, the order's warehouse and the dispatch's (`GET /stock/availability`, `warehouse_id`)",
    owner: "shared",
    status: "in-progress",
  },
  "DISP-001": {
    domain: "DISP",
    title: "Dispatch work queue — orders to ship, and the dispatch log",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /orders?status=approved,partially_dispatched", "GET /dispatches"],
    notes:
      "Record a dispatch opens the order with ?record=dispatch, which opens the DISP-002 form at once.",
  },
  "ADMN-001": {
    domain: "ADMN",
    title: "People — the list of staff and partner users, with filters and an Excel export",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /users", "GET /users/export"],
  },
  "ADMN-002": {
    domain: "ADMN",
    title: "A person — identity, role, office or partner, territories, sign-in state",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /users/{id}"],
  },
  "ADMN-003": {
    domain: "ADMN",
    title: "Add a person — a staff member with a temporary password, or a partner user",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /users", "GET /lookups/roles", "GET /org-units"],
  },
  "ADMN-004": {
    domain: "ADMN",
    title: "Correct a person — details, role, office, territories; deactivate or reactivate",
    owner: "shared",
    status: "in-progress",
    endpoints: ["PATCH /users/{id}"],
  },
  "ADMN-005": {
    domain: "ADMN",
    title: "Account actions — a new temporary password, sign out everywhere, unlock",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /users/{id}/password",
      "POST /users/{id}/sessions/revoke",
      "POST /users/{id}/unlock",
    ],
  },
  "ADMN-006": {
    domain: "ADMN",
    title: "A leaver — hand over their open leads and tasks, then deactivate or delete",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /users/{id}/handover", "DELETE /users/{id}"],
  },
  "ADMN-007": {
    domain: "ADMN",
    title: "Company settings — how amended orders are re-approved, and complaint reopening",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /settings", "PATCH /settings"],
  },
  "ADMN-008": {
    domain: "ADMN",
    title: "Org chart — who reports to whom, my team, or the whole company",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /users/org-chart"],
  },
  "ADMN-009": {
    domain: "ADMN",
    title: "Setup check — people and partners set up so that leads, dealers or approvals go astray",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /users/setup-check"],
    notes:
      "FS-082. users.edit at global scope, else 403. Also the user form's 422 office_has_no_area (ADMN-002, ADMN-003).",
  },
  "ADMN-010": {
    domain: "ADMN",
    title:
      "Reports to — a staff member's named manager on the user form, and who an approval step or a complaint check waits on",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /users/reports-to-choices", "POST /users", "PATCH /users/{id}"],
    notes:
      "FS-099. reports_to_user_id on create and edit (null clears); reports_to and reports_to_active on the user; waiting_on_person on approval steps and inbox rows; checker on a complaint. 422 reports_to_invalid, reports_to_broken.",
  },
  "ADMN-011": {
    domain: "ADMN",
    title: "Deposit per state — a new dealer's and distributor's deposit for each state",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /settings", "PATCH /settings"],
    notes:
      "FS-102. Settings of kind state_amounts: dealer_deposit_by_state and distributor_deposit_by_state, a map of state code to whole rupees, sent whole. A state not listed takes the any-other-state amount. 422 fields under values.<key>.",
  },
  "SITE-001": {
    domain: "SITE",
    title:
      "Public website at `/`: the farmers' sign-in beside the admin's headline, picture and product names, contact, social links and SEO (`GET /public/site`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["GET /public/site"],
    notes:
      "BE-049. Server-rendered for search engines (5-minute cache); falls back to built-in copy when the API can't be reached. Everything else in the client's sheet shows only after sign-in.",
  },
  "SITE-002": {
    domain: "SITE",
    title:
      "Website sign-in for any mobile number: a new number becomes a website lead automatically (`POST /auth/otp/request`, `POST /auth/otp/verify` with `purpose: website`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /auth/otp/request", "POST /auth/otp/verify"],
    notes: "BE-050. Staff and dealer numbers sign in as themselves and go to the main app.",
  },
  "SITE-003": {
    domain: "SITE",
    title:
      "A new website visitor gives their name and place once, completing their lead (`POST /portal/profile`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /portal/profile"],
    notes: "BE-050. `profile_complete` on `GET /portal/me` says whether to ask.",
  },
  "SITE-004": {
    domain: "SITE",
    title:
      "The signed-in website: welcome, vision, mission, values, milestones, story, certifications, team, services, products, gallery, downloads, CSR, contact (`GET /portal/site`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["GET /portal/site"],
    notes: "BE-049. Any signed-in user may read it; hidden items are left out by the backend.",
  },
  "SITE-005": {
    domain: "SITE",
    title: "A farmer raises a complaint from the website (`POST /portal/complaints`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /portal/complaints"],
    notes: "BE-051.",
  },
  "SITE-006": {
    domain: "SITE",
    title: "A farmer sends a new request, which becomes a lead (`POST /portal/enquiries`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /portal/enquiries"],
    notes: "BE-051.",
  },
  "SITE-007": {
    domain: "SITE",
    title: "A farmer sends general feedback about Polysil (`POST /portal/feedback`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /portal/feedback"],
    notes: "BE-051. Ratings of an installation or a service stay FARM-003.",
  },
  "SITE-008": {
    domain: "SITE",
    title:
      "Admin · Public website: every section's items, hidden ones included, and the settings (`GET /website/content`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["GET /website/content"],
    notes: "BE-049. Module `website` (view).",
  },
  "SITE-009": {
    domain: "SITE",
    title:
      "Admin · Add, edit, hide or delete a website item (`POST /website/items`, `PATCH /website/items/{itemId}`, `DELETE /website/items/{itemId}`)",
    owner: "shared",
    status: "mocked",
    endpoints: [
      "POST /website/items",
      "PATCH /website/items/{itemId}",
      "DELETE /website/items/{itemId}",
    ],
    notes: "BE-049. Module `website` (create, edit, delete).",
  },
  "SITE-010": {
    domain: "SITE",
    title: "Admin · Reorder a section's items (`PUT /website/items/order`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["PUT /website/items/order"],
    notes: "BE-049.",
  },
  "SITE-011": {
    domain: "SITE",
    title:
      "Admin · Upload a website image or file — photos, certificates, QR codes, brochures (`POST /website/media`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["POST /website/media"],
    notes:
      "BE-049. Images up to 8 MB (JPEG, PNG, WebP), files up to 20 MB (PDF). Served from a public, cacheable URL.",
  },
  "SITE-012": {
    domain: "SITE",
    title:
      "Admin · Website settings — front page, welcome message, contact details and SEO (`PATCH /website/settings`)",
    owner: "shared",
    status: "mocked",
    endpoints: ["PATCH /website/settings"],
    notes: "BE-049.",
  },
  "SITE-013": {
    domain: "SITE",
    title: "Search engines — metadata, Open Graph, structured data, sitemap and robots.txt",
    owner: "frontend",
    status: "in-progress",
    notes: "Only the public front page is indexed; the CRM and the signed-in pages stay out.",
  },
  "NOTIF-001": {
    domain: "NOTIF",
    title: "In-app notifications — bell, latest notifications and unread count",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /notifications"],
    notes:
      "Served since BE-009 (backend/docs/api/notifications.md). The badge polls ?limit=1 every 30 s; the list is read when the bell opens. No push.",
  },
  "NOTIF-002": {
    domain: "NOTIF",
    title: "Mark notifications as read — one or all",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /notifications/read"],
  },
  "MSG-001": {
    domain: "MSG",
    title: "Conversation list with unread counts",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /conversations"],
    notes:
      "Served since BE-010 (backend/docs/api/messages.md). Staff only: partner users get 403. A conversation is listed once someone writes in it.",
  },
  "MSG-002": {
    domain: "MSG",
    title: "Messages in a conversation",
    owner: "shared",
    status: "in-progress",
    endpoints: ["GET /conversations/{conversationId}/messages"],
  },
  "MSG-003": {
    domain: "MSG",
    title: "Send a message, optionally linking a CRM record",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /conversations/{conversationId}/messages"],
  },
  "MSG-004": {
    domain: "MSG",
    title: "Start or read one conversation — staff directory search",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "GET /staff-directory",
      "POST /conversations",
      "GET /conversations/{conversationId}",
    ],
  },
  "MSG-005": {
    domain: "MSG",
    title: "Mark a conversation as read",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /conversations/{conversationId}/read"],
  },
  "MSG-006": {
    domain: "MSG",
    title: "Group chats — start a group, rename it, add, remove and leave",
    owner: "shared",
    status: "in-progress",
    endpoints: [
      "POST /conversations/groups",
      "PATCH /conversations/{conversationId}",
      "GET /conversations/{conversationId}/members",
      "POST /conversations/{conversationId}/members",
      "DELETE /conversations/{conversationId}/members/{userId}",
    ],
    notes: "FS-048. A conversation's `kind` and `group`; `participant` is null for a group.",
  },
  "RATE-001": {
    domain: "RATE",
    title:
      "Rate an installation, a shipped product or a closed complaint's service (`POST /ratings`)",
    owner: "shared",
    status: "in-progress",
    notes:
      "FS-043. Staff record the farmer's rating, a dealer's user its own; one per thing per kind of rater, never changed.",
  },
  "RATE-002": {
    domain: "RATE",
    title: "Ratings on an order or complaint, and the list with the low ones (`GET /ratings`)",
    owner: "shared",
    status: "in-progress",
    notes: "A dealer reads a customer's rating as the score only.",
  },
  "RATE-003": {
    domain: "RATE",
    title: "Ratings by dealer, product or kind (`GET /ratings/summary`)",
    owner: "shared",
    status: "in-progress",
  },
  "RATE-004": {
    domain: "RATE",
    title:
      "A dealer's rating from days to payment and order value (`GET /partners/{id}/dealer-rating`)",
    owner: "shared",
    status: "in-progress",
    notes: "Staff who see payments, and the dealer itself; 403 `rating_not_permitted` hides it.",
  },
  "FARM-001": {
    domain: "FARM",
    title:
      "The farmers' portal: their details, enquiries, quotations, orders and complaints (`GET /portal/me`, `/portal/enquiries`, `/portal/quotations`, `/portal/orders`, `/portal/complaints`)",
    owner: "shared",
    status: "in-progress",
    notes: "FS-044. Off by default (`consumer_portal`); 403 `portal_off`, `not_a_consumer`.",
  },
  "FARM-002": {
    domain: "FARM",
    title: "A farmer records or withdraws their own consent (`PATCH /portal/me`)",
    owner: "shared",
    status: "in-progress",
  },
  "FARM-003": {
    domain: "FARM",
    title:
      "A farmer rates an installation or a service (`GET /portal/ratings`, `POST /portal/ratings`)",
    owner: "shared",
    status: "in-progress",
    notes: "FS-060. By the order or complaint number; 409 `rating_exists`, 422 `not_rateable`.",
  },
  "TRK-001": {
    domain: "TRK",
    title: "The team map: where each person on duty was last seen (`GET /tracking/team/latest`)",
    owner: "shared",
    status: "in-progress",
    notes:
      "Field tracking contract (migration 030). Polled every 60 seconds at most; the read is logged.",
  },
  "TRK-002": {
    domain: "TRK",
    title:
      "One person's day: path, stops, visits, duty and distance (`GET /tracking/users/{id}/route`)",
    owner: "shared",
    status: "in-progress",
    notes: "404 outside the user's team. Another person's route is logged.",
  },
  "TRK-003": {
    domain: "TRK",
    title:
      "Check in at a lead, a dealer or a place, with consent first (`POST /visits`, `GET /me/tracking-config`, `POST /tracking/consent`)",
    owner: "shared",
    status: "in-progress",
    notes: "409 `visit_open` names the open visit; 409 `consent_required` asks for consent.",
  },
  "TRK-004": {
    domain: "TRK",
    title:
      "An open visit: photos and check-out (`POST /visits/{id}/check-out`, `POST /visits/{id}/photos`, `GET /visits/{id}/photos/{photo_id}`)",
    owner: "shared",
    status: "in-progress",
    notes: "409 `photo_required`, `visit_closed`, `photo_limit`, `photo_window_closed`.",
  },
  "TRK-005": {
    domain: "TRK",
    title: "My visits of a day, and one visit (`GET /visits`, `GET /visits/{id}`)",
    owner: "shared",
    status: "in-progress",
  },
  "TRK-006": {
    domain: "TRK",
    title:
      "Tracking settings: the policy in force, and a new version from a date (`GET /tracking/policy`, `PUT /tracking/policy`)",
    owner: "shared",
    status: "in-progress",
    notes:
      "Versions are never edited. A new consent version asks everyone again; 409 `policy_exists`.",
  },
  "TRK-007": {
    domain: "TRK",
    title: "Who looked at whose route, visits or the team map (`GET /tracking/view-log`)",
    owner: "shared",
    status: "in-progress",
    notes: "Admin and MD read it; for anyone else it is empty.",
  },
  "TRK-008": {
    domain: "TRK",
    title: "The Android app's duty: go on and off duty, and the route recorded natively in between",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /tracking/duty/start", "POST /tracking/duty/end", "POST /locations/batch"],
    notes:
      "Capacitor shell (mobile/) plus our own Kotlin plugin: Fused location, a foreground service, Room, OkHttp, WorkManager. Uploads use the phone's device token (TRK-009).",
  },
  "TRK-009": {
    domain: "TRK",
    title:
      "The phone's device token, so the route uploads while the app is closed (`POST /tracking/device-token`)",
    owner: "shared",
    status: "in-progress",
    endpoints: ["POST /tracking/device-token"],
    notes:
      "BE-032. Asked for after duty start and on every launch while a duty is open, one call at a time. The native side keeps it sealed with an Android Keystore key and sends it on batches; on 401 or any 403 it forgets it and keeps the points.",
  },
  "BOT-001": {
    domain: "BOT",
    title: "Find an action or a record from the command menu (`GET /assistant?q=`)",
    owner: "shared",
    status: "in-progress",
    notes: "FS-045. A search box, not a chatbot. Records from 3 characters; debounced 250 ms.",
  },
  "BOT-002": {
    domain: "BOT",
    title: "Help: everything the user may do here (`GET /assistant/actions`)",
    owner: "shared",
    status: "in-progress",
  },
} as const satisfies Record<string, DataIdDefinition>;

export type DataId = keyof typeof DATA_IDS;
