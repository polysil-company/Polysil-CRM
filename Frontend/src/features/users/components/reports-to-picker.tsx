"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import type * as React from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { reportsToChoicesQueryOptions } from "@/features/users/api/users.queries";

/** A picked manager, as the form keeps it. */
export interface ReportsToValue {
  readonly id: string;
  readonly name: string;
}

/** The empty choice: the manager is worked out from office and role, as before FS-099. */
const AUTO = "auto";
const AUTO_LABEL = "Worked out from office";

/**
 * ADMN-010 · "Reports to" on the user form (FS-099): the people who may be this person's
 * manager, for the form's current role and office, lowest level first. Asked again whenever
 * either changes. A pick that is no longer offered is cleared — unless it is the one already
 * saved (an inactive manager, say), which stays until the admin changes it, so editing a name
 * never quietly changes someone's manager.
 */
export function ReportsToPicker({
  id,
  role,
  officeId,
  userId,
  saved,
  value,
  onValueChange,
  invalid,
  describedBy,
}: {
  id: string;
  role: string | null;
  officeId: string | null;
  /** The person being edited; null when adding one. */
  userId: string | null;
  /** The manager stored on the person now, if any. */
  saved: ReportsToValue | null;
  value: ReportsToValue | null;
  onValueChange: (next: ReportsToValue | null) => void;
  invalid?: boolean;
  describedBy?: string | undefined;
}): React.JSX.Element {
  const ready = role !== null && officeId !== null;
  const choices = useQuery({
    ...reportsToChoicesQueryOptions({ role: role ?? "", officeId: officeId ?? "", userId }),
    enabled: ready,
  });
  const offered = choices.data ?? [];
  const stale =
    value !== null &&
    choices.isSuccess &&
    value.id !== saved?.id &&
    !offered.some((choice) => choice.id === value.id);

  useEffect(() => {
    if (stale) onValueChange(null);
  }, [stale, onValueChange]);

  const items = [
    { value: AUTO, label: AUTO_LABEL },
    // The saved manager stays listed even when no longer offered, so it can be seen.
    ...(value !== null && !offered.some((choice) => choice.id === value.id)
      ? [{ value: value.id, label: value.name }]
      : []),
    ...offered.map((choice) => ({
      value: choice.id,
      label: `${choice.name} · ${choice.role.name}, ${choice.office.name}`,
    })),
  ];

  return (
    <Select
      items={items}
      value={value?.id ?? AUTO}
      disabled={!ready}
      onValueChange={(next) => {
        if (next === AUTO || typeof next !== "string") {
          onValueChange(null);
          return;
        }
        const choice = offered.find((item) => item.id === next);
        if (choice !== undefined) onValueChange({ id: choice.id, name: choice.name });
      }}
    >
      <SelectTrigger
        id={id}
        className="w-full"
        aria-invalid={invalid === true ? true : undefined}
        aria-describedby={describedBy}
      >
        <SelectValue placeholder={!ready ? "Choose the role and office first" : AUTO_LABEL} />
      </SelectTrigger>
      <SelectContent>
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
