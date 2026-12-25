import { z } from "zod";

/**
 * RPT-002, RPT-003 · The reports and a lead's 360° view (`backend/docs/handover/reports-contract.md`,
 * read against `api/services/reports.py`). Every report answers
 * `{ data: { rows, totals, truncated, filters } }`; at most 1,000 rows, with totals over all.
 * A figure the user may not see is null, never 0. Money and percentages are decimal strings.
 */

const id = z.string().min(1);
const decimal = z.string().regex(/^-?\d+(\.\d+)?$/);
const count = z.number().int().nonnegative();
const isoDate = z.iso.date();
const isoDateTime = z.iso.datetime({ offset: true });

export const REPORT_NAMES = [
  "lead-conversion",
  "salesperson-performance",
  "lost-leads",
  "follow-ups",
  "dealer-performance",
  "campaign-performance",
  "territory-performance",
  "complaints",
  // FS-079
  "sales-forecast",
  "insights",
  // FS-106 · RPT-007, needs tracking
  "visits-km",
  // FS-110 Part E · RPT-008, needs dispatch and sales orders
  "dispatches",
] as const;

export type ReportName = (typeof REPORT_NAMES)[number];

/** The reports that answer rows, totals and filters in one shape; the FS-079 two have their own. */
export type TableReportName = Exclude<ReportName, "sales-forecast" | "insights">;

/** The most rows a report returns; past it `truncated` is true and the totals still count all. */
export const REPORT_ROW_CAP = 1000;

/** The longest window a report takes, in days (backend `domain.window`). */
export const REPORT_MAX_DAYS = 366;

/** Up to 20 territories, as on the lists. */
export const REPORT_MAX_TERRITORIES = 20;

/** FS-082 · Up to 10 roles on a report's role filter. */
export const REPORT_MAX_ROLES = 10;

const filtersSchema = z
  .object({
    from: isoDate.optional(),
    to: isoDate.optional(),
    /** Follow-ups only: the moment the figures were taken. */
    as_of: isoDateTime.optional(),
    territory_id: z.array(id).nullish(),
    owner_id: id.nullish(),
    /** FS-082 · The team and roles asked for, echoed. */
    team_of: id.nullish(),
    roles: z.array(z.string()).nullish(),
    /** Unknown modes are kept and shown as sent. */
    sale_counted_at: z.string().min(1).optional(),
  })
  .transform((wire) => ({
    from: wire.from ?? null,
    to: wire.to ?? null,
    asOf: wire.as_of ?? null,
    saleCountedAt: wire.sale_counted_at ?? null,
  }));

/** A row's group: a source, person, territory, reason or complaint type. Null id: unassigned. */
const keySchema = z.object({ id: id.nullable(), label: z.string() });

const personSchema = z
  .object({ id: id.nullable(), full_name: z.string() })
  .transform((wire) => ({ id: wire.id, name: wire.full_name }));

function reportSchema<Row extends z.ZodType, Totals extends z.ZodType>(
  row: Row,
  totals: Totals,
): z.ZodObject<{
  data: z.ZodObject<{
    rows: z.ZodArray<Row>;
    totals: Totals;
    truncated: z.ZodBoolean;
    filters: typeof filtersSchema;
  }>;
}> {
  return z.object({
    data: z.object({ rows: z.array(row), totals, truncated: z.boolean(), filters: filtersSchema }),
  });
}

// ── lead conversion ───────────────────────────────────────────────────────────────

const conversionRowSchema = z
  .object({
    key: keySchema,
    leads: count,
    contacted: count,
    qualified: count,
    quoted: count,
    won: count,
    lost: count,
    open: count,
    conversion_pct: decimal,
  })
  .transform((wire) => ({
    key: wire.key,
    leads: wire.leads,
    contacted: wire.contacted,
    qualified: wire.qualified,
    quoted: wire.quoted,
    won: wire.won,
    lost: wire.lost,
    open: wire.open,
    conversionPct: wire.conversion_pct,
  }));

const conversionTotalsSchema = z
  .object({ leads: count, won: count, conversion_pct: decimal })
  .transform((wire) => ({ leads: wire.leads, won: wire.won, conversionPct: wire.conversion_pct }));

// ── salesperson performance ──────────────────────────────────────────────────────

const salespersonRowSchema = z
  .object({
    user: personSchema,
    /** FS-082 · The person's role and office now; every team member gets a row, zeros too. */
    role: z.object({ code: z.string(), name: z.string() }).nullish(),
    office: z.object({ id, name: z.string() }).nullish(),
    leads_created: count,
    leads_won: count,
    quotations_sent: count.nullable(),
    orders: count.nullable(),
    order_value: decimal.nullable(),
    visits: count.nullable(),
    tasks_done: count.nullable(),
    tasks_overdue: count.nullable(),
  })
  .transform((wire) => ({
    user: wire.user,
    role: wire.role?.name ?? null,
    office: wire.office?.name ?? null,
    leadsCreated: wire.leads_created,
    leadsWon: wire.leads_won,
    quotationsSent: wire.quotations_sent,
    orders: wire.orders,
    orderValue: wire.order_value,
    visits: wire.visits,
    tasksDone: wire.tasks_done,
    tasksOverdue: wire.tasks_overdue,
  }));

const salespersonTotalsSchema = z
  .object({ leads_created: count, leads_won: count })
  .transform((wire) => ({ leadsCreated: wire.leads_created, leadsWon: wire.leads_won }));

// ── lost leads ───────────────────────────────────────────────────────────────────

const lostRowSchema = z
  .object({
    key: keySchema,
    count,
    share_pct: decimal,
    avg_days_to_loss: decimal.nullable(),
    /** Where they dropped off: a lead stage, or "unknown". */
    by_stage: z.record(z.string(), count),
  })
  .transform((wire) => ({
    key: wire.key,
    count: wire.count,
    sharePct: wire.share_pct,
    avgDaysToLoss: wire.avg_days_to_loss,
    byStage: wire.by_stage,
  }));

const lostTotalsSchema = z.object({ lost: count });

// ── follow-ups ───────────────────────────────────────────────────────────────────

const followUpRowSchema = z
  .object({
    user: personSchema,
    due_today: count,
    overdue_1_2: count,
    overdue_3_7: count,
    overdue_8_30: count,
    overdue_31_plus: count,
    oldest_due_at: isoDateTime.nullable(),
  })
  .transform((wire) => ({
    user: wire.user,
    dueToday: wire.due_today,
    overdue1to2: wire.overdue_1_2,
    overdue3to7: wire.overdue_3_7,
    overdue8to30: wire.overdue_8_30,
    overdue31Plus: wire.overdue_31_plus,
    oldestDueAt: wire.oldest_due_at,
  }));

const followUpTotalsSchema = z
  .object({
    due_today: count,
    overdue_1_2: count,
    overdue_3_7: count,
    overdue_8_30: count,
    overdue_31_plus: count,
  })
  .transform((wire) => ({
    dueToday: wire.due_today,
    overdue1to2: wire.overdue_1_2,
    overdue3to7: wire.overdue_3_7,
    overdue8to30: wire.overdue_8_30,
    overdue31Plus: wire.overdue_31_plus,
  }));

// ── dealer performance ───────────────────────────────────────────────────────────

const dealerRowSchema = z
  .object({
    partner: z.object({ id, name: z.string() }),
    orders: count,
    order_value: decimal,
    dispatched_value: decimal,
    leads_assigned: count.nullable(),
    /** All time, not windowed. */
    received: decimal.nullable(),
    balance: decimal.nullable(),
    complaints: count.nullable(),
    /**
     * RPT-002 · FS-103: the dealer's rating today, as on its card — not windowed, not filtered.
     * Null when the reader can't see ratings or no order counts yet.
     */
    rating: decimal.nullish(),
    feedback_average: decimal.nullish(),
    /** `0` is a real 0; null is "not for you". */
    feedback_count: count.nullish(),
  })
  .transform((wire) => ({
    partner: wire.partner,
    orders: wire.orders,
    orderValue: wire.order_value,
    dispatchedValue: wire.dispatched_value,
    leadsAssigned: wire.leads_assigned,
    received: wire.received,
    balance: wire.balance,
    complaints: wire.complaints,
    rating: wire.rating ?? null,
    feedbackAverage: wire.feedback_average ?? null,
    feedbackCount: wire.feedback_count ?? null,
  }));

const dealerTotalsSchema = z
  .object({ orders: count, order_value: decimal })
  .transform((wire) => ({ orders: wire.orders, orderValue: wire.order_value }));

// ── campaign performance ─────────────────────────────────────────────────────────

const campaignRowSchema = z
  .object({
    campaign: z.object({
      id,
      name: z.string(),
      type: z.string(),
      start_date: isoDate,
      end_date: isoDate.nullable(),
      is_active: z.boolean(),
    }),
    leads: count,
    qualified: count,
    won: count,
    lost: count,
    open: count,
    conversion_pct: decimal,
    sales_count: count.nullable(),
    sales_value: decimal.nullable(),
    cost_planned: decimal.nullable(),
    cost_actual: decimal.nullable(),
    cost: decimal.nullable(),
    cost_per_lead: decimal.nullable(),
    cost_per_won: decimal.nullable(),
  })
  .transform((wire) => ({
    campaign: {
      id: wire.campaign.id,
      name: wire.campaign.name,
      type: wire.campaign.type,
      startDate: wire.campaign.start_date,
      endDate: wire.campaign.end_date,
      isActive: wire.campaign.is_active,
    },
    leads: wire.leads,
    qualified: wire.qualified,
    won: wire.won,
    lost: wire.lost,
    open: wire.open,
    conversionPct: wire.conversion_pct,
    salesCount: wire.sales_count,
    salesValue: wire.sales_value,
    cost: wire.cost,
    costPerLead: wire.cost_per_lead,
    costPerWon: wire.cost_per_won,
  }));

const campaignTotalsSchema = z
  .object({
    leads: count,
    won: count,
    sales_value: decimal.nullable(),
    cost: decimal.nullable(),
  })
  .transform((wire) => ({
    leads: wire.leads,
    won: wire.won,
    salesValue: wire.sales_value,
    cost: wire.cost,
  }));

// ── territory performance ────────────────────────────────────────────────────────

const territoryRowSchema = z
  .object({
    /** Null id: leads sitting above the chosen level. */
    territory: z.object({ id: id.nullable(), name: z.string() }),
    leads: count,
    won: count,
    conversion_pct: decimal,
    orders: count.nullable(),
    order_value: decimal.nullable(),
  })
  .transform((wire) => ({
    territory: wire.territory,
    leads: wire.leads,
    won: wire.won,
    conversionPct: wire.conversion_pct,
    orders: wire.orders,
    orderValue: wire.order_value,
  }));

const territoryTotalsSchema = z.object({ leads: count, won: count });

// ── complaints ───────────────────────────────────────────────────────────────────

const complaintRowSchema = z
  .object({
    key: keySchema,
    count,
    resolved: count,
    resolved_within_sla_pct: decimal,
    response_breaches: count,
  })
  .transform((wire) => ({
    key: wire.key,
    count: wire.count,
    resolved: wire.resolved,
    resolvedWithinSlaPct: wire.resolved_within_sla_pct,
    responseBreaches: wire.response_breaches,
  }));

const complaintTotalsSchema = z.object({
  count,
  resolved: count,
  refunds: z.object({ count, amount: decimal }),
});

// ── visits and km (RPT-007, FS-106) ──────────────────────────────────────────────

const visitsKmRowSchema = z
  .object({
    user: z.object({
      id,
      full_name: z.string(),
      /** False once deactivated; null when the reader can't see the account (moved or deleted). */
      is_active: z.boolean().nullish(),
    }),
    role: z.object({ code: z.string(), name: z.string() }).nullish(),
    office: z.object({ id, name: z.string() }).nullish(),
    days_on_duty: count,
    duty_hours: decimal,
    visits: count,
    visits_lead: count,
    visits_partner: count,
    visits_other: count,
    visits_auto_closed: count,
    /** From the phone's GPS track, the same as the day's route; one decimal. */
    km: decimal,
    /** Null with no duty days. */
    km_per_duty_day: decimal.nullish(),
    days_without_km: count,
    /** Days on a fake-location app; the row is marked when above 0. */
    days_with_mock: count,
    /** Today's km is provisional. */
    km_today_live: z.boolean().nullish(),
  })
  .transform((wire) => ({
    user: { id: wire.user.id, name: wire.user.full_name, active: wire.user.is_active ?? null },
    role: wire.role?.name ?? null,
    office: wire.office?.name ?? null,
    daysOnDuty: wire.days_on_duty,
    dutyHours: wire.duty_hours,
    visits: wire.visits,
    visitsLead: wire.visits_lead,
    visitsPartner: wire.visits_partner,
    visitsOther: wire.visits_other,
    visitsAutoClosed: wire.visits_auto_closed,
    km: wire.km,
    kmPerDutyDay: wire.km_per_duty_day ?? null,
    daysWithoutKm: wire.days_without_km,
    daysWithMock: wire.days_with_mock,
    kmTodayLive: wire.km_today_live === true,
  }));

/** The same sums; `km_per_duty_day` is km on duty days over duty days, across every row. */
const visitsKmTotalsSchema = z
  .object({
    days_on_duty: count,
    duty_hours: decimal,
    visits: count,
    visits_lead: count.nullish(),
    visits_partner: count.nullish(),
    visits_other: count.nullish(),
    visits_auto_closed: count.nullish(),
    km: decimal,
    km_per_duty_day: decimal.nullish(),
    days_without_km: count.nullish(),
    days_with_mock: count.nullish(),
  })
  .transform((wire) => ({
    daysOnDuty: wire.days_on_duty,
    dutyHours: wire.duty_hours,
    visits: wire.visits,
    visitsLead: wire.visits_lead ?? null,
    visitsPartner: wire.visits_partner ?? null,
    visitsOther: wire.visits_other ?? null,
    visitsAutoClosed: wire.visits_auto_closed ?? null,
    km: wire.km,
    kmPerDutyDay: wire.km_per_duty_day ?? null,
    daysWithoutKm: wire.days_without_km ?? null,
    daysWithMock: wire.days_with_mock ?? null,
  }));

// ── sales forecast (RPT-004, FS-079) ──────────────────────────────────────────────

/** `later`: anything past the three months shown. */
export const FORECAST_LATER = "later";

const moneyOrNull = decimal.nullable();

const forecastFiguresShape = {
  open: count,
  with_value: count,
  pipeline_value: decimal,
  /** Null when there's too little history to weigh it; never 0 for that. */
  weighted_value: moneyOrNull,
  /** `YYYY-MM` for this month and the next two, then `later`. */
  by_month: z.record(z.string(), moneyOrNull),
  valued_by: z.object({ quotation: count, estimate: count }),
};

function toForecastFigures(wire: z.output<z.ZodObject<typeof forecastFiguresShape>>): {
  open: number;
  withValue: number;
  pipeline: string;
  weighted: string | null;
  byMonth: Readonly<Record<string, string | null>>;
  byQuotation: number;
  byEstimate: number;
} {
  return {
    open: wire.open,
    withValue: wire.with_value,
    pipeline: wire.pipeline_value,
    weighted: wire.weighted_value,
    byMonth: wire.by_month,
    byQuotation: wire.valued_by.quotation,
    byEstimate: wire.valued_by.estimate,
  };
}

const forecastSchema = z.object({
  data: z
    .object({
      group_by: z.string().nullable(),
      months: z.array(z.string()),
      rows: z.array(z.object({ key: keySchema, ...forecastFiguresShape })),
      truncated: z.boolean(),
      rates: z.array(
        z.object({
          stage: z.string(),
          win_rate_pct: decimal,
          closed: count,
          /** Borrowed an earlier stage's rate: too few leads closed from this one. */
          low_confidence: z.boolean(),
        }),
      ),
      median_days_to_win: z.number().nullable(),
      /** `not_enough_history` when no rate could be worked out. */
      reason: z.string().nullable(),
      filters: z.object({
        history_days: count,
        as_of: isoDate.optional(),
        team_of: id.nullish(),
        roles: z.array(z.string()).nullish(),
      }),
      totals: z.object(forecastFiguresShape),
    })
    .transform((wire) => ({
      months: wire.months,
      rows: wire.rows.map((row) => ({ key: row.key, ...toForecastFigures(row) })),
      truncated: wire.truncated,
      rates: wire.rates.map((rate) => ({
        stage: rate.stage,
        winRatePct: rate.win_rate_pct,
        closed: rate.closed,
        lowConfidence: rate.low_confidence,
      })),
      medianDaysToWin: wire.median_days_to_win,
      notEnoughHistory: wire.reason === "not_enough_history",
      historyDays: wire.filters.history_days,
      asOf: wire.filters.as_of ?? null,
      totals: toForecastFigures(wire.totals),
    })),
});

// ── insights (RPT-005, FS-079) ────────────────────────────────────────────────────

const insightsSchema = z.object({
  data: z
    .object({
      rows: z.array(
        z.object({
          code: z.string().min(1),
          /** A plain sentence, the backend's own. */
          title: z.string(),
          figure: decimal,
          previous: decimal.nullable(),
          /** `pct`, `hour` or `hours`; another unit is shown as sent. */
          unit: z.string(),
          /** The report behind it, with its grouping. */
          link: z.object({ report: z.string(), group_by: z.string().optional() }).nullable(),
        }),
      ),
      truncated: z.boolean(),
      filters: z.object({
        from: isoDate.optional(),
        to: isoDate.optional(),
        previous_from: isoDate.optional(),
        previous_to: isoDate.optional(),
      }),
    })
    .transform((wire) => ({
      rows: wire.rows.map((row) => ({
        code: row.code,
        title: row.title,
        figure: row.figure,
        previous: row.previous,
        unit: row.unit,
        link: row.link,
      })),
      from: wire.filters.from ?? null,
      to: wire.filters.to ?? null,
      previousFrom: wire.filters.previous_from ?? null,
      previousTo: wire.filters.previous_to ?? null,
    })),
});

// ── dispatches (RPT-008, FS-110 Part E) ──────────────────────────────────────────

/** How the dispatch report groups its lines; absent, one row per dispatch line. */
export const DISPATCH_GROUPS = [
  "product",
  "category",
  "dealer",
  "district",
  "office",
  "state",
  "month",
  "order_type",
] as const;
export type DispatchGroup = (typeof DISPATCH_GROUPS)[number];

/** A quantity per unit: a dealer's row can hold Nos and Mtr. Quantities are decimal strings. */
const qtyByUomSchema = z.record(z.string(), decimal);

const dispatchLineSchema = z
  .object({
    dispatch_no: z.string(),
    dispatched_on: isoDate,
    dealer: z.object({ id, name: z.string().nullable() }).nullable(),
    product: z.object({ id: id.nullable(), name: z.string() }),
    uom: z.string(),
    qty: decimal,
    /** Taxable (after discount, before GST) for the share dispatched. */
    value: decimal,
    order_type: z.string(),
  })
  .transform((wire) => ({
    kind: "line" as const,
    dispatchNo: wire.dispatch_no,
    dispatchedOn: wire.dispatched_on,
    dealer: wire.dealer === null ? null : (wire.dealer.name ?? "A dealer"),
    product: wire.product.name,
    uom: wire.uom,
    qty: wire.qty,
    value: wire.value,
    orderType: wire.order_type,
  }));

const dispatchGroupSchema = z
  .object({
    /** A null id is its own bucket, labelled by the backend: "No dealer", "No district". */
    key: keySchema,
    qty_by_uom: qtyByUomSchema,
    value: decimal,
    /** Counted per unit: a dispatch with two units counts in each. */
    dispatches: count,
    /** The quantities in one cell, as the Excel shows them: "120 MTR, 40 NOS". */
    qty_units: z.string(),
    /** Only when grouped by product with one unit. */
    uom: z.string().optional(),
    qty: decimal.optional(),
  })
  .transform((wire) => ({
    kind: "group" as const,
    key: wire.key,
    qtyByUom: wire.qty_by_uom,
    qtyUnits: wire.qty_units,
    value: wire.value,
    dispatches: wire.dispatches,
  }));

const dispatchTotalsSchema = z
  .object({ qty_by_uom: qtyByUomSchema, qty_units: z.string(), value: decimal })
  .transform((wire) => ({
    qtyByUom: wire.qty_by_uom,
    qtyUnits: wire.qty_units,
    value: wire.value,
  }));

/**
 * RPT-008 · GET /reports/dispatches: one row per dispatch line (the first 1,000), or one per
 * group when `group_by` is set. The two row shapes come apart on `group_by`.
 */
const dispatchesSchema = z.object({
  data: z
    .object({
      group_by: z.enum(DISPATCH_GROUPS).nullable(),
      rows: z.array(z.union([dispatchLineSchema, dispatchGroupSchema])),
      truncated: z.boolean(),
      row_count: count.optional(),
      filters: filtersSchema,
      totals: dispatchTotalsSchema,
    })
    .transform((wire) => ({
      groupBy: wire.group_by,
      rows: wire.rows,
      truncated: wire.truncated,
      filters: wire.filters,
      totals: wire.totals,
    })),
});

export type DispatchRow = z.output<typeof dispatchesSchema>["data"]["rows"][number];

/** Each report's answer, by name. */
export const REPORT_SCHEMAS = {
  "lead-conversion": reportSchema(conversionRowSchema, conversionTotalsSchema),
  "salesperson-performance": reportSchema(salespersonRowSchema, salespersonTotalsSchema),
  "lost-leads": reportSchema(lostRowSchema, lostTotalsSchema),
  "follow-ups": reportSchema(followUpRowSchema, followUpTotalsSchema),
  "dealer-performance": reportSchema(dealerRowSchema, dealerTotalsSchema),
  "campaign-performance": reportSchema(campaignRowSchema, campaignTotalsSchema),
  "territory-performance": reportSchema(territoryRowSchema, territoryTotalsSchema),
  complaints: reportSchema(complaintRowSchema, complaintTotalsSchema),
  "sales-forecast": forecastSchema,
  insights: insightsSchema,
  "visits-km": reportSchema(visitsKmRowSchema, visitsKmTotalsSchema),
  dispatches: dispatchesSchema,
} as const;

export type ReportData<N extends ReportName> = z.output<(typeof REPORT_SCHEMAS)[N]>["data"];

export type ReportWire<N extends ReportName> = z.input<(typeof REPORT_SCHEMAS)[N]>["data"];

/** What the screen asks a report for; each report sends only the filters it takes. */
export interface ReportParams {
  /** Indian dates, inclusive; null for the backend's default (the last 30 days). */
  readonly from: string | null;
  readonly to: string | null;
  readonly territories: readonly string[];
  readonly owner: string | null;
  /** FS-082 · One person and everyone below them on the org chart; never with `owner`. */
  readonly teamOf: string | null;
  /** FS-082 · Only people holding one of these roles now (up to 10 codes). */
  readonly roles: readonly string[];
  /** `group_by`, or `level` on the territory report; null for the report's default. */
  readonly groupBy: string | null;
  /** RPT-008 · The dispatch report's own filters (FS-110 Part E); the others leave them out. */
  readonly dispatch?: DispatchFilters;
}

/**
 * RPT-008 · What the dispatch report narrows to: one product, category, dealer or office, and
 * order types.
 */
export interface DispatchFilters {
  readonly productId: string | null;
  readonly categoryId: string | null;
  readonly partnerId: string | null;
  /** The order's office (`org_unit_id`). */
  readonly officeId: string | null;
  /** Order types; replacement and sample orders count unless left out. */
  readonly orderTypes: readonly string[];
}

// ── the 360° lead view (RPT-003) ─────────────────────────────────────────────────

export const lead360Schema = z
  .object({
    data: z.object({
      lead: z.object({
        id,
        inquiry_no: z.string(),
        farmer_name: z.string(),
        mobile: z.string(),
        stage: z.string(),
      }),
      related_leads: z.array(
        z.object({
          id,
          inquiry_no: z.string(),
          stage: z.string(),
          relation: z.string(),
        }),
      ),
      summary: z.object({
        quotations: count.nullable(),
        orders: count.nullable(),
        order_value: decimal.nullable(),
        received: decimal.nullable(),
        complaints: count.nullable(),
        visits: count.nullable(),
        open_tasks: count.nullable(),
        /** The application's current stage number. */
        subsidy_stage: z.number().int().nullable(),
      }),
    }),
  })
  .transform(({ data }) => ({
    relatedLeads: data.related_leads.map((lead) => ({
      id: lead.id,
      inquiryNo: lead.inquiry_no,
      stage: lead.stage,
      relation: lead.relation,
    })),
    summary: {
      quotations: data.summary.quotations,
      orders: data.summary.orders,
      orderValue: data.summary.order_value,
      received: data.summary.received,
      complaints: data.summary.complaints,
      visits: data.summary.visits,
      openTasks: data.summary.open_tasks,
      subsidyStage: data.summary.subsidy_stage,
    },
  }));

export type Lead360 = z.output<typeof lead360Schema>;
export type Lead360Wire = z.input<typeof lead360Schema>["data"];
