"use client";

import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";

import {
  createBoqTemplate,
  fillBoqTemplate,
  replaceBoqTemplate,
  setBoqTemplateRetired,
} from "./boq-templates.api";
import { boqTemplateKeys } from "./boq-templates.queries";
import type { BoqTemplate, FillResult } from "./boq-templates.schemas";

function useRefresh(): () => void {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: boqTemplateKeys.all });
  };
}

/** SUBS-020 · Make a template. */
export function useCreateBoqTemplate(): UseMutationResult<
  BoqTemplate,
  Error,
  Parameters<typeof createBoqTemplate>[0]
> {
  const refresh = useRefresh();
  return useMutation({
    mutationKey: [...boqTemplateKeys.all, "create"],
    mutationFn: createBoqTemplate,
    meta: { dataId: "SUBS-020" },
    onSuccess: refresh,
  });
}

/** SUBS-020 · Replace a template whole, with the version read. */
export function useReplaceBoqTemplate(): UseMutationResult<
  BoqTemplate,
  Error,
  Parameters<typeof replaceBoqTemplate>[0]
> {
  const refresh = useRefresh();
  return useMutation({
    mutationKey: [...boqTemplateKeys.all, "replace"],
    mutationFn: replaceBoqTemplate,
    meta: { dataId: "SUBS-020" },
    onSuccess: refresh,
  });
}

/** SUBS-020 · Retire a template, or bring it back. */
export function useSetBoqTemplateRetired(): UseMutationResult<
  BoqTemplate,
  Error,
  Parameters<typeof setBoqTemplateRetired>[0]
> {
  const refresh = useRefresh();
  return useMutation({
    mutationKey: [...boqTemplateKeys.all, "retire"],
    mutationFn: setBoqTemplateRetired,
    meta: { dataId: "SUBS-020" },
    onSuccess: refresh,
  });
}

/** SUBS-021 · Fill a template into calculator lines. Stores nothing, so nothing to refresh. */
export function useFillBoqTemplate(): UseMutationResult<
  FillResult,
  Error,
  Parameters<typeof fillBoqTemplate>[0]
> {
  return useMutation({
    mutationKey: [...boqTemplateKeys.all, "fill"],
    mutationFn: fillBoqTemplate,
    meta: { dataId: "SUBS-021" },
  });
}
