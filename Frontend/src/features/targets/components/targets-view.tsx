"use client";

import { ArrowLeft01Icon, ArrowRight01Icon, Target02Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { createParser, parseAsArrayOf, useQueryStates } from "nuqs";
import { useState } from "react";
import type * as React from "react";

import { EmptyState } from "@/components/patterns/empty-state";
import { FilterPill, SingleFilterPill } from "@/components/patterns/filter-pill";
import { Notice } from "@/components/patterns/notice";
import { ProportionBar } from "@/components/patterns/proportion-bar";
import { QueryView } from "@/components/patterns/query-view";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Icon } from "@/components/ui/icon";
import { Skeleton } from "@/components/ui/skeleton";
import { useCan, useIsStaff, useSession } from "@/features/session/hooks/use-session";
import {
  achievementQueryOptions,
  teamAchievementQueryOptions,
} from "@/features/targets/api/targets.queries";
import {
  TARGET_MAX_ROLES,
  TARGET_METRICS,
  type Achievement,
  type AchievementParams,
  type Measure,
  type TargetMetric,
  type TeamAchievement,
} from "@/features/targets/api/targets.schemas";
import { formatMeasure, formatShare, METRIC_LABELS } from "@/features/targets/lib/target-labels";
import { staffAssigneesQueryOptions } from "@/features/tasks/api/tasks.queries";
import { roleListQueryOptions } from "@/features/users/api/users.queries";
import {
  formatDateTime,
  formatMonthLong,
  formatNumber,
  shiftMonth,
  todayInIndia,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import { SetTargetsDialog } from "./set-targets-dialog";

const parseAsMonth = createParser({
  parse: (value: string) => (/^\d{4}-(0[1-9]|1[0-2])$/.test(value) ? value : null),
  serialize: (value: string) => value,
});

const parseAsId = createParser({
  parse: (value: string) => (/^[\w-]{1,64}$/.test(value) ? value : null),
  serialize: (value: string) => value,
});

const parseAsRole = createParser({
  parse: (value: string) => (/^[a-z_]{1,40}$/.test(value) ? value : null),
  serialize: (value: string) => value,
});

const parseAsGrouping = createParser({
  parse: (value: string) => (value === "team" ? value : null),
  serialize: (value: string) => value,
});

/** The month, a team, roles and the grouping live in the URL, so a view can be sent on. */
const targetSearchParams = {
  month: parseAsMonth,
  team: parseAsId,
  roles: parseAsArrayOf(parseAsRole).withDefault([]),
  by: parseAsGrouping,
};

/**
 * TGT-001, TGT-002 · Targets: your month against its targets, live, then a card per person
 * below you with theirs, and Set targets for those you may set. The month is in the URL.
 */
export function TargetsView(): React.JSX.Element {
  const thisMonth = todayInIndia().slice(0, 7);
  const [values, setValues] = useQueryStates(targetSearchParams, {
    history: "replace",
    clearOnDefault: true,
  });
  // TGT-003 · A team, roles and the team grouping are for staff who see more than themselves
  // (FS-107): a field officer's own scope has no team to split.
  const isStaff = useIsStaff();
  const { data: session } = useSession();
  const targetsScope =
    session?.permissions.find((permission) => permission.module === "targets")?.scope ?? null;
  const staff = isStaff && targetsScope !== null && targetsScope !== "own";
  const month = values.month ?? thisMonth;
  const params: AchievementParams = {
    month,
    teamOf: staff ? values.team : null,
    roles: staff ? [...new Set(values.roles)].slice(0, TARGET_MAX_ROLES) : [],
  };
  const byTeam = staff && values.by === "team";

  const go = (next: string): void => {
    void setValues({ month: next === thisMonth ? null : next });
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="icon-md"
          aria-label="Previous month"
          onClick={() => {
            go(shiftMonth(month, -1));
          }}
        >
          <Icon icon={ArrowLeft01Icon} />
        </Button>
        <h2
          className="min-w-36 text-center text-lg font-semibold text-foreground"
          aria-live="polite"
        >
          {formatMonthLong(month)}
        </h2>
        <Button
          variant="outline"
          size="icon-md"
          aria-label="Next month"
          onClick={() => {
            go(shiftMonth(month, 1));
          }}
        >
          <Icon icon={ArrowRight01Icon} />
        </Button>
        {month === thisMonth ? null : (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              go(thisMonth);
            }}
          >
            This month
          </Button>
        )}
      </div>
      {staff ? (
        <div className="flex flex-wrap items-center gap-2">
          <TeamFilter
            selected={params.teamOf}
            onChange={(team) => {
              void setValues({ team });
            }}
          />
          <RolesFilter
            selected={params.roles}
            onChange={(roles) => {
              void setValues({ roles: roles.length === 0 ? null : roles });
            }}
          />
          <div role="group" aria-label="Group by" className="flex items-center gap-1">
            <GroupingButton
              pressed={!byTeam}
              onClick={() => {
                void setValues({ by: null });
              }}
            >
              By person
            </GroupingButton>
            <GroupingButton
              pressed={byTeam}
              onClick={() => {
                void setValues({ by: "team" });
              }}
            >
              By team
            </GroupingButton>
          </div>
          {params.teamOf !== null || params.roles.length > 0 ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                void setValues({ team: null, roles: null });
              }}
            >
              Everyone
            </Button>
          ) : null}
        </div>
      ) : null}
      {byTeam ? (
        <TeamTargets
          params={params}
          onOpenTeam={(leadId) => {
            void setValues({ team: leadId, by: null });
          }}
        />
      ) : (
        <PersonTargets params={params} pastMonth={month < thisMonth} />
      )}
    </div>
  );
}

function PersonTargets({
  params,
  pastMonth,
}: {
  params: AchievementParams;
  pastMonth: boolean;
}): React.JSX.Element {
  const query = useQuery(achievementQueryOptions(params));
  return (
    <QueryView
      query={query}
      pending={<TargetsSkeleton />}
      isEmpty={(data) => data.rows.length === 0}
      empty={
        <EmptyState
          icon={Target02Icon}
          title="No one here carries targets"
          description={
            params.teamOf === null && params.roles.length === 0
              ? "Targets are set for staff who work leads and orders."
              : "No one in this team or these roles carries targets. Pick another, or Everyone."
          }
          className="rounded-xl border border-dashed border-border"
        />
      }
    >
      {(data) => <TargetsBody data={data} month={params.month} pastMonth={pastMonth} />}
    </QueryView>
  );
}

/** A "By person" or "By team" choice, pressed when it is the one shown. */
function GroupingButton({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <Button
      variant={pressed ? "secondary" : "ghost"}
      size="sm"
      aria-pressed={pressed}
      onClick={onClick}
    >
      {children}
    </Button>
  );
}

/** FS-107 · One person and everyone below them: you, then the staff below you. */
function TeamFilter({
  selected,
  onChange,
}: {
  selected: string | null;
  onChange: (team: string | null) => void;
}): React.JSX.Element {
  const people = useQuery(staffAssigneesQueryOptions());
  return (
    <SingleFilterPill
      label="Team"
      options={(people.data ?? []).map((person) => ({ value: person.id, label: person.name }))}
      selected={selected}
      emptyMessage={people.isPending ? "Loading people…" : "The people couldn't be loaded."}
      onChange={onChange}
    />
  );
}

/** FS-107 · Only people holding one of these roles now: the staff roles. */
function RolesFilter({
  selected,
  onChange,
}: {
  selected: readonly string[];
  onChange: (roles: string[]) => void;
}): React.JSX.Element {
  const roles = useQuery(roleListQueryOptions());
  return (
    <FilterPill
      label="Roles"
      options={(roles.data ?? [])
        .filter((role) => !role.portal)
        .map((role) => ({ value: role.code, label: role.name }))}
      selected={selected}
      emptyMessage={roles.isPending ? "Loading roles…" : "The roles couldn't be loaded."}
      onChange={(next) => {
        onChange(next.slice(0, TARGET_MAX_ROLES));
      }}
    />
  );
}

/**
 * TGT-003 · By team (FS-107): the subject's own row, a row per direct report's team (open it
 * by person), and the others. Rows can overlap, so there is no sum line: the totals count
 * each person once.
 */
function TeamTargets({
  params,
  onOpenTeam,
}: {
  params: AchievementParams;
  onOpenTeam: (leadId: string) => void;
}): React.JSX.Element {
  const query = useQuery(teamAchievementQueryOptions(params));
  return (
    <QueryView
      query={query}
      pending={<TargetsSkeleton />}
      isEmpty={(data) => data.rows.length === 0}
      empty={
        <EmptyState
          icon={Target02Icon}
          title="No teams here"
          description="No one in this team or these roles carries targets."
          className="rounded-xl border border-dashed border-border"
        />
      }
    >
      {(data) => (
        <TeamTargetsBody data={data} picked={params.teamOf !== null} onOpenTeam={onOpenTeam} />
      )}
    </QueryView>
  );
}

function teamRowTitle(
  row: TeamAchievement["rows"][number],
  subject: TeamAchievement["subject"],
  picked: boolean,
): string {
  switch (row.kind) {
    case "self":
      return picked && subject !== null ? `${subject.name}'s own targets` : "My own targets";
    case "team":
      return row.lead?.name ?? "A team";
    case "others":
      return "Others";
  }
}

function peopleCount(people: number): string {
  return `${formatNumber(people)} ${people === 1 ? "person" : "people"}`;
}

function TeamTargetsBody({
  data,
  picked,
  onOpenTeam,
}: {
  data: TeamAchievement;
  picked: boolean;
  onOpenTeam: (leadId: string) => void;
}): React.JSX.Element {
  const onlyOthers = data.rows.length === 1 && data.rows[0]?.kind === "others";
  return (
    <div className="flex flex-col gap-4">
      {data.asOf === null ? null : (
        <p className="text-xs text-muted-foreground">As of {formatDateTime(data.asOf)}.</p>
      )}
      {data.truncated ? (
        <Notice tone="info">
          More people matched than are counted here. Pick a team or roles to narrow it.
        </Notice>
      ) : null}
      {onlyOthers && !picked ? (
        <Notice tone="info">Pick a team to see the figures split by team.</Notice>
      ) : null}
      <ul aria-label="Targets by team" className="flex flex-col gap-3">
        {data.rows.map((row, index) => {
          const title = teamRowTitle(row, data.subject, picked);
          const lead = row.kind === "team" ? row.lead : null;
          return (
            <li key={`${row.kind}-${row.lead?.id ?? String(index)}`}>
              <Card className="flex flex-col gap-3 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <h3 className="font-medium text-foreground">{title}</h3>
                    <p className="text-xs text-muted-foreground">
                      {[
                        row.kind === "team" ? (row.lead?.role ?? null) : null,
                        row.kind === "others" ? "In none of these teams" : null,
                        peopleCount(row.people),
                      ]
                        .filter((part) => part !== null)
                        .join(" · ")}
                    </p>
                  </div>
                  {lead === null ? null : (
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`Open ${lead.name}'s team by person`}
                      onClick={() => {
                        onOpenTeam(lead.id);
                      }}
                    >
                      By person
                      <Icon icon={ArrowRight01Icon} />
                    </Button>
                  )}
                </div>
                <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  {TARGET_METRICS.map((metric) => (
                    <CompactMeasure key={metric} metric={metric} measure={row.metrics[metric]} />
                  ))}
                </dl>
              </Card>
            </li>
          );
        })}
      </ul>
      <Card className="flex flex-col gap-3 bg-muted/40 p-4">
        <h3 className="font-medium text-foreground">
          All together{" "}
          <span className="font-normal text-muted-foreground">
            · {peopleCount(data.totals.people)}
          </span>
        </h3>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {TARGET_METRICS.map((metric) => (
            <CompactMeasure key={metric} metric={metric} measure={data.totals.metrics[metric]} />
          ))}
        </dl>
      </Card>
      <p className="text-xs text-muted-foreground">
        Someone who reports to two people counts in both teams, and once in the total. Teams are as
        they are today.
      </p>
    </div>
  );
}

function TargetsBody({
  data,
  month,
  pastMonth,
}: {
  data: Achievement;
  month: string;
  pastMonth: boolean;
}): React.JSX.Element {
  const session = useSession();
  const canSet = useCan("targets", "create");
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null);
  const meId = session.data?.user.id;
  const mine = data.rows.find((row) => row.user.id === meId);
  const team = data.rows.filter((row) => row.user.id !== meId);

  return (
    <div className="flex flex-col gap-6">
      {data.truncated ? (
        <Notice tone="info">
          More people matched than are counted here. Pick a team or roles to narrow it.
        </Notice>
      ) : null}
      <p className="text-xs text-muted-foreground">
        As of {formatDateTime(data.asOf)}.
        {data.saleCountedAt === null
          ? ""
          : ` Sales counted at: ${data.saleCountedAt.replaceAll("_", " ")}.`}
      </p>

      {mine === undefined ? null : (
        <section aria-labelledby="targets-mine" className="flex flex-col gap-3">
          <h3 id="targets-mine" className="text-base font-semibold text-foreground">
            Your month
          </h3>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {TARGET_METRICS.map((metric) => (
              <MeasureCard key={metric} metric={metric} measure={mine.metrics[metric]} />
            ))}
          </div>
        </section>
      )}

      {team.length === 0 ? null : (
        <section aria-labelledby="targets-team" className="flex flex-col gap-3">
          <div className="flex flex-col gap-0.5">
            <h3 id="targets-team" className="text-base font-semibold text-foreground">
              {mine === undefined ? "Everyone" : "Your team"}
            </h3>
            <p className="text-sm text-muted-foreground">
              Everyone below you, with or without a target.
            </p>
          </div>
          <ul className="flex flex-col gap-3">
            {team.map((row) => (
              <li key={row.user.id}>
                <Card className="flex flex-col gap-3 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="font-medium text-foreground">{row.user.name}</h4>
                    {canSet ? (
                      <Button
                        variant="outline"
                        size="sm"
                        aria-label={`Set targets for ${row.user.name}`}
                        onClick={() => {
                          setEditing({ id: row.user.id, name: row.user.name });
                        }}
                      >
                        Set targets
                      </Button>
                    ) : null}
                  </div>
                  <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                    {TARGET_METRICS.map((metric) => (
                      <CompactMeasure key={metric} metric={metric} measure={row.metrics[metric]} />
                    ))}
                  </dl>
                </Card>
              </li>
            ))}
          </ul>
          <Card className="flex flex-col gap-3 bg-muted/40 p-4">
            <h4 className="font-medium text-foreground">All together</h4>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {TARGET_METRICS.map((metric) => (
                <CompactMeasure key={metric} metric={metric} measure={data.totals[metric]} />
              ))}
            </dl>
          </Card>
        </section>
      )}

      <Dialog
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
      >
        <DialogContent size="md">
          {editing === null ? null : (
            <SetTargetsDialog
              userId={editing.id}
              name={editing.name}
              month={month}
              pastMonth={pastMonth}
              onClose={() => {
                setEditing(null);
              }}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

/** Achieved, read out as "not available" when withheld. */
function Achieved({
  metric,
  measure,
}: {
  metric: TargetMetric;
  measure: Measure;
}): React.ReactNode {
  return measure.achieved === null ? (
    <>
      <span aria-hidden className="text-muted-foreground">
        —
      </span>
      <span className="sr-only">Not available to you</span>
    </>
  ) : (
    formatMeasure(metric, measure.achieved)
  );
}

function progressOf(measure: Measure): { value: number; done: boolean } | null {
  if (measure.pct === null) return null;
  const pct = Number(measure.pct);
  return { value: pct, done: pct >= 100 };
}

function MeasureCard({
  metric,
  measure,
}: {
  metric: TargetMetric;
  measure: Measure;
}): React.JSX.Element {
  const progress = progressOf(measure);
  return (
    <Card className="flex flex-col gap-2 p-4">
      <span className="text-sm font-medium text-muted-foreground">{METRIC_LABELS[metric]}</span>
      <span className="text-2xl font-semibold text-foreground tabular-nums">
        <Achieved metric={metric} measure={measure} />
      </span>
      <span className="text-xs text-muted-foreground tabular-nums">
        {measure.target === null || Number(measure.target) === 0
          ? "No target set"
          : `of ${formatMeasure(metric, measure.target)}${progress === null ? "" : ` · ${formatShare(measure.pct ?? "0")}`}`}
      </span>
      {progress === null ? null : (
        <ProportionBar
          value={progress.value}
          max={100}
          tone={progress.done ? "success" : "primary"}
        />
      )}
    </Card>
  );
}

function CompactMeasure({
  metric,
  measure,
}: {
  metric: TargetMetric;
  measure: Measure;
}): React.JSX.Element {
  const progress = progressOf(measure);
  const target = measure.target === null || Number(measure.target) === 0 ? null : measure.target;
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{METRIC_LABELS[metric]}</dt>
      <dd className="text-sm text-foreground tabular-nums">
        <Achieved metric={metric} measure={measure} />
        <span className="text-muted-foreground">
          {target === null ? " · no target" : ` of ${formatMeasure(metric, target)}`}
        </span>
      </dd>
      {progress === null ? null : (
        <dd
          className={cn(
            "flex items-center gap-2 text-xs tabular-nums",
            progress.done ? "text-success" : "text-muted-foreground",
          )}
        >
          <ProportionBar
            value={progress.value}
            max={100}
            tone={progress.done ? "success" : "primary"}
            className="h-1.5"
          />
          {formatShare(measure.pct ?? "0")}
        </dd>
      )}
    </div>
  );
}

function TargetsSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-label="Loading targets" className="flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {TARGET_METRICS.map((metric) => (
          <Skeleton key={metric} className="h-28 w-full rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-32 w-full rounded-xl" />
    </div>
  );
}
