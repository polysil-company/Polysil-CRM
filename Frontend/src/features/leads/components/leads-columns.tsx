"use client";

import Link from "next/link";
import type * as React from "react";

import { AvatarLabel } from "@/components/patterns/avatar-label";
import {
  createDataTableColumnHelper,
  createSelectionColumn,
} from "@/components/patterns/data-table";
import { TagList, toneForLabel } from "@/components/patterns/tag";
import { Badge } from "@/components/ui/badge";
import type { Lead } from "@/features/leads/api/leads.schemas";
import { LEAD_COLUMN_META } from "@/features/leads/lib/lead-table-layout";
import { LookupName } from "@/features/lookups/components/lookup-name";
import { EMPTY_VALUE, formatDate, formatInr } from "@/lib/format";

import { LeadStageBadge } from "./lead-stage-badge";
import { RestoreLeadButton } from "./restore-lead-button";

const columnHelper = createDataTableColumnHelper<Lead>();

function LeadNameText({ lead }: { lead: Lead }): React.JSX.Element {
  return (
    <>
      <span className="truncate text-sm font-medium text-foreground underline-offset-4 group-hover/name:underline">
        {lead.customerName}
      </span>
      <span className="truncate text-xs text-muted-foreground">
        <span className="font-mono">{lead.code}</span> · {lead.village ? `${lead.village}, ` : ""}
        {lead.territory.name}
      </span>
    </>
  );
}

function LeadNameCell({ lead }: { lead: Lead }): React.JSX.Element {
  return (
    <Link
      href={`/leads/${lead.id}`}
      transitionTypes={["nav-forward"]}
      className="group/name flex min-w-0 flex-col rounded-sm focus-ring-inset"
    >
      <LeadNameText lead={lead} />
    </Link>
  );
}

/**
 * LEAD-019 · A deleted lead's name, not a link: its page would offer edits and stage changes
 * on a lead nobody else can see. Restore (LEAD-020) brings it back first.
 */
function DeletedLeadNameCell({ lead }: { lead: Lead }): React.JSX.Element {
  return (
    <div className="flex min-w-0 flex-col">
      <LeadNameText lead={lead} />
      {lead.deletedAt === null ? null : (
        // LEAD-020 · When and by whom, from the backend (BE-033).
        <span className="truncate text-xs text-subtle-foreground">
          Deleted {formatDate(lead.deletedAt)}
          {lead.deletedBy ? ` by ${lead.deletedBy.name}` : ""}
        </span>
      )}
    </div>
  );
}

/**
 * A column the backend does not supply on the list. TODO(TASK-001): a lead's next follow-up
 * is a task (BE-002); it shows here once the tasks module is connected.
 */
function NotRecorded(): React.JSX.Element {
  return <span className="text-sm text-subtle-foreground">{EMPTY_VALUE}</span>;
}

/** The columns after the customer's name, shared by the live and the deleted lists. */
const detailColumns = columnHelper.columns([
  columnHelper.accessor("stage", {
    header: "Stage",
    enableSorting: false,
    // LEAD-021 · A win waiting for the partner to confirm is marked under the stage (FS-105).
    cell: ({ getValue, row }) =>
      row.original.winPending ? (
        <span className="flex flex-col items-start gap-1">
          <LeadStageBadge stage={getValue()} />
          <Badge variant="info" size="sm">
            Awaiting the partner
          </Badge>
        </span>
      ) : (
        <LeadStageBadge stage={getValue()} />
      ),
    meta: LEAD_COLUMN_META.stage,
  }),
  columnHelper.accessor("source", {
    header: "Source",
    enableSorting: false,
    cell: ({ getValue }) => (
      <span className="text-sm text-muted-foreground">
        <LookupName list="lead-sources" code={getValue()} />
      </span>
    ),
    meta: LEAD_COLUMN_META.source,
  }),
  columnHelper.accessor("crops", {
    header: "Crops",
    enableSorting: false,
    cell: ({ getValue }) => {
      const crops = getValue();
      return crops.length === 0 ? (
        <NotRecorded />
      ) : (
        <TagList
          max={2}
          items={crops.map((crop) => ({
            id: crop.code,
            label: crop.name,
            tone: toneForLabel(crop.name),
          }))}
        />
      );
    },
    meta: LEAD_COLUMN_META.crops,
  }),
  columnHelper.accessor((lead) => lead.owner?.name ?? null, {
    id: "owner",
    header: "Owner",
    enableSorting: false,
    cell: ({ getValue }) => {
      const name = getValue();
      return name === null ? (
        <span className="text-sm text-muted-foreground">Unassigned</span>
      ) : (
        <AvatarLabel name={name} size="xs" />
      );
    },
    meta: LEAD_COLUMN_META.owner,
  }),
  columnHelper.display({
    id: "followUpAt",
    header: "Follow-up",
    cell: () => <NotRecorded />,
    meta: LEAD_COLUMN_META.followUpAt,
  }),
  columnHelper.accessor("estimatedValue", {
    header: "Value",
    enableSorting: true,
    // Whole rupees in every row, so a column never mixes "₹69,910" with "₹2.41 L".
    cell: ({ getValue }) => <span className="font-medium">{formatInr(getValue())}</span>,
    meta: LEAD_COLUMN_META.estimatedValue,
  }),
]);

/** Columns in display order. Widths and breakpoints come from LEAD_COLUMN_META (shared with the skeleton). */
export const leadColumns = columnHelper.columns([
  createSelectionColumn(columnHelper, (lead) => lead.customerName),
  columnHelper.accessor("customerName", {
    header: "Customer",
    enableSorting: true,
    cell: ({ row }) => <LeadNameCell lead={row.original} />,
    meta: LEAD_COLUMN_META.customerName,
  }),
  ...detailColumns,
]);

/**
 * LEAD-019 · The deleted leads: the same columns, the selection column kept so the layout and
 * skeleton match, names that are not links, and Restore at the end (LEAD-020).
 */
export const deletedLeadColumns = columnHelper.columns([
  createSelectionColumn(columnHelper, (lead) => lead.customerName),
  columnHelper.accessor("customerName", {
    header: "Customer",
    enableSorting: true,
    cell: ({ row }) => <DeletedLeadNameCell lead={row.original} />,
    meta: LEAD_COLUMN_META.customerName,
  }),
  ...detailColumns,
  columnHelper.display({
    id: "restore",
    header: () => <span className="sr-only">Restore</span>,
    cell: ({ row }) => <RestoreLeadButton lead={row.original} />,
    meta: LEAD_COLUMN_META.restore,
  }),
]);
