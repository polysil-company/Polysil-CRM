import { queryOptions } from "@tanstack/react-query";

import { getBoqTemplate, listBoqTemplates } from "./boq-templates.api";
import type { BoqTemplateListParams } from "./boq-templates.schemas";

export const boqTemplateKeys = {
  all: ["boq-templates"] as const,
  list: (params: BoqTemplateListParams) => [...boqTemplateKeys.all, "list", params] as const,
  detail: (id: string) => [...boqTemplateKeys.all, "detail", id] as const,
};

/** SUBS-020 · A system's templates for a state, or head office's whole list. */
export function boqTemplateListQueryOptions(params: BoqTemplateListParams) {
  return queryOptions({
    queryKey: boqTemplateKeys.list(params),
    queryFn: ({ signal }) => listBoqTemplates(params, signal),
    meta: { dataId: "SUBS-020" },
  });
}

/** SUBS-020 · One template with its rows. */
export function boqTemplateQueryOptions(id: string) {
  return queryOptions({
    queryKey: boqTemplateKeys.detail(id),
    queryFn: ({ signal }) => getBoqTemplate(id, signal),
    meta: { dataId: "SUBS-020" },
  });
}
