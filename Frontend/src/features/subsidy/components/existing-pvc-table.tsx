"use client";

import { Add01Icon, Delete02Icon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import {
  emptyPipe,
  isBlankPipe,
  MAX_PIPES,
  pipeAmount,
  pipePaths,
  pipesTotal,
  type DraftPipe,
  type DraftProblems,
} from "@/features/subsidy/lib/calculator-draft";
import { formatInr } from "@/lib/format";
import { cn } from "@/lib/utils";

const FIELDS = [
  { key: "sizeMm", wire: "size_mm", label: "Size (mm)", inputMode: "numeric" },
  { key: "qty", wire: "qty", label: "Metres", inputMode: "decimal" },
  { key: "rate", wire: "rate", label: "Rate (₹/m)", inputMode: "decimal" },
] as const;

/** The backend names a malformed cell `existing_pvc.1.qty`, and a half-filled row with `[1]`. */
function problemAt(problems: DraftProblems, path: string): string | undefined {
  return problems[path] ?? problems[path.replace(/\[(\d+)\]/, ".$1")];
}

export interface ExistingPvcTableProps {
  pipes: readonly DraftPipe[];
  problems: DraftProblems;
  onChange: (next: readonly DraftPipe[]) => void;
}

/**
 * SUBS-026 · The PVC main line the farmer already has, by size. Metres x rate of every row comes
 * off the scheme's unit cost. A row with neither is not sent.
 */
export function ExistingPvcTable({
  pipes,
  problems,
  onChange,
}: ExistingPvcTableProps): React.JSX.Element {
  const paths = pipePaths(pipes);
  const problem = problems.existing_pvc;
  return (
    <div
      role="group"
      aria-labelledby="existing-pvc-title"
      aria-describedby={problem === undefined ? "existing-pvc-hint" : "existing-pvc-error"}
      className="flex flex-col gap-2 sm:col-span-2"
    >
      <div className="flex flex-col gap-0.5">
        <h3 id="existing-pvc-title" className="text-sm font-medium text-foreground">
          The farmer&apos;s own PVC pipes
        </h3>
        <p id="existing-pvc-hint" className="text-xs text-muted-foreground">
          Type the metres and rate of each size the farmer has. Leave the others empty. The total
          comes off the unit cost.
        </p>
      </div>
      <div
        aria-hidden
        className="hidden grid-cols-12 gap-2 px-1 text-xs text-muted-foreground md:grid"
      >
        {FIELDS.map((field) => (
          <span key={field.key} className={field.key === "sizeMm" ? "col-span-2" : "col-span-3"}>
            {field.label}
          </span>
        ))}
        <span className="col-span-3 text-right">Amount</span>
      </div>
      <ul aria-label="Existing PVC pipes" className="flex flex-col gap-2">
        {pipes.map((pipe, index) => {
          const name = `pipe ${String(index + 1)}`;
          const path = paths[pipe.key];
          const errors =
            path === undefined
              ? []
              : FIELDS.map((field) => problemAt(problems, `${path}.${field.wire}`));
          const message = errors.find((error) => error !== undefined);
          const messageId = `existing-pvc-${pipe.key}-message`;
          const amount = pipeAmount(pipe);
          return (
            <li
              key={pipe.key}
              aria-label={`Existing PVC ${name}`}
              className={cn(
                "grid grid-cols-12 gap-2 rounded-lg border border-border p-2 md:border-0 md:p-0",
                message !== undefined && "border-danger",
              )}
            >
              {FIELDS.map((field, at) => {
                const id = `existing-pvc-${pipe.key}-${field.wire}`;
                return (
                  <div
                    key={field.key}
                    className={cn(
                      "flex min-w-0 flex-col gap-1",
                      field.key === "sizeMm"
                        ? "col-span-10 md:col-span-2"
                        : "col-span-6 md:col-span-3",
                    )}
                  >
                    <label htmlFor={id} className="text-xs text-muted-foreground md:sr-only">
                      {field.label} <span className="sr-only">of {name}</span>
                    </label>
                    <Input
                      id={id}
                      value={pipe[field.key]}
                      inputMode={field.inputMode}
                      autoComplete="off"
                      className="tabular-nums"
                      aria-invalid={errors[at] === undefined ? undefined : true}
                      aria-describedby={message === undefined ? undefined : messageId}
                      onChange={(event) => {
                        const next = { ...pipe, [field.key]: event.target.value };
                        onChange(pipes.map((row) => (row.key === pipe.key ? next : row)));
                      }}
                    />
                  </div>
                );
              })}
              <p
                className={cn(
                  "col-span-12 self-center text-right text-sm text-foreground tabular-nums md:col-span-3 md:block",
                  amount === null && "hidden text-muted-foreground",
                )}
              >
                <span className="text-xs text-muted-foreground md:sr-only">Amount </span>
                {amount === null ? "—" : formatInr(amount, { paise: true })}
              </p>
              <div className="col-span-2 col-start-11 row-start-1 flex items-end justify-end md:col-span-1 md:col-start-12 md:items-center">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-md"
                  aria-label={`Remove existing PVC ${name}`}
                  disabled={pipes.length === 1 && isBlankPipe(pipe) && pipe.sizeMm.trim() === ""}
                  onClick={() => {
                    const rest = pipes.filter((row) => row.key !== pipe.key);
                    onChange(rest.length === 0 ? [emptyPipe()] : rest);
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
            </li>
          );
        })}
      </ul>
      {problem === undefined ? null : (
        <p id="existing-pvc-error" className="text-xs text-danger">
          {problem}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={pipes.length >= MAX_PIPES}
          onClick={() => {
            onChange([...pipes, emptyPipe()]);
          }}
        >
          <Icon icon={Add01Icon} />
          Add a pipe size
        </Button>
        <p className="text-sm text-muted-foreground">
          Total taken off{" "}
          <span className="font-medium text-foreground tabular-nums">
            {formatInr(pipesTotal(pipes), { paise: true })}
          </span>
        </p>
      </div>
    </div>
  );
}
