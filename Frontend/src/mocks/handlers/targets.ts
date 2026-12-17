import { http, HttpResponse } from "msw";
import { z } from "zod";

import {
  TARGET_METRICS,
  TARGET_MAX_ROLES,
  type AchievementWire,
  type PersonTargetsWire,
  type TargetMetric,
  type TeamAchievementWire,
} from "@/features/targets/api/targets.schemas";
import { buildApiUrl } from "@/lib/api/url";
import { readMockRole } from "@/lib/dev/mock-settings";
import { calendarDayOf, todayInIndia } from "@/lib/format";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import { mockMeFor } from "@/mocks/data/sessions";
import { MOCK_TEAM } from "@/mocks/data/tasks";
import { mockDb } from "@/mocks/db";

import { applyScenario } from "./scenario";
import { errorResponse } from "./shared";

/**
 * TGT-001, TGT-002 · Targets for the mock backend (`api/services/targets.py`).
 *  - Who: a field officer sees their own row; a manager themselves and the team below them;
 *    Admin everyone who carries targets (Admin carries none, so has no row of their own).
 *  - Achieved: orders approved in the month (the default sale setting) and leads won in it, by
 *    owner. Leads carry no won date here, so a lead counts in the month of its last activity.
 *    Visits belong to a module the mock grants only Admin, so they are null for everyone else.
 *  - Setting: someone below you (Admin: anyone carrying targets), this month to twelve ahead;
 *    a past month only for Admin.
 *
 * TGT-003 (FS-107) · `team_of`, `roles` and `group_by=team`, on a fixed org chart (`LINES`):
 * Asha and Nirav report to the signed-in manager; Bharat to Asha; Kajal to both Asha and
 * Nirav (so she counts in two teams, once in the total); Ravi to no one (the others row).
 */

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;
const SALE_TYPES: ReadonlySet<string> = new Set([
  "commercial",
  "industrial",
  "export",
  "subsidised",
]);

interface Person {
  readonly id: string;
  readonly full_name: string;
}

function targetsScope(): string | null {
  return (
    mockPermissionsFor(readMockRole()).find((grant) => grant.module === "targets")?.scope ?? null
  );
}

function canSet(): boolean {
  return (
    mockPermissionsFor(readMockRole())
      .find((grant) => grant.module === "targets")
      ?.actions.includes("create") ?? false
  );
}

function me(): Person {
  const data = mockMeFor(readMockRole()).data;
  return { id: data.id, full_name: data.full_name };
}

/** The people whose targets the caller sees, as the backend lists them. */
function people(scope: string): Person[] {
  if (scope === "global") return [...MOCK_TEAM];
  if (scope === "own") return [me()];
  return [me(), ...MOCK_TEAM];
}

/** Everyone who carries targets: the team, and the signed-in officer or manager. */
function carrier(userId: string): Person | undefined {
  return [me(), ...MOCK_TEAM].find((person) => person.id === userId);
}

/** FS-107 · Who reports to whom, by MOCK_TEAM index; -1 is the signed-in manager. */
const LINES: readonly (readonly [number, number])[] = [
  [0, -1],
  [4, -1],
  [2, 0],
  [3, 0],
  [3, 4],
];

function teammateId(index: number): string | null {
  return index === -1 ? me().id : (MOCK_TEAM[index]?.id ?? null);
}

/** The people directly below someone on the mock's org chart. */
function directReports(personId: string): string[] {
  return LINES.filter(([, boss]) => teammateId(boss) === personId)
    .map(([member]) => teammateId(member))
    .filter((member) => member !== null);
}

/** A person and everyone below them. */
function chainOf(personId: string): Set<string> {
  const seen = new Set<string>([personId]);
  const queue = [personId];
  while (queue.length > 0) {
    const next = queue.shift();
    if (next === undefined) break;
    for (const member of directReports(next)) {
      if (!seen.has(member)) {
        seen.add(member);
        queue.push(member);
      }
    }
  }
  return seen;
}

function roleOf(userId: string): { code: string; name: string } | null {
  const role = mockDb.users.find((user) => user.id === userId)?.role;
  return role == null ? null : { code: role.code, name: role.name };
}

interface Narrowing {
  readonly teamOf: string | null;
  readonly roles: readonly string[];
  readonly groupByTeam: boolean;
}

/** FS-107 · Reads team_of, roles and group_by, refusing what the backend refuses. */
function narrowingOf(params: URLSearchParams, scope: string): Narrowing | Response {
  const teamOf = params.get("team_of");
  const roles = (params.get("roles") ?? "")
    .split(",")
    .map((code) => code.trim().toLowerCase())
    .filter((code) => code !== "");
  const groupBy = params.get("group_by") ?? "person";
  if (groupBy !== "person" && groupBy !== "team") {
    return errorResponse(422, "validation_error", "Bad grouping.", { group_by: "person or team" });
  }
  const groupByTeam = groupBy === "team";
  if (params.get("user_id") !== null && (teamOf !== null || roles.length > 0 || groupByTeam)) {
    return errorResponse(422, "validation_error", "One person, or a team.", {
      user_id: "not with team_of, roles or group_by=team",
    });
  }
  const partner = mockMeFor(readMockRole()).data.user_type !== "staff";
  if (partner && (teamOf !== null || roles.length > 0 || groupByTeam)) {
    return errorResponse(422, "validation_error", "Teams are for staff.", {
      [groupByTeam ? "group_by" : teamOf !== null ? "team_of" : "roles"]: "staff only",
    });
  }
  if (roles.length > TARGET_MAX_ROLES) {
    return errorResponse(422, "validation_error", "Too many roles.", { roles: "at most 10" });
  }
  if (teamOf !== null) {
    const visible = people(scope).map((person) => person.id);
    if (!visible.includes(teamOf)) {
      return errorResponse(404, "not_in_your_line", "That person isn't in your line.");
    }
  }
  return { teamOf, roles, groupByTeam };
}

/** The people a narrowing keeps, among those the caller may see. */
function narrowed(scope: string, narrowing: Narrowing): Person[] {
  const chain = narrowing.teamOf === null ? null : chainOf(narrowing.teamOf);
  return people(scope).filter(
    (person) =>
      (chain === null || chain.has(person.id)) &&
      (narrowing.roles.length === 0 || narrowing.roles.includes(roleOf(person.id)?.code ?? "")),
  );
}

function current(userId: string, month: string): Partial<Record<string, string | number>> {
  const values: Partial<Record<string, string | number>> = {};
  for (const entry of mockDb.targets) {
    if (entry.userId === userId && entry.month === month) values[entry.metric] = entry.value;
  }
  return values;
}

function format(metric: TargetMetric, value: number): string | number {
  return metric === "order_value" ? value.toFixed(2) : Math.round(value);
}

function achieved(userId: string, month: string): Record<TargetMetric, number | null> {
  const orders = mockDb.orders.filter(
    (order) =>
      order.owner?.id === userId &&
      SALE_TYPES.has(order.order_type) &&
      order.status !== "draft" &&
      order.status !== "cancelled" &&
      order.approved_at !== null &&
      calendarDayOf(order.approved_at).startsWith(month),
  );
  return {
    order_value: orders.reduce((sum, order) => sum + Number(order.totals.total), 0),
    orders: orders.length,
    leads_won: mockDb.leads.filter(
      (lead) =>
        lead.owner?.id === userId &&
        lead.stage === "won" &&
        calendarDayOf(lead.last_activity_at).startsWith(month),
    ).length,
    visits: readMockRole() === "admin" ? (userId.length * 7) % 23 : null,
  };
}

function pct(achievedValue: number, target: number): string {
  return ((achievedValue / target) * 100).toFixed(1);
}

function achievement(
  month: string,
  crowd: readonly Person[],
  only: string | null,
): AchievementWire {
  const rows = crowd
    .filter((person) => only === null || person.id === only)
    .sort((left, right) => left.full_name.localeCompare(right.full_name));
  const totals: Record<TargetMetric, { target: number; achieved: number | null }> = {
    order_value: { target: 0, achieved: 0 },
    orders: { target: 0, achieved: 0 },
    leads_won: { target: 0, achieved: 0 },
    visits: { target: 0, achieved: 0 },
  };
  const measure = (
    metric: TargetMetric,
    target: number | null,
    got: number | null,
  ): { target: string | number | null; achieved: string | number | null; pct: string | null } => ({
    target: target === null ? null : format(metric, target),
    achieved: got === null ? null : format(metric, got),
    pct: target === null || target === 0 || got === null ? null : pct(got, target),
  });
  const out = rows.map((person) => {
    const set = current(person.id, month);
    const got = achieved(person.id, month);
    const metrics = Object.fromEntries(
      TARGET_METRICS.map((metric) => {
        const raw = set[metric];
        const target = raw === undefined ? null : Number(raw);
        const value = got[metric];
        totals[metric].target += target ?? 0;
        const total = totals[metric];
        total.achieved = value === null || total.achieved === null ? null : total.achieved + value;
        return [metric, measure(metric, target, value)];
      }),
    );
    return {
      user: person,
      metrics: {
        order_value: metrics.order_value ?? measure("order_value", null, null),
        orders: metrics.orders ?? measure("orders", null, null),
        leads_won: metrics.leads_won ?? measure("leads_won", null, null),
        visits: metrics.visits ?? measure("visits", null, null),
      },
    };
  });
  return {
    month,
    as_of: new Date().toISOString(),
    rows: out,
    totals: {
      order_value: measure("order_value", totals.order_value.target, totals.order_value.achieved),
      orders: measure("orders", totals.orders.target, totals.orders.achieved),
      leads_won: measure("leads_won", totals.leads_won.target, totals.leads_won.achieved),
      visits: measure("visits", totals.visits.target, totals.visits.achieved),
    },
    filters: { sale_counted_at: "approval" },
    truncated: false,
  };
}

/**
 * TGT-003 · By team: the subject's own row, a row per direct report's team, and the others.
 * A team's sums come from the by-person figures of its members.
 */
function teamAchievement(
  month: string,
  crowd: readonly Person[],
  subjectId: string,
): TeamAchievementWire {
  const ids = new Set(crowd.map((person) => person.id));
  const sums = (members: readonly Person[]): AchievementWire["totals"] =>
    achievement(month, members, null).totals;
  const pick = (members: Iterable<string>): Person[] =>
    crowd.filter((person) => new Set(members).has(person.id));
  const subject = carrier(subjectId) ?? me();
  const rows: TeamAchievementWire["rows"] = [];
  const counted = new Set<string>();
  if (ids.has(subjectId)) {
    rows.push({
      kind: "self",
      lead: { id: subject.id, full_name: subject.full_name, role: null },
      people: 1,
      metrics: sums(pick([subjectId])),
    });
    counted.add(subjectId);
  }
  for (const leadId of directReports(subjectId)) {
    const members = pick(chainOf(leadId));
    if (members.length === 0) continue;
    for (const member of members) counted.add(member.id);
    const lead = carrier(leadId);
    rows.push({
      kind: "team",
      lead: { id: leadId, full_name: lead?.full_name ?? "", role: roleOf(leadId) },
      people: members.length,
      metrics: sums(members),
    });
  }
  const others = crowd.filter((person) => !counted.has(person.id));
  if (others.length > 0) {
    rows.push({ kind: "others", lead: null, people: others.length, metrics: sums(others) });
  }
  return {
    month,
    as_of: new Date().toISOString(),
    group_by: "team",
    truncated: false,
    subject: { id: subject.id, full_name: subject.full_name },
    rows,
    totals: { people: crowd.length, metrics: sums(crowd) },
    filters: { sale_counted_at: "approval" },
  };
}

function personTargets(person: Person, month: string): PersonTargetsWire {
  const set = current(person.id, month);
  const value = (metric: TargetMetric): string | number | null => {
    const raw = set[metric];
    return raw === undefined ? null : format(metric, Number(raw));
  };
  const orderValue = value("order_value");
  const countOf = (metric: TargetMetric): number | null => {
    const raw = value(metric);
    return raw === null ? null : Number(raw);
  };
  return {
    user: person,
    month,
    targets: {
      order_value: orderValue === null ? null : String(orderValue),
      orders: countOf("orders"),
      leads_won: countOf("leads_won"),
      visits: countOf("visits"),
    },
    history: mockDb.targets
      .filter((entry) => entry.userId === person.id && entry.month === month)
      .reverse()
      .map((entry) => ({
        metric: entry.metric,
        value: entry.value,
        set_by: entry.setBy,
        set_at: entry.setAt,
      })),
  };
}

const putSchema = z.object({
  user_id: z.string().min(1),
  month: z.string(),
  targets: z.record(z.string(), z.union([z.string(), z.number()])),
});

function valueProblem(metric: string, raw: string | number): string | null {
  if (!TARGET_METRICS.some((item) => item === metric)) return "unknown metric";
  const value = Number(raw);
  if (!Number.isFinite(value)) return "a number";
  if (value < 0) return "negative";
  if (metric !== "order_value" && !Number.isInteger(value)) return "a whole number";
  if (metric === "order_value" && Math.round(value * 100) !== value * 100) {
    return "at most two decimal places";
  }
  return null;
}

function monthIndex(month: string): number {
  const [year = 0, index = 1] = month.split("-").map(Number);
  return year * 12 + index - 1;
}

export const targetHandlers = [
  http.get(buildApiUrl("/targets/achievement"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const scope = targetsScope();
    if (scope === null)
      return errorResponse(403, "insufficient_permission", "No targets permission.");
    const params = new URL(request.url).searchParams;
    const month = params.get("month") ?? "";
    if (!MONTH.test(month))
      return errorResponse(422, "validation_error", "Bad month.", { month: "YYYY-MM" });
    const narrowing = narrowingOf(params, scope);
    if (narrowing instanceof Response) return narrowing;
    const crowd = narrowed(scope, narrowing);
    if (narrowing.groupByTeam) {
      return HttpResponse.json({
        data: teamAchievement(month, crowd, narrowing.teamOf ?? me().id),
      });
    }
    return HttpResponse.json({ data: achievement(month, crowd, params.get("user_id")) });
  }),

  http.get(buildApiUrl("/targets"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (targetsScope() === null) {
      return errorResponse(403, "insufficient_permission", "No targets permission.");
    }
    const params = new URL(request.url).searchParams;
    const month = params.get("month") ?? "";
    if (!MONTH.test(month))
      return errorResponse(422, "validation_error", "Bad month.", { month: "YYYY-MM" });
    const person = carrier(params.get("user_id") ?? "");
    if (person === undefined) return errorResponse(404, "not_found", "No such person.");
    return HttpResponse.json({ data: personTargets(person, month) });
  }),

  http.put(buildApiUrl("/targets"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (request.headers.get("idempotency-key") === null) {
      return errorResponse(400, "idempotency_key_required", "Send an Idempotency-Key.");
    }
    const scope = targetsScope();
    if (scope === null || !canSet()) {
      return errorResponse(403, "insufficient_permission", "No targets.create.");
    }
    const parsed = putSchema.safeParse(await request.json());
    if (!parsed.success || !MONTH.test(parsed.data.month)) {
      return errorResponse(422, "validation_error", "Bad request.", { month: "YYYY-MM" });
    }
    const body = parsed.data;
    const gap = monthIndex(body.month) - monthIndex(todayInIndia().slice(0, 7));
    if (gap > 12) {
      return errorResponse(422, "validation_error", "Too far ahead.", {
        month: "more than 12 months ahead",
      });
    }
    if (gap < 0 && scope !== "global") {
      return errorResponse(422, "month_closed", "Targets for a past month are closed.", {
        month: "past",
      });
    }
    const bad: Record<string, string> = {};
    for (const [metric, value] of Object.entries(body.targets)) {
      const problem = valueProblem(metric, value);
      if (problem !== null) bad[metric] = problem;
    }
    if (Object.keys(body.targets).length === 0) bad.targets = "at least one metric";
    if (Object.keys(bad).length > 0) {
      return errorResponse(422, "validation_error", "Some targets need correcting.", bad);
    }
    const person = carrier(body.user_id);
    if (person === undefined) return errorResponse(404, "not_found", "No such person.");
    if (scope !== "global" && (person.id === me().id || scope === "own")) {
      return errorResponse(403, "not_your_team", "Set targets only for people below you.");
    }
    const setAt = new Date().toISOString();
    for (const [metric, value] of Object.entries(body.targets).sort(([left], [right]) =>
      left.localeCompare(right),
    )) {
      mockDb.targets.push({
        userId: person.id,
        month: body.month,
        metric,
        value: metric === "order_value" ? Number(value).toFixed(2) : Number(value),
        setBy: me(),
        setAt,
      });
    }
    return HttpResponse.json({ data: personTargets(person, body.month) });
  }),
];
