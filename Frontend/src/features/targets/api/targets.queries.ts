import { queryOptions } from "@tanstack/react-query";

import { getAchievement, getPersonTargets, getTeamAchievement } from "./targets.api";
import type { AchievementParams } from "./targets.schemas";

export const targetKeys = {
  all: ["targets"] as const,
  /** Every view of a month: by person or by team, any team or roles. */
  achievement: (month: string) => [...targetKeys.all, "achievement", month] as const,
  byPerson: (params: AchievementParams) =>
    [...targetKeys.achievement(params.month), "person", params.teamOf, params.roles] as const,
  byTeam: (params: AchievementParams) =>
    [...targetKeys.achievement(params.month), "team", params.teamOf, params.roles] as const,
  person: (userId: string, month: string) => [...targetKeys.all, "person", userId, month] as const,
};

/** TGT-001 · The month's achievement: live, so it refreshes when the page is looked at again. */
export function achievementQueryOptions(params: AchievementParams) {
  return queryOptions({
    queryKey: targetKeys.byPerson(params),
    queryFn: ({ signal }) => getAchievement(params, signal),
    meta: { dataId: params.teamOf === null && params.roles.length === 0 ? "TGT-001" : "TGT-003" },
  });
}

/** TGT-003 · The month by team (FS-107). */
export function teamAchievementQueryOptions(params: AchievementParams) {
  return queryOptions({
    queryKey: targetKeys.byTeam(params),
    queryFn: ({ signal }) => getTeamAchievement(params, signal),
    meta: { dataId: "TGT-003" },
  });
}

/** TGT-002 · One person's targets for the month, with their history. */
export function personTargetsQueryOptions(userId: string, month: string) {
  return queryOptions({
    queryKey: targetKeys.person(userId, month),
    queryFn: ({ signal }) => getPersonTargets(userId, month, signal),
    meta: { dataId: "TGT-002" },
  });
}
