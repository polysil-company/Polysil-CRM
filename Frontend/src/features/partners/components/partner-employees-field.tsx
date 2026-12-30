"use client";

import { Cancel01Icon, UserAdd01Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { Avatar, AvatarFallback, getInitials } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Spinner } from "@/components/ui/spinner";
import { ChoicePicker, type Choice } from "@/features/leads/components/choice-picker";
import { describePerson } from "@/features/messages/lib/format-messages";
import { staffSearchQueryOptions } from "@/features/partners/api/partners.queries";
import {
  PARTNER_EMPLOYEES_MAX,
  type PartnerEmployee,
} from "@/features/partners/api/partners.schemas";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { cn } from "@/lib/utils";

/** Search once typing pauses for this long, as the other pickers do. */
const SEARCH_DEBOUNCE_MS = 250;

/** The picker's resting choice: nobody, so its name shows as the placeholder. */
const ADD_SOMEONE: Choice = { id: "", name: "Search a colleague by name", detail: null };

export interface PartnerEmployeesFieldProps {
  id: string;
  /** The staff chosen so far, in the order they were added. */
  value: readonly PartnerEmployee[];
  onChange: (next: readonly PartnerEmployee[]) => void;
  /** The signed-in staff member: the directory leaves them out, so "Add me" offers them. */
  me: { id: string; name: string } | null;
  error: string | undefined;
}

/**
 * CHNL-012 · The staff who look after a partner (FS-109, BE-040), at most ten. Search the staff
 * directory to add someone; "Add me" adds the signed-in user, whom the directory leaves out.
 * Someone who has left stays on the list, marked, until they are taken off: the backend keeps
 * them, and refuses only a newly added person who isn't active staff. FS-110: only an administrator
 * (partners edit, company-wide) changes the list; the people on it see the dealer from any area,
 * and alone (with an administrator) quote and order for it.
 */
export function PartnerEmployeesField({
  id,
  value,
  onChange,
  me,
  error,
}: PartnerEmployeesFieldProps): React.JSX.Element {
  const [search, setSearch] = useState("");
  const term = useDebouncedValue(search.trim(), SEARCH_DEBOUNCE_MS);
  const directory = useQuery(staffSearchQueryOptions(term));
  const chosenIds = new Set(value.map((employee) => employee.id));
  const full = value.length >= PARTNER_EMPLOYEES_MAX;
  const results: Choice[] = (directory.data ?? [])
    .filter((person) => !chosenIds.has(person.id))
    .map((person) => ({
      id: person.id,
      name: person.name,
      detail: describePerson(person) === "" ? null : describePerson(person),
    }));
  const waiting = search.trim() !== term || directory.isFetching;

  const add = (employee: PartnerEmployee): void => {
    if (chosenIds.has(employee.id) || full) return;
    onChange([...value, employee]);
    setSearch("");
  };
  const remove = (employeeId: string): void => {
    onChange(value.filter((employee) => employee.id !== employeeId));
  };
  const describedBy = error === undefined ? `${id}-description` : `${id}-error`;

  return (
    <Field data-invalid={error === undefined ? undefined : true}>
      <FieldLabel htmlFor={id}>Looked after by (optional)</FieldLabel>

      {value.length === 0 ? null : (
        <ul aria-label="Staff who look after it" className="flex flex-col gap-1">
          {value.map((employee) => (
            <li
              key={employee.id}
              className="flex min-h-control-md items-center gap-3 rounded-lg border border-border px-2.5 py-1.5"
            >
              <Avatar size="sm">
                <AvatarFallback>{getInitials(employee.name)}</AvatarFallback>
              </Avatar>
              <span className="flex min-w-0 flex-1 flex-col">
                <span
                  className={cn(
                    "truncate text-sm text-foreground",
                    !employee.active && "text-muted-foreground",
                  )}
                >
                  {employee.name}
                  {me !== null && employee.id === me.id ? (
                    <span className="text-muted-foreground"> (you)</span>
                  ) : null}
                </span>
                {employee.active ? null : (
                  <span className="text-xs text-muted-foreground">
                    Has left: take them off when someone else takes over
                  </span>
                )}
              </span>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={`Take ${employee.name} off`}
                onClick={() => {
                  remove(employee.id);
                }}
              >
                <Icon icon={Cancel01Icon} />
              </Button>
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
        <div className="min-w-0 flex-1">
          <ChoicePicker
            id={id}
            items={results}
            value={ADD_SOMEONE}
            onChange={(choice) => {
              if (choice.id !== "") add({ id: choice.id, name: choice.name, active: true });
            }}
            onSearch={setSearch}
            placeholder={full ? "That's as many as a partner takes" : ADD_SOMEONE.name}
            disabled={full}
            invalid={error !== undefined}
            describedBy={describedBy}
            emptyText={term === "" ? "No colleagues to add." : `No colleague matches “${term}”.`}
            status={
              directory.isError ? (
                "Colleagues couldn't be loaded. Check your connection, then type again."
              ) : waiting ? (
                <>
                  <Spinner />
                  Searching…
                </>
              ) : null
            }
          />
        </div>
        {me === null || chosenIds.has(me.id) ? null : (
          <Button
            type="button"
            variant="outline"
            disabled={full}
            onClick={() => {
              add({ id: me.id, name: me.name, active: true });
            }}
          >
            <Icon icon={UserAdd01Icon} />
            Add me
          </Button>
        )}
      </div>

      {error === undefined ? (
        <FieldDescription id={`${id}-description`}>
          {value.length === 0
            ? `Up to ${String(PARTNER_EMPLOYEES_MAX)} colleagues the partner calls first. Each finds it under "My dealers".`
            : `${String(value.length)} of ${String(PARTNER_EMPLOYEES_MAX)}. Each finds it under "My dealers".`}
        </FieldDescription>
      ) : null}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </Field>
  );
}
