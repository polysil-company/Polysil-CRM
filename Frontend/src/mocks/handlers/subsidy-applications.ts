import { http, HttpResponse } from "msw";
import { z } from "zod";

import type { LeadWire } from "@/features/leads/api/leads.schemas";
import {
  APPLICATION_DOCUMENT_MAX_BYTES,
  APPLICATION_DOCUMENT_TYPES,
  APPLICATION_DOCUMENTS_MAX,
  APPLICATION_STATUSES,
  type ApplicationDesignWire,
  type ApplicationDocumentWire,
  type ApplicationWire,
  type DocumentTypeWire,
  type StageEntryWire,
} from "@/features/subsidy/api/subsidy-applications.schemas";
import { PRINTED_SCHEMES } from "@/features/subsidy/api/subsidy-print.api";
import { buildApiUrl } from "@/lib/api/url";
import { can } from "@/lib/auth/permissions";
import { readMockRole } from "@/lib/dev/mock-settings";
import { calendarDayOf, todayInIndia } from "@/lib/format";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import { MOCK_PRODUCTS } from "@/mocks/data/quotations";
import { MOCK_ID_SPACE, mockUuid } from "@/mocks/data/reference";
import { MOCK_DEMO_DEALER, mockMeFor } from "@/mocks/data/sessions";
import { MOCK_SUBSIDY_CROPS } from "@/mocks/data/subsidy";
import {
  MOCK_DOCUMENT_TYPES,
  MOCK_STAGE_DEFS,
  type MockStageDef,
} from "@/mocks/data/subsidy-applications";
import { MOCK_DEFAULT_SCHEME, type MockScheme } from "@/mocks/data/subsidy-schemes";
import { mockTerritoryLineage } from "@/mocks/data/territories";
import { mockDb } from "@/mocks/db";

import { askPartnerToConfirmWin, recordLeadEvent } from "./lead-events";
import { quantityRefusal, rateLockRefusal } from "./rate-lock";
import { applyScenario } from "./scenario";
import { decodeCursor, encodeCursor, errorResponse, mockPdf, mockWorkbook } from "./shared";
import { calculate, checkCalculation, type CalculateBody } from "./subsidy";
import { mockScheme, schemeReady } from "./subsidy-readiness";

/**
 * SUBS-004 … SUBS-008 · Subsidy applications, with the backend's rules: who may start one, the
 * stages in any order (a remark going back or repeating), the application closing itself once
 * every stage-16 amount has its stage-17 date, cancel, the checklist's files and the PIMS sheet.
 * SUBS-015 · Reopen a closed one (`subsidy.approve`); it closes again only on an entry that
 * writes a stage-16 amount or a stage-17 date.
 */

/** SUBS-024 · The state's printed sheets (BE-057), named as the backend names them. */
export function mockSubsidyPrint(request: Request, scheme: string, number: string): Response {
  if (!PRINTED_SCHEMES.has(scheme)) {
    return errorResponse(
      422,
      "print_not_for_scheme",
      "This state's printed sheets are not built yet.",
      { scheme },
    );
  }
  const part = new URL(request.url).searchParams.get("part");
  const name =
    part === "summary"
      ? "Quotation-Summary"
      : part === "quotation-a"
        ? "Quotation-A"
        : `${scheme}-Quotation`;
  return mockPdf(`${name}-${number.replaceAll(/[^A-Za-z0-9]+/g, "-")}.pdf`);
}

const SYSTEMS = ["drip", "mini_sprinkler", "sprinkler"] as const;
const FORWARDABLE: readonly LeadWire["stage"][] = ["qualified", "quoted", "negotiation", "won"];
const PAGE_SIZE = 25;
const SEED_COUNT = 6;
const FIRST_STAGE = MOCK_STAGE_DEFS[0];

/** The date a seeded stage entry records, so the ageing report has figures to show. */
const SEED_DATE_FIELD: Readonly<Record<string, string>> = {
  submitted_wo_pending: "submission",
  farmer_share: "supply",
  wo_issued: "wo_received",
  tpa_sent: "tpa_received",
  inspection_call_pending: "tpa_cleared",
  tr_pending: "inspection_sent",
  tr_done: "tr_date",
  fp_invoice_submitted: "fp_submitted",
};

interface Caller {
  readonly view: boolean;
  /** Start, record, upload and cancel need create or edit; view-only users get 403. */
  readonly write: boolean;
  /** Reopen needs `subsidy.approve`: Admin Sales and the MD. */
  readonly approve: boolean;
  readonly user: { readonly id: string; readonly full_name: string };
}

function caller(): Caller {
  const role = readMockRole();
  const permissions = mockPermissionsFor(role);
  const me = mockMeFor(role).data;
  return {
    view: can(permissions, "subsidy", "view"),
    write: can(permissions, "subsidy", "create") || can(permissions, "subsidy", "edit"),
    approve: can(permissions, "subsidy", "approve"),
    user: { id: me.id, full_name: me.full_name },
  };
}

/** The checklist as `GET /subsidy-document-types` sends it. */
function mockDocumentTypes(): DocumentTypeWire[] {
  return MOCK_DOCUMENT_TYPES.map((type, index) => ({
    id: mockUuid(MOCK_ID_SPACE.subsidyDocument, 0x100 + index),
    code: type.code,
    name: type.name,
    is_active: true,
  }));
}

function forbidden(): Response {
  return errorResponse(403, "forbidden", "No subsidy permission.");
}

function viewOnly(): Response {
  return errorResponse(403, "forbidden", "You may view applications but not change them.");
}

function invalid(fields: Record<string, string>, code = "validation_error"): Response {
  return errorResponse(422, code, "Some fields need correcting.", fields);
}

function moved(): Response {
  return errorResponse(409, "status_changed", "The application is closed or cancelled; reload it.");
}

function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);
}

function shiftDay(day: string, days: number): string {
  return new Date(Date.parse(day) + days * 86_400_000).toISOString().slice(0, 10);
}

function statusOf(application: ApplicationWire): ApplicationWire["status"] {
  return application.status;
}

function stageByCode(code: string): MockStageDef | undefined {
  return MOCK_STAGE_DEFS.find((stage) => stage.code === code);
}

// ── the store ─────────────────────────────────────────────────────────────────────

/** SUBS-023 · The catalogue item a seeded line was picked from; a line without one was typed. */
function picked(index: number): { product_id?: string; uom?: string } {
  const product = MOCK_PRODUCTS[index];
  return product === undefined ? {} : { product_id: product.id, uom: product.uom };
}

/** A plausible request for a lead's system, so a seeded application has figures. */
function seedCalculation(system: (typeof SYSTEMS)[number], index: number): CalculateBody {
  const crop = MOCK_SUBSIDY_CROPS[index % MOCK_SUBSIDY_CROPS.length]?.crop ?? null;
  if (system === "sprinkler") {
    return {
      system_type: "sprinkler",
      crops: [
        {
          crop,
          inter_crop: null,
          area: "1.200",
          crop_spacing: "",
          lateral_spacing: "12",
          lines: [],
        },
      ],
      nozzle: "plastic",
    };
  }
  return {
    system_type: system,
    crops: [
      {
        crop,
        inter_crop: null,
        area: (1 + (index % 3) * 0.5).toFixed(3),
        crop_spacing: "",
        lateral_spacing: "1.50",
        lines: [
          {
            description: "16 mm lateral, inline 4 lph",
            uom: "Mtr.",
            rate: "12.50",
            qty: "6500",
            ...picked(1),
          },
          // the drip ones have an item typed by hand, from before the price list was required
          ...(system === "drip"
            ? [{ description: "63 mm PVC sub-main", uom: "Mtr.", rate: "142.00", qty: "120" }]
            : []),
        ],
      },
    ],
    head_lines: [
      {
        description: "Screen filter 25 m³/h",
        uom: "No.",
        rate: "6500.00",
        qty: "1",
        ...picked(3),
      },
    ],
    installation_rate_per_ha: "4000",
  };
}

function figuresFor(
  result: ReturnType<typeof calculate>,
  categoryCode: string,
): ApplicationWire["figures"] & { category: ApplicationWire["category"] } {
  let subsidy = 0;
  let farmerShare = 0;
  let category: ApplicationWire["category"] = { code: categoryCode, name: categoryCode, pct: "0" };
  for (const crop of result.crops) {
    const row = crop.categories.find((item) => item.code === categoryCode);
    if (row === undefined) continue;
    subsidy += Number(row.subsidy);
    farmerShare += Number(row.farmer_share);
    category = { code: row.code, name: row.name, pct: row.pct };
  }
  return {
    total_cost: result.total.blocks.total_incl_gst,
    subsidy: subsidy.toFixed(2),
    farmer_share: farmerShare.toFixed(2),
    category,
  };
}

function newApplication(
  lead: LeadWire,
  body: CalculateBody,
  categoryCode: string,
  surveyNo: string | null,
  createdOn: string,
): ApplicationWire {
  const serial = (mockDb.subsidyApplications?.length ?? 0) + 1;
  const result = calculate(body);
  const { category, ...figures } = figuresFor(result, categoryCode);
  const totalArea = body.crops.reduce((sum, crop) => sum + Number(crop.area), 0);
  const application: ApplicationWire = {
    id: mockUuid(MOCK_ID_SPACE.subsidyApplication, serial),
    application_no: `SA/GJ/2026-27/${String(serial).padStart(5, "0")}`,
    reg_no: null,
    status: "open",
    current_stage: {
      seq: FIRST_STAGE?.seq ?? 4,
      code: FIRST_STAGE?.code ?? "application_in_process",
      name: FIRST_STAGE?.name ?? "Application in process",
      since: createdOn,
    },
    scheme: "GGRC",
    system_type: body.system_type,
    category,
    lead: { id: lead.id, inquiry_no: lead.inquiry_no },
    farmer_name: lead.farmer_name,
    mobile: lead.mobile,
    village: lead.village,
    survey_no: surveyNo,
    territory: lead.territory,
    partner:
      lead.assigned_partner === null
        ? null
        : { id: lead.assigned_partner.id, name: lead.assigned_partner.name },
    total_area: totalArea.toFixed(3),
    group_total_area: body.group_total_area ?? null,
    figures,
    owner: lead.owner,
    owner_org_unit: lead.owner_org_unit,
    documents: { uploaded: 0, listed: MOCK_DOCUMENT_TYPES.length },
    ageing: { days_in_stage: 0, days_since_inward: null },
    full_fp_received_on: null,
    dispatched_on: null,
    created_at: new Date(`${createdOn}T10:00:00+05:30`).toISOString(),
    cancellation: null,
  };
  mockDb.subsidyCalculations.set(application.id, result);
  // Stored as the backend dumps it: the scheme always named.
  mockDb.subsidyDesigns.set(application.id, { ...body, scheme: body.scheme ?? "GGRC" });
  return application;
}

function newEntry(
  application: ApplicationWire,
  stage: MockStageDef,
  occurredOn: string,
  values: Record<string, string | null>,
  remark: string | null,
  enteredBy: Caller["user"] | null,
): StageEntryWire {
  const entries = mockDb.subsidyEntries.get(application.id) ?? [];
  const entry: StageEntryWire = {
    id: mockUuid(
      MOCK_ID_SPACE.subsidyEntry,
      [...mockDb.subsidyEntries.values()].reduce((sum, list) => sum + list.length, 0) + 1,
    ),
    stage: { seq: stage.seq, code: stage.code, name: stage.name, since: occurredOn },
    occurred_on: occurredOn,
    values,
    remark,
    entered_by: enteredBy,
    entered_at: new Date().toISOString(),
  };
  mockDb.subsidyEntries.set(application.id, [...entries, entry]);
  return entry;
}

/** The latest value of each field, across every entry. */
export function latestValues(applicationId: string): Record<string, string | null> {
  const values: Record<string, string | null> = {};
  for (const entry of mockDb.subsidyEntries.get(applicationId) ?? []) {
    Object.assign(values, entry.values);
  }
  return values;
}

/**
 * SUBS-006 · The first dispatch (IST day) of a subsidised order that names the lead, voided
 * ones left out (`subsidy-completion.md` §2).
 */
function firstDispatchFor(leadId: string): string | null {
  const days = mockDb.orders
    .filter(
      (order) =>
        order.order_type === "subsidised" &&
        (order.subsidy?.leads ?? []).some((lead) => lead.id === leadId),
    )
    .flatMap((order) => order.dispatches)
    .filter((dispatch) => dispatch.voided_at === null)
    .map((dispatch) => calendarDayOf(dispatch.dispatched_at))
    .sort();
  return days[0] ?? null;
}

/** Re-derives what follows from the entries: stage, Reg. No., ageing, closing. */
/** The stage-16 amounts and their stage-17 dates: an entry writing one may close the file. */
const PAYMENT_KEYS: ReadonlySet<string> = new Set(
  MOCK_STAGE_DEFS.flatMap((stage) => stage.fields)
    .filter((field) => field.pairsWith !== undefined)
    .flatMap((field) => [field.key, field.pairsWith ?? field.key]),
);

/**
 * Brings the derived fields up to date. With `closeCheck`, an entry that wrote a payment field
 * may close the file, as the backend checks closure only then (so a reopened file stays open).
 */
function refresh(application: ApplicationWire, closeCheck = false): void {
  // A seeded date stays until a real dispatch names the lead.
  application.dispatched_on = firstDispatchFor(application.lead.id) ?? application.dispatched_on;
  const entries = mockDb.subsidyEntries.get(application.id) ?? [];
  const last = entries.at(-1);
  if (last !== undefined) application.current_stage = last.stage;
  const values = latestValues(application.id);
  const regNo = values.reg_no;
  if (regNo !== undefined) application.reg_no = regNo === null || regNo === "" ? null : regNo;
  const today = todayInIndia();
  const firstInward = entries.find((entry) => entry.stage.code === FIRST_STAGE?.code);
  const inward = values.app_inward ?? firstInward?.occurred_on ?? null;
  application.ageing = {
    days_in_stage: daysBetween(application.current_stage.since, today),
    days_since_inward: inward === null ? null : daysBetween(inward, today),
  };
  const files = mockDb.subsidyDocuments.get(application.id);
  application.documents = {
    uploaded:
      files === undefined ? 0 : [...files.values()].filter((list) => list.length > 0).length,
    listed: MOCK_DOCUMENT_TYPES.length,
  };
  // Closes once every stage-16 amount entered has its stage-17 received date.
  const amounts = MOCK_STAGE_DEFS.flatMap((stage) => stage.fields).filter(
    (field) => field.pairsWith !== undefined,
  );
  const entered = amounts.filter((field) => (values[field.key] ?? "") !== "");
  if (
    closeCheck &&
    application.status === "open" &&
    entered.length > 0 &&
    entered.every((field) => (values[field.pairsWith ?? ""] ?? "") !== "")
  ) {
    application.status = "full_fp_received";
    application.full_fp_received_on = today;
  }
}

/** One file through every stage, every payment received: closed, so it can be reopened. */
function seedClosed(lead: LeadWire, today: string): void {
  const system = SYSTEMS.find((item) => item === lead.mis_system) ?? "drip";
  const started = shiftDay(today, -120);
  const application = newApplication(
    lead,
    seedCalculation(system, SEED_COUNT),
    "small_farmer",
    "214/1",
    started,
  );
  mockDb.subsidyApplications?.push(application);
  const last = MOCK_STAGE_DEFS.length - 1;
  MOCK_STAGE_DEFS.forEach((stage, step) => {
    const day = shiftDay(started, step * 6);
    const key = SEED_DATE_FIELD[stage.code];
    const values: Record<string, string | null> =
      step === 0
        ? { app_inward: day, reg_no: "GGRC/24/214" }
        : key === undefined
          ? {}
          : { [key]: day };
    if (stage.code === "fp_cleared_pay_pending") {
      Object.assign(values, {
        fp_cleared: day,
        pfms_amt: "38500.00",
        state_share_amt: "16500.00",
        fp_farmer_share_amt: "9200.00",
      });
    }
    if (step === last) {
      Object.assign(values, {
        pfms_received: day,
        state_share_received: day,
        farmer_share_received: day,
      });
    }
    newEntry(application, stage, day, values, null, lead.owner);
  });
  refresh(application, true);
  // FS-110 Part D: whoever handled the lead set the dealer's 5% before it closed.
  if (lead.assigned_partner !== null) lead.commission_pct ??= "5.00";
  // closed on the day the last payment came in, not today
  application.full_fp_received_on = shiftDay(started, last * 6);
}

/** Seeds a few applications from subsidised leads on first use, at different stages. */
export function mockApplications(): ApplicationWire[] {
  if (mockDb.subsidyApplications !== null) return mockDb.subsidyApplications;
  mockDb.subsidyApplications = [];
  const today = todayInIndia();
  const leads = mockDb.leads.filter(
    (lead) =>
      lead.inquiry_type === "subsidised" &&
      lead.stage === "won" &&
      SYSTEMS.some((system) => system === lead.mis_system),
  );
  leads.slice(0, SEED_COUNT).forEach((lead, index) => {
    const system = SYSTEMS.find((item) => item === lead.mis_system) ?? "drip";
    const started = shiftDay(today, -(60 - index * 9));
    const application = newApplication(
      lead,
      seedCalculation(system, index),
      index % 3 === 2 ? "sc_st" : "small_farmer",
      index % 2 === 0 ? `${String(100 + index)}/2` : null,
      started,
    );
    mockDb.subsidyApplications?.unshift(application);
    const first = MOCK_STAGE_DEFS[0];
    if (first !== undefined) {
      newEntry(
        application,
        first,
        started,
        {
          app_inward: started,
          reg_no: index > 0 ? `GGRC/24/${String(index).padStart(3, "0")}` : null,
        },
        null,
        lead.owner,
      );
    }
    // Later applications have moved further along.
    MOCK_STAGE_DEFS.slice(1, 1 + index * 2).forEach((stage, step) => {
      const shifted = shiftDay(started, (step + 1) * 2);
      // Never after today: a business date can't be in the future.
      const day = shifted > today ? today : shifted;
      const key = SEED_DATE_FIELD[stage.code];
      newEntry(application, stage, day, key === undefined ? {} : { [key]: day }, null, lead.owner);
    });
    // One file, short of stage 7, whose subsidised order has already gone out
    if (index === 1) application.dispatched_on = shiftDay(today, -3);
    if (index === SEED_COUNT - 1) {
      application.status = "cancelled";
      application.cancellation = { reason: "The farmer chose a commercial purchase instead." };
    }
    refresh(application, true);
  });
  const closedLead = leads[SEED_COUNT];
  if (closedLead !== undefined) seedClosed(closedLead, today);
  // FS-110 Part D: two older closed files of the demo dealer's, so My commissions has history.
  leads.slice(SEED_COUNT + 1, SEED_COUNT + 3).forEach((lead, index) => {
    lead.assigned_partner = { ...MOCK_DEMO_DEALER, partner_type: "dealer" };
    seedClosed(lead, shiftDay(today, -(45 + index * 60)));
  });
  return mockDb.subsidyApplications;
}

function findApplication(applicationId: unknown): ApplicationWire | Response {
  const found = mockApplications().find((item) => item.id === applicationId);
  return found ?? errorResponse(404, "not_found", "Not an application in your scope.");
}

function documentsOf(applicationId: string): Map<string, ApplicationDocumentWire[]> {
  const known = mockDb.subsidyDocuments.get(applicationId);
  if (known !== undefined) return known;
  const fresh = new Map<string, ApplicationDocumentWire[]>();
  mockDb.subsidyDocuments.set(applicationId, fresh);
  return fresh;
}

function objectUrlOf(file: Blob): string {
  try {
    return URL.createObjectURL(file);
  } catch {
    return "/icon.png";
  }
}

// ── request shapes ────────────────────────────────────────────────────────────────

const createSchema = z.object({
  lead_id: z.string().min(1),
  category_code: z.string().min(1).max(60),
  calculation: z.unknown(),
  survey_no: z.string().max(100).nullish(),
});

const stageSchema = z.object({
  stage_code: z.string().min(1).max(60),
  occurred_on: z.iso.date(),
  values: z.record(z.string(), z.string().nullable()).default({}),
  remark: z.string().trim().max(1000).nullish(),
});

const cancelSchema = z.object({ reason: z.string().trim().min(1).max(500) });
const reopenSchema = z.object({ reason: z.string().trim().min(1).max(500) });

/**
 * The scheme an application on this lead uses, as `subsidy_scheme_for_lead` finds it: the active
 * scheme of the lead's state; in legacy mode (no active scheme names a state) the one active
 * scheme. A Response is the backend's 422.
 */
export function schemeForLead(territoryId: string): MockScheme | Response {
  const state = mockTerritoryLineage(territoryId).find((territory) => territory.level === "state");
  if (state === undefined) {
    return errorResponse(
      422,
      "territory_without_state_code",
      "The lead's territory sits under no state.",
    );
  }
  const active = mockDb.subsidySchemes.filter((scheme) => scheme.is_active);
  const own = active.find((scheme) => scheme.state_territory_id === state.id);
  if (own !== undefined) return own;
  const legacy = active.every((scheme) => scheme.state_territory_id === null) ? active : [];
  const [only] = legacy;
  if (only !== undefined && legacy.length === 1) return only;
  return errorResponse(422, "no_scheme_for_state", "No active subsidy scheme covers this state.");
}

/** The backend's per-type checks on a stage's values. */
function valueProblems(
  stage: MockStageDef,
  values: Record<string, string | null>,
): Record<string, string> {
  const fields: Record<string, string> = {};
  const today = todayInIndia();
  for (const [key, value] of Object.entries(values)) {
    const field = stage.fields.find((item) => item.key === key);
    const at = `values.${key}`;
    if (field === undefined) {
      fields[at] = "not a field of this stage";
      continue;
    }
    if (value === null || value === "") continue;
    if (field.type === "date") {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) fields[at] = "a date, YYYY-MM-DD";
      else if (value > today) fields[at] = "not after today";
    } else if (field.type === "amount") {
      if (!/^\d+(\.\d{1,2})?$/.test(value)) fields[at] = "an amount, at most two decimals";
      else if (Number(value) >= 1e12) fields[at] = "too large";
    } else if (value.length > 500) {
      fields[at] = "up to 500 characters";
    }
  }
  return fields;
}

const base = (rest = ""): string => buildApiUrl(`/subsidy-applications${rest}`);

export const subsidyApplicationHandlers = [
  http.get(buildApiUrl("/subsidy-schemes/for-lead/:leadId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const lead = mockDb.leads.find((item) => item.id === params.leadId);
    if (lead === undefined) return errorResponse(404, "not_found", "No such visible lead.");
    const scheme = schemeForLead(lead.territory.id);
    if (scheme instanceof Response) return scheme;
    return HttpResponse.json({
      data: { code: scheme.code, name: scheme.name, ready: schemeReady(scheme, todayInIndia()) },
    });
  }),

  http.get(buildApiUrl("/subsidy-stages"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const scheme = mockScheme(new URL(request.url).searchParams.get("scheme"));
    if (scheme === undefined) return errorResponse(404, "not_found", "No such scheme.");
    return HttpResponse.json({
      data: MOCK_STAGE_DEFS.flatMap((stage) => {
        // The scheme's own names: an administrator may have renamed a stage (SUBS-014).
        const own = scheme.stages.find((item) => item.code === stage.code);
        return own === undefined || !own.is_active ? [] : [{ ...stage, name: own.name }];
      }).map((stage) => ({
        seq: stage.seq,
        code: stage.code,
        name: stage.name,
        fields: stage.fields.map((field) => ({
          key: field.key,
          label: field.label,
          type: field.type,
          required: false,
        })),
      })),
    });
  }),

  http.get(base(), async ({ request }) => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const url = new URL(request.url);
    const status = url.searchParams.get("status");
    const stage = url.searchParams.get("stage");
    const q = (url.searchParams.get("q") ?? "").trim().toLowerCase();
    const leadId = url.searchParams.get("lead_id");
    if (status !== null && !APPLICATION_STATUSES.some((item) => item === status)) {
      return invalid({ status: "open, full_fp_received or cancelled" });
    }
    const rows =
      scenario === "empty"
        ? []
        : mockApplications().filter(
            (row) =>
              (status === null || row.status === status) &&
              (stage === null || row.current_stage.code === stage) &&
              (leadId === null || row.lead.id === leadId) &&
              (q === "" ||
                row.application_no.toLowerCase().includes(q) ||
                (row.reg_no ?? "").toLowerCase().includes(q) ||
                row.farmer_name.toLowerCase().includes(q)),
          );
    const cursor = url.searchParams.get("cursor");
    const offset = cursor === null ? 0 : (decodeCursor(cursor) ?? 0);
    const limit = Number(url.searchParams.get("limit") ?? PAGE_SIZE);
    const page = rows.slice(offset, offset + limit);
    return HttpResponse.json({
      data: page,
      meta: { next_cursor: offset + limit < rows.length ? encodeCursor(offset + limit) : null },
    });
  }),

  http.get(base("/export"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    return mockWorkbook(
      "subsidy-applications",
      ["Application No.", "Reg. No.", "Farmer", "Stage", "Days in stage", "Status"],
      mockApplications().map((row) => [
        row.application_no,
        row.reg_no ?? "",
        row.farmer_name,
        row.current_stage.name,
        String(row.ageing.days_in_stage),
        row.status,
      ]),
      request,
    );
  }),

  http.post(base(), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const who = caller();
    if (!who.view) return forbidden();
    if (!who.write) return viewOnly();
    const raw = await request.text();
    const key = request.headers.get("idempotency-key");
    const replay = key === null ? undefined : mockDb.subsidyWrites.get(key);
    if (replay !== undefined) {
      if (replay.body !== raw) {
        return errorResponse(
          409,
          "idempotency_key_reused",
          "That key was used for another request.",
        );
      }
      const earlier = mockApplications().find((item) => item.id === replay.applicationId);
      if (earlier !== undefined) return HttpResponse.json({ data: earlier }, { status: 201 });
    }
    const parsed = createSchema.safeParse(JSON.parse(raw));
    if (!parsed.success) return invalid({ lead_id: "required", category_code: "required" });
    const lead = mockDb.leads.find((item) => item.id === parsed.data.lead_id);
    if (lead === undefined) return errorResponse(404, "not_found", "Not a lead in your scope.");
    if (lead.inquiry_type !== "subsidised") {
      return invalid(
        { lead_id: "the lead's inquiry type is not subsidised" },
        "lead_not_subsidised",
      );
    }
    if (!FORWARDABLE.includes(lead.stage)) {
      return invalid(
        { lead_id: "the lead is not qualified, quoted, in negotiation or won" },
        "lead_not_forwardable",
      );
    }
    const system = SYSTEMS.find((item) => item === lead.mis_system);
    if (system === undefined) {
      return invalid(
        { lead_id: "the lead's system has no subsidy calculation" },
        "lead_system_not_subsidised",
      );
    }
    if (
      mockApplications().some((item) => item.lead.id === lead.id && item.status !== "cancelled")
    ) {
      return invalid({ lead_id: "the lead already has a live application" }, "already_forwarded");
    }
    const checked = checkCalculation(parsed.data.calculation);
    if ("fields" in checked) {
      return invalid(
        Object.fromEntries(
          Object.entries(checked.fields).map(([path, reason]) => [`calculation.${path}`, reason]),
        ),
      );
    }
    const scheme = schemeForLead(lead.territory.id);
    if (scheme instanceof Response) return scheme;
    if ((checked.body.scheme ?? MOCK_DEFAULT_SCHEME).toUpperCase() !== scheme.code) {
      return invalid({ "calculation.scheme": "not the lead's scheme" });
    }
    if (checked.body.system_type !== system) {
      return invalid({ "calculation.system_type": "must be the lead's system" });
    }
    // FS-110 Part A · a GGRC application's lines are the price list's
    if (scheme.code.toUpperCase() === "GGRC") {
      const locked = rateLockRefusal(parsed.data.calculation);
      if (locked !== null) return locked;
    }
    const badQuantity = quantityRefusal(parsed.data.calculation);
    if (badQuantity !== null) return badQuantity;
    const result = calculate(checked.body);
    const notApplying = result.crops.find(
      (crop) =>
        crop.categories.find((row) => row.code === parsed.data.category_code)?.applicable !== true,
    );
    if (notApplying !== undefined) {
      return invalid({
        category_code: `does not apply on ${notApplying.crop ?? "a crop"}; choose another category`,
      });
    }
    const today = todayInIndia();
    const application = newApplication(
      lead,
      checked.body,
      parsed.data.category_code,
      parsed.data.survey_no?.trim() || null,
      today,
    );
    mockApplications().unshift(application);
    if (FIRST_STAGE !== undefined) newEntry(application, FIRST_STAGE, today, {}, null, who.user);
    refresh(application);
    // LEAD-021 · A partner's lead waits for the partner to confirm (FS-105).
    if (lead.stage !== "won" && !askPartnerToConfirmWin(lead, "subsidy_application")) {
      recordLeadEvent(lead, "lead.stage_changed", {
        from: lead.stage,
        to: "won",
        via: "subsidy_application",
      });
      lead.stage = "won";
    }
    recordLeadEvent(lead, "subsidy.created", { application_no: application.application_no });
    if (key !== null) mockDb.subsidyWrites.set(key, { body: raw, applicationId: application.id });
    return HttpResponse.json({ data: application }, { status: 201 });
  }),

  http.get(base("/:applicationId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    refresh(application);
    return HttpResponse.json({ data: application });
  }),

  http.get(base("/:applicationId/calculation"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    const stored = mockDb.subsidyCalculations.get(application.id);
    if (stored === undefined) return errorResponse(404, "not_found", "No stored calculation.");
    return HttpResponse.json({ data: stored });
  }),

  // SUBS-023 · BE-053: the stored request, untouched.
  http.get(base("/:applicationId/calculation-request"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    const calculation = mockDb.subsidyDesigns.get(application.id);
    if (calculation === undefined) return errorResponse(404, "not_found", "No stored design.");
    const data: ApplicationDesignWire["data"] = {
      application_no: application.application_no,
      lead_id: application.lead.id,
      category_code: application.category.code,
      calculation,
    };
    return HttpResponse.json({ data });
  }),

  http.get(base("/:applicationId/stages"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    return HttpResponse.json({ data: mockDb.subsidyEntries.get(application.id) ?? [] });
  }),

  http.post(base("/:applicationId/stages"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const who = caller();
    if (!who.view) return forbidden();
    if (!who.write) return viewOnly();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    if (application.status !== "open") return moved();
    const parsed = stageSchema.safeParse(await request.json());
    if (!parsed.success) {
      const fields: Record<string, string> = {};
      for (const issue of parsed.error.issues) {
        fields[issue.path.map(String).join(".")] =
          issue.path[0] === "values" ? "a string or null, never a number" : issue.message;
      }
      return invalid(fields);
    }
    const body = parsed.data;
    const stage = stageByCode(body.stage_code);
    if (stage === undefined) return invalid({ stage_code: "not a stage of this scheme" });
    if (body.occurred_on > todayInIndia()) return invalid({ occurred_on: "not after today" });
    const problems = valueProblems(stage, body.values);
    if (Object.keys(problems).length > 0) return invalid(problems);
    const remark = body.remark?.trim() || null;
    if (stage.seq <= application.current_stage.seq && remark === null) {
      return invalid({ remark: "a remark is needed going back, or for the same stage" });
    }
    const values = Object.fromEntries(
      Object.entries(body.values).map(([key, value]) => [key, value === "" ? null : value]),
    );
    // Stage 7 takes the dispatch date as the supply date when the key isn't sent (§2)
    const takesSupply = stage.fields.some((field) => field.key === "supply");
    const dispatched = application.dispatched_on ?? null;
    if (takesSupply && !("supply" in body.values) && dispatched !== null) {
      values.supply = dispatched;
    }
    const before = application.current_stage.seq;
    newEntry(application, stage, body.occurred_on, values, remark, who.user);
    refresh(
      application,
      Object.entries(values).some(([key, value]) => value !== null && PAYMENT_KEYS.has(key)),
    );
    const lead = mockDb.leads.find((item) => item.id === application.lead.id);
    if (lead !== undefined) {
      recordLeadEvent(lead, "subsidy.stage_recorded", {
        application_no: application.application_no,
        stage: stage.name,
        direction: stage.seq > before ? "forward" : stage.seq === before ? "same" : "back",
      });
      // Read afresh: recording the stage may just have closed it.
      if (statusOf(application) === "full_fp_received") {
        recordLeadEvent(lead, "subsidy.closed", { application_no: application.application_no });
      }
    }
    return HttpResponse.json({ data: application }, { status: 201 });
  }),

  http.post(base("/:applicationId/cancel"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const who = caller();
    if (!who.view) return forbidden();
    if (!who.write) return viewOnly();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    if (application.status !== "open") return moved();
    const parsed = cancelSchema.safeParse(await request.json());
    if (!parsed.success) return invalid({ reason: "1 to 500 characters" });
    application.status = "cancelled";
    application.cancellation = { reason: parsed.data.reason };
    const lead = mockDb.leads.find((item) => item.id === application.lead.id);
    if (lead !== undefined) {
      recordLeadEvent(lead, "subsidy.cancelled", {
        application_no: application.application_no,
        reason: parsed.data.reason,
      });
    }
    return HttpResponse.json({ data: application });
  }),

  /** SUBS-015 · Reopen a closed file: `subsidy.approve` only; its stages and values stay. */
  http.post(base("/:applicationId/reopen"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const who = caller();
    if (!who.view) return forbidden();
    if (!who.approve) return errorResponse(403, "forbidden", "You may not reopen applications.");
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    const parsed = reopenSchema.safeParse(await request.json());
    if (!parsed.success) return invalid({ reason: "Required." });
    if (application.status !== "full_fp_received") {
      return errorResponse(
        409,
        "application_not_closed",
        "Only a closed application can be reopened.",
      );
    }
    application.status = "open";
    application.full_fp_received_on = null;
    refresh(application);
    const lead = mockDb.leads.find((item) => item.id === application.lead.id);
    if (lead !== undefined) {
      recordLeadEvent(lead, "subsidy.reopened", {
        application_no: application.application_no,
        reason: parsed.data.reason,
      });
    }
    return HttpResponse.json({ data: application });
  }),

  /** SUBS-007 · The checklist every application is given. */
  http.get(buildApiUrl("/subsidy-document-types"), async () => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    return HttpResponse.json({ data: mockDocumentTypes() });
  }),

  http.get(base("/:applicationId/documents"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    const files = documentsOf(application.id);
    return HttpResponse.json({
      data: mockDocumentTypes().map((type) => ({ type, files: files.get(type.code) ?? [] })),
    });
  }),

  http.post(base("/:applicationId/documents"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const who = caller();
    if (!who.view) return forbidden();
    if (!who.write) return viewOnly();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    if (application.status === "cancelled") return moved();
    const form = await request.formData();
    const file = form.get("file");
    const documentType = form.get("document_type");
    // A shape check, not `instanceof File`: the parsed part may come from another realm.
    if (file === null || typeof file === "string") return invalid({ file: "a file is needed" });
    if (
      typeof documentType !== "string" ||
      !MOCK_DOCUMENT_TYPES.some((type) => type.code === documentType)
    ) {
      return invalid({ document_type: "not on the checklist" });
    }
    if (file.size === 0) return invalid({ file: "empty" });
    if (file.size > APPLICATION_DOCUMENT_MAX_BYTES) {
      return errorResponse(413, "payload_too_large", "Up to 10 MB.");
    }
    if (!APPLICATION_DOCUMENT_TYPES.some((type) => type === file.type)) {
      return errorResponse(422, "attachment_type", "PDF, JPEG, PNG, WebP or HEIC only.", {
        file: "not an accepted type",
      });
    }
    const files = documentsOf(application.id);
    const all = [...files.values()].flat();
    const same = all.find((item) => item.filename === file.name && item.size_bytes === file.size);
    if (same !== undefined) return HttpResponse.json({ data: same });
    if (all.length >= APPLICATION_DOCUMENTS_MAX) {
      return errorResponse(422, "too_many_documents", "Up to 40 files per application.");
    }
    const document: ApplicationDocumentWire = {
      id: mockUuid(MOCK_ID_SPACE.subsidyDocument, mockDb.subsidyFiles.size + 1),
      content_type: file.type,
      size_bytes: file.size,
      filename: file.name,
      uploaded_by: who.user,
      created_at: new Date().toISOString(),
    };
    mockDb.subsidyFiles.set(document.id, file);
    files.set(documentType, [...(files.get(documentType) ?? []), document]);
    refresh(application);
    const lead = mockDb.leads.find((item) => item.id === application.lead.id);
    if (lead !== undefined) {
      recordLeadEvent(lead, "subsidy.document_added", {
        application_no: application.application_no,
        document_type: documentType,
      });
    }
    return HttpResponse.json({ data: document }, { status: 201 });
  }),

  http.get(base("/:applicationId/documents/:documentId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    const known = [...documentsOf(application.id).values()]
      .flat()
      .some((item) => item.id === params.documentId);
    if (!known) return errorResponse(404, "not_found", "No such file.");
    const file =
      typeof params.documentId === "string"
        ? mockDb.subsidyFiles.get(params.documentId)
        : undefined;
    return HttpResponse.json({
      data: {
        url: file === undefined ? "/icon.png" : objectUrlOf(file),
        expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
      },
    });
  }),

  http.get(base("/:applicationId/pims.xlsx"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    return mockWorkbook(
      `pims-${application.application_no.replaceAll("/", "-")}`,
      [
        "CostType",
        "Crop",
        "ItemCode",
        "Item",
        "Size",
        "Unit",
        "Rate",
        "Quantity",
        "Amount",
        "Remark",
      ],
      [],
    );
  }),

  http.get(base("/:applicationId/subsidy-quotation.pdf"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!caller().view) return forbidden();
    const application = findApplication(params.applicationId);
    if (application instanceof Response) return application;
    return mockSubsidyPrint(request, application.scheme, application.application_no);
  }),
];
