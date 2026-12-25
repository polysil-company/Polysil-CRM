import { http, HttpResponse } from "msw";
import { z } from "zod";

import {
  AREA_UNITS,
  INSTALLATION_SCOPES,
  PARTNER_TYPES,
  type PartnerType,
} from "@/features/dealer-applications/api/data-sheet.schemas";
import {
  DEALER_APPLICATION_STATUSES,
  FIRM_TYPES,
  OPEN_STATUSES,
  type DealerApplicationWire,
} from "@/features/dealer-applications/api/dealer-applications.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { can } from "@/lib/auth/permissions";
import { isPartnerRole } from "@/lib/auth/roles";
import { MOCK_OTP_CODE, readMockRole } from "@/lib/dev/mock-settings";
import { normalizeIndianMobile, todayInIndia } from "@/lib/format";
import type { MockDealerApplication } from "@/mocks/data/dealer-applications";
import type { MockDocument } from "@/mocks/data/documents";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import { MOCK_ID_SPACE, MOCK_STAFF, mockUuid } from "@/mocks/data/reference";
import { mockMeFor } from "@/mocks/data/sessions";
import {
  findMockTerritory,
  MOCK_TERRITORIES,
  mockTerritoryLineage,
} from "@/mocks/data/territories";
import { mockDb } from "@/mocks/db";

import { addMockPartner, gstinLookup } from "./partners";
import { applyScenario } from "./scenario";
import { mockDepositFor, mockSettings } from "./settings";
import { errorResponse, readMultipart } from "./shared";

/**
 * CHNL-007 · Dealer applications for the mock backend, following `dealer_applications.py`:
 *  - staff who see partners start, read, fill, submit, withdraw and renew;
 *  - the roles the company settings name for the type, never whoever started it, decide a
 *    submitted one;
 *  - `missing` names the fields and documents still needed; submitting needs none missing;
 *  - the link (`apply_url`) is in the answer only after creating it or renewing it;
 *  - FS-071: an application makes a dealer or a distributor, carries the data sheet, and the
 *    company settings name the extra fields each type must have;
 *  - FS-071: the type's deposit is copied from its setting at the start; it is recorded with
 *    a pay slip, or lowered by the roles the settings name; approval waits until it is paid.
 */

const GSTIN_PATTERN = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
const PAN_PATTERN = /^[A-Z]{5}\d{4}[A-Z]$/;
const IFSC_PATTERN = /^[A-Z]{4}0[A-Z0-9]{6}$/;
const LINK_DAYS = 30;
/** The roles that decide, besides Admin: State Manager or above (role level 3+). */
/** The mock's role as the backend's role code, for the settings that name roles. */
const BACKEND_ROLE: Readonly<Record<string, string>> = {
  admin: "admin_sales",
  employee: "field_officer",
  qa_manager: "qc_manager",
};

const DAY = 24 * 60 * 60 * 1000;

function caller(): { id: string; full_name: string } {
  const me = mockMeFor(readMockRole()).data;
  return { id: me.id, full_name: me.full_name };
}

function seesPartners(): boolean {
  const role = readMockRole();
  return !isPartnerRole(role) && can(mockPermissionsFor(role), "partners", "view");
}

function forbidden(): Response {
  return errorResponse(
    403,
    "insufficient_permission",
    "Dealer applications are for staff who see partners.",
  );
}

function notFound(): Response {
  return errorResponse(404, "not_found", "No such application.");
}

function closed(): Response {
  return errorResponse(409, "application_closed", "This application is closed to changes.");
}

function invalid(fields: Record<string, string>, code = "validation_error"): Response {
  return errorResponse(422, code, "Some fields need correcting.", fields);
}

/** Where the applicant fills it in: this app's own `/dealer-apply/<token>` page. */
function applyUrl(token: string): string {
  const origin = typeof window === "undefined" ? "http://localhost:3000" : window.location.origin;
  return `${origin}/dealer-apply/${token}`;
}

function newToken(): string {
  return `apply-${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`;
}

function documentsOf(applicationId: string): Set<string> {
  return new Set(
    mockDb.documents
      .filter(
        (document) =>
          !document.removed &&
          document.record_type === "dealer_application" &&
          document.record_id === applicationId,
      )
      .map((document) => document.doc_type),
  );
}

/** FS-071 · The extra fields the company settings require of this type (`*_application_required`). */
function requiredExtras(application: MockDealerApplication): string[] {
  const key =
    application.partner_type === "distributor"
      ? "distributor_application_required"
      : "dealer_application_required";
  const value = mockSettings().find((setting) => setting.key === key)?.value;
  return Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
}

/** Whether a required extra is filled in, as `dealer_application_missing` reads each. */
function extraFilled(
  application: MockDealerApplication,
  extra: string,
  docs: Set<string>,
): boolean {
  const filled = (value: unknown): boolean =>
    value !== null &&
    value !== undefined &&
    value !== "" &&
    !(Array.isArray(value) && value.length === 0);
  switch (extra) {
    case "vehicles":
      return [application.two_wheelers, application.cars, application.other_vehicles].some(filled);
    case "staff_counts":
      return filled(application.sales_executives) && filled(application.technicians);
    case "shop_photo":
    case "shop_licence":
      return docs.has(extra);
    default:
      return filled(Object.entries(application).find(([key]) => key === extra)?.[1]);
  }
}

/** The backend's `dealer_application_missing`: fields first, then the documents. */
export function missingOf(application: MockDealerApplication): string[] {
  const docs = documentsOf(application.id);
  const extras = requiredExtras(application).filter(
    (extra) => !extraFilled(application, extra, docs),
  );
  const missing = [
    application.firm_type === null ? "firm_type" : null,
    application.gst_registered && application.gstin === null ? "gstin" : null,
    application.pan === null ? "pan" : null,
    application.address === null ? "address" : null,
    application.pincode === null ? "pincode" : null,
    application.bank_account_name === null ? "bank_account_name" : null,
    application.bank_account_no === null ? "bank_account_no" : null,
    application.bank_ifsc === null ? "bank_ifsc" : null,
    application.gst_registered && !docs.has("gst_certificate") ? "gst_certificate" : null,
    docs.has("pan_card") ? null : "pan_card",
    docs.has("cancelled_cheque") ? null : "cancelled_cheque",
    ...extras,
  ];
  return [...new Set(missing.filter((item) => item !== null))].sort();
}

/** FS-071 · Who decides this type: the company setting `*_application_deciders`. */
function decidersOf(application: MockDealerApplication): readonly string[] {
  const key =
    application.partner_type === "distributor"
      ? "distributor_application_deciders"
      : "dealer_application_deciders";
  const value = mockSettings().find((setting) => setting.key === key)?.value;
  return Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
}

type MockDeposit = NonNullable<MockDealerApplication["deposit"]>;

/**
 * FS-071, FS-102 · The type's deposit, in rupees with two decimals: the territory's state in
 * the by-state map first, else the any-other-state setting.
 */
function depositFor(type: PartnerType, territoryId: string): string {
  const state = mockTerritoryLineage(territoryId).find((territory) => territory.level === "state");
  return mockDepositFor(type, state?.code ?? null).toFixed(2);
}

function newDeposit(amount: string): MockDeposit {
  return {
    status: Number(amount) > 0 ? "pending" : "not_required",
    amount_set: amount,
    amount_due: amount,
    paid_amount: null,
    paid_on: null,
    reference: null,
    slip_id: null,
    history: [],
  };
}

/** `dealer_application_deposit_status()`: paid, waived, pending or not required. */
function depositStatusOf(deposit: MockDeposit): MockDeposit["status"] {
  const due = Number(deposit.amount_due);
  if (deposit.paid_amount != null && Number(deposit.paid_amount) >= due) return "paid";
  if (due === 0 && deposit.history.some((entry) => entry.kind === "relaxation")) return "waived";
  return due > 0 ? "pending" : "not_required";
}

function depositOf(application: MockDealerApplication): MockDeposit {
  const deposit = application.deposit ?? newDeposit("0.00");
  application.deposit = deposit;
  return deposit;
}

function mayRelax(application: MockDealerApplication): boolean {
  const deposit = depositOf(application);
  const role = readMockRole();
  const roles = mockSettings().find((setting) => setting.key === "deposit_relaxation_roles")?.value;
  return (
    OPEN_STATUSES.some((status) => status === application.status) &&
    application.created_by?.id !== caller().id &&
    !deposit.history.some((entry) => entry.kind === "payment") &&
    Number(deposit.amount_due) > 0 &&
    Array.isArray(roles) &&
    roles.includes(BACKEND_ROLE[role] ?? role)
  );
}

function mayDecide(application: MockDealerApplication): boolean {
  const role = readMockRole();
  return (
    application.status === "submitted" &&
    decidersOf(application).includes(BACKEND_ROLE[role] ?? role) &&
    application.created_by?.id !== caller().id
  );
}

/** The application as the API sends it, with what is missing and what the reader may do. */
export function dealerApplicationWire(
  application: MockDealerApplication,
  withLink = false,
): DealerApplicationWire {
  const { token, session: _session, lastCodeAt: _lastCodeAt, ...stored } = application;
  const open = OPEN_STATUSES.some((status) => status === application.status);
  const decide = mayDecide(application);
  const seesBank = decide || can(mockPermissionsFor(readMockRole()), "partners", "edit");
  const account = application.bank_account_no;
  return {
    ...stored,
    bank_account_no: account === null || seesBank ? account : `XXXX${account.slice(-4)}`,
    missing: missingOf(application),
    apply_url: withLink ? applyUrl(token) : null,
    can: {
      edit: open,
      decide,
      withdraw: open,
      renew: application.status === "draft" || application.status === "returned",
      record_deposit: open && Number(depositOf(application).amount_due) > 0,
      relax_deposit: mayRelax(application),
    },
  };
}

function blankApplication(input: {
  firm: string;
  contact: string;
  mobile: string;
  territory: { id: string; name: string };
  leadId: string | null;
  by: { id: string; full_name: string } | null;
  createdAt: string;
  serial: number;
  partnerType?: PartnerType;
}): MockDealerApplication {
  return {
    id: mockUuid(MOCK_ID_SPACE.dealerApplication, input.serial),
    token: newToken(),
    status: "draft",
    partner_type: input.partnerType ?? "dealer",
    deposit: newDeposit(depositFor(input.partnerType ?? "dealer", input.territory.id)),
    firm_name: input.firm,
    contact_name: input.contact,
    mobile: input.mobile,
    territory: input.territory,
    lead_id: input.leadId,
    firm_type: null,
    gst_registered: true,
    gstin: null,
    pan: null,
    address: null,
    pincode: null,
    email: null,
    godown_address: null,
    years_in_business: null,
    current_brands: null,
    notes: null,
    bank_account_name: null,
    bank_account_no: null,
    bank_ifsc: null,
    ...EMPTY_DATA_SHEET,
    gst_lookup: null,
    gst_state_mismatch: false,
    partner_id: null,
    user_id: null,
    decided_by: null,
    decided_at: null,
    decision_remark: null,
    link_expires_at: new Date(Date.parse(input.createdAt) + LINK_DAYS * DAY).toISOString(),
    created_by: input.by,
    created_at: input.createdAt,
    submitted_at: null,
  };
}

/** FS-071 · A new application's data sheet: nothing filled in yet. */
const EMPTY_DATA_SHEET = {
  telephone: null,
  established_on: null,
  bank_name: null,
  bank_branch: null,
  bank_address: null,
  working_capital: null,
  other_sources_lakhs: null,
  working_capital_total_lakhs: null,
  two_wheelers: null,
  cars: null,
  other_vehicles: null,
  office_area: null,
  godown_area: null,
  area_unit: "sq_ft",
  manpower: null,
  previous_installations: null,
  sales_executives: null,
  technicians: null,
  appointment_place: null,
} as const;

/** FS-071 · A stand-in for a printed sheet: a PDF header and the name the backend would give. */
function mockPdf(filename: string): Response {
  return new HttpResponse("%PDF-1.4\n% Polysil mock data sheet\n", {
    headers: {
      "content-type": "application/pdf",
      "content-disposition": `attachment; filename="${filename}"`,
    },
  });
}

/** Replays: the same Idempotency-Key and body answer the first response again. */
const replays = new Map<string, { body: string; response: () => Response }>();

/** A few applications at different steps, started by a colleague so a manager may decide. */
export function mockDealerApplications(): MockDealerApplication[] {
  if (mockDb.dealerApplications !== null) return mockDb.dealerApplications;
  replays.clear();
  const districts = MOCK_TERRITORIES.filter((territory) => territory.level === "district");
  const by = MOCK_STAFF[1] ?? null;
  const now = Date.now();
  const at = (days: number): string => new Date(now - days * DAY).toISOString();
  const place = (index: number): { id: string; name: string } => {
    const district = districts[index % Math.max(districts.length, 1)];
    return district === undefined
      ? { id: "unknown", name: "Unknown" }
      : { id: district.id, name: district.name };
  };
  const complete = {
    firm_type: "proprietorship",
    gst_registered: true,
    pan: "AAACP1234F",
    address: "Shop 4, Market Yard, Rajkot",
    pincode: "360001",
    bank_account_name: "Patel Agro",
    bank_account_no: "001234567890",
    bank_ifsc: "SBIN0001234",
  } as const;
  const rows: MockDealerApplication[] = [
    {
      ...blankApplication({
        firm: "Shree Krishna Krishi Kendra",
        contact: "Mahesh Bhalala",
        mobile: "919824012345",
        territory: place(0),
        leadId: null,
        by,
        createdAt: at(2),
        serial: 1,
      }),
    },
    {
      ...blankApplication({
        firm: "Patel Agro",
        contact: "Jignesh Patel",
        mobile: "919825098765",
        territory: place(1),
        leadId: null,
        by,
        createdAt: at(6),
        serial: 2,
      }),
      ...complete,
      gstin: "24AAACP1234F1Z5",
      gst_lookup: {
        valid: true,
        lookup: "found",
        legal_name: "Patel Agro Irrigation Private Limited",
        trade_name: "Patel Agro",
      },
      years_in_business: 8,
      current_brands: "Jain, Netafim",
      status: "submitted",
      submitted_at: at(1),
    },
    {
      ...blankApplication({
        firm: "Umiya Irrigation",
        contact: "Ketan Ghodasara",
        mobile: "919879011122",
        territory: place(2),
        leadId: null,
        by,
        createdAt: at(10),
        serial: 3,
      }),
      ...complete,
      gst_registered: false,
      pan: "BBBPU1234K",
      bank_account_name: "Umiya Irrigation",
      status: "returned",
      submitted_at: at(5),
      decided_by: MOCK_STAFF[3] ?? null,
      decided_at: at(4),
      decision_remark: "The cancelled cheque is unreadable. Upload a clearer photo.",
    },
  ];
  // the first was started while a dealer's deposit was set at 50,000: it still owes it
  const first = rows[0];
  if (first !== undefined) first.deposit = newDeposit("50000.00");
  // fixed links for the seeds, so a demo can open /dealer-apply/apply-demo-1 after a reload
  rows.forEach((row, index) => {
    row.token = `apply-demo-${String(index + 1)}`;
  });
  mockDb.dealerApplications = rows;
  // the submitted one has its documents, so it is complete
  const submitted = rows[1];
  if (submitted !== undefined) {
    for (const docType of ["gst_certificate", "pan_card", "cancelled_cheque"]) {
      mockDb.documents.push({
        id: mockUuid(MOCK_ID_SPACE.document, 900 + mockDb.documents.length),
        record_type: "dealer_application",
        record_id: submitted.id,
        record_label: null,
        doc_type: docType,
        doc_type_label: docType.replaceAll("_", " "),
        name: null,
        filename: `${docType}.pdf`,
        content_type: "application/pdf",
        size_bytes: 120_000,
        preview: true,
        uploaded_by: by,
        uploaded_at: at(2),
        fingerprint: `seed-${docType}`,
        removed: false,
      });
    }
  }
  return rows;
}

function find(applicationId: unknown): MockDealerApplication | undefined {
  return mockDealerApplications().find((item) => item.id === String(applicationId));
}

/**
 * LEAD-015 · Winning a dealership lead starts an application (FS-053), with the same
 * refusals as starting one by hand.
 */
export function startMockDealerApplicationFor(input: {
  firm: string;
  contact: string;
  mobile: string;
  territory: { id: string; name: string };
  leadId: string | null;
  partnerType?: PartnerType;
}): { application: MockDealerApplication } | { refused: "mobile_in_use" | "application_open" } {
  const rows = mockDealerApplications();
  if (
    mockDb.partners.some((partner) => partner.mobile === input.mobile) ||
    mockDb.users.some((user) => user.mobile === input.mobile)
  ) {
    return { refused: "mobile_in_use" };
  }
  if (
    rows.some(
      (row) => row.mobile === input.mobile && OPEN_STATUSES.some((status) => status === row.status),
    )
  ) {
    return { refused: "application_open" };
  }
  const application = blankApplication({
    ...input,
    by: caller(),
    createdAt: new Date().toISOString(),
    serial: 100 + rows.length,
  });
  rows.unshift(application);
  return { application };
}

const text = z.string().trim();
const nullableText = z
  .string()
  .trim()
  .nullable()
  .transform((value) => (value === "" ? null : value));

const createSchema = z.object({
  firm_name: text.min(1).max(200),
  contact_name: text.min(1).max(120),
  mobile: text.min(1),
  territory_id: text.min(1),
  lead_id: z.string().nullish(),
  partner_type: z.enum(PARTNER_TYPES).optional(),
});

/** The backend's decimal strings (`Lakhs`, `Area`): digits, at most two decimals. */
const lakhs = z
  .string()
  .trim()
  .regex(/^\d{1,5}(\.\d{1,2})?$/, "lakhs, at most two decimals");
const areaText = z
  .string()
  .trim()
  .regex(/^\d{1,7}(\.\d{1,2})?$/, "an area, at most two decimals");
const thisYear = new Date().getFullYear();

const fieldsSchema = z.object({
  firm_name: text.min(1).max(200).optional(),
  contact_name: text.min(1).max(120).optional(),
  firm_type: z.enum(FIRM_TYPES).nullable().optional(),
  gst_registered: z.boolean().optional(),
  gstin: nullableText.optional(),
  pan: nullableText.optional(),
  address: nullableText.optional(),
  pincode: nullableText.optional(),
  email: nullableText.optional(),
  godown_address: nullableText.optional(),
  years_in_business: z.number().int().min(0).max(200).nullable().optional(),
  current_brands: nullableText.optional(),
  notes: nullableText.optional(),
  bank_account_name: nullableText.optional(),
  bank_account_no: nullableText.optional(),
  bank_ifsc: nullableText.optional(),
  // FS-071 · the data sheet, with the backend's limits
  telephone: nullableText.optional(),
  established_on: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/)
    .refine((value) => value >= "1900-01-01" && value <= todayInIndia(), {
      message: "from 1900, not after today",
    })
    .nullable()
    .optional(),
  bank_name: nullableText.optional(),
  bank_branch: nullableText.optional(),
  bank_address: nullableText.optional(),
  working_capital: z
    .array(z.object({ facility: text.min(1).max(100), amount_lakhs: lakhs }))
    .max(10)
    .nullable()
    .optional(),
  other_sources_lakhs: lakhs.nullable().optional(),
  two_wheelers: z.number().int().min(0).max(999).nullable().optional(),
  cars: z.number().int().min(0).max(999).nullable().optional(),
  other_vehicles: nullableText.optional(),
  office_area: areaText.nullable().optional(),
  godown_area: areaText.nullable().optional(),
  area_unit: z.enum(AREA_UNITS).nullable().optional(),
  manpower: z
    .array(
      z.object({
        category: text.min(1).max(100),
        qualification: z.string().trim().max(100).nullish(),
        work_type: z.string().trim().max(100).nullish(),
        experience_years: z.number().int().min(0).max(80).nullish(),
        people: z.number().int().min(1).max(9999),
      }),
    )
    .max(20)
    .nullable()
    .optional(),
  previous_installations: z
    .array(
      z.object({
        year: z.number().int().min(1950).max(thisYear),
        customers: z.number().int().min(0).max(999999),
        description: text.min(1).max(300),
        scope: z.enum(INSTALLATION_SCOPES),
        cost_lakhs: lakhs,
      }),
    )
    .max(50)
    .nullable()
    .optional(),
  sales_executives: z.number().int().min(0).max(9999).nullable().optional(),
  technicians: z.number().int().min(0).max(9999).nullable().optional(),
  appointment_place: nullableText.optional(),
});

/** The backend's `Money`: rupees, digits with at most two decimals. */
const money = z
  .string()
  .trim()
  .regex(/^\d{1,8}(\.\d{1,2})?$/, "rupees, at most two decimals");

const depositRecordSchema = z.object({
  amount: money.refine((value) => Number(value) > 0, { message: "above 0" }),
  paid_on: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "a date"),
  reference: z.string().trim().max(100).nullish(),
  slip_id: z.string().min(1, "required"),
});

const depositRelaxationSchema = z.object({
  amount_due: money,
  reason: z.string().trim().min(1, "required").max(1000),
});

/** Staff may also change the type, while draft or returned and before any deposit entry. */
const staffFieldsSchema = fieldsSchema.extend({
  partner_type: z.enum(PARTNER_TYPES).optional(),
});

const decisionSchema = z.object({
  decision: z.enum(["approve", "reject", "return"]),
  remark: z.string().trim().nullish(),
  parent_id: z.string().nullish(),
  code: z.string().trim().nullish(),
});

/** The fields written, upper-cased and checked as `_clean_fields` does. */
function applyFields(
  application: MockDealerApplication,
  body: z.infer<typeof fieldsSchema>,
): Record<string, string> | null {
  const fields: Record<string, string> = {};
  const upper = (value: string | null | undefined): string | null | undefined =>
    value === undefined || value === null ? value : value.toUpperCase();
  const gstin = upper(body.gstin);
  const pan = upper(body.pan);
  const ifsc = upper(body.bank_ifsc);
  if (gstin != null && !GSTIN_PATTERN.test(gstin)) fields.gstin = "not a GSTIN";
  if (pan != null && !PAN_PATTERN.test(pan)) fields.pan = "not a PAN";
  if (ifsc != null && !IFSC_PATTERN.test(ifsc)) fields.bank_ifsc = "not an IFSC";
  if (body.pincode != null && !/^\d{6}$/.test(body.pincode)) fields.pincode = "six digits";
  if (body.bank_account_no != null && !/^\d{9,18}$/.test(body.bank_account_no)) {
    fields.bank_account_no = "9 to 18 digits";
  }
  if (Object.keys(fields).length > 0) return fields;
  const nextGstin = gstin === undefined ? application.gstin : gstin;
  const nextPan = pan === undefined ? application.pan : pan;
  if (nextGstin !== null && nextPan !== null && nextGstin.slice(2, 12) !== nextPan) {
    return { pan: "not the PAN inside the GSTIN" };
  }
  const { gstin: _g, pan: _p, bank_ifsc: _i, ...rest } = body;
  for (const [key, value] of Object.entries(rest)) {
    if (value !== undefined) Object.assign(application, { [key]: value });
  }
  if (gstin !== undefined) {
    application.gstin = gstin;
    const lookup = gstin === null ? null : gstinLookup(gstin);
    application.gst_lookup =
      lookup === null
        ? null
        : {
            valid: lookup.valid,
            lookup: lookup.lookup,
            legal_name: lookup.legal_name ?? null,
            trade_name: lookup.trade_name ?? null,
          };
  }
  if (pan !== undefined) application.pan = pan;
  if (ifsc !== undefined) application.bank_ifsc = ifsc;
  application.working_capital_total_lakhs = workingCapitalTotal(application);
  return null;
}

/** The rows plus other sources, in lakhs; null when neither is filled. */
function workingCapitalTotal(application: MockDealerApplication): string | null {
  const rows = application.working_capital ?? [];
  const other = application.other_sources_lakhs ?? null;
  if (rows.length === 0 && other === null) return null;
  const paise = [
    ...rows.map((row) => String(row.amount_lakhs)),
    ...(other === null ? [] : [String(other)]),
  ]
    .map((amount) => Math.round(Number(amount) * 100))
    .reduce((sum, value) => sum + value, 0);
  return (paise / 100).toFixed(2);
}

function nextPartnerCode(type: PartnerType): string {
  const prefix = type === "distributor" ? "DIST-GJ-" : "DLR-GJ-";
  const taken = mockDb.partners.filter((partner) => partner.code.startsWith(prefix)).length;
  return `${prefix}${String(taken + 1).padStart(4, "0")}`;
}

function replayOf(request: Request, raw: unknown): Response | null | "conflict" {
  const key = request.headers.get("idempotency-key");
  if (key === null)
    return errorResponse(400, "idempotency_key_required", "Send an Idempotency-Key.");
  const seen = replays.get(key);
  if (seen === undefined) return null;
  return seen.body === JSON.stringify(raw) ? seen.response() : "conflict";
}

function remember(request: Request, raw: unknown, response: () => Response): Response {
  const key = request.headers.get("idempotency-key");
  if (key !== null) replays.set(key, { body: JSON.stringify(raw), response });
  return response();
}

async function bodyOf(request: Request): Promise<unknown> {
  const text = await request.text();
  if (text === "") return null;
  const parsed: unknown = JSON.parse(text);
  return parsed;
}

const base = (rest = ""): string => buildApiUrl(`/dealer-applications${rest}`);

export const dealerApplicationHandlers = [
  http.get(base(), async ({ request }) => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const url = new URL(request.url);
    const statuses = (url.searchParams.get("status") ?? "").split(",").filter(Boolean);
    if (statuses.some((status) => !DEALER_APPLICATION_STATUSES.some((item) => item === status))) {
      return invalid({ status: "not a status" });
    }
    const q = (url.searchParams.get("q") ?? "").trim().toLowerCase();
    const type = url.searchParams.get("partner_type");
    if (type !== null && !PARTNER_TYPES.some((item) => item === type)) {
      return invalid({ partner_type: "dealer or distributor" });
    }
    const rows =
      scenario === "empty"
        ? []
        : mockDealerApplications().filter(
            (row) =>
              (statuses.length === 0 || statuses.includes(row.status)) &&
              (type === null || row.partner_type === type) &&
              (q === "" ||
                row.firm_name.toLowerCase().includes(q) ||
                row.contact_name.toLowerCase().includes(q) ||
                row.mobile.includes(q)),
          );
    return HttpResponse.json({
      data: rows.slice(0, 200).map((row) => ({
        id: row.id,
        status: row.status,
        partner_type: row.partner_type ?? "dealer",
        deposit_status: depositOf(row).status,
        firm_name: row.firm_name,
        contact_name: row.contact_name,
        territory_name: row.territory.name,
        created_at: row.created_at,
        submitted_at: row.submitted_at,
      })),
    });
  }),

  http.post(base(), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const raw = await bodyOf(request);
    const replay = replayOf(request, raw);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    const parsed = createSchema.safeParse(raw);
    if (!parsed.success) {
      const fields: Record<string, string> = {};
      for (const issue of parsed.error.issues) fields[String(issue.path[0])] = "required";
      return invalid(fields);
    }
    const body = parsed.data;
    const mobile = normalizeIndianMobile(body.mobile)?.replace(/^\+/, "") ?? null;
    if (mobile === null) return invalid({ mobile: "not an Indian mobile number" });
    const territory = findMockTerritory(body.territory_id);
    if (territory === undefined) return invalid({ territory_id: "outside your scope" });
    const started = startMockDealerApplicationFor({
      firm: body.firm_name,
      contact: body.contact_name,
      mobile,
      territory: { id: territory.id, name: territory.name },
      leadId: body.lead_id ?? null,
      partnerType: body.partner_type ?? "dealer",
    });
    if ("refused" in started) {
      return started.refused === "mobile_in_use"
        ? errorResponse(409, "mobile_in_use", "This mobile already signs someone in.")
        : errorResponse(409, "application_open", "An open application already has this mobile.");
    }
    const wire = dealerApplicationWire(started.application, true);
    return remember(request, raw, () => HttpResponse.json({ data: wire }, { status: 201 }));
  }),

  // FS-071 · the blank form, before "/:applicationId" so "form.pdf" isn't read as an id
  http.get(base("/form.pdf"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const type = new URL(request.url).searchParams.get("partner_type") ?? "dealer";
    if (!PARTNER_TYPES.some((item) => item === type)) {
      return invalid({ partner_type: "dealer or distributor" });
    }
    return mockPdf(`${type}-application-form.pdf`);
  }),

  http.get(base("/:applicationId/pdf"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    return mockPdf(`application-${application.firm_name.toLowerCase().replace(/\W+/g, "-")}.pdf`);
  }),

  http.get(base("/:applicationId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    return HttpResponse.json({ data: dealerApplicationWire(application) });
  }),

  http.patch(base("/:applicationId"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const raw = await bodyOf(request);
    const replay = replayOf(request, raw);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    if (!OPEN_STATUSES.some((status) => status === application.status)) return closed();
    const parsed = staffFieldsSchema.safeParse(raw);
    if (!parsed.success) {
      const fields: Record<string, string> = {};
      for (const issue of parsed.error.issues) fields[issue.path.join(".")] = issue.message;
      return invalid(fields);
    }
    const { partner_type: partnerType, ...fieldsOnly } = parsed.data;
    if (partnerType !== undefined && partnerType !== application.partner_type) {
      if (application.status === "submitted") return closed();
      if (depositOf(application).history.length > 0) {
        return errorResponse(
          409,
          "deposit_recorded",
          "A deposit is recorded, so the type cannot change.",
        );
      }
      application.partner_type = partnerType;
      application.deposit = newDeposit(depositFor(partnerType, application.territory.id));
    }
    const problems = applyFields(application, fieldsOnly);
    if (problems !== null) return invalid(problems);
    const wire = dealerApplicationWire(application);
    return remember(request, raw, () => HttpResponse.json({ data: wire }));
  }),

  http.post(base("/:applicationId/submit"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const replay = replayOf(request, null);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    if (application.status !== "draft" && application.status !== "returned") return closed();
    const missing = missingOf(application);
    if (missing.length > 0) {
      return invalid(
        Object.fromEntries(missing.map((key) => [key, "required"])),
        "application_incomplete",
      );
    }
    application.status = "submitted";
    application.submitted_at = new Date().toISOString();
    const wire = dealerApplicationWire(application);
    return remember(request, null, () => HttpResponse.json({ data: wire }));
  }),

  http.post(base("/:applicationId/withdraw"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const raw = await bodyOf(request);
    const replay = replayOf(request, raw);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    const parsed = z.object({ remark: z.string().trim().min(1).max(500) }).safeParse(raw);
    if (!parsed.success) return invalid({ remark: "required" });
    if (!OPEN_STATUSES.some((status) => status === application.status)) return closed();
    application.status = "withdrawn";
    application.decision_remark = parsed.data.remark;
    application.decided_by = caller();
    application.decided_at = new Date().toISOString();
    const wire = dealerApplicationWire(application);
    return remember(request, raw, () => HttpResponse.json({ data: wire }));
  }),

  http.post(base("/:applicationId/link"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const replay = replayOf(request, null);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    if (application.status !== "draft" && application.status !== "returned") return closed();
    application.token = newToken();
    application.link_expires_at = new Date(Date.now() + LINK_DAYS * DAY).toISOString();
    const wire = dealerApplicationWire(application, true);
    return remember(request, null, () => HttpResponse.json({ data: wire }));
  }),

  http.post(base("/:applicationId/decision"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const raw = await bodyOf(request);
    const replay = replayOf(request, raw);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    const parsed = decisionSchema.safeParse(raw);
    if (!parsed.success) return invalid({ decision: "approve, reject or return" });
    const body = parsed.data;
    if (application.status !== "submitted") {
      return OPEN_STATUSES.some((status) => status === application.status)
        ? closed()
        : errorResponse(409, "already_decided", "This application has already been decided.");
    }
    if (!mayDecide(application)) {
      return errorResponse(
        403,
        "insufficient_permission",
        "Only the roles the company settings name, other than whoever started it, decide.",
      );
    }
    const remark = body.remark?.trim() || null;
    if (body.decision !== "approve" && remark === null) {
      return invalid({ remark: "required to reject or return" });
    }
    if (body.decision === "approve") {
      if (depositOf(application).status === "pending") {
        return errorResponse(409, "deposit_pending", "The deposit is not paid or relaxed yet.");
      }
      const parent =
        body.parent_id == null
          ? null
          : mockDb.partners.find(
              (partner) =>
                partner.id === body.parent_id &&
                partner.partner_type === "distributor" &&
                partner.is_active,
            );
      if (body.parent_id != null && (parent === undefined || parent === null)) {
        return invalid({ parent_id: "not an active distributor" });
      }
      const type: PartnerType = application.partner_type ?? "dealer";
      if (type === "distributor" && body.parent_id != null) {
        return invalid({ parent_id: "a distributor sits directly under Polysil" });
      }
      const code = body.code?.trim() ? body.code.trim().toUpperCase() : nextPartnerCode(type);
      if (mockDb.partners.some((partner) => partner.code === code)) {
        return errorResponse(409, "code_in_use", "That partner code is taken.");
      }
      application.partner_id = addMockPartner({
        code,
        name: application.firm_name,
        partner_type: type,
        price_tier: type,
        parent:
          parent == null ? null : { id: parent.id, name: parent.name, partner_type: "distributor" },
        parent_id: parent?.id ?? null,
        territory: { ...application.territory, level: "district" },
        contact_name: application.contact_name,
        mobile: application.mobile,
        email: application.email,
        address: application.address,
        gstin: application.gstin,
        pan: application.pan,
        is_gst_registered: application.gst_registered,
        credit_limit: null,
        payment_terms_days: null,
        is_active: true,
      });
      application.status = "approved";
    } else {
      application.status = body.decision === "return" ? "returned" : "rejected";
    }
    application.decision_remark = remark;
    application.decided_by = caller();
    application.decided_at = new Date().toISOString();
    const wire = dealerApplicationWire(application);
    return remember(request, raw, () => HttpResponse.json({ data: wire }));
  }),

  http.post(base("/:applicationId/deposit"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const raw = await bodyOf(request);
    const replay = replayOf(request, raw);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    if (!OPEN_STATUSES.some((status) => status === application.status)) return closed();
    const deposit = depositOf(application);
    if (Number(deposit.amount_due) <= 0) {
      return errorResponse(409, "deposit_not_due", "No deposit is due on this application.");
    }
    const parsed = depositRecordSchema.safeParse(raw);
    if (!parsed.success) {
      const fields: Record<string, string> = {};
      for (const issue of parsed.error.issues) fields[issue.path.join(".")] = issue.message;
      return invalid(fields);
    }
    const body = parsed.data;
    if (body.paid_on > todayInIndia()) {
      return invalid({ paid_on: "not after today" });
    }
    if (Number(body.amount) > Number(deposit.amount_set)) {
      return invalid({ amount: "above 0 and not above the amount set" });
    }
    if (Number(body.amount) < Number(deposit.amount_due)) {
      return invalid({ amount: "below the amount due" }, "deposit_short");
    }
    const slip = mockDb.documents.find(
      (document) =>
        document.id === body.slip_id &&
        !document.removed &&
        document.record_type === "dealer_application" &&
        document.record_id === application.id &&
        document.doc_type === "deposit_slip",
    );
    if (slip === undefined) {
      return invalid({ slip_id: "upload the pay slip as a deposit_slip document first" });
    }
    const at = new Date().toISOString();
    deposit.history.push({
      kind: "payment",
      amount: Number(body.amount).toFixed(2),
      paid_on: body.paid_on,
      reference: body.reference ?? null,
      slip_id: body.slip_id,
      by: caller(),
      at,
    });
    deposit.paid_amount = Number(body.amount).toFixed(2);
    deposit.paid_on = body.paid_on;
    deposit.reference = body.reference ?? null;
    deposit.slip_id = body.slip_id;
    deposit.status = depositStatusOf(deposit);
    const wire = dealerApplicationWire(application);
    return remember(request, raw, () => HttpResponse.json({ data: wire }));
  }),

  http.post(base("/:applicationId/deposit/relaxation"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!seesPartners()) return forbidden();
    const application = find(params.applicationId);
    if (application === undefined) return notFound();
    const raw = await bodyOf(request);
    const replay = replayOf(request, raw);
    if (replay === "conflict")
      return errorResponse(409, "idempotency_conflict", "Another request used that key.");
    if (replay !== null) return replay;
    if (!OPEN_STATUSES.some((status) => status === application.status)) return closed();
    const deposit = depositOf(application);
    if (deposit.history.some((entry) => entry.kind === "payment")) {
      return errorResponse(
        409,
        "deposit_paid",
        "A payment is recorded, so the deposit cannot be relaxed.",
      );
    }
    if (Number(deposit.amount_due) <= 0) {
      return errorResponse(409, "deposit_not_due", "No deposit is due on this application.");
    }
    if (!mayRelax(application)) {
      return errorResponse(
        403,
        "not_your_relaxation",
        "Only a role the settings name relaxes a deposit, never whoever started it.",
      );
    }
    const parsed = depositRelaxationSchema.safeParse(raw);
    if (!parsed.success) {
      const fields: Record<string, string> = {};
      for (const issue of parsed.error.issues) fields[issue.path.join(".")] = issue.message;
      return invalid(fields);
    }
    const body = parsed.data;
    if (Number(body.amount_due) >= Number(deposit.amount_due)) {
      return invalid({ amount_due: "lower than the amount due" }, "not_lower");
    }
    const to = Number(body.amount_due).toFixed(2);
    deposit.history.push({
      kind: "relaxation",
      from_due: deposit.amount_due,
      to,
      reason: body.reason,
      by: caller(),
      at: new Date().toISOString(),
    });
    deposit.amount_due = to;
    deposit.status = depositStatusOf(deposit);
    const wire = dealerApplicationWire(application);
    return remember(request, raw, () => HttpResponse.json({ data: wire }));
  }),

  ...applicantHandlers(),
];

// ── CHNL-008 · the applicant's page (public) ─────────────────────────────────────

const SESSION_MS = 2 * 60 * 60 * 1000;
const CODE_GAP_MS = 60 * 1000;
const APPLICANT_DOC_TYPES = new Set([
  "gst_certificate",
  "pan_card",
  "cancelled_cheque",
  "shop_photo",
  "shop_licence",
  "other",
]);

/** The application a live link opens: draft, returned or submitted, not expired. */
function byToken(token: unknown): MockDealerApplication | undefined {
  return mockDealerApplications().find(
    (item) =>
      item.token === String(token) &&
      ["draft", "returned", "submitted"].includes(item.status) &&
      Date.parse(item.link_expires_at) > Date.now(),
  );
}

function linkGone(): Response {
  return errorResponse(404, "not_found", "This link is not valid.");
}

function verified(application: MockDealerApplication, request: Request): boolean {
  const sent = request.headers.get("x-apply-session");
  const session = application.session ?? null;
  return (
    sent !== null && session !== null && session.value === sent && session.expiresAt > Date.now()
  );
}

function noSession(): Response {
  return errorResponse(403, "no_session", "Verify your mobile first.");
}

function applicantDocuments(application: MockDealerApplication): MockDocument[] {
  return mockDb.documents.filter(
    (document) =>
      !document.removed &&
      document.record_type === "dealer_application" &&
      document.record_id === application.id,
  );
}

/** `dealer_apply_view`: the outline without a session, every field and document with one. */
function applicantView(application: MockDealerApplication, withSession: boolean): unknown {
  const outline = {
    firm_name: application.firm_name,
    status: application.status,
    mobile_masked: `+91 xxxxxx${application.mobile.slice(-4)}`,
    missing: missingOf(application),
    session: withSession,
  };
  if (!withSession) return outline;
  return {
    ...outline,
    remark: application.status === "returned" ? application.decision_remark : null,
    id: application.id,
    contact_name: application.contact_name,
    firm_type: application.firm_type,
    gst_registered: application.gst_registered,
    gstin: application.gstin,
    pan: application.pan,
    address: application.address,
    pincode: application.pincode,
    email: application.email,
    godown_address: application.godown_address,
    years_in_business: application.years_in_business,
    current_brands: application.current_brands,
    notes: application.notes,
    bank_account_name: application.bank_account_name,
    bank_account_no: application.bank_account_no,
    bank_ifsc: application.bank_ifsc,
    partner_type: application.partner_type,
    telephone: application.telephone,
    established_on: application.established_on,
    bank_name: application.bank_name,
    bank_branch: application.bank_branch,
    bank_address: application.bank_address,
    working_capital: application.working_capital,
    other_sources_lakhs: application.other_sources_lakhs,
    working_capital_total_lakhs: application.working_capital_total_lakhs,
    two_wheelers: application.two_wheelers,
    cars: application.cars,
    other_vehicles: application.other_vehicles,
    office_area: application.office_area,
    godown_area: application.godown_area,
    area_unit: application.area_unit,
    manpower: application.manpower,
    previous_installations: application.previous_installations,
    sales_executives: application.sales_executives,
    technicians: application.technicians,
    appointment_place: application.appointment_place,
    documents: applicantDocuments(application).map((document) => ({
      id: document.id,
      doc_type: document.doc_type,
      name: document.name,
      filename: document.filename,
      mine: document.uploaded_by === null,
    })),
  };
}

function applicantHandlers(): ReturnType<typeof http.get>[] {
  const apply = (rest = ""): string => buildApiUrl(`/public/dealer-apply/:token${rest}`);
  return [
    http.get(apply(), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      return HttpResponse.json({
        data: applicantView(application, verified(application, request)),
      });
    }),

    http.post(apply("/verify"), async ({ params }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined || application.status === "submitted") return linkGone();
      const last = application.lastCodeAt ?? null;
      if (last !== null && Date.now() - last < CODE_GAP_MS) {
        return errorResponse(422, "rate_limited", "Wait a minute before asking for another code.");
      }
      application.lastCodeAt = Date.now();
      return HttpResponse.json({ data: { sent: true } }, { status: 202 });
    }),

    http.post(apply("/verify/check"), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      const parsed = z.object({ code: z.string() }).safeParse(await bodyOf(request));
      if (!parsed.success || parsed.data.code.trim() !== MOCK_OTP_CODE) {
        return errorResponse(
          422,
          "invalid_code",
          "That code didn't work. Check it, or ask for a new one.",
        );
      }
      const value = `sess-${newToken()}`;
      application.session = { value, expiresAt: Date.now() + SESSION_MS };
      return HttpResponse.json({ data: { session: value } });
    }),

    http.patch(apply(), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      if (!verified(application, request)) return noSession();
      if (application.status !== "draft" && application.status !== "returned") return closed();
      const parsed = fieldsSchema.safeParse(await bodyOf(request));
      if (!parsed.success) {
        const fields: Record<string, string> = {};
        for (const issue of parsed.error.issues) fields[issue.path.join(".")] = issue.message;
        return invalid(fields);
      }
      const problems = applyFields(application, parsed.data);
      if (problems !== null) return invalid(problems);
      return HttpResponse.json({ data: applicantView(application, true) });
    }),

    http.get(apply("/pdf"), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      if (!verified(application, request)) return noSession();
      return mockPdf("my-application.pdf");
    }),

    http.get(apply("/gstin/:gstin"), async ({ params }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      if (byToken(params.token) === undefined) return linkGone();
      return HttpResponse.json({ data: gstinLookup(String(params.gstin).toUpperCase()) });
    }),

    http.post(apply("/documents"), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      if (!verified(application, request)) return noSession();
      if (application.status !== "draft" && application.status !== "returned") return closed();
      const form = await readMultipart(request);
      const docType = form.get("doc_type");
      const nameField = form.get("name");
      const file = form.get("file");
      if (typeof docType !== "string" || !APPLICANT_DOC_TYPES.has(docType)) {
        return invalid({ doc_type: "not a document type" });
      }
      if (file === undefined || typeof file === "string" || file.size === 0) {
        return invalid({ file: "1 byte to 10 MB" });
      }
      if (file.size > 10 * 1024 * 1024)
        return errorResponse(413, "attachment_too_large", "Up to 10 MB.");
      const name =
        typeof nameField === "string" && nameField.trim() !== "" ? nameField.trim() : null;
      if (docType === "other" && name === null) return invalid({ name: "name the document" });
      const accepted = [
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/heic",
        "image/heif",
        "application/pdf",
      ];
      if (!accepted.includes(file.type) && !/\.(heic|heif)$/i.test(file.name)) {
        return errorResponse(422, "attachment_type", "JPEG, PNG, WebP, HEIC or PDF only.", {
          file: "not an allowed type",
        });
      }
      const document: MockDocument = {
        id: mockUuid(MOCK_ID_SPACE.document, 0x2000 + mockDb.documents.length + 1),
        record_type: "dealer_application",
        record_id: application.id,
        record_label: null,
        doc_type: docType,
        doc_type_label: docType.replaceAll("_", " "),
        name,
        filename: file.name,
        content_type: file.type || "image/heic",
        size_bytes: file.size,
        preview: !/heic|heif/.test(file.type),
        uploaded_by: null,
        uploaded_at: new Date().toISOString(),
        fingerprint: `${file.name}:${String(file.size)}`,
        removed: false,
      };
      mockDb.documents.unshift(document);
      return HttpResponse.json({ data: { id: document.id, created: true } }, { status: 201 });
    }),

    http.delete(apply("/documents/:documentId"), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      if (!verified(application, request)) return noSession();
      const document = applicantDocuments(application).find(
        (item) => item.id === String(params.documentId) && item.uploaded_by === null,
      );
      if (document === undefined)
        return errorResponse(404, "not_found", "No such document of yours.");
      document.removed = true;
      return new HttpResponse(null, { status: 204 });
    }),

    http.post(apply("/submit"), async ({ params, request }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      const application = byToken(params.token);
      if (application === undefined) return linkGone();
      if (!verified(application, request)) return noSession();
      if (application.status === "submitted") {
        return HttpResponse.json({ data: { submitted: true } });
      }
      const missing = missingOf(application);
      if (missing.length > 0) {
        return invalid(
          Object.fromEntries(missing.map((key) => [key, "required"])),
          "application_incomplete",
        );
      }
      application.status = "submitted";
      application.submitted_at = new Date().toISOString();
      return HttpResponse.json({ data: { submitted: true } });
    }),
  ];
}
