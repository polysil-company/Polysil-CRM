import { http, HttpResponse } from "msw";
import { z } from "zod";

import type { UserPageWire, UserRowWire } from "@/features/users/api/users.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { can, type PermissionAction } from "@/lib/auth/permissions";
import { readMockRole } from "@/lib/dev/mock-settings";
import { normalizeIndianMobile } from "@/lib/format";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import { MOCK_ID_SPACE, MOCK_PARTNERS, MOCK_STAFF, mockUuid } from "@/mocks/data/reference";
import { mockMeFor } from "@/mocks/data/sessions";
import { findMockTerritory } from "@/mocks/data/territories";
import {
  MOCK_ADMIN_ROLES,
  MOCK_ROLES,
  MOCK_TERRITORY_ROLES,
  type MockUserRecord,
} from "@/mocks/data/users";
import { mockDb } from "@/mocks/db";

import { applyScenario } from "./scenario";
import { decodeCursor, encodeCursor, errorResponse, mockWorkbook } from "./shared";

/**
 * ADMN-001…006 · People, with the backend's rules (`users.md`, handover
 * `administration-and-sign-in.md`):
 *  - a staff member needs an email, a non-portal role, an open office and a temporary password
 *    of 12 or more; a partner user a mobile and an active partner, the role following its type;
 *  - nobody changes their own role, office, partner, territories or active flag;
 *  - the last administrator is never deactivated, demoted or deleted;
 *  - delete is refused while the person owns open leads: hand over first, 500 at a time.
 */

const PASSWORD_MIN = 12;
const HANDOVER_BATCH = 500;
const OPEN_STAGES_EXCLUDED = new Set(["won", "lost", "merged"]);

function allowed(action: PermissionAction): boolean {
  return can(mockPermissionsFor(readMockRole()), "users", action);
}

function forbidden(): Response {
  return errorResponse(403, "insufficient_permission", "You may not do this.");
}

function invalid(fields: Record<string, string>): Response {
  return errorResponse(422, "validation_error", "Some fields need correcting.", fields);
}

function notFound(): Response {
  return errorResponse(404, "not_found", "No such person in your scope.");
}

function myId(): string {
  return mockMeFor(readMockRole()).data.id;
}

function live(): MockUserRecord[] {
  return mockDb.users.filter((user) => user.deleted_at === null);
}

// ── MSTR-011 · offices ────────────────────────────────────────────────────────

function mayEditMasters(): boolean {
  return can(mockPermissionsFor(readMockRole()), "masters", "edit");
}

type MockOffice = (typeof mockDb.offices)[number];

/** An office with its live count of active people, as the backend answers it. */
function withPeople(office: MockOffice): MockOffice {
  return {
    ...office,
    active_users: live().filter((user) => user.is_active && user.org_unit?.id === office.id).length,
  };
}

function territoryRef(territoryId: string | null): MockOffice["territory"] {
  if (territoryId === null) return null;
  const territory = findMockTerritory(territoryId);
  return territory === undefined
    ? null
    : { id: territory.id, name: territory.name, level: territory.level };
}

/** The office below `officeId` in the tree: a move under one of them would make a loop. */
function isBelow(candidateId: string, officeId: string): boolean {
  let current = mockDb.offices.find((item) => item.id === candidateId);
  while (current?.parent) {
    if (current.parent.id === officeId) return true;
    const parentId = current.parent.id;
    current = mockDb.offices.find((item) => item.id === parentId);
  }
  return false;
}

/** The backend's refusals for an office's place and name, on their fields. */
function officeProblem(
  name: string,
  parentId: string | null,
  territoryId: string | null,
  selfId: string | null,
): Record<string, string> | null {
  if (parentId !== null) {
    const parent = mockDb.offices.find((item) => item.id === parentId);
    if (parent === undefined || !parent.is_open) return { parent_id: "not an open office" };
    if (selfId !== null && (parentId === selfId || isBelow(parentId, selfId))) {
      return { parent_id: "an office can't sit under itself or one of its own" };
    }
  }
  if (territoryId !== null && findMockTerritory(territoryId) === undefined) {
    return { territory_id: "no such territory" };
  }
  const sibling = mockDb.offices.find(
    (item) =>
      item.id !== selfId &&
      (item.parent?.id ?? null) === parentId &&
      item.name.trim().toLowerCase() === name.trim().toLowerCase(),
  );
  return sibling === undefined ? null : { name: "already used beside it" };
}

const officeCreateSchema = z.object({
  name: z.string().trim().min(1).max(120),
  role_level: z.number().int().min(1).max(5),
  parent_id: z.string().min(1).nullish(),
  territory_id: z.string().min(1).nullish(),
});

const officePatchSchema = z.object({
  name: z.string().trim().min(1).max(120).optional(),
  parent_id: z.string().min(1).nullable().optional(),
  territory_id: z.string().min(1).nullable().optional(),
});

function openLeadsOf(userId: string): number {
  return mockDb.leads.filter(
    (lead) => lead.owner?.id === userId && !OPEN_STAGES_EXCLUDED.has(lead.stage),
  ).length;
}

/** The row as the API sends it: open leads counted now, and nothing a row doesn't carry. */
function toRow(user: MockUserRecord): UserRowWire {
  return {
    id: user.id,
    user_type: user.user_type,
    full_name: user.full_name,
    email: user.email,
    mobile: user.mobile,
    role: user.role,
    org_unit: user.org_unit,
    partner: user.partner,
    is_active: user.is_active,
    must_change_password: user.must_change_password,
    last_login_at: user.last_login_at,
    open_leads: user.user_type === "staff" ? openLeadsOf(user.id) : null,
    reports_to: user.reports_to ?? null,
    reports_to_active:
      user.reports_to == null
        ? null
        : mockDb.users.some(
            (item) => item.id === user.reports_to?.id && item.is_active && item.deleted_at === null,
          ),
  };
}

function toDetail(user: MockUserRecord): Record<string, unknown> {
  const editor = allowed("edit");
  const lockedUntil =
    user.locked_until !== null && Date.parse(user.locked_until) > Date.now()
      ? user.locked_until
      : null;
  return {
    ...toRow(user),
    territories: user.territories,
    locked_until: editor && user.user_type === "staff" ? lockedUntil : null,
    active_sessions: editor ? user.active_sessions : null,
    password_changed_at: user.password_changed_at,
    created_at: user.created_at,
    deleted_at: user.deleted_at,
    created_by: user.created_by,
  };
}

function matches(user: MockUserRecord, url: URL): boolean {
  const params = url.searchParams;
  const q = (params.get("q") ?? "").trim().toLowerCase();
  if (q !== "") {
    const digits = q.replace(/\D/g, "");
    const hit =
      user.full_name.toLowerCase().includes(q) ||
      (user.email ?? "").includes(q) ||
      (digits.length >= 3 && /^\+?\d[\d\s]*$/.test(q) && (user.mobile ?? "").includes(digits));
    if (!hit) return false;
  }
  const type = params.get("user_type");
  if (type !== null ? user.user_type !== type : false) return false;
  const role = params.get("role");
  if (role !== null && user.role?.code !== role) return false;
  const active = params.get("is_active");
  if (active !== null && String(user.is_active) !== active) return false;
  return true;
}

function filtered(url: URL): MockUserRecord[] {
  return live()
    .filter((user) => matches(user, url))
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
}

function find(userId: string): MockUserRecord | undefined {
  return live().find((user) => user.id === userId);
}

/** Whether `user` stops being an active administrator leaves nobody holding users.edit. */
function isLastAdmin(user: MockUserRecord): boolean {
  if (!user.is_active || user.role === null || !MOCK_ADMIN_ROLES.has(user.role.code)) return false;
  return !live().some(
    (other) =>
      other.id !== user.id &&
      other.is_active &&
      other.role !== null &&
      MOCK_ADMIN_ROLES.has(other.role.code),
  );
}

function roleOf(code: string): { code: string; name: string; portal: boolean } | null {
  const role = MOCK_ROLES.find((item) => item.code === code);
  return role === undefined ? null : { code: role.code, name: role.name, portal: role.is_portal };
}

function openOffice(officeId: string): { id: string; name: string } | null {
  const office = mockDb.offices.find((item) => item.id === officeId && item.is_open);
  return office === undefined ? null : { id: office.id, name: office.name };
}

/** FS-082 rule 4 · The roles that must sit in an office covering an area (GAP-556: unconfirmed). */
const AREA_ROLES: ReadonlySet<string> = new Set(["field_officer", "district_manager"]);

/** FS-082 · `422 office_has_no_area` when an area role lands in an office that covers none. */
function officeHasNoArea(
  roleCode: string | undefined,
  officeId: string | undefined,
  field: "org_unit_id" | "role",
): Response | null {
  if (roleCode === undefined || officeId === undefined || !AREA_ROLES.has(roleCode)) return null;
  const office = mockDb.offices.find((item) => item.id === officeId);
  if (office === undefined || office.territory !== null) return null;
  const role = MOCK_ROLES.find((item) => item.code === roleCode)?.name ?? roleCode;
  return errorResponse(
    422,
    "office_has_no_area",
    `A ${role} must be in an office that covers an area. ${office.name} covers none.`,
    { [field]: `a ${role} needs an office that covers an area` },
  );
}

function territoryRefs(
  ids: readonly string[],
): { id: string; name: string; level: string }[] | null {
  const refs = ids.map((territoryId) => findMockTerritory(territoryId));
  if (refs.some((ref) => ref === undefined)) return null;
  return refs.flatMap((ref) =>
    ref === undefined ? [] : [{ id: ref.id, name: ref.name, level: ref.level }],
  );
}

function mobileOf(value: string): string | null {
  const normalized = normalizeIndianMobile(value);
  return normalized === null ? null : normalized.slice(1);
}

function takenBy(field: "email" | "mobile", value: string, except: string | null): boolean {
  return live().some((user) => user.id !== except && user[field] === value);
}

/** ADMN-010 · A role's level, as the mock's roles give it. */
function levelOf(code: string | undefined): number {
  return MOCK_ROLES.find((role) => role.code === code)?.level ?? 0;
}

/**
 * ADMN-010 · FS-099: who may be the manager of someone with this role and office — active
 * staff at a higher level, in that office or one above it, never the person nor anyone who
 * reports to them. Lowest level first, then by name.
 */
function reportsToChoicesFor(
  role: string,
  officeId: string,
  userId: string | null,
): MockUserRecord[] {
  const level = levelOf(role);
  const below = new Set<string>(userId === null ? [] : [userId]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const user of mockDb.users) {
      if (user.reports_to != null && below.has(user.reports_to.id) && !below.has(user.id)) {
        below.add(user.id);
        grew = true;
      }
    }
  }
  return live()
    .filter(
      (user) =>
        user.user_type === "staff" &&
        user.is_active &&
        !below.has(user.id) &&
        levelOf(user.role?.code) > level &&
        user.org_unit !== null &&
        (user.org_unit.id === officeId || isBelow(officeId, user.org_unit.id)),
    )
    .sort(
      (left, right) =>
        levelOf(left.role?.code) - levelOf(right.role?.code) ||
        left.full_name.localeCompare(right.full_name),
    );
}

/** ADMN-010 · `reports_to_invalid` when the pick isn't among the choices. */
function reportsToProblem(
  pick: string,
  role: string,
  officeId: string,
  userId: string | null,
): string | null {
  if (pick === userId) return "You can't report to yourself.";
  return reportsToChoicesFor(role, officeId, userId).some((user) => user.id === pick)
    ? null
    : "Choose someone at a higher level, in their office or one above it.";
}

const createSchema = z.discriminatedUnion("user_type", [
  z.object({
    user_type: z.literal("staff"),
    full_name: z.string().trim().min(1, "Field required").max(200),
    email: z.email("Not an email address").transform((value) => value.trim().toLowerCase()),
    mobile: z.string().nullish(),
    role: z.string().min(1, "Field required"),
    org_unit_id: z.string().min(1, "Field required"),
    territory_ids: z.array(z.string()).default([]),
    password: z.string(),
    reports_to_user_id: z.string().nullish(),
  }),
  z.object({
    user_type: z.literal("partner_user"),
    full_name: z.string().trim().min(1, "Field required").max(200),
    mobile: z.string().min(1, "Field required"),
    partner_id: z.string().min(1, "Field required"),
  }),
]);

const patchSchema = z.object({
  full_name: z.string().trim().min(1).max(200).optional(),
  email: z.string().optional(),
  mobile: z.string().optional(),
  role: z.string().optional(),
  org_unit_id: z.string().optional(),
  partner_id: z.string().optional(),
  territory_ids: z.array(z.string()).optional(),
  is_active: z.boolean().optional(),
  reports_to_user_id: z.string().nullish(),
});

function fieldsOf(error: z.ZodError): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const issue of error.issues)
    fields[issue.path.map(String).join(".") || "body"] = issue.message;
  return fields;
}

function newUserId(): string {
  return mockUuid(MOCK_ID_SPACE.staff, 1000 + mockDb.users.length);
}

const base = (rest = ""): string => buildApiUrl(`/users${rest}`);

export const userHandlers = [
  http.get(buildApiUrl("/lookups/roles"), async () => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    return HttpResponse.json({ data: MOCK_ROLES });
  }),

  /**
   * ADMN-009 · GET /users/setup-check (FS-082). The mock runs the five checks on its seeds:
   * Junagadh and Amreli have no District Manager, so their field officers skip a level.
   */
  // ADMN-010 · FS-099: who may be picked as "Reports to" for the form's role and office.
  http.get(buildApiUrl("/users/reports-to-choices"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("create") && !allowed("edit")) return forbidden();
    const params = new URL(request.url).searchParams;
    const role = params.get("role");
    const officeId = params.get("org_unit_id");
    if (role === null || officeId === null) {
      return invalid({
        ...(role === null ? { role: "Field required" } : {}),
        ...(officeId === null ? { org_unit_id: "Field required" } : {}),
      });
    }
    const choices = reportsToChoicesFor(role, officeId, params.get("user_id"));
    return HttpResponse.json({
      data: choices.map((user) => ({
        id: user.id,
        full_name: user.full_name,
        role: user.role ?? { code: "", name: "" },
        level: levelOf(user.role?.code),
        org_unit: user.org_unit ?? { id: "", name: "" },
      })),
    });
  }),

  http.get(buildApiUrl("/users/setup-check"), async () => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const staff = mockDb.users
      .filter((user) => user.user_type === "staff" && user.is_active && user.deleted_at === null)
      .sort((left, right) => left.full_name.localeCompare(right.full_name));
    const detail = (user: (typeof staff)[number]): string =>
      [user.role?.name, user.org_unit?.name ?? "no office"].filter(Boolean).join(" · ");
    const item = (user: (typeof staff)[number]): { id: string; name: string; detail: string } => ({
      id: user.id,
      name: user.full_name,
      detail: detail(user),
    });
    const officeOf = (id: string | undefined): (typeof mockDb.offices)[number] | undefined =>
      mockDb.offices.find((office) => office.id === id);
    const managedOffices = new Set(
      staff
        .filter((user) => user.role?.code === "district_manager")
        .map((user) => user.org_unit?.id),
    );
    const groups: readonly [string, string, string, readonly (typeof staff)[number][]][] = [
      [
        "staff_without_area",
        "Field staff in an office that covers no area",
        "They see no dealers, and their manager reads everything under the office.",
        staff.filter(
          (user) =>
            AREA_ROLES.has(user.role?.code ?? "") &&
            user.org_unit !== null &&
            officeOf(user.org_unit.id)?.territory === null,
        ),
      ],
      [
        "staff_without_territories",
        "Staff whose role works by area, with no area",
        "Their leads and reports come out empty until they have one.",
        staff.filter(
          (user) =>
            MOCK_TERRITORY_ROLES.has(user.role?.code ?? "") && user.territories.length === 0,
        ),
      ],
      [
        "staff_skipping_a_level",
        "Staff with no manager one level above them",
        "Their approvals and escalations jump straight to someone two levels up.",
        staff.filter(
          (user) =>
            user.role?.code === "field_officer" &&
            user.org_unit !== null &&
            !managedOffices.has(user.org_unit.id),
        ),
      ],
      [
        "unplaced_staff",
        "Staff on the System office",
        "They sit outside every team, so nobody manages them.",
        staff.filter((user) => user.org_unit === null),
      ],
      [
        "partners_without_area",
        "Partners with no area",
        "Their leads and orders fall outside every territory report.",
        [],
      ],
    ];
    const checks = groups.map(([code, title, why, people]) => ({
      code,
      title,
      why,
      count: people.length,
      items: people.slice(0, 100).map(item),
    }));
    return HttpResponse.json({
      data: { ok: checks.every((check) => check.count === 0), checks },
    });
  }),

  http.get(buildApiUrl("/org-units"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const params = new URL(request.url).searchParams;
    const q = (params.get("q") ?? "").trim().toLowerCase();
    const open = params.get("is_open");
    const parentId = params.get("parent_id");
    const rows = mockDb.offices
      .filter((office) => (q === "" ? true : office.name.toLowerCase().includes(q)))
      .filter((office) => (open === null ? true : String(office.is_open) === open))
      .filter((office) => (parentId === null ? true : office.parent?.id === parentId))
      .map(withPeople);
    return HttpResponse.json({ data: rows, meta: { limit: 50 } });
  }),

  // MSTR-011 · Offices: anyone signed in reads them; writes need masters.edit.
  http.get(buildApiUrl("/org-units/:officeId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const office = mockDb.offices.find((item) => item.id === String(params.officeId));
    if (office === undefined) return errorResponse(404, "not_found", "No such row in your scope.");
    return HttpResponse.json({ data: withPeople(office) });
  }),

  http.post(buildApiUrl("/org-units"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayEditMasters()) return forbidden();
    const parsed = officeCreateSchema.safeParse(await request.json());
    if (!parsed.success) return invalid({ name: "1 to 120 characters", role_level: "1 to 5" });
    const {
      name,
      role_level: roleLevel,
      parent_id: parentId,
      territory_id: territoryId,
    } = parsed.data;
    const problem = officeProblem(name, parentId ?? null, territoryId ?? null, null);
    if (problem !== null) return invalid(problem);

    const parent = parentId ? (mockDb.offices.find((item) => item.id === parentId) ?? null) : null;
    const office = {
      id: mockUuid(MOCK_ID_SPACE.orgUnit, 100 + mockDb.offices.length),
      name: name.trim(),
      role_level: roleLevel,
      parent: parent === null ? null : { id: parent.id, name: parent.name },
      territory: territoryRef(territoryId ?? null),
      is_open: true,
      closed_at: null,
      active_users: 0,
      created_at: new Date().toISOString(),
    };
    mockDb.offices = [office, ...mockDb.offices];
    return HttpResponse.json({ data: office }, { status: 201 });
  }),

  http.patch(buildApiUrl("/org-units/:officeId"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!mayEditMasters()) return forbidden();
    const office = mockDb.offices.find((item) => item.id === String(params.officeId));
    if (office === undefined) return errorResponse(404, "not_found", "No such row in your scope.");
    const parsed = officePatchSchema.safeParse(await request.json());
    if (!parsed.success) return invalid({ name: "1 to 120 characters" });
    const body = parsed.data;
    const name = body.name ?? office.name;
    const parentId = body.parent_id === undefined ? (office.parent?.id ?? null) : body.parent_id;
    const territoryId =
      body.territory_id === undefined ? (office.territory?.id ?? null) : body.territory_id;
    const problem = officeProblem(name, parentId, territoryId, office.id);
    if (problem !== null) return invalid(problem);

    const parent = parentId === null ? null : mockDb.offices.find((item) => item.id === parentId);
    const updated = {
      ...office,
      name: name.trim(),
      parent: parent === undefined || parent === null ? null : { id: parent.id, name: parent.name },
      territory: territoryRef(territoryId),
    };
    mockDb.offices = mockDb.offices.map((item) => (item.id === office.id ? updated : item));
    return HttpResponse.json({ data: withPeople(updated) });
  }),

  ...(["close", "reopen"] as const).map((action) =>
    http.post(buildApiUrl(`/org-units/:officeId/${action}`), async ({ params }) => {
      const { failure } = await applyScenario();
      if (failure) return failure;
      if (!mayEditMasters()) return forbidden();
      const office = mockDb.offices.find((item) => item.id === String(params.officeId));
      if (office === undefined) {
        return errorResponse(404, "not_found", "No such row in your scope.");
      }
      if (action === "close" && withPeople(office).active_users > 0) {
        return invalid({ id: "active people are anchored on this office" });
      }
      const updated = {
        ...office,
        is_open: action === "reopen",
        closed_at: action === "reopen" ? null : (office.closed_at ?? new Date().toISOString()),
      };
      mockDb.offices = mockDb.offices.map((item) => (item.id === office.id ? updated : item));
      return HttpResponse.json({ data: withPeople(updated) });
    }),
  ),

  http.get(base(), async ({ request }) => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("view")) return forbidden();
    const url = new URL(request.url);
    const limit = Number(url.searchParams.get("limit") ?? "25");
    const cursor = url.searchParams.get("cursor");
    const offset = cursor === null ? 0 : (decodeCursor(cursor) ?? 0);
    const rows = scenario === "empty" ? [] : filtered(url);
    const page = rows.slice(offset, offset + limit);
    const next = offset + limit < rows.length ? encodeCursor(offset + limit) : null;
    const body: UserPageWire = {
      data: page.map(toRow),
      meta: {
        limit,
        ...(next === null ? {} : { next_cursor: next }),
        ...(url.searchParams.get("include_total") === "true" ? { total: rows.length } : {}),
      },
    };
    return HttpResponse.json(body);
  }),

  /** Before /users/:userId. */
  http.get(base("/export"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("view")) return forbidden();
    const rows = filtered(new URL(request.url));
    if (rows.length > 5000) {
      return errorResponse(422, "export_too_large", "More than 5,000 rows: narrow the filters.");
    }
    return mockWorkbook(
      "users",
      ["Name", "Type", "Role", "Office or partner", "Email", "Mobile", "Active"],
      rows.map((user) => [
        user.full_name,
        user.user_type,
        user.role?.name ?? "",
        user.org_unit?.name ?? user.partner?.name ?? "",
        user.email ?? "",
        user.mobile ?? "",
        user.is_active ? "yes" : "no",
      ]),
      request,
    );
  }),

  http.get(base("/:userId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("view")) return forbidden();
    const user = mockDb.users.find((item) => item.id === params.userId);
    if (user === undefined || (user.deleted_at !== null && !allowed("delete"))) return notFound();
    return HttpResponse.json({ data: toDetail(user) });
  }),

  http.post(base(), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("create")) return forbidden();
    const key = request.headers.get("idempotency-key");
    if (key === null)
      return errorResponse(400, "idempotency_key_required", "Send an Idempotency-Key.");
    const raw = await request.text();
    const replay = mockDb.userWrites.get(key);
    if (replay !== undefined) {
      if (replay.body !== raw) {
        return errorResponse(
          409,
          "idempotency_key_reused",
          "The key was used for a different body.",
        );
      }
      const made = mockDb.users.find((user) => user.id === replay.userId);
      if (made !== undefined) return HttpResponse.json({ data: toDetail(made) }, { status: 201 });
    }
    const parsed = createSchema.safeParse(JSON.parse(raw));
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;
    const now = new Date().toISOString();
    const me = mockDb.users.find((user) => user.id === myId());
    const createdBy = me === undefined ? null : { id: me.id, full_name: me.full_name };
    let person: MockUserRecord;
    if (body.user_type === "staff") {
      const fields: Record<string, string> = {};
      if (takenBy("email", body.email, null)) fields.email = "already used by someone else";
      const mobile =
        body.mobile == null || body.mobile.trim() === "" ? null : mobileOf(body.mobile);
      if (body.mobile != null && body.mobile.trim() !== "" && mobile === null) {
        fields.mobile = "not an Indian mobile number";
      } else if (mobile !== null && takenBy("mobile", mobile, null)) {
        fields.mobile = "already used by someone else";
      }
      const role = roleOf(body.role);
      if (role === null) fields.role = "no such role";
      else if (role.portal) fields.role = "a partner user's role; choose a staff role";
      const office = openOffice(body.org_unit_id);
      if (office === null) fields.org_unit_id = "not an open office";
      const territories = territoryRefs(body.territory_ids);
      if (territories === null) fields.territory_ids = "a territory that doesn't exist";
      else if (role !== null && MOCK_TERRITORY_ROLES.has(role.code) && territories.length === 0) {
        fields.territory_ids = "this role reads by territory: choose at least one";
      }
      if (body.password.length < PASSWORD_MIN) {
        fields.password = `at least ${String(PASSWORD_MIN)} characters`;
      }
      if (
        Object.keys(fields).length > 0 ||
        role === null ||
        office === null ||
        territories === null
      ) {
        return invalid(fields);
      }
      const noArea = officeHasNoArea(role.code, office.id, "org_unit_id");
      if (noArea !== null) return noArea;
      const pick = body.reports_to_user_id ?? null;
      const pickProblem = pick === null ? null : reportsToProblem(pick, role.code, office.id, null);
      if (pickProblem !== null) {
        return errorResponse(422, "reports_to_invalid", pickProblem, {
          reports_to_user_id: pickProblem,
        });
      }
      const manager = pick === null ? undefined : find(pick);
      person = {
        reports_to: manager === undefined ? null : { id: manager.id, full_name: manager.full_name },
        id: newUserId(),
        user_type: "staff",
        full_name: body.full_name,
        email: body.email,
        mobile,
        role: { code: role.code, name: role.name },
        org_unit: office,
        partner: null,
        is_active: true,
        must_change_password: true,
        last_login_at: null,
        open_leads: 0,
        territories,
        locked_until: null,
        active_sessions: 0,
        password_changed_at: null,
        created_at: now,
        deleted_at: null,
        created_by: createdBy,
      };
    } else {
      const fields: Record<string, string> = {};
      const mobile = mobileOf(body.mobile);
      if (mobile === null) fields.mobile = "not an Indian mobile number";
      else if (takenBy("mobile", mobile, null)) fields.mobile = "already used by someone else";
      const partner = MOCK_PARTNERS.find((item) => item.id === body.partner_id);
      if (partner === undefined) fields.partner_id = "not an active partner";
      if (Object.keys(fields).length > 0 || partner === undefined || mobile === null) {
        return invalid(fields);
      }
      const role = roleOf(partner.partner_type);
      person = {
        id: newUserId(),
        user_type: "partner_user",
        full_name: body.full_name,
        email: null,
        mobile,
        role: role === null ? null : { code: role.code, name: role.name },
        org_unit: null,
        partner: { id: partner.id, name: partner.name },
        is_active: true,
        must_change_password: false,
        last_login_at: null,
        open_leads: null,
        territories: [],
        locked_until: null,
        active_sessions: 0,
        password_changed_at: null,
        created_at: now,
        deleted_at: null,
        created_by: createdBy,
      };
    }
    mockDb.users.push(person);
    mockDb.userWrites.set(key, { body: raw, userId: person.id });
    return HttpResponse.json({ data: toDetail(person) }, { status: 201 });
  }),

  http.patch(base("/:userId"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const user = find(String(params.userId));
    if (user === undefined) return notFound();
    const parsed = patchSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;
    const fields: Record<string, string> = {};
    const own = user.id === myId();
    const staff = user.user_type === "staff";
    for (const field of [
      "role",
      "org_unit_id",
      "partner_id",
      "territory_ids",
      "is_active",
      "reports_to_user_id",
    ] as const) {
      if (own && body[field] !== undefined) fields[field] = "not on your own row";
    }
    if (!staff) {
      for (const field of ["email", "role", "org_unit_id", "territory_ids"] as const) {
        if (body[field] !== undefined) fields[field] = "staff only";
      }
    } else if (body.partner_id !== undefined) {
      fields.partner_id = "partner users only";
    }
    let email = user.email;
    if (body.email !== undefined && staff) {
      const parsedEmail = z.email().safeParse(body.email.trim().toLowerCase());
      if (!parsedEmail.success) fields.email = "not an email address";
      else if (takenBy("email", parsedEmail.data, user.id))
        fields.email = "already used by someone else";
      else email = parsedEmail.data;
    }
    let mobile = user.mobile;
    if (body.mobile !== undefined) {
      const next = mobileOf(body.mobile);
      if (next === null) fields.mobile = "not an Indian mobile number";
      else if (takenBy("mobile", next, user.id)) fields.mobile = "already used by someone else";
      else mobile = next;
    }
    const role = body.role === undefined ? null : roleOf(body.role);
    if (body.role !== undefined && (role === null || role.portal)) fields.role = "not a staff role";
    const office = body.org_unit_id === undefined ? null : openOffice(body.org_unit_id);
    if (body.org_unit_id !== undefined && office === null)
      fields.org_unit_id = "not an open office";
    const partner =
      body.partner_id === undefined
        ? null
        : (MOCK_PARTNERS.find((item) => item.id === body.partner_id) ?? null);
    if (body.partner_id !== undefined && partner === null)
      fields.partner_id = "not an active partner";
    const territories = body.territory_ids === undefined ? null : territoryRefs(body.territory_ids);
    if (body.territory_ids !== undefined && territories === null) {
      fields.territory_ids = "a territory that doesn't exist";
    }
    const nextRole = role ?? user.role;
    const nextTerritories = territories ?? user.territories;
    if (
      staff &&
      nextRole !== null &&
      MOCK_TERRITORY_ROLES.has(nextRole.code) &&
      nextTerritories.length === 0 &&
      fields.territory_ids === undefined
    ) {
      fields.territory_ids = "this role reads by territory: choose at least one";
    }
    const demoted = role !== null && !MOCK_ADMIN_ROLES.has(role.code);
    if ((body.is_active === false || demoted) && isLastAdmin(user)) {
      fields.id = `${user.full_name} is the last administrator`;
    }
    if (
      body.is_active === true &&
      staff &&
      user.org_unit !== null &&
      openOffice(user.org_unit.id) === null &&
      office === null
    ) {
      fields.is_active = "their office is closed: choose an open one";
    }
    if (Object.keys(fields).length > 0) return invalid(fields);
    // ADMN-010 · FS-099: the named manager must fit the role and office the person ends with.
    const pick = body.reports_to_user_id;
    if (staff && typeof pick === "string") {
      const problem = reportsToProblem(
        pick,
        (role ?? user.role)?.code ?? "",
        (office ?? user.org_unit)?.id ?? "",
        user.id,
      );
      if (problem !== null) {
        return errorResponse(422, "reports_to_invalid", problem, {
          reports_to_user_id: problem,
        });
      }
    }
    // ADMN-010 · A new role that no longer sits above someone who reports to this person.
    if (staff && role !== null) {
      const reporting = live().find(
        (item) => item.reports_to?.id === user.id && levelOf(item.role?.code) >= levelOf(role.code),
      );
      if (reporting !== undefined) {
        const message = `${reporting.full_name} reports to this person and would no longer be below them. Re-point them first.`;
        return errorResponse(422, "reports_to_broken", message, { role: message });
      }
    }
    // On a change of role or office only, as the backend: fixing a misplaced person's name works.
    if (staff && (role !== null || office !== null)) {
      const noArea = officeHasNoArea(
        (role ?? user.role)?.code,
        (office ?? user.org_unit)?.id,
        office !== null ? "org_unit_id" : "role",
      );
      if (noArea !== null) return noArea;
    }

    user.full_name = body.full_name ?? user.full_name;
    user.email = email;
    user.mobile = mobile;
    if (role !== null) user.role = { code: role.code, name: role.name };
    if (office !== null) user.org_unit = office;
    if (partner !== null) {
      user.partner = { id: partner.id, name: partner.name };
      const partnerRole = roleOf(partner.partner_type);
      user.role =
        partnerRole === null ? user.role : { code: partnerRole.code, name: partnerRole.name };
    }
    if (territories !== null) user.territories = territories;
    if (staff && pick !== undefined) {
      const manager = pick === null ? undefined : find(pick);
      user.reports_to =
        manager === undefined ? null : { id: manager.id, full_name: manager.full_name };
    }
    if (body.is_active !== undefined) {
      user.is_active = body.is_active;
      if (!body.is_active) user.active_sessions = 0;
    }
    return HttpResponse.json({ data: toDetail(user) });
  }),

  http.post(base("/:userId/password"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const user = find(String(params.userId));
    if (user === undefined) return notFound();
    if (user.user_type !== "staff") {
      return invalid({ user_type: "a partner user signs in by code and has no password" });
    }
    const parsed = z.object({ password: z.string() }).safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    if (parsed.data.password.length < PASSWORD_MIN) {
      return invalid({ password: `at least ${String(PASSWORD_MIN)} characters` });
    }
    const revoked = user.active_sessions;
    user.active_sessions = 0;
    user.must_change_password = true;
    user.locked_until = null;
    user.password_changed_at = new Date().toISOString();
    return HttpResponse.json({
      data: { id: user.id, must_change_password: true, sessions_revoked: revoked },
    });
  }),

  http.post(base("/:userId/sessions/revoke"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const user = find(String(params.userId));
    if (user === undefined) return notFound();
    const revoked = user.active_sessions;
    user.active_sessions = 0;
    return HttpResponse.json({ data: { id: user.id, sessions_revoked: revoked } });
  }),

  http.post(base("/:userId/unlock"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const user = find(String(params.userId));
    if (user === undefined) return notFound();
    if (user.user_type !== "staff") {
      return invalid({ user_type: "a partner user signs in by code; there is nothing to unlock" });
    }
    const wasLocked = user.locked_until !== null && Date.parse(user.locked_until) > Date.now();
    user.locked_until = null;
    return HttpResponse.json({ data: { id: user.id, was_locked: wasLocked } });
  }),

  http.post(base("/:userId/handover"), async ({ params, request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const leaver = find(String(params.userId));
    if (leaver === undefined) return notFound();
    const parsed = z
      .object({
        to_user_id: z.string().min(1).nullish(),
        deactivate: z.boolean().default(false),
        dealer_leads: z.enum(["to_user", "keep_with_dealer"]).default("to_user"),
      })
      .safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const { to_user_id: toUserId, deactivate, dealer_leads: dealerLeads } = parsed.data;
    const keep = dealerLeads === "keep_with_dealer";
    if (deactivate && leaver.id === myId()) {
      return invalid({ deactivate: "never your own row" });
    }
    const open = mockDb.leads.filter(
      (lead) => lead.owner?.id === leaver.id && !OPEN_STAGES_EXCLUDED.has(lead.stage),
    );
    // FS-110 Part C · a lead with a working dealer may stay with the dealer, owned by no one
    const workingDealer = (
      lead: (typeof open)[number],
    ): (typeof mockDb.partners)[number] | undefined => {
      const id = lead.assigned_partner?.id;
      return id === undefined ? undefined : mockDb.partners.find((p) => p.id === id && p.is_active);
    };
    const kept = keep ? open.filter((lead) => workingDealer(lead) !== undefined) : [];
    const toPerson = open.filter((lead) => !kept.includes(lead));
    const openTasks = mockDb.tasks.filter(
      (task) => task.status === "open" && task.assigned_to?.id === leaver.id,
    );
    const target =
      toUserId == null
        ? undefined
        : (live().find(
            (user) => user.id === toUserId && user.is_active && user.user_type === "staff",
          ) ?? MOCK_STAFF.find((person) => person.id === toUserId));
    if (toUserId == null && (!keep || toPerson.length > 0 || openTasks.length > 0)) {
      return invalid({
        to_user_id: keep
          ? "some leads have no working dealer, or open tasks need a person: choose who takes them"
          : "required",
      });
    }
    if (toUserId != null && (target === undefined || toUserId === leaver.id)) {
      return invalid({ to_user_id: "an active staff member who can work leads, not the leaver" });
    }
    const owner = target === undefined ? null : { id: target.id, full_name: target.full_name };
    let unworked = 0;
    for (const lead of kept) {
      lead.owner = null;
      const dealer = workingDealer(lead);
      if (!(dealer?.employees ?? []).some((employee) => employee.is_active)) unworked += 1;
    }
    const moving = toPerson.slice(0, HANDOVER_BATCH);
    if (owner !== null) for (const lead of moving) lead.owner = owner;
    const remaining = toPerson.length - moving.length;
    let tasksMoved = 0;
    if (owner !== null) {
      for (const task of openTasks) {
        task.assigned_to = owner;
        tasksMoved += 1;
      }
    }
    if (deactivate && remaining > 0) {
      return invalid({ deactivate: "hand over every open lead first" });
    }
    if (deactivate) {
      if (isLastAdmin(leaver))
        return invalid({ id: `${leaver.full_name} is the last administrator` });
      leaver.is_active = false;
      leaver.active_sessions = 0;
    }
    return HttpResponse.json({
      data: {
        leads_moved: moving.length,
        remaining,
        tasks_moved: tasksMoved,
        deactivated: deactivate,
        kept_with_dealer: kept.length,
        kept_with_dealer_unworked: unworked,
      },
    });
  }),

  http.delete(base("/:userId"), async ({ params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("delete")) return forbidden();
    const user = mockDb.users.find((item) => item.id === params.userId);
    if (user === undefined) return notFound();
    if (user.deleted_at !== null) return new HttpResponse(null, { status: 204 });
    if (user.id === myId()) return invalid({ id: "not your own row" });
    const leads = user.user_type === "staff" ? openLeadsOf(user.id) : 0;
    if (leads > 0) {
      return invalid({ open_leads: `owns ${String(leads)} open leads: hand them over first` });
    }
    if (isLastAdmin(user)) return invalid({ id: `${user.full_name} is the last administrator` });
    user.deleted_at = new Date().toISOString();
    user.is_active = false;
    user.active_sessions = 0;
    return new HttpResponse(null, { status: 204 });
  }),
];
