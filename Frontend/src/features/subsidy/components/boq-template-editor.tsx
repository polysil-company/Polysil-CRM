"use client";

import {
  ArchiveIcon,
  ArchiveRestoreIcon,
  ArrowDown01Icon,
  ArrowLeft01Icon,
  ArrowUp01Icon,
  Delete02Icon,
} from "@hugeicons/core-free-icons";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Notice } from "@/components/patterns/notice";
import { QueryView } from "@/components/patterns/query-view";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { territoryListQueryOptions } from "@/features/masters/api/masters.queries";
import {
  useCreateBoqTemplate,
  useReplaceBoqTemplate,
  useSetBoqTemplateRetired,
} from "@/features/subsidy/api/boq-templates.mutations";
import {
  boqTemplateKeys,
  boqTemplateQueryOptions,
} from "@/features/subsidy/api/boq-templates.queries";
import {
  QTY_KINDS,
  TEMPLATE_SYSTEMS,
  type BoqTemplate,
  type QtyKind,
  type TemplateBlock,
} from "@/features/subsidy/api/boq-templates.schemas";
import {
  BLOCK_LABELS,
  QTY_KIND_LABELS,
  TEMPLATE_SYSTEM_LABELS,
  draftFromTemplate,
  draftProblems,
  draftToRequest,
  emptyTemplateDraft,
  mapServerFields,
  moveRow,
  newRowKey,
  rowProblemLabel,
  type DraftProblems,
  type DraftRow,
  type TemplateDraft,
} from "@/features/subsidy/lib/boq-template-draft";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { formatDateTime } from "@/lib/format";
import { createLogger } from "@/lib/logger";

import { BoqProductPicker } from "./boq-product-picker";

const log = createLogger({
  file: "features/subsidy/components/boq-template-editor.tsx",
  dataId: "SUBS-020",
});

const ALL_STATES = "all";

const SYSTEM_ITEMS = TEMPLATE_SYSTEMS.map((value) => ({
  value,
  label: TEMPLATE_SYSTEM_LABELS[value],
}));
const QTY_KIND_ITEMS = QTY_KINDS.map((value) => ({ value, label: QTY_KIND_LABELS[value] }));

const BLOCK_HINTS: Readonly<Record<TemplateBlock, string>> = {
  head: "Filled once. A per-hectare quantity uses the group's total area, or else every crop's.",
  field: "Filled in every crop block. A per-hectare quantity uses that crop's area.",
};

/** The handover's words for the conflicts a save can meet. */
function conflictMessage(code: string | undefined): string | null {
  switch (code) {
    case "stale_version":
      return "Someone changed this template. Reload to see their version.";
    case "template_retired":
      return "This template was retired. Restore it first.";
    default:
      return null;
  }
}

/**
 * SUBS-020 · Make or change a BOQ template: name, system (fixed once made), a state or every
 * state, notes, and the head-unit then field-unit rows, each a product, a quantity kind and a
 * quantity, in order. Saving replaces the whole template with the version read.
 */
export function BoqTemplateEditor({
  id,
  onBack,
  onCreated,
}: {
  id: string | null;
  onBack: () => void;
  onCreated: (id: string) => void;
}): React.JSX.Element {
  return (
    <section
      aria-label={id === null ? "New BOQ template" : "BOQ template"}
      className="flex flex-col gap-4"
    >
      <div>
        <Button variant="ghost" size="sm" onClick={onBack}>
          <Icon icon={ArrowLeft01Icon} size="sm" />
          All templates
        </Button>
      </div>
      {id === null ? (
        <EditorForm template={null} onCreated={onCreated} />
      ) : (
        <ExistingTemplate id={id} onCreated={onCreated} />
      )}
    </section>
  );
}

function ExistingTemplate({
  id,
  onCreated,
}: {
  id: string;
  onCreated: (id: string) => void;
}): React.JSX.Element {
  const query = useQuery(boqTemplateQueryOptions(id));
  return (
    <QueryView query={query} pending={<EditorSkeleton />} isEmpty={() => false} empty={null}>
      {(template) => (
        // A new version (saved here, or reloaded after a conflict) starts a fresh draft.
        <EditorForm
          key={`${template.id}-${String(template.version)}`}
          template={template}
          onCreated={onCreated}
        />
      )}
    </QueryView>
  );
}

function useStates(): {
  readonly items: readonly { readonly value: string; readonly label: string }[];
  readonly failed: boolean;
} {
  const query = useInfiniteQuery(
    territoryListQueryOptions({ level: "state", parentId: null, q: "" }),
  );
  const states = (query.data?.pages ?? [])
    .flatMap((page) => page.items)
    .map((territory) => ({ value: territory.id, label: territory.name }))
    .sort((left, right) => left.label.localeCompare(right.label));
  return { items: [{ value: ALL_STATES, label: "All states" }, ...states], failed: query.isError };
}

function EditorForm({
  template,
  onCreated,
}: {
  template: BoqTemplate | null;
  onCreated: (id: string) => void;
}): React.JSX.Element {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<TemplateDraft>(() =>
    template === null ? emptyTemplateDraft() : draftFromTemplate(template),
  );
  const [shown, setShown] = useState(false);
  const [serverProblems, setServerProblems] = useState<DraftProblems>({});
  const [refusal, setRefusal] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const create = useCreateBoqTemplate();
  const replace = useReplaceBoqTemplate();
  const retire = useSetBoqTemplateRetired();
  const idempotency = useIdempotencyKey();
  const retireKey = useIdempotencyKey();
  const states = useStates();

  const retired = template !== null && !template.active;
  const problems = draftProblems(draft);
  const problemOf = (key: string): string | null =>
    serverProblems[key] ?? (shown ? (problems[key] ?? null) : null);

  const update = (next: Partial<TemplateDraft>, cleared: readonly string[] = []): void => {
    setDraft((current) => ({ ...current, ...next }));
    if (cleared.length > 0) {
      setServerProblems((current) =>
        Object.fromEntries(Object.entries(current).filter(([key]) => !cleared.includes(key))),
      );
    }
  };

  const save = useAsyncAction({
    action: () => {
      const body = draftToRequest(draft);
      if (template === null) {
        return create.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
      }
      const put = { ...body, version: template.version };
      return replace.mutateAsync({
        id: template.id,
        body: put,
        idempotencyKey: idempotency.keyFor(put),
      });
    },
    logger: log,
    fn: "handleSaveBoqTemplate",
    dataId: "SUBS-020",
    onSuccess: (saved) => {
      idempotency.reset();
      toast.success(template === null ? "Template made" : "Template saved", {
        description: saved.name,
      });
      if (template === null) onCreated(saved.id);
    },
    onError: (error) => {
      const fields = readFieldErrors(error);
      if (fields !== null && Object.keys(fields).length > 0) {
        setServerProblems(mapServerFields(draft, fields));
        return;
      }
      if (isApiError(error) && error.code === "name_taken") {
        setServerProblems({ name: "A template with this name exists (it may be retired)." });
        return;
      }
      if (isApiError(error) && error.code === "stale_version") setStale(true);
      setRefusal(
        conflictMessage(isApiError(error) ? error.code : undefined) ??
          toUserFacingError(error).title,
      );
    },
  });

  const toggleRetired = useAsyncAction({
    action: () => {
      if (template === null) throw new Error("Only a saved template can be retired");
      const intent = { id: template.id, retired: template.active };
      return retire.mutateAsync({ ...intent, idempotencyKey: retireKey.keyFor(intent) });
    },
    logger: log,
    fn: "handleRetireBoqTemplate",
    dataId: "SUBS-020",
    onSuccess: (saved) => {
      retireKey.reset();
      toast.success(saved.active ? "Template restored" : "Template retired", {
        description: saved.active
          ? "Co-ordinators can start from it again."
          : "Co-ordinators no longer see it. Restore it any time.",
      });
    },
    onError: (error) => {
      setRefusal(toUserFacingError(error).title);
    },
  });

  const rowsOf = (block: TemplateBlock): readonly DraftRow[] =>
    block === "head" ? draft.head : draft.field;
  const setRows = (block: TemplateBlock, rows: readonly DraftRow[]): void => {
    update(block === "head" ? { head: rows } : { field: rows }, ["rows"]);
  };

  return (
    <form
      noValidate
      aria-label={template === null ? "New BOQ template" : `Edit ${template.name}`}
      className="flex flex-col gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        setShown(true);
        setRefusal(null);
        if (Object.keys(problems).length > 0) return;
        void save.run();
      }}
    >
      <header className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="flex flex-wrap items-center gap-2 text-lg font-semibold text-foreground">
            {template === null ? "New BOQ template" : template.name}
            {retired ? (
              <Badge variant="neutral" size="sm">
                Retired
              </Badge>
            ) : null}
          </h2>
          {template === null ? null : (
            <p className="text-xs text-muted-foreground">
              Version {template.version} · saved {formatDateTime(template.updatedAt)}
              {template.updatedBy?.fullName == null ? "" : ` by ${template.updatedBy.fullName}`}.
              Calculations already made keep their own lines.
            </p>
          )}
        </div>
        {template === null ? null : (
          <Button
            type="button"
            variant="outline"
            className="shrink-0"
            state={toggleRetired.state}
            loadingLabel={retired ? "Restoring…" : "Retiring…"}
            onClick={() => {
              setRefusal(null);
              void toggleRetired.run();
            }}
          >
            <Icon icon={retired ? ArchiveRestoreIcon : ArchiveIcon} />
            {retired ? "Restore" : "Retire"}
          </Button>
        )}
      </header>

      {retired ? (
        <Notice tone="info">
          Retired: co-ordinators don&apos;t see it. Restore it to change it or use it again.
        </Notice>
      ) : null}
      {refusal === null ? null : (
        <Notice tone={stale ? "warning" : "danger"}>
          <span>{refusal}</span>
          {stale ? (
            <span>
              <Button
                type="button"
                variant="link"
                onClick={() => {
                  setStale(false);
                  setRefusal(null);
                  void queryClient.invalidateQueries({ queryKey: boqTemplateKeys.all });
                }}
              >
                Reload their version
              </Button>
            </span>
          ) : null}
        </Notice>
      )}

      <fieldset disabled={retired} className="flex flex-col gap-6 disabled:opacity-70">
        <div className="grid gap-4 md:grid-cols-2">
          <Field data-invalid={problemOf("name") === null ? undefined : true}>
            <FieldLabel htmlFor="boq-name">Name</FieldLabel>
            <Input
              id="boq-name"
              autoComplete="off"
              maxLength={120}
              placeholder="Drip 16 mm inline, 1.2 m lateral"
              value={draft.name}
              aria-invalid={problemOf("name") === null ? undefined : true}
              aria-describedby={problemOf("name") === null ? undefined : "boq-name-error"}
              onChange={(event) => {
                update({ name: event.target.value }, ["name"]);
              }}
            />
            {problemOf("name") === null ? null : (
              <FieldError id="boq-name-error">{problemOf("name")}</FieldError>
            )}
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field data-invalid={problemOf("system_type") === null ? undefined : true}>
              <FieldLabel htmlFor="boq-system">System</FieldLabel>
              <Select
                items={SYSTEM_ITEMS}
                value={draft.systemType}
                disabled={template !== null}
                onValueChange={(next) => {
                  const system = TEMPLATE_SYSTEMS.find((value) => value === next);
                  if (system !== undefined) update({ systemType: system }, ["system_type"]);
                }}
              >
                <SelectTrigger
                  id="boq-system"
                  className="w-full"
                  aria-describedby="boq-system-hint"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SYSTEM_ITEMS.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <FieldDescription id="boq-system-hint">
                {template === null
                  ? "Fixed once made. Sprinkler has no templates."
                  : "Fixed once made."}
              </FieldDescription>
              {problemOf("system_type") === null ? null : (
                <FieldError>{problemOf("system_type")}</FieldError>
              )}
            </Field>
            <Field data-invalid={problemOf("state_territory_id") === null ? undefined : true}>
              <FieldLabel htmlFor="boq-state">State</FieldLabel>
              <Select
                items={states.items}
                value={draft.stateId ?? ALL_STATES}
                onValueChange={(next) => {
                  if (typeof next !== "string") return;
                  update({ stateId: next === ALL_STATES ? null : next }, ["state_territory_id"]);
                }}
              >
                <SelectTrigger id="boq-state" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {states.items.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {states.failed ? (
                <FieldDescription>The states couldn&apos;t be loaded.</FieldDescription>
              ) : null}
              {problemOf("state_territory_id") === null ? null : (
                <FieldError>{problemOf("state_territory_id")}</FieldError>
              )}
            </Field>
          </div>
        </div>
        <Field data-invalid={problemOf("notes") === null ? undefined : true}>
          <FieldLabel htmlFor="boq-notes">
            Notes <span className="font-normal text-muted-foreground">(optional)</span>
          </FieldLabel>
          <Textarea
            id="boq-notes"
            rows={2}
            maxLength={1000}
            value={draft.notes}
            placeholder="When to use it, and what to check"
            onChange={(event) => {
              update({ notes: event.target.value }, ["notes"]);
            }}
          />
          {problemOf("notes") === null ? null : <FieldError>{problemOf("notes")}</FieldError>}
        </Field>

        {problemOf("rows") === null ? null : <Notice tone="danger">{problemOf("rows")}</Notice>}
        {(["head", "field"] as const).map((block) => (
          <BlockRows
            key={block}
            block={block}
            rows={rowsOf(block)}
            problemOf={problemOf}
            onChange={(rows, cleared) => {
              setRows(block, rows);
              if (cleared !== null) {
                setServerProblems((current) =>
                  Object.fromEntries(
                    Object.entries(current).filter(([key]) => !key.startsWith(`${cleared}.`)),
                  ),
                );
              }
            }}
          />
        ))}
      </fieldset>

      {retired ? null : (
        <div className="flex flex-col-reverse gap-2 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-end">
          {shown && Object.keys(problems).length > 0 ? (
            <p role="status" className="text-sm text-danger sm:mr-auto">
              Fix the marked fields to save.
            </p>
          ) : null}
          <Button type="submit" state={save.state} loadingLabel="Saving…" successLabel="Saved">
            {template === null ? "Make template" : "Save template"}
          </Button>
        </div>
      )}
    </form>
  );
}

/**
 * One block's rows, in order: product, quantity kind, quantity, and move up, move down and
 * remove. On a phone each row stacks.
 */
function BlockRows({
  block,
  rows,
  problemOf,
  onChange,
}: {
  block: TemplateBlock;
  rows: readonly DraftRow[];
  problemOf: (key: string) => string | null;
  /** `cleared`: the row key whose server problems no longer apply, or null. */
  onChange: (rows: readonly DraftRow[], cleared: string | null) => void;
}): React.JSX.Element {
  const label = BLOCK_LABELS[block];
  const headingId = `boq-${block}-heading`;
  const replaceRow = (index: number, next: DraftRow): void => {
    onChange(
      rows.map((row, at) => (at === index ? next : row)),
      next.key,
    );
  };

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <div className="flex flex-col gap-0.5">
        <h3
          id={headingId}
          className="flex items-baseline gap-2 text-sm font-semibold text-foreground"
        >
          {label}
          <span className="text-xs font-normal text-muted-foreground tabular-nums">
            {rows.length} {rows.length === 1 ? "row" : "rows"}
          </span>
        </h3>
        <p className="text-xs text-muted-foreground">{BLOCK_HINTS[block]}</p>
      </div>
      {rows.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border p-3 text-sm text-muted-foreground">
          No {label.toLowerCase()} products yet.
        </p>
      ) : (
        <ol aria-label={`${label} rows`} className="flex flex-col gap-2">
          {rows.map((row, index) => {
            const productProblem = problemOf(`${row.key}.product`);
            const qtyProblem = problemOf(`${row.key}.qty`);
            const qtyId = `boq-${row.key}-qty`;
            const kindId = `boq-${row.key}-kind`;
            const name = `${label} row ${String(index + 1)}`;
            return (
              <li
                key={row.key}
                aria-label={name}
                data-invalid={productProblem === null && qtyProblem === null ? undefined : true}
                className="grid gap-3 rounded-lg border border-border bg-card p-3 data-invalid:border-danger md:grid-cols-[minmax(0,1fr)_11rem_9rem_auto] md:items-start"
              >
                <div className="flex min-w-0 flex-col gap-1">
                  <span className="flex items-start gap-2 text-sm text-foreground">
                    <span className="w-5 shrink-0 pt-px text-xs text-muted-foreground tabular-nums">
                      {index + 1}.
                    </span>
                    <span className="min-w-0 wrap-break-word">{row.product.description}</span>
                  </span>
                  <span className="flex flex-wrap items-center gap-2 pl-7 text-xs text-muted-foreground">
                    {row.product.uom}
                    {row.problem === null ? null : (
                      <Badge variant="warning" size="sm" dot>
                        {rowProblemLabel(row.problem, block)}
                      </Badge>
                    )}
                  </span>
                  {productProblem === null ? null : (
                    <p className="pl-7 text-xs text-danger">{productProblem}</p>
                  )}
                </div>
                <Field>
                  <FieldLabel htmlFor={kindId} className="md:sr-only">
                    Quantity kind
                  </FieldLabel>
                  <Select
                    items={QTY_KIND_ITEMS}
                    value={row.qtyKind}
                    onValueChange={(next) => {
                      const kind: QtyKind | undefined = QTY_KINDS.find((value) => value === next);
                      if (kind === undefined) return;
                      replaceRow(index, {
                        ...row,
                        qtyKind: kind,
                        qty: kind === "typed" ? "" : row.qty,
                      });
                    }}
                  >
                    <SelectTrigger
                      id={kindId}
                      className="w-full"
                      aria-label={`${name} quantity kind`}
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {QTY_KIND_ITEMS.map((item) => (
                        <SelectItem key={item.value} value={item.value}>
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                <Field data-invalid={qtyProblem === null ? undefined : true}>
                  <FieldLabel htmlFor={qtyId} className="md:sr-only">
                    {row.qtyKind === "per_ha" ? `${row.product.uom} per hectare` : "Quantity"}
                  </FieldLabel>
                  <Input
                    id={qtyId}
                    inputMode="decimal"
                    autoComplete="off"
                    className="tabular-nums"
                    disabled={row.qtyKind === "typed"}
                    placeholder={row.qtyKind === "typed" ? "Typed each time" : "0"}
                    value={row.qty}
                    aria-label={`${name} quantity`}
                    aria-invalid={qtyProblem === null ? undefined : true}
                    aria-describedby={qtyProblem === null ? undefined : `${qtyId}-error`}
                    onChange={(event) => {
                      replaceRow(index, { ...row, qty: event.target.value });
                    }}
                  />
                  {qtyProblem === null ? null : (
                    <FieldError id={`${qtyId}-error`}>{qtyProblem}</FieldError>
                  )}
                </Field>
                <div className="flex items-center gap-1 md:pt-0.5">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Move ${name} up`}
                    disabled={index === 0}
                    onClick={() => {
                      onChange(moveRow(rows, index, -1), null);
                    }}
                  >
                    <Icon icon={ArrowUp01Icon} />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Move ${name} down`}
                    disabled={index === rows.length - 1}
                    onClick={() => {
                      onChange(moveRow(rows, index, 1), null);
                    }}
                  >
                    <Icon icon={ArrowDown01Icon} />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Remove ${name}`}
                    onClick={() => {
                      onChange(
                        rows.filter((_, at) => at !== index),
                        row.key,
                      );
                    }}
                  >
                    <Icon icon={Delete02Icon} />
                  </Button>
                </div>
              </li>
            );
          })}
        </ol>
      )}
      <Field className="sm:max-w-md">
        <FieldLabel htmlFor={`boq-${block}-add`} className="sr-only">
          Add a {label.toLowerCase()} product
        </FieldLabel>
        <BoqProductPicker
          id={`boq-${block}-add`}
          block={block}
          onPick={(product) => {
            onChange(
              [...rows, { key: newRowKey(), product, qtyKind: "fixed", qty: "", problem: null }],
              null,
            );
          }}
        />
      </Field>
    </section>
  );
}

function EditorSkeleton(): React.JSX.Element {
  return (
    <div aria-hidden className="flex flex-col gap-4">
      <Skeleton className="h-6 w-72 max-w-full" />
      <div className="grid gap-4 md:grid-cols-2">
        <Skeleton className="h-control-md w-full" />
        <Skeleton className="h-control-md w-full" />
      </div>
      {[0, 1, 2].map((index) => (
        <Skeleton key={index} className="h-16 w-full" />
      ))}
    </div>
  );
}
