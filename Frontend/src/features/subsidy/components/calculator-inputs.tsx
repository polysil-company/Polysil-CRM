"use client";

import { Add01Icon, Delete02Icon } from "@hugeicons/core-free-icons";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { FieldGroup, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { quotePreviewQueryOptions } from "@/features/quotations/api/quotations.queries";
import { TextField } from "@/features/quotations/components/builder-parts";
import type { BoqTemplateProduct } from "@/features/subsidy/api/boq-templates.schemas";
import {
  FIELD_SECTIONS,
  GRAVEL_FILTER_SIZES,
  HYDROCYCLONE_SIZES,
  NOZZLES,
  PIPE_SIZES,
  type FieldSection,
  type Nozzle,
  type SchemeInput,
  type SubsidyCrop,
  type SystemConfig,
} from "@/features/subsidy/api/subsidy.schemas";
import {
  emptyLine,
  isBlankLine,
  linePaths,
  needsSection,
  type CalculatorDraft,
  type DraftCrop,
  type DraftLine,
  type DraftProblems,
  type SchemeInputsDraft,
  sprinklerAreaHint,
} from "@/features/subsidy/lib/calculator-draft";
import { priceRequestOf, type PriceSource } from "@/features/subsidy/lib/rate-lock";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";
import { cn } from "@/lib/utils";

import { BoqProductPicker } from "./boq-product-picker";
import { CropPicker } from "./crop-picker";
import { ExistingPvcTable } from "./existing-pvc-table";

const log = createLogger({
  file: "features/subsidy/components/calculator-inputs.tsx",
  dataId: "SUBS-002",
});

const NOZZLE_LABELS: Readonly<Record<Nozzle, string>> = { plastic: "Plastic", brass: "Brass" };

const LINE_FIELDS = ["description", "uom", "rate", "qty"] as const;
type LineField = (typeof LINE_FIELDS)[number];

const LINE_FIELD_LABELS: Readonly<Record<LineField, string>> = {
  description: "Item",
  uom: "Unit",
  rate: "Rate",
  qty: "Quantity",
};

/** SUBS-025 · The printed sheet's groups, in its order. */
const SECTION_LABELS: Readonly<Record<FieldSection, string>> = {
  carrier: "Water carrier",
  distribution: "Water distribution",
  other: "Other",
};
const SECTION_ITEMS = FIELD_SECTIONS.map((value) => ({ value, label: SECTION_LABELS[value] }));

/** The first problem among a group of field paths, for a message under the group. */
function firstProblem(problems: DraftProblems, paths: readonly string[]): string | undefined {
  for (const path of paths) {
    const problem = problems[path];
    if (problem !== undefined) return problem;
  }
  return undefined;
}

// ── lines ─────────────────────────────────────────────────────────────────────────

export interface LinesEditorProps {
  /** e.g. "crop-0-lines" — unique on the page. */
  idPrefix: string;
  /** The backend's path for these rows, e.g. "crops[0].lines" or "head_lines". */
  basePath: string;
  /** "Field unit item" — names each row for assistive technology. */
  rowName: string;
  lines: readonly DraftLine[];
  problems: DraftProblems;
  onChange: (lines: readonly DraftLine[]) => void;
  /**
   * FS-110 · Present when the lines must be price-list items (GGRC, to be saved): the item is
   * picked, and its rate and unit come from this price source, read only.
   */
  priceSource?: PriceSource | undefined;
  /** SUBS-025 · Each item takes a section: Rajasthan's field items. */
  sectioned?: boolean | undefined;
}

/**
 * SUBS-002 · Bill-of-quantities rows as the designer types them: item, unit, rate, quantity.
 * A row left blank is not sent. The rate is the scheme's, not our price list's (GAP-080) —
 * except where FS-110 locks it: on a GGRC calculation that will be saved, the designer picks
 * each item from the price list and types only the quantity. SUBS-025 · On Rajasthan's field
 * items it also asks which section of the printed quotation each belongs to.
 */
export function LinesEditor({
  idPrefix,
  basePath,
  rowName,
  lines,
  problems,
  onChange,
  priceSource,
  sectioned = false,
}: LinesEditorProps): React.JSX.Element {
  const queryClient = useQueryClient();
  const [pricing, setPricing] = useState<string | null>(null);
  const paths = linePaths(lines, basePath);
  const locked = priceSource !== undefined;
  const block = basePath === "head_lines" ? "head" : "field";
  const change = (next: DraftLine): void => {
    onChange(lines.map((line) => (line.key === next.key ? next : line)));
  };
  /** FS-110 · The picked item at the price list's rate and unit; no price leaves the rate blank. */
  const pick = (line: DraftLine, product: BoqTemplateProduct): Promise<void> =>
    log.trace("handlePickPriceListItem", async () => {
      if (priceSource === undefined) return;
      setPricing(line.key);
      const base = {
        key: line.key,
        description: product.description,
        uom: product.uom,
        qty: line.qty,
        productId: product.id,
        ...(line.section === undefined ? {} : { section: line.section }),
      };
      try {
        const preview = await queryClient.fetchQuery(
          quotePreviewQueryOptions(priceRequestOf(priceSource, product.id)),
        );
        const priced = preview.lines[0];
        change({
          ...base,
          description: priced?.description ?? product.description,
          uom: priced?.uom ?? product.uom,
          rate: priced?.rate ?? "",
        });
      } catch (error) {
        // No list prices it (or the catalogue item can't be sold): the line can't be used.
        if (
          isApiError(error) &&
          (error.code === "product_not_priced" ||
            readFieldErrors(error)?.["lines[0].product_id"] !== undefined)
        ) {
          change({ ...base, rate: "" });
          return;
        }
        log.warn("handlePickPriceListItem", "The item couldn't be priced", {
          context: { productId: product.id },
          error,
        });
        const view = toUserFacingError(error);
        toast.error(`${product.description} couldn't be priced`, {
          description: view.description,
        });
      } finally {
        setPricing(null);
      }
    });
  /** SUBS-021 · Renaming a filled item drops its product; typing a field clears its notes. */
  const edit = (line: DraftLine, field: LineField, value: string): DraftLine => {
    const { productId, notes, ...rest } = line;
    const kept = (notes ?? []).filter((note) => note.field !== field);
    return {
      ...rest,
      [field]: value,
      ...(productId === undefined || field === "description" ? {} : { productId }),
      ...(kept.length === 0 ? {} : { notes: kept }),
    };
  };

  return (
    <div className="flex flex-col gap-2">
      <div
        aria-hidden
        className={cn(
          "hidden grid-cols-12 gap-2 px-1 text-xs text-muted-foreground md:grid",
          sectioned && "px-2",
        )}
      >
        <span className="col-span-5">Item</span>
        <span className="col-span-2">Unit</span>
        <span className="col-span-2">Rate (₹)</span>
        <span className="col-span-2">Quantity</span>
      </div>
      <ul aria-label={`${rowName}s`} className="flex flex-col gap-2">
        {lines.map((line, index) => {
          const number = index + 1;
          const path = paths[line.key];
          const message =
            path === undefined
              ? undefined
              : firstProblem(problems, [
                  `${path}.product_id`,
                  ...LINE_FIELDS.map((field) => `${path}.${field}`),
                  `${path}.section`,
                ]);
          const messageId = `${idPrefix}-${line.key}-message`;
          return (
            <li
              key={line.key}
              aria-label={`${rowName} ${String(number)}`}
              className={cn(
                "grid grid-cols-12 gap-2 rounded-lg border border-border p-2",
                !sectioned && "md:border-0 md:p-0",
                message !== undefined && "border-danger",
              )}
            >
              {LINE_FIELDS.map((field) => {
                const id = `${idPrefix}-${line.key}-${field}`;
                const invalid =
                  path !== undefined &&
                  (problems[`${path}.${field}`] !== undefined ||
                    (field === "description" && problems[`${path}.product_id`] !== undefined));
                const numeric = field === "rate" || field === "qty";
                // FS-110 · Locked: the item is picked; its unit and rate are the price list's.
                const fromList = locked && field !== "qty";
                // SUBS-021 · A filled line's blank rate or quantity waits to be typed.
                const toType =
                  numeric && !fromList && line.productId !== undefined && line[field].trim() === "";
                const picking = locked && field === "description" && line.productId === undefined;
                return (
                  <div
                    key={field}
                    className={cn(
                      "flex min-w-0 flex-col gap-1",
                      field === "description" && "col-span-10 md:col-span-5",
                      field === "uom" && "col-span-3 md:col-span-2",
                      field === "rate" && "col-span-5 md:col-span-2",
                      field === "qty" && "col-span-4 md:col-span-2",
                    )}
                  >
                    <label htmlFor={id} className="text-xs text-muted-foreground md:sr-only">
                      {LINE_FIELD_LABELS[field]}{" "}
                      <span className="sr-only">
                        of {rowName.toLowerCase()} {number}
                      </span>
                    </label>
                    {picking && pricing !== line.key ? (
                      <BoqProductPicker
                        id={id}
                        block={block}
                        placeholder="Pick from the price list"
                        aria-describedby={message === undefined ? undefined : messageId}
                        onPick={(product) => {
                          void pick(line, product);
                        }}
                      />
                    ) : (
                      <Input
                        id={id}
                        value={
                          picking ? "Pricing…" : fromList && line[field] === "" ? "—" : line[field]
                        }
                        readOnly={fromList}
                        inputMode={numeric && !fromList ? "decimal" : undefined}
                        autoComplete="off"
                        placeholder={
                          fromList
                            ? undefined
                            : field === "uom"
                              ? "Mtr."
                              : toType
                                ? "Type it"
                                : undefined
                        }
                        className={cn(
                          numeric && "tabular-nums",
                          toType && "border-warning bg-warning-soft",
                          fromList && "bg-muted text-muted-foreground",
                        )}
                        aria-invalid={invalid || undefined}
                        aria-busy={picking || undefined}
                        aria-describedby={message === undefined ? undefined : messageId}
                        onChange={(event) => {
                          if (fromList) return;
                          change(edit(line, field, event.target.value));
                        }}
                      />
                    )}
                  </div>
                );
              })}
              {sectioned ? (
                <SectionSelect
                  id={`${idPrefix}-${line.key}-section`}
                  itemName={`${rowName.toLowerCase()} ${String(number)}`}
                  value={line.section ?? null}
                  wanted={needsSection(line)}
                  invalid={path !== undefined && problems[`${path}.section`] !== undefined}
                  describedBy={message === undefined ? undefined : messageId}
                  onChange={(section) => {
                    change({ ...line, section });
                  }}
                />
              ) : null}
              <div className="col-span-2 col-start-11 row-start-1 flex items-end justify-end md:col-span-1 md:col-start-12 md:items-center">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-md"
                  aria-label={`Remove ${rowName.toLowerCase()} ${String(number)}`}
                  disabled={lines.length === 1 && isBlankLine(line)}
                  onClick={() => {
                    const rest = lines.filter((item) => item.key !== line.key);
                    onChange(rest.length === 0 ? [emptyLine()] : rest);
                  }}
                >
                  <Icon icon={Delete02Icon} />
                </Button>
              </div>
              {message === undefined ? null : (
                <p id={messageId} className="col-span-12 text-xs text-danger">
                  {message}
                </p>
              )}
              {line.notes === undefined || line.notes.length === 0 ? null : (
                <p className="col-span-12 text-xs text-warning">
                  {line.notes
                    .map((note) => `${LINE_FIELD_LABELS[note.field]}: ${note.text}`)
                    .join(" · ")}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      {sectioned && lines.some(needsSection) ? (
        <p role="note" className="text-xs text-warning">
          Choose a section for every item. Until then the printed quotation lists them as one group.
        </p>
      ) : null}
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="self-start"
        onClick={() => {
          onChange([...lines, emptyLine()]);
        }}
      >
        <Icon icon={Add01Icon} />
        Add {rowName.toLowerCase()}
      </Button>
    </div>
  );
}

/** SUBS-025 · Which part of Rajasthan's printed quotation a field item belongs to. */
function SectionSelect({
  id,
  itemName,
  value,
  wanted,
  invalid,
  describedBy,
  onChange,
}: {
  id: string;
  /** "field unit item 2" — names the choice for assistive technology. */
  itemName: string;
  value: FieldSection | null;
  /** The item has a quantity and no section yet. */
  wanted: boolean;
  invalid: boolean;
  describedBy: string | undefined;
  onChange: (next: FieldSection) => void;
}): React.JSX.Element {
  return (
    <div className="col-span-12 flex min-w-0 flex-col gap-1 md:col-span-5">
      <label htmlFor={id} className="text-xs text-muted-foreground md:sr-only">
        Section <span className="sr-only">of {itemName}</span>
      </label>
      <Select
        items={SECTION_ITEMS}
        value={value}
        onValueChange={(next) => {
          if (next !== null) onChange(next);
        }}
      >
        <SelectTrigger
          id={id}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={cn("w-full", wanted && "border-warning bg-warning-soft")}
        >
          <SelectValue placeholder="Choose the section" />
        </SelectTrigger>
        <SelectContent>
          {SECTION_ITEMS.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

// ── a crop block ──────────────────────────────────────────────────────────────────

export interface CropBlockCardProps {
  crop: DraftCrop;
  index: number;
  system: SystemConfig;
  catalogue: readonly SubsidyCrop[];
  problems: DraftProblems;
  onChange: (next: DraftCrop) => void;
  /** Absent for the first block, which always stays. */
  onRemove?: (() => void) | undefined;
  /** FS-110 · Lines come from this price source (GGRC, to be saved). */
  priceSource?: PriceSource | undefined;
  /** SUBS-025 · The field items take a section (Rajasthan's drip and mini sprinkler). */
  sectioned?: boolean | undefined;
}

function standardOf(catalogue: readonly SubsidyCrop[], name: string | null): string | null {
  if (name === null) return null;
  return catalogue.find((row) => row.crop === name)?.standardSpacing ?? null;
}

/**
 * SUBS-002 · One crop block: what grows, on how much land, at what spacing, and its field-unit
 * lines. The inter-crop, when there is one, sets the standard spacing — not the main crop.
 */
export function CropBlockCard({
  crop,
  index,
  system,
  catalogue,
  problems,
  onChange,
  onRemove,
  priceSource,
  sectioned,
}: CropBlockCardProps): React.JSX.Element {
  const at = `crops[${String(index)}]`;
  const id = `crop-${String(index)}`;
  const isSprinkler = system.systemType === "sprinkler";
  const standard = standardOf(catalogue, crop.interCrop ?? crop.crop);
  const setter =
    <TKey extends keyof DraftCrop>(key: TKey) =>
    (value: DraftCrop[TKey]): void => {
      onChange({ ...crop, [key]: value });
    };

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-0.5">
          <CardTitle>
            {system.cropCountMax > 1 ? `Crop block ${String(index + 1)}` : "Crop"}
          </CardTitle>
          <CardDescription>
            {isSprinkler
              ? "The engine derives the pipes, couplers and nozzles from the area."
              : "Its own area, spacing and field-unit items."}
          </CardDescription>
        </div>
        {onRemove === undefined ? null : (
          <Button type="button" variant="ghost" size="sm" onClick={onRemove}>
            <Icon icon={Delete02Icon} />
            Remove
          </Button>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <TextField
            id={`${id}-crop`}
            label="Crop"
            optional
            error={problems[`${at}.crop`]}
            description={
              crop.crop === null
                ? "No crop means a standard spacing of 0."
                : `Standard spacing ${standardOf(catalogue, crop.crop) ?? "—"} m.`
            }
          >
            {(aria) => (
              <CropPicker
                {...aria}
                crops={catalogue}
                value={crop.crop}
                onValueChange={setter("crop")}
                placeholder="Search crops"
              />
            )}
          </TextField>
          <TextField
            id={`${id}-inter-crop`}
            label="Inter-crop"
            optional
            error={problems[`${at}.inter_crop`]}
            description={
              crop.interCrop === null
                ? "A second crop in the same block sets the standard spacing."
                : `Standard spacing ${standardOf(catalogue, crop.interCrop) ?? "—"} m — this one counts.`
            }
          >
            {(aria) => (
              <CropPicker
                {...aria}
                crops={catalogue}
                value={crop.interCrop}
                onValueChange={setter("interCrop")}
                placeholder="None"
              />
            )}
          </TextField>

          {/* SUBS-002 · Sprinkler takes an area between its table's steps too (§5) */}
          <TextField
            id={`${id}-area`}
            label="Area"
            error={problems[`${at}.area`]}
            description={
              isSprinkler
                ? sprinklerAreaHint(system.sprinklerAreas)
                : "In hectares, up to three decimals."
            }
          >
            {(aria) => (
              <InputGroup>
                <InputGroupInput
                  {...aria}
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="1.000"
                  className="tabular-nums"
                  value={crop.area}
                  onChange={(event) => {
                    setter("area")(event.target.value);
                  }}
                />
                <InputGroupAddon align="end">Ha</InputGroupAddon>
              </InputGroup>
            )}
          </TextField>

          <TextField
            id={`${id}-lateral`}
            label="Lateral spacing"
            error={problems[`${at}.lateral_spacing`]}
            description={
              standard === null
                ? "As designed, in metres."
                : `As designed. The subsidy uses the larger of this and ${standard} m.`
            }
          >
            {(aria) => (
              <InputGroup>
                <InputGroupInput
                  {...aria}
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="1.20"
                  className="tabular-nums"
                  value={crop.lateralSpacing}
                  onChange={(event) => {
                    setter("lateralSpacing")(event.target.value);
                  }}
                />
                <InputGroupAddon align="end">m</InputGroupAddon>
              </InputGroup>
            )}
          </TextField>

          <TextField
            id={`${id}-crop-spacing`}
            label="Crop spacing"
            optional
            error={problems[`${at}.crop_spacing`]}
            description="As it prints on the quotation, e.g. 1.37 x 0.50."
            className="sm:col-span-2"
          >
            {(aria) => (
              <Input
                {...aria}
                autoComplete="off"
                maxLength={60}
                value={crop.cropSpacing}
                onChange={(event) => {
                  setter("cropSpacing")(event.target.value);
                }}
              />
            )}
          </TextField>
        </FieldGroup>

        {isSprinkler ? null : (
          <div role="group" aria-labelledby={`${id}-lines-title`} className="flex flex-col gap-2">
            <h3 id={`${id}-lines-title`} className="text-sm font-medium text-foreground">
              Field unit
            </h3>
            <LinesEditor
              idPrefix={`${id}-lines`}
              basePath={`${at}.lines`}
              rowName="Field unit item"
              lines={crop.lines}
              problems={problems}
              onChange={setter("lines")}
              priceSource={priceSource}
              sectioned={sectioned}
            />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ── the head unit and the costs ─────────────────────────────────────────────────

export interface QuotationCostsCardProps {
  draft: CalculatorDraft;
  system: SystemConfig;
  problems: DraftProblems;
  onChange: (next: CalculatorDraft) => void;
}

/** SUBS-002 · The head unit, shared across crops by area. Drip and Mini Sprinkler only. */
export function HeadUnitCard({
  draft,
  problems,
  onChange,
  priceSource,
}: Omit<QuotationCostsCardProps, "system"> & {
  /** FS-110 · Lines come from this price source (GGRC, to be saved). */
  priceSource?: PriceSource | undefined;
}): React.JSX.Element {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-0.5">
          <CardTitle>Head unit</CardTitle>
          <CardDescription>
            The pump-end equipment, sent once and shared across the crops by area.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <LinesEditor
          idPrefix="head-lines"
          basePath="head_lines"
          rowName="Head unit item"
          lines={draft.headLines}
          problems={problems}
          onChange={(headLines) => {
            onChange({ ...draft, headLines });
          }}
          priceSource={priceSource}
        />
      </CardContent>
    </Card>
  );
}

/** SUBS-002 · Installation, the sump, a shared water source, and Sprinkler's nozzle. */
export function QuotationCostsCard({
  draft,
  system,
  problems,
  onChange,
}: QuotationCostsCardProps): React.JSX.Element {
  const isSprinkler = system.systemType === "sprinkler";
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-0.5">
          <CardTitle>Installation and extras</CardTitle>
          <CardDescription>Rates per hectare; the quantity is the area.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <TextField
            id="installation-rate"
            label="Installation rate"
            optional
            error={problems.installation_rate_per_ha}
            description="Per hectare."
          >
            {(aria) => (
              <InputGroup>
                <InputGroupAddon>₹</InputGroupAddon>
                <InputGroupInput
                  {...aria}
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="0"
                  className="tabular-nums"
                  value={draft.installationRate}
                  onChange={(event) => {
                    onChange({ ...draft, installationRate: event.target.value });
                  }}
                />
                <InputGroupAddon align="end">/ Ha</InputGroupAddon>
              </InputGroup>
            )}
          </TextField>

          {isSprinkler ? null : (
            <TextField
              id="sump-rate"
              label="Sump rate"
              optional
              error={problems["sump.rate_per_ha"]}
              description="The farmer's own cost. Raises the allowed cost, not the subsidy share."
            >
              {(aria) => (
                <InputGroup>
                  <InputGroupAddon>₹</InputGroupAddon>
                  <InputGroupInput
                    {...aria}
                    inputMode="decimal"
                    autoComplete="off"
                    placeholder="No sump"
                    className="tabular-nums"
                    value={draft.sumpRate}
                    onChange={(event) => {
                      onChange({ ...draft, sumpRate: event.target.value });
                    }}
                  />
                  <InputGroupAddon align="end">/ Ha</InputGroupAddon>
                </InputGroup>
              )}
            </TextField>
          )}

          {system.supportsGroup ? (
            <TextField
              id="group-total-area"
              label="Group's total area"
              optional
              error={problems.group_total_area}
              description="Farmers sharing one water source: everyone's land, at least these crops'. Empty for one farmer."
              className="sm:col-span-2"
            >
              {(aria) => (
                <InputGroup className="sm:max-w-1/2">
                  <InputGroupInput
                    {...aria}
                    inputMode="decimal"
                    autoComplete="off"
                    placeholder="Quoting alone"
                    className="tabular-nums"
                    value={draft.groupTotalArea}
                    onChange={(event) => {
                      onChange({ ...draft, groupTotalArea: event.target.value });
                    }}
                  />
                  <InputGroupAddon align="end">Ha</InputGroupAddon>
                </InputGroup>
              )}
            </TextField>
          ) : null}

          {isSprinkler ? (
            <div className="flex flex-col gap-2 sm:col-span-2">
              <FieldLabel id="nozzle-label">Nozzle</FieldLabel>
              <RadioGroup<Nozzle>
                aria-labelledby="nozzle-label"
                aria-describedby={problems.nozzle === undefined ? undefined : "nozzle-error"}
                value={draft.nozzle}
                onValueChange={(nozzle) => {
                  onChange({ ...draft, nozzle });
                }}
                className="flex-row flex-wrap gap-5"
              >
                {NOZZLES.map((nozzle) => (
                  <label key={nozzle} className="flex items-center gap-2 text-sm text-foreground">
                    <RadioGroupItem value={nozzle} />
                    {NOZZLE_LABELS[nozzle]}
                  </label>
                ))}
              </RadioGroup>
              {system.inputs.includes("pipe_size_mm") ? null : (
                <p className="text-xs text-muted-foreground">
                  The pipe size follows the area: the result names it.
                </p>
              )}
              {problems.nozzle === undefined ? null : (
                <p id="nozzle-error" className="text-xs text-danger">
                  {problems.nozzle}
                </p>
              )}
            </div>
          ) : null}
        </FieldGroup>
      </CardContent>
    </Card>
  );
}

// ── the scheme's own inputs ──────────────────────────────────────────────────────

const PIPE_SIZE_ITEMS = PIPE_SIZES.map((size) => ({
  value: String(size),
  label: `${String(size)} mm`,
}));
const sizeItems = (sizes: readonly number[]): { value: string; label: string }[] =>
  sizes.map((size) => ({ value: String(size), label: size === 0 ? "None" : `${String(size)} m³` }));
const HYDROCYCLONE_ITEMS = sizeItems(HYDROCYCLONE_SIZES);
const GRAVEL_FILTER_ITEMS = sizeItems(GRAVEL_FILTER_SIZES);

export interface SchemeInputsCardProps {
  draft: CalculatorDraft;
  system: SystemConfig;
  problems: DraftProblems;
  onChange: (next: CalculatorDraft) => void;
}

/**
 * SUBS-002 · What this scheme asks for beyond the design, from its config's `inputs`: a
 * sprinkler set size, a spacing from the scheme's list, RJ's filters and existing equipment,
 * AP drip's guided cost and fittings amount from the state portal. Nothing here is decided by
 * state; a scheme that asks for none shows no card.
 */
export function SchemeInputsCard({
  draft,
  system,
  problems,
  onChange,
}: SchemeInputsCardProps): React.JSX.Element | null {
  if (system.inputs.length === 0 && system.unknownInputs.length === 0) return null;
  const asks = (input: SchemeInput): boolean => system.inputs.includes(input);
  const set = (next: Partial<SchemeInputsDraft>): void => {
    onChange({ ...draft, scheme: { ...draft.scheme, ...next } });
  };
  const fromPortal = asks("guided_cost") || asks("fittings_amount");

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-0.5">
          <CardTitle>The scheme&apos;s inputs</CardTitle>
          <CardDescription>
            {fromPortal
              ? "Copy these, and the lines above, from the portal's bill of quantities."
              : "What this scheme asks for beyond the design."}
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          {asks("pipe_size_mm") ? (
            <ChoiceField
              id="scheme-pipe-size"
              label="Sprinkler set size"
              items={PIPE_SIZE_ITEMS}
              value={draft.scheme.pipeSizeMm}
              placeholder="Choose the size"
              error={problems.pipe_size_mm}
              onChange={(pipeSizeMm) => {
                set({ pipeSizeMm });
              }}
            />
          ) : null}
          {asks("spacing_label") ? (
            <ChoiceField
              id="scheme-spacing-label"
              label="Spacing"
              items={system.spacingLabels.map((label) => ({ value: label, label }))}
              value={draft.scheme.spacingLabel}
              placeholder="Choose the spacing"
              description="As the scheme's table names it."
              error={problems.spacing_label}
              onChange={(spacingLabel) => {
                set({ spacingLabel });
              }}
            />
          ) : null}
          {asks("hydrocyclone_m3") ? (
            <ChoiceField
              id="scheme-hydrocyclone"
              label="Hydrocyclone filter"
              items={HYDROCYCLONE_ITEMS}
              value={draft.scheme.hydrocycloneM3}
              error={problems.hydrocyclone_m3}
              onChange={(hydrocycloneM3) => {
                set({ hydrocycloneM3 });
              }}
            />
          ) : null}
          {asks("gravel_filter_m3") ? (
            <ChoiceField
              id="scheme-gravel-filter"
              label="Gravel filter"
              items={GRAVEL_FILTER_ITEMS}
              value={draft.scheme.gravelFilterM3}
              error={problems.gravel_filter_m3}
              onChange={(gravelFilterM3) => {
                set({ gravelFilterM3 });
              }}
            />
          ) : null}
          {asks("head_unit_existing") ? (
            <ToggleField
              id="scheme-head-unit-existing"
              label="Farmer already has a head unit"
              checked={draft.scheme.headUnitExisting}
              error={problems.head_unit_existing}
              onChange={(headUnitExisting) => {
                set({ headUnitExisting });
              }}
            />
          ) : null}
          {asks("pvc_existing") ? (
            <ToggleField
              id="scheme-pvc-existing"
              label="Farmer already has the PVC main line"
              checked={draft.scheme.pvcExisting}
              error={problems.pvc_existing}
              onChange={(pvcExisting) => {
                set({ pvcExisting });
              }}
            />
          ) : null}
          {asks("pvc_existing") && draft.scheme.pvcExisting ? (
            <ExistingPvcTable
              pipes={draft.scheme.existingPvc}
              problems={problems}
              onChange={(existingPvc) => {
                set({ existingPvc });
              }}
            />
          ) : null}
          {asks("guided_cost") ? (
            <MoneyField
              id="scheme-guided-cost"
              label="Guided cost (from the AP MIP portal)"
              description="The portal's total, not per hectare."
              value={draft.scheme.guidedCost}
              error={problems.guided_cost}
              onChange={(guidedCost) => {
                set({ guidedCost });
              }}
            />
          ) : null}
          {asks("fittings_amount") ? (
            <MoneyField
              id="scheme-fittings-amount"
              label="Fittings and accessories (from the portal)"
              description="0 if the portal shows none."
              value={draft.scheme.fittingsAmount}
              error={problems.fittings_amount}
              onChange={(fittingsAmount) => {
                set({ fittingsAmount });
              }}
            />
          ) : null}
        </FieldGroup>
        {system.unknownInputs.length === 0 ? null : (
          <p role="note" className="mt-4 text-xs text-muted-foreground">
            This scheme also asks for {system.unknownInputs.join(", ")}, which this screen
            can&apos;t take yet. Its figures may be refused until it can.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function ChoiceField({
  id,
  label,
  items,
  value,
  placeholder,
  description,
  error,
  onChange,
}: {
  id: string;
  label: string;
  items: readonly { value: string; label: string }[];
  value: string;
  placeholder?: string;
  description?: string;
  error: string | undefined;
  onChange: (next: string) => void;
}): React.JSX.Element {
  return (
    <TextField id={id} label={label} error={error} {...(description ? { description } : {})}>
      {(aria) => (
        <Select
          items={items}
          value={value === "" ? null : value}
          onValueChange={(next) => {
            if (typeof next === "string") onChange(next);
          }}
        >
          <SelectTrigger {...aria} className="w-full">
            <SelectValue placeholder={placeholder} />
          </SelectTrigger>
          <SelectContent>
            {items.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </TextField>
  );
}

function ToggleField({
  id,
  label,
  checked,
  error,
  onChange,
}: {
  id: string;
  label: string;
  checked: boolean;
  error: string | undefined;
  onChange: (next: boolean) => void;
}): React.JSX.Element {
  return (
    <div className="flex flex-col gap-1 sm:col-span-2">
      <div className="flex items-center gap-2">
        <Checkbox
          id={id}
          checked={checked}
          aria-invalid={error === undefined ? undefined : true}
          aria-describedby={error === undefined ? undefined : `${id}-error`}
          onCheckedChange={(next) => {
            onChange(next);
          }}
        />
        <Label htmlFor={id} className="text-sm font-normal">
          {label}
        </Label>
      </div>
      {error === undefined ? null : (
        <p id={`${id}-error`} className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

function MoneyField({
  id,
  label,
  description,
  value,
  error,
  onChange,
}: {
  id: string;
  label: string;
  description: string;
  value: string;
  error: string | undefined;
  onChange: (next: string) => void;
}): React.JSX.Element {
  return (
    <TextField id={id} label={label} error={error} description={description}>
      {(aria) => (
        <InputGroup>
          <InputGroupAddon>₹</InputGroupAddon>
          <InputGroupInput
            {...aria}
            inputMode="decimal"
            autoComplete="off"
            className="tabular-nums"
            value={value}
            onChange={(event) => {
              onChange(event.target.value);
            }}
          />
        </InputGroup>
      )}
    </TextField>
  );
}
