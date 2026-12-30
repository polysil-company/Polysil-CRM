"use client";

import { Add01Icon, Calculator01Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { parseAsString, parseAsStringLiteral, useQueryState } from "nuqs";
import { useState } from "react";
import type * as React from "react";

import { EmptyState } from "@/components/patterns/empty-state";
import { ErrorState } from "@/components/patterns/error-state";
import { Notice } from "@/components/patterns/notice";
import { QueryView } from "@/components/patterns/query-view";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { schemeListQueryOptions } from "@/features/subsidy/api/subsidy-schemes.queries";
import type { SchemeRow } from "@/features/subsidy/api/subsidy-schemes.schemas";
import {
  subsidyCategoriesQueryOptions,
  subsidyConfigQueryOptions,
  subsidyCropsQueryOptions,
  unitCostDatesQueryOptions,
} from "@/features/subsidy/api/subsidy.queries";
import {
  DEFAULT_SUBSIDY_SCHEME,
  SYSTEM_TYPES,
  type SubsidyCrop,
  type SystemConfig,
  type SystemType,
} from "@/features/subsidy/api/subsidy.schemas";
import {
  useSubsidyCalculation,
  type SubsidyCalculationState,
} from "@/features/subsidy/hooks/use-subsidy-calculation";
import {
  emptyCrop,
  emptyDraft,
  takesSections,
  type CalculatorDraft,
  type DraftProblems,
} from "@/features/subsidy/lib/calculator-draft";
import type { PriceSource } from "@/features/subsidy/lib/rate-lock";
import { SYSTEM_LABELS } from "@/features/subsidy/lib/subsidy-labels";
import { formatFullDate } from "@/lib/format";

import {
  CropBlockCard,
  HeadUnitCard,
  QuotationCostsCard,
  SchemeInputsCard,
} from "./calculator-inputs";
import { CalculatorResults, CalculatorResultsSkeleton } from "./calculator-results";
import { StartFromTemplate, type TemplateSource } from "./start-from-template";
import { UnitCostDateField } from "./unit-cost-date-field";

type Drafts = Readonly<Record<SystemType, CalculatorDraft>>;

/** The paths an input on screen shows; anything else is listed above the figures. */
const PLACED_PATH =
  /^(crops\[\d+\]\.(crop|inter_crop|area|lateral_spacing|crop_spacing|lines\[\d+\]\.(product_id|description|uom|rate|qty|section))|head_lines\[\d+\]\.(product_id|description|uom|rate|qty)|sump\.rate_per_ha|group_total_area|installation_rate_per_ha|nozzle|pipe_size_mm|spacing_label|hydrocyclone_m3|gravel_filter_m3|head_unit_existing|pvc_existing|existing_pvc((\[\d+\]|\.\d+)\.(size_mm|qty|rate))?|guided_cost|fittings_amount|unit_cost_as_of)$/;

const UNPLACED_NAMES: Readonly<Record<string, string>> = {
  crops: "Crop blocks",
  scheme: "Scheme",
  system_type: "System",
  as_of: "Date",
};

function unplacedProblems(problems: DraftProblems): string[] {
  return Object.entries(problems)
    .filter(([path]) => !PLACED_PATH.test(path))
    .map(([path, problem]) => `${UNPLACED_NAMES[path] ?? path}: ${problem}`);
}

/**
 * SUBS-002 · The subsidy calculator. Drip, Mini Sprinkler and Sprinkler are three screens, each
 * shaped by `GET /subsidy/config` rather than hard-coded: how many crop blocks, whether there is
 * a head unit or a group, which areas Sprinkler takes. Each keeps its own inputs while the
 * designer moves between them. Nothing is saved. Where more than one state's scheme is active,
 * the designer picks the scheme to calculate under (SUBS-014); none picked is the backend's
 * default.
 */
export function SubsidyCalculator(): React.JSX.Element {
  const [systemType, setSystemType] = useQueryState(
    "system",
    parseAsStringLiteral(SYSTEM_TYPES).withDefault("drip"),
  );
  const [scheme, setScheme] = useQueryState("scheme", parseAsString);
  const schemes = useQuery(schemeListQueryOptions());
  const config = useQuery(subsidyConfigQueryOptions(scheme));
  const crops = useQuery(subsidyCropsQueryOptions(scheme));
  const active = (schemes.data ?? []).filter((row) => row.active);
  // SUBS-021 · Templates and rates follow the chosen scheme's state; none linked hides them.
  const schemeRow = active.find((row) => row.code === (scheme ?? DEFAULT_SUBSIDY_SCHEME));
  const template: TemplateSource | undefined =
    schemeRow?.state == null
      ? undefined
      : {
          quotationId: null,
          placeOfSupplyTerritoryId: schemeRow.state.id,
          scheme: schemeRow.code,
        };
  const [drafts, setDrafts] = useState<Drafts>(() => ({
    drip: emptyDraft("drip"),
    mini_sprinkler: emptyDraft("mini_sprinkler"),
    sprinkler: emptyDraft("sprinkler"),
  }));

  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-prose text-sm text-muted-foreground">
        Enter the design as you would on the scheme&apos;s sheet. The figures come from the
        scheme&apos;s masters in force today and update as you type.
      </p>
      {active.length > 1 ? (
        <SchemePicker
          schemes={active}
          value={scheme}
          onChange={(next) => {
            void setScheme(next);
            // SUBS-027 · Another state has its own tables, so its own dates.
            setDrafts((current) => ({
              drip: { ...current.drip, unitCostAsOf: null },
              mini_sprinkler: { ...current.mini_sprinkler, unitCostAsOf: null },
              sprinkler: { ...current.sprinkler, unitCostAsOf: null },
            }));
          }}
        />
      ) : null}
      <QueryView
        query={config}
        pending={<SubsidyCalculatorSkeleton />}
        isEmpty={(data) => data.systems.length === 0}
        empty={
          <EmptyState
            icon={Calculator01Icon}
            title="No subsidy tables in force"
            description="The scheme's masters for today haven't been loaded. Ask an administrator."
            className="rounded-xl border border-dashed border-border"
          />
        }
      >
        {(data) => (
          <Tabs
            value={systemType}
            onValueChange={(value: SystemType) => {
              void setSystemType(value);
            }}
          >
            <TabsList variant="segmented" aria-label="System">
              {SYSTEM_TYPES.map((type) => (
                <TabsTrigger
                  key={type}
                  value={type}
                  variant="segmented"
                  disabled={!data.systems.some((system) => system.systemType === type)}
                >
                  {SYSTEM_LABELS[type]}
                </TabsTrigger>
              ))}
            </TabsList>
            {SYSTEM_TYPES.map((type) => {
              const system = data.systems.find((row) => row.systemType === type);
              return (
                <TabsContent key={type} value={type}>
                  {system === undefined ? null : (
                    <SystemCalculator
                      system={system}
                      parameters={data.parameters}
                      catalogue={crops.data ?? []}
                      cropsFailed={crops.isError}
                      onRetryCrops={() => {
                        void crops.refetch();
                      }}
                      draft={drafts[type]}
                      onDraftChange={(next) => {
                        setDrafts((current) => ({ ...current, [type]: next }));
                      }}
                      scheme={scheme}
                      template={template}
                    />
                  )}
                </TabsContent>
              );
            })}
          </Tabs>
        )}
      </QueryView>
    </div>
  );
}

/**
 * SUBS-014 · Which state's scheme to calculate under. The backend's default (GGRC) stands for
 * none; any other is sent by code. The list is in code order, so the default isn't always first.
 */
function SchemePicker({
  schemes,
  value,
  onChange,
}: {
  schemes: readonly SchemeRow[];
  value: string | null;
  onChange: (next: string | null) => void;
}): React.JSX.Element {
  const fallback =
    schemes.find((row) => row.code === DEFAULT_SUBSIDY_SCHEME)?.code ?? schemes[0]?.code ?? "";
  const items = schemes.map((row) => ({
    value: row.code,
    label: `${row.code} · ${row.state?.name ?? row.name}`,
  }));
  return (
    <Field className="sm:w-72">
      <FieldLabel htmlFor="calculator-scheme">Scheme</FieldLabel>
      <Select
        items={items}
        value={value ?? fallback}
        onValueChange={(next) => {
          if (typeof next !== "string") return;
          onChange(next === fallback ? null : next);
        }}
      >
        <SelectTrigger id="calculator-scheme" className="w-full">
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
  );
}

export interface SystemCalculatorProps {
  system: SystemConfig;
  parameters: Readonly<Record<string, string>>;
  catalogue: readonly SubsidyCrop[];
  cropsFailed: boolean;
  onRetryCrops: () => void;
  draft: CalculatorDraft;
  onDraftChange: (next: CalculatorDraft) => void;
  /** Shown under the figures, given the calculation: starting an application adds its pick. */
  after?: (calculation: SubsidyCalculationState) => React.ReactNode;
  /** The scheme to calculate under; null leaves the backend's default (GGRC). */
  scheme?: string | null;
  /** SUBS-021 · Where the farmer is, to offer "Start from template"; absent hides it. */
  template?: TemplateSource | undefined;
  /**
   * FS-110 · Present when the calculation will be saved under a GGRC scheme: every line is a
   * price-list item at this source's rate and unit.
   */
  priceSource?: PriceSource | undefined;
  /** The save's refusals by field path, shown on the inputs as the preview's are. */
  savedProblems?: DraftProblems | undefined;
}

/** SUBS-002 · One system's inputs beside its figures. */
export function SystemCalculator({
  system,
  parameters,
  catalogue,
  cropsFailed,
  onRetryCrops,
  draft,
  onDraftChange,
  after,
  scheme = null,
  template,
  priceSource,
  savedProblems,
}: SystemCalculatorProps): React.JSX.Element {
  // SUBS-027 · With fewer than two dates there is nothing to choose, and nothing is sent. When
  // they can't be read, a saved subsidy still goes with its own date.
  const dates = useQuery(unitCostDatesQueryOptions(system.systemType, scheme));
  const offered = dates.data !== undefined && dates.data.length > 1 ? dates.data : [];
  const unitCostDate =
    offered.find((item) => item.date === draft.unitCostAsOf) ?? offered[0] ?? null;
  const calculation = useSubsidyCalculation(draft, system, scheme, priceSource !== undefined, {
    date: dates.isLoadingError ? draft.unitCostAsOf : (unitCostDate?.date ?? null),
    pending: dates.isPending,
  });
  const categories = useQuery(subsidyCategoriesQueryOptions(system.systemType, scheme));
  const { plan } = calculation;
  const problems = { ...savedProblems, ...calculation.problems };
  const blocks = draft.crops.slice(0, system.cropCountMax);
  const label = SYSTEM_LABELS[system.systemType];

  const missingDesign = plan.missing.some((path) => path.startsWith("crops"));
  const missingScheme = plan.missing.some((path) => !path.startsWith("crops"));
  const waitingFor = missingDesign
    ? system.systemType === "sprinkler"
      ? "Choose the area and enter the lateral spacing to see the subsidy."
      : "Enter each crop's area and lateral spacing to see the subsidy."
    : missingScheme
      ? "Fill in the scheme's inputs to see the subsidy."
      : Object.keys(problems).length > 0
        ? "Correct the marked fields to see the subsidy."
        : null;

  return (
    <div className="grid gap-6 xl:grid-cols-2 xl:items-start">
      <form
        aria-label={`${label} inputs`}
        noValidate
        className="flex min-w-0 flex-col gap-4"
        onSubmit={(event) => {
          // Nothing to submit: the figures follow the inputs.
          event.preventDefault();
        }}
      >
        {cropsFailed ? (
          <Notice tone="danger">
            <p>The crop list couldn&apos;t be loaded, so crops can&apos;t be chosen yet.</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="self-start"
              onClick={onRetryCrops}
            >
              Try again
            </Button>
          </Notice>
        ) : null}
        {dates.isLoadingError || unitCostDate !== null ? (
          <UnitCostDateField
            dates={offered}
            value={unitCostDate?.date ?? null}
            saved={draft.unitCostAsOf}
            problem={problems.unit_cost_as_of}
            onChange={(date) => {
              onDraftChange({ ...draft, unitCostAsOf: date });
            }}
            onRetry={() => {
              void dates.refetch();
            }}
          />
        ) : null}
        {template === undefined ? null : (
          <StartFromTemplate
            system={system}
            source={template}
            draft={draft}
            onDraftChange={onDraftChange}
          />
        )}
        {/* SUBS-002 · The head unit (A) comes before the field unit (B), as the figures list
            them (the client's ask, 3 Dec). */}
        {priceSource === undefined ? null : (
          <Notice tone="info">
            <p>
              Under GGRC every item comes from the price list, at its rate and unit
              {priceSource.asOf === null ? " today" : ` on ${formatFullDate(priceSource.asOf)}`}.
              Pick each item, then type its quantity.
            </p>
          </Notice>
        )}
        {system.hasHeadUnit ? (
          <HeadUnitCard
            draft={draft}
            problems={problems}
            onChange={onDraftChange}
            priceSource={priceSource}
          />
        ) : null}
        {blocks.map((crop, index) => (
          <CropBlockCard
            key={crop.key}
            crop={crop}
            index={index}
            system={system}
            catalogue={catalogue}
            problems={problems}
            priceSource={priceSource}
            sectioned={takesSections(scheme, system.systemType)}
            onChange={(next) => {
              onDraftChange({
                ...draft,
                crops: draft.crops.map((item) => (item.key === next.key ? next : item)),
              });
            }}
            onRemove={
              index === 0
                ? undefined
                : () => {
                    onDraftChange({
                      ...draft,
                      crops: draft.crops.filter((item) => item.key !== crop.key),
                    });
                  }
            }
          />
        ))}
        {blocks.length < system.cropCountMax ? (
          <Button
            type="button"
            variant="outline"
            className="self-start"
            onClick={() => {
              onDraftChange({ ...draft, crops: [...blocks, emptyCrop()] });
            }}
          >
            <Icon icon={Add01Icon} />
            Add a crop block
          </Button>
        ) : null}
        <SchemeInputsCard
          draft={draft}
          system={system}
          problems={problems}
          onChange={onDraftChange}
        />
        <QuotationCostsCard
          draft={draft}
          system={system}
          problems={problems}
          onChange={onDraftChange}
        />
      </form>

      <CalculatorResults
        system={system}
        parameters={parameters}
        result={calculation.result}
        upToDate={calculation.upToDate}
        calculating={calculation.calculating}
        waitingFor={waitingFor}
        categories={categories.data ?? null}
        unplaced={unplacedProblems(problems)}
        failed={
          calculation.failed ? (
            <ErrorState
              error={calculation.query.error}
              onRetry={() => {
                void calculation.query.refetch();
              }}
            />
          ) : null
        }
        after={after?.(calculation)}
      />
    </div>
  );
}

export function SubsidyCalculatorSkeleton(): React.JSX.Element {
  return (
    <div className="flex flex-col gap-4" aria-hidden>
      <Skeleton className="h-control-sm w-72 max-w-full rounded-md" />
      <div className="grid gap-6 pt-4 xl:grid-cols-2">
        <div className="flex flex-col gap-4">
          <Skeleton className="h-96 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
        </div>
        <CalculatorResultsSkeleton />
      </div>
    </div>
  );
}
