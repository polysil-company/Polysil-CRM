import { apiRequest } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  calculateResponseSchema,
  subsidyCategoriesSchema,
  subsidyConfigSchema,
  subsidyCropsSchema,
  unitCostDatesSchema,
  type CalculateRequest,
  type SubsidyCalculation,
  type SubsidyCategory,
  type SubsidyConfig,
  type SubsidyCrop,
  type SystemType,
  type UnitCostDate,
} from "./subsidy.schemas";

const log = createLogger({ file: "features/subsidy/api/subsidy.api.ts", dataId: "SUBS-002" });

/** SUBS-003 · GET /subsidy/config — what each system accepts, from the masters in force. */
export function getSubsidyConfig(
  scheme: string | null,
  signal?: AbortSignal,
): Promise<SubsidyConfig> {
  return apiRequest({
    dataId: "SUBS-003",
    logger: log,
    fn: "getSubsidyConfig",
    path: "/subsidy/config",
    query: { scheme: scheme ?? undefined },
    schema: subsidyConfigSchema,
    signal,
  });
}

/** SUBS-003 · GET /subsidy/crops — the crop picker, each with its standard lateral spacing. */
export function listSubsidyCrops(
  scheme: string | null,
  signal?: AbortSignal,
): Promise<SubsidyCrop[]> {
  return apiRequest({
    dataId: "SUBS-003",
    logger: log,
    fn: "listSubsidyCrops",
    path: "/subsidy/crops",
    query: { scheme: scheme ?? undefined },
    schema: subsidyCropsSchema,
    signal,
  });
}

/** SUBS-003 · GET /subsidy/categories — one system's categories, in the order they print. */
export function listSubsidyCategories(
  systemType: SystemType,
  scheme: string | null,
  signal?: AbortSignal,
): Promise<SubsidyCategory[]> {
  return apiRequest({
    dataId: "SUBS-003",
    logger: log,
    fn: "listSubsidyCategories",
    path: "/subsidy/categories",
    query: { system_type: systemType, scheme: scheme ?? undefined },
    schema: subsidyCategoriesSchema,
    signal,
  });
}

/** SUBS-027 · GET /subsidy/unit-cost-dates — the government's unit cost tables, newest first. */
export function listUnitCostDates(
  systemType: SystemType,
  scheme: string | null,
  signal?: AbortSignal,
): Promise<UnitCostDate[]> {
  return apiRequest({
    dataId: "SUBS-027",
    logger: log,
    fn: "listUnitCostDates",
    path: "/subsidy/unit-cost-dates",
    query: { system_type: systemType, scheme: scheme ?? undefined },
    schema: unitCostDatesSchema,
    signal,
  });
}

/**
 * SUBS-002 · POST /subsidy/calculate — a preview: nothing is stored and nothing changes, so it
 * takes no idempotency key and is safe to call as the designer types (debounced).
 */
export function calculateSubsidy(
  body: CalculateRequest,
  signal?: AbortSignal,
): Promise<SubsidyCalculation> {
  return apiRequest({
    dataId: "SUBS-002",
    logger: log,
    fn: "calculateSubsidy",
    method: "POST",
    path: "/subsidy/calculate",
    body,
    schema: calculateResponseSchema,
    signal,
  });
}
