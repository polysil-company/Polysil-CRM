"use client";

import { Add01Icon, ArrowRight01Icon, Task01Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { parseAsBoolean, parseAsString, useQueryStates } from "nuqs";
import type * as React from "react";

import { EmptyState } from "@/components/patterns/empty-state";
import { Notice } from "@/components/patterns/notice";
import { QueryView } from "@/components/patterns/query-view";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Icon } from "@/components/ui/icon";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { boqTemplateListQueryOptions } from "@/features/subsidy/api/boq-templates.queries";
import type { BoqTemplateSummary } from "@/features/subsidy/api/boq-templates.schemas";
import { TEMPLATE_SYSTEM_LABELS } from "@/features/subsidy/lib/boq-template-draft";
import { formatDate } from "@/lib/format";

import { BoqTemplateEditor } from "./boq-template-editor";

/** `?template=new` opens a blank editor; any other value is a template's id. */
const NEW = "new";

/**
 * SUBS-020 · Subsidy masters › BOQ templates, for whoever may edit masters: head office's named
 * product lists per system, which co-ordinators start the calculator from. Retired ones stay
 * listed behind "Show retired" and can be brought back.
 */
export function BoqTemplatesPanel({ canEdit }: { canEdit: boolean }): React.JSX.Element {
  const [state, setState] = useQueryStates({
    template: parseAsString,
    retired: parseAsBoolean.withDefault(false),
  });

  if (!canEdit) {
    return (
      <Notice tone="info">
        Only administrators of masters manage BOQ templates. Co-ordinators pick one with &quot;Start
        from template&quot; in the subsidy calculator.
      </Notice>
    );
  }

  if (state.template !== null) {
    return (
      <BoqTemplateEditor
        key={state.template}
        id={state.template === NEW ? null : state.template}
        onBack={() => {
          void setState({ template: null });
        }}
        onCreated={(id) => {
          void setState({ template: id });
        }}
      />
    );
  }

  return (
    <BoqTemplateList
      showRetired={state.retired}
      onShowRetired={(next) => {
        void setState({ retired: next ? true : null });
      }}
      onOpen={(id) => {
        void setState({ template: id });
      }}
    />
  );
}

function BoqTemplateList({
  showRetired,
  onShowRetired,
  onOpen,
}: {
  showRetired: boolean;
  onShowRetired: (next: boolean) => void;
  onOpen: (id: string) => void;
}): React.JSX.Element {
  const query = useQuery(boqTemplateListQueryOptions({ includeRetired: showRetired }));

  return (
    <section aria-label="BOQ templates" className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <p className="max-w-prose text-sm text-muted-foreground">
          Named product lists for drip and mini sprinkler, like the BOQ workbooks. A co-ordinator
          starts the calculator from one: the head-unit lines come once, the field-unit lines in
          every crop block, with rates from the price list in force. Sprinkler works out its own
          lines, so it has none.
        </p>
        <Button
          className="shrink-0"
          onClick={() => {
            onOpen(NEW);
          }}
        >
          <Icon icon={Add01Icon} />
          New template
        </Button>
      </div>
      <div className="flex items-center gap-2">
        <Checkbox
          id="boq-templates-retired"
          checked={showRetired}
          onCheckedChange={(checked) => {
            onShowRetired(checked);
          }}
        />
        <Label htmlFor="boq-templates-retired">Show retired</Label>
      </div>

      <QueryView
        query={query}
        pending={<BoqTemplateListSkeleton />}
        isEmpty={(rows) => rows.length === 0}
        empty={
          <EmptyState
            icon={Task01Icon}
            title={showRetired ? "No BOQ templates yet" : "No BOQ templates in use"}
            description="Make one from the products a typical drip or mini sprinkler BOQ takes, so co-ordinators don't type every line."
            className="rounded-xl border border-dashed border-border"
          />
        }
      >
        {(rows) => (
          <ul aria-label="BOQ templates" className="flex flex-col gap-2">
            {rows.map((row) => (
              <li key={row.id}>
                <BoqTemplateRowButton
                  row={row}
                  onOpen={() => {
                    onOpen(row.id);
                  }}
                />
              </li>
            ))}
          </ul>
        )}
      </QueryView>
    </section>
  );
}

function BoqTemplateRowButton({
  row,
  onOpen,
}: {
  row: BoqTemplateSummary;
  onOpen: () => void;
}): React.JSX.Element {
  const by = row.updatedBy?.fullName ?? null;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="group flex w-full min-w-0 items-center gap-3 rounded-xl border border-border bg-card p-3 text-left transition-colors duration-fast ease-out hover:border-border-strong hover:bg-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:p-4"
    >
      <span className="flex min-w-0 flex-1 flex-col gap-1.5">
        <span className="flex flex-wrap items-center gap-2">
          <span className="min-w-0 truncate text-sm font-medium text-foreground">{row.name}</span>
          {row.active ? null : (
            <Badge variant="neutral" size="sm">
              Retired
            </Badge>
          )}
        </span>
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
          <span>{TEMPLATE_SYSTEM_LABELS[row.systemType]}</span>
          <span>{row.state?.name ?? "All states"}</span>
          <span className="tabular-nums">
            {row.rowCounts.head} head-unit · {row.rowCounts.field} field-unit
          </span>
          <span>
            Saved {formatDate(row.updatedAt)}
            {by === null ? "" : ` by ${by}`}
          </span>
        </span>
      </span>
      <Icon
        icon={ArrowRight01Icon}
        className="text-muted-foreground transition-transform duration-fast ease-out group-hover:translate-x-0.5"
      />
    </button>
  );
}

function BoqTemplateListSkeleton(): React.JSX.Element {
  return (
    <div aria-hidden className="flex flex-col gap-2">
      {[0, 1, 2].map((index) => (
        <div key={index} className="flex flex-col gap-2 rounded-xl border border-border p-3 sm:p-4">
          <Skeleton className="h-4 w-56" />
          <Skeleton className="h-3 w-72 max-w-full" />
        </div>
      ))}
    </div>
  );
}
