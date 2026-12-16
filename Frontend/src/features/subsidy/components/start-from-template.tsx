"use client";

import { Refresh01Icon, Task01Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Notice } from "@/components/patterns/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useFillBoqTemplate } from "@/features/subsidy/api/boq-templates.mutations";
import { boqTemplateListQueryOptions } from "@/features/subsidy/api/boq-templates.queries";
import {
  TEMPLATE_SYSTEMS,
  type FillRequest,
  type FillResult,
  type TemplateSystem,
} from "@/features/subsidy/api/boq-templates.schemas";
import type { SystemConfig } from "@/features/subsidy/api/subsidy.schemas";
import type { CalculatorDraft } from "@/features/subsidy/lib/calculator-draft";
import {
  applyFill,
  areasChangedSinceFill,
  fillAreas,
  fillBanners,
  fillSourceText,
  hasTypedLines,
  type FillAreas,
} from "@/features/subsidy/lib/template-fill";
import { useAsyncAction } from "@/hooks/use-async-action";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/subsidy/components/start-from-template.tsx",
  dataId: "SUBS-021",
});

/**
 * SUBS-021 · Where the farmer is, for the templates and the rates. A subsidised quotation sends
 * its id, so its place of supply, price date and chosen list are used; otherwise the farmer's
 * district or state, and the calculator's scheme for the scheme warnings.
 */
export type TemplateSource =
  | { readonly quotationId: string; readonly placeOfSupplyTerritoryId: string }
  | {
      readonly quotationId: null;
      readonly placeOfSupplyTerritoryId: string;
      readonly scheme: string | null;
    };

function templateSystemOf(system: SystemConfig): TemplateSystem | null {
  return TEMPLATE_SYSTEMS.find((value) => value === system.systemType) ?? null;
}

function requestFor(source: TemplateSource, areas: FillAreas): FillRequest {
  const base = { crops: areas.crops, group_total_area: areas.groupTotalArea };
  return source.quotationId === null
    ? {
        ...base,
        place_of_supply_territory_id: source.placeOfSupplyTerritoryId,
        scheme: source.scheme,
        as_of: null,
        chosen_price_list_id: null,
      }
    : { ...base, quotation_id: source.quotationId };
}

/** What a refused fill means, in the handover's words where it has them. */
function refusalOf(error: unknown): string {
  if (isApiError(error) && error.code === "template_retired") {
    return "This template was retired. Pick another.";
  }
  const fields = readFieldErrors(error);
  const first = fields === null ? undefined : Object.values(fields)[0];
  if (first !== undefined) return first;
  return toUserFacingError(error).title;
}

/** Filled lines whose rate or quantity still needs typing. */
function blanksIn(draft: CalculatorDraft): number {
  return [...draft.headLines, ...draft.crops.flatMap((crop) => crop.lines)]
    .filter((line) => line.productId !== undefined)
    .reduce(
      (count, line) => count + (line.rate.trim() === "" ? 1 : 0) + (line.qty.trim() === "" ? 1 : 0),
      0,
    );
}

/**
 * SUBS-021 · "Start from template": pick one of the system's BOQ templates for the farmer's state
 * and fill the head-unit and field-unit lines for the areas entered. Lines already typed are
 * replaced only after asking. When an area changes, it offers to fill again so per-hectare
 * quantities follow. Sprinkler works out its own lines, so it shows nothing.
 */
export function StartFromTemplate({
  system,
  source,
  draft,
  onDraftChange,
}: {
  system: SystemConfig;
  source: TemplateSource;
  draft: CalculatorDraft;
  onDraftChange: (next: CalculatorDraft) => void;
}): React.JSX.Element | null {
  const templateSystem = templateSystemOf(system);
  const templates = useQuery({
    ...boqTemplateListQueryOptions({
      systemType: templateSystem ?? "drip",
      stateTerritoryId: source.placeOfSupplyTerritoryId,
    }),
    enabled: templateSystem !== null,
  });
  const fill = useFillBoqTemplate();
  const [picked, setPicked] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [banners, setBanners] = useState<readonly string[]>([]);
  const [refusal, setRefusal] = useState<string | null>(null);

  const areas = fillAreas(draft, system);
  const rows = templates.data ?? [];
  const chosen =
    rows.find((row) => row.id === picked) ??
    rows.find((row) => row.id === draft.filledFrom?.templateId) ??
    rows[0] ??
    null;
  const stale = areasChangedSinceFill(draft, system);
  const blanks = blanksIn(draft);

  const run = useAsyncAction({
    action: async (): Promise<{ result: FillResult; areas: FillAreas }> => {
      if (chosen === null || areas === null) throw new Error("Nothing to fill yet");
      const result = await fill.mutateAsync({ id: chosen.id, body: requestFor(source, areas) });
      return { result, areas };
    },
    logger: log,
    fn: "handleFillTemplate",
    dataId: "SUBS-021",
    onSuccess: ({ result, areas: filledFor }) => {
      setBanners(fillBanners(result));
      onDraftChange(applyFill(draft, result, filledFor, system));
      toast.success("Lines filled", { description: fillSourceText(result) });
    },
    onError: (error) => {
      if (isApiError(error) && error.code === "template_retired") void templates.refetch();
      setRefusal(refusalOf(error));
    },
  });

  if (templateSystem === null) return null;

  const start = (): void => {
    setRefusal(null);
    if (hasTypedLines(draft, system)) {
      setConfirming(true);
      return;
    }
    void run.run();
  };

  const items = rows.map((row) => ({
    value: row.id,
    label: row.state === null ? row.name : `${row.name} · ${row.state.name}`,
  }));
  const fillDisabled = chosen === null || areas === null || run.state === "loading";

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-0.5">
          <CardTitle>Start from a BOQ template</CardTitle>
          <CardDescription>
            Fills the head-unit and field-unit lines for the areas entered, with rates from the
            price list in force. Change what differs, then calculate as usual.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {templates.isPending ? (
          <div aria-hidden className="flex flex-col gap-2 sm:flex-row">
            <Skeleton className="h-control-md w-full sm:max-w-sm" />
            <Skeleton className="h-control-md w-28" />
          </div>
        ) : templates.isError ? (
          <Notice tone="danger">
            <p>The templates couldn&apos;t be loaded.</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="self-start"
              onClick={() => {
                void templates.refetch();
              }}
            >
              Try again
            </Button>
          </Notice>
        ) : rows.length === 0 ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Icon icon={Task01Icon} size="sm" />
            No templates for this system in this state yet. Head office adds them in Subsidy
            masters.
          </p>
        ) : (
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <Field className="min-w-0 sm:max-w-sm sm:flex-1">
              <FieldLabel htmlFor={`template-${system.systemType}`}>Template</FieldLabel>
              <Select
                items={items}
                value={chosen?.id ?? null}
                onValueChange={(next) => {
                  if (typeof next === "string") setPicked(next);
                  setRefusal(null);
                }}
              >
                <SelectTrigger
                  id={`template-${system.systemType}`}
                  className="w-full"
                  aria-describedby={`template-${system.systemType}-hint`}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {items.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Button
              type="button"
              variant="outline"
              className="shrink-0"
              disabled={fillDisabled}
              state={run.state}
              loadingLabel="Filling…"
              onClick={start}
            >
              {draft.filledFrom === null ? "Fill lines" : "Fill again"}
            </Button>
          </div>
        )}
        {rows.length === 0 || templates.isPending ? null : (
          <FieldDescription id={`template-${system.systemType}-hint`}>
            {areas === null
              ? "Enter every crop block's area first: per-hectare quantities follow it."
              : (chosen?.notes ?? "") === ""
                ? "Head-unit lines come once; field-unit lines in every crop block."
                : chosen?.notes}
          </FieldDescription>
        )}

        {refusal === null ? null : (
          <Notice tone="danger">
            <p>{refusal}</p>
          </Notice>
        )}
        {draft.filledFrom !== null && stale ? (
          <Notice tone="warning">
            <p>
              The areas changed since the lines were filled from {draft.filledFrom.templateName}.
              Fill again so the per-hectare quantities match.
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="self-start"
              disabled={fillDisabled}
              onClick={start}
            >
              <Icon icon={Refresh01Icon} />
              Fill again
            </Button>
          </Notice>
        ) : null}
        {draft.filledFrom === null ? null : (
          <div role="status" className="flex flex-col gap-2">
            {blanks > 0 ? (
              <Notice tone="warning">
                <p>
                  {blanks === 1
                    ? "1 rate or quantity to type, marked in yellow."
                    : `${String(blanks)} rates or quantities to type, marked in yellow.`}{" "}
                  The subsidy waits until they are typed.
                </p>
              </Notice>
            ) : null}
            {banners.length > 0 ? (
              <Notice tone="warning">
                <ul className="flex list-disc flex-col gap-1 pl-4">
                  {banners.map((banner) => (
                    <li key={banner}>{banner}</li>
                  ))}
                </ul>
              </Notice>
            ) : null}
          </div>
        )}
      </CardContent>

      <Dialog open={confirming} onOpenChange={setConfirming}>
        <DialogContent size="sm">
          <DialogHeader>
            <DialogTitle>Replace the lines?</DialogTitle>
            <DialogDescription>
              The head-unit and field-unit lines entered now will be replaced by{" "}
              {chosen?.name ?? "the template"}&apos;s. Crops, areas and other inputs stay.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button type="button" variant="outline" />}>
              Keep my lines
            </DialogClose>
            <Button
              type="button"
              onClick={() => {
                setConfirming(false);
                void run.run();
              }}
            >
              Replace lines
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
