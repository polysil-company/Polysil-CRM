import { ArrowRight01Icon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Notice } from "@/components/patterns/notice";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { TARGET_METRICS, type TeamAchievement } from "@/features/targets/api/targets.schemas";
import { formatDateTime, formatNumber } from "@/lib/format";

import { CompactMeasure } from "./target-measures";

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

/**
 * TGT-003 · The figures by team (FS-107): the subject's own row, a row per direct report's team
 * with a way to open it by person, the others, and everyone together counted once.
 */
export function TeamTargetsBody({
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
