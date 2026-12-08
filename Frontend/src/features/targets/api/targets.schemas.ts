import { z } from "zod";

/**
 * TGT-001, TGT-002 · Monthly targets per person, and achievement live
 * (`backend/docs/handover/targets-contract.md`, read against `api/services/targets.py`).
 * Months are `YYYY-MM`. Order value is a decimal string in rupees; the other three are whole
 * numbers. `achieved` is null for a measure the user may not see; `pct` is null without a
 * target (or without the achieved figure).
 */

const id = z.string().min(1);
const decimal = z.string().regex(/^-?\d+(\.\d+)?$/);
const count = z.number().int().nonnegative();
const isoDateTime = z.iso.datetime({ offset: true });
const month = z.string().regex(/^\d{4}-\d{2}$/);

export const TARGET_METRICS = ["order_value", "orders", "leads_won", "visits"] as const;
export type TargetMetric = (typeof TARGET_METRICS)[number];

const personSchema = z
  .object({ id, full_name: z.string() })
  .transform((wire) => ({ id: wire.id, name: wire.full_name.trim() || "Unnamed" }));

/** A figure, in rupees for order value and a count for the others; null when not set or hidden. */
const figure = z.union([decimal, count]).nullable();

const measureSchema = z.object({ target: figure, achieved: figure, pct: decimal.nullable() });

export type Measure = z.output<typeof measureSchema>;

const measuresSchema = z.object({
  order_value: measureSchema,
  orders: measureSchema,
  leads_won: measureSchema,
  visits: measureSchema,
});

export const achievementSchema = z
  .object({
    data: z.object({
      month,
      as_of: isoDateTime,
      rows: z.array(z.object({ user: personSchema, metrics: measuresSchema })),
      totals: measuresSchema,
      filters: z.object({ sale_counted_at: z.string().min(1).optional() }).optional(),
      /** TGT-003 · FS-107: more people matched than were counted (500 by person). */
      truncated: z.boolean().optional(),
    }),
  })
  .transform(({ data }) => ({
    month: data.month,
    asOf: data.as_of,
    rows: data.rows,
    totals: data.totals,
    saleCountedAt: data.filters?.sale_counted_at ?? null,
    truncated: data.truncated === true,
  }));

export type Achievement = z.output<typeof achievementSchema>;
export type AchievementWire = z.input<typeof achievementSchema>["data"];

// ── by team (TGT-003, FS-107) ──────────────────────────────────────────────────────

/** FS-107 · Up to 10 role codes, as on the reports. */
export const TARGET_MAX_ROLES = 10;

/** What the achievement is asked for: the month, and a team or roles to narrow it to. */
export interface AchievementParams {
  readonly month: string;
  /** One person and everyone below them on the org chart; staff only. */
  readonly teamOf: string | null;
  /** Only people holding one of these roles now; staff only. */
  readonly roles: readonly string[];
}

const NO_MEASURE = { target: null, achieved: null, pct: null } as const;

/** A team's measure: a field left out (the handover's example sends `{}`) reads as null. */
const teamMeasureSchema = z
  .object({ target: figure.optional(), achieved: figure.optional(), pct: decimal.nullish() })
  .transform((wire) => ({
    target: wire.target ?? null,
    achieved: wire.achieved ?? null,
    pct: wire.pct ?? null,
  }));

/** A team's measures: one the backend leaves out reads as nothing set and nothing achieved. */
const teamMeasuresSchema = z
  .object({
    order_value: teamMeasureSchema.nullish(),
    orders: teamMeasureSchema.nullish(),
    leads_won: teamMeasureSchema.nullish(),
    visits: teamMeasureSchema.nullish(),
  })
  .transform((wire) => ({
    order_value: wire.order_value ?? NO_MEASURE,
    orders: wire.orders ?? NO_MEASURE,
    leads_won: wire.leads_won ?? NO_MEASURE,
    visits: wire.visits ?? NO_MEASURE,
  }));

export const TEAM_ROW_KINDS = ["self", "team", "others"] as const;

const teamRowSchema = z
  .object({
    /** self: the subject's own row; team: a direct report and everyone below them; others. */
    kind: z.enum(TEAM_ROW_KINDS),
    lead: z
      .object({
        id,
        full_name: z.string(),
        role: z.object({ code: z.string(), name: z.string() }).nullish(),
      })
      .nullable(),
    people: count,
    metrics: teamMeasuresSchema,
  })
  .transform((wire) => ({
    kind: wire.kind,
    lead:
      wire.lead === null
        ? null
        : {
            id: wire.lead.id,
            name: wire.lead.full_name.trim() || "Unnamed",
            role: wire.lead.role?.name ?? null,
          },
    people: wire.people,
    metrics: wire.metrics,
  }));

/**
 * TGT-003 · GET /targets/achievement?group_by=team (FS-107): your own row, a row per direct
 * report's team, and the others. Rows can overlap (someone reporting to two people counts in
 * both), so the totals count each person once and no row sums them.
 */
export const teamAchievementSchema = z
  .object({
    data: z.object({
      month,
      as_of: isoDateTime.nullish(),
      group_by: z.literal("team"),
      truncated: z.boolean().optional(),
      subject: z.object({ id, full_name: z.string() }).nullish(),
      rows: z.array(teamRowSchema),
      totals: z.object({ people: count, metrics: teamMeasuresSchema }),
      filters: z.object({ sale_counted_at: z.string().min(1).optional() }).optional(),
    }),
  })
  .transform(({ data }) => ({
    month: data.month,
    asOf: data.as_of ?? null,
    truncated: data.truncated === true,
    subject:
      data.subject == null
        ? null
        : { id: data.subject.id, name: data.subject.full_name.trim() || "Unnamed" },
    rows: data.rows,
    totals: data.totals,
    saleCountedAt: data.filters?.sale_counted_at ?? null,
  }));

export type TeamAchievement = z.output<typeof teamAchievementSchema>;
export type TeamAchievementWire = z.input<typeof teamAchievementSchema>["data"];

export const personTargetsSchema = z
  .object({
    data: z.object({
      user: personSchema,
      month,
      targets: z.object({
        order_value: decimal.nullable(),
        orders: count.nullable(),
        leads_won: count.nullable(),
        visits: count.nullable(),
      }),
      history: z.array(
        z.object({
          metric: z.string().min(1),
          value: z.union([decimal, count]),
          /** The setter's name is blank for a reader without users.view (GAP-228). */
          set_by: z.object({ id: id.nullable(), full_name: z.string() }),
          set_at: isoDateTime,
        }),
      ),
    }),
  })
  .transform(({ data }) => ({
    user: data.user,
    month: data.month,
    targets: {
      orderValue: data.targets.order_value,
      orders: data.targets.orders,
      leadsWon: data.targets.leads_won,
      visits: data.targets.visits,
    },
    history: data.history.map((entry) => ({
      metric: entry.metric,
      value: entry.value,
      setBy: entry.set_by.full_name.trim() || null,
      setAt: entry.set_at,
    })),
  }));

export type PersonTargets = z.output<typeof personTargetsSchema>;
export type PersonTargetsWire = z.input<typeof personTargetsSchema>["data"];

/** PUT /targets: only the measures that change; 0 clears one. */
export interface SetTargetsRequest {
  readonly user_id: string;
  readonly month: string;
  readonly targets: Partial<Record<TargetMetric, string | number>>;
}
