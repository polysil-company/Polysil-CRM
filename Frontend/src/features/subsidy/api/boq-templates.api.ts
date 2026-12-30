import { apiRequest } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  boqTemplateListSchema,
  boqTemplateSchema,
  fillResultSchema,
  type BoqTemplate,
  type BoqTemplateListParams,
  type BoqTemplatePutRequest,
  type BoqTemplateRequest,
  type BoqTemplateSummary,
  type FillRequest,
  type FillResult,
} from "./boq-templates.schemas";

const log = createLogger({
  file: "features/subsidy/api/boq-templates.api.ts",
  dataId: "SUBS-020",
});

function templatePath(id: string, rest = ""): `/${string}` {
  return `/subsidy/boq-templates/${encodeURIComponent(id)}${rest}`;
}

/**
 * SUBS-020 · GET /subsidy/boq-templates — a system's templates for a state (and the all-states
 * ones), or head office's whole list. `includeRetired` needs `masters.edit`.
 */
export function listBoqTemplates(
  params: BoqTemplateListParams,
  signal?: AbortSignal,
): Promise<BoqTemplateSummary[]> {
  return apiRequest({
    dataId: "SUBS-020",
    logger: log,
    fn: "listBoqTemplates",
    path: "/subsidy/boq-templates",
    query: {
      system_type: params.systemType,
      state_territory_id: params.stateTerritoryId,
      include_retired: params.includeRetired === true ? true : undefined,
    },
    schema: boqTemplateListSchema,
    signal,
  });
}

/** SUBS-020 · GET /subsidy/boq-templates/{id} — the template, its rows and each row's problem. */
export function getBoqTemplate(id: string, signal?: AbortSignal): Promise<BoqTemplate> {
  return apiRequest({
    dataId: "SUBS-020",
    logger: log,
    fn: "getBoqTemplate",
    path: templatePath(id),
    schema: boqTemplateSchema,
    signal,
  });
}

/** SUBS-020 · POST /subsidy/boq-templates. 409 `name_taken`; 422 on fields and rows. */
export function createBoqTemplate({
  body,
  idempotencyKey,
}: {
  body: BoqTemplateRequest;
  idempotencyKey: string;
}): Promise<BoqTemplate> {
  return apiRequest({
    dataId: "SUBS-020",
    logger: log,
    fn: "createBoqTemplate",
    method: "POST",
    path: "/subsidy/boq-templates",
    body,
    idempotencyKey,
    schema: boqTemplateSchema,
  });
}

/**
 * SUBS-020 · PUT /subsidy/boq-templates/{id} — the whole template with the version read.
 * 409 `stale_version`, `name_taken`, `template_retired`.
 */
export function replaceBoqTemplate({
  id,
  body,
  idempotencyKey,
}: {
  id: string;
  body: BoqTemplatePutRequest;
  idempotencyKey: string;
}): Promise<BoqTemplate> {
  return apiRequest({
    dataId: "SUBS-020",
    logger: log,
    fn: "replaceBoqTemplate",
    method: "PUT",
    path: templatePath(id),
    body,
    idempotencyKey,
    schema: boqTemplateSchema,
  });
}

/** SUBS-020 · POST /subsidy/boq-templates/{id}/retire or /restore. */
export function setBoqTemplateRetired({
  id,
  retired,
  idempotencyKey,
}: {
  id: string;
  retired: boolean;
  idempotencyKey: string;
}): Promise<BoqTemplate> {
  return apiRequest({
    dataId: "SUBS-020",
    logger: log,
    fn: retired ? "retireBoqTemplate" : "restoreBoqTemplate",
    method: "POST",
    path: templatePath(id, retired ? "/retire" : "/restore"),
    idempotencyKey,
    schema: boqTemplateSchema,
  });
}

/**
 * SUBS-021 · POST /subsidy/boq-templates/{id}/fill — calculator lines for this farmer. Stores
 * nothing, so it takes no Idempotency-Key. 409 `template_retired`; 422 on `crops` (too many for
 * the template), areas, the place of supply or the quotation.
 */
export function fillBoqTemplate({
  id,
  body,
}: {
  id: string;
  body: FillRequest;
}): Promise<FillResult> {
  return apiRequest({
    dataId: "SUBS-021",
    logger: log,
    fn: "fillBoqTemplate",
    method: "POST",
    path: templatePath(id, "/fill"),
    body,
    schema: fillResultSchema,
  });
}
