import { apiRequest } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  achievementSchema,
  personTargetsSchema,
  teamAchievementSchema,
  type Achievement,
  type AchievementParams,
  type PersonTargets,
  type SetTargetsRequest,
  type TeamAchievement,
} from "./targets.schemas";

const log = createLogger({ file: "features/targets/api/targets.api.ts", dataId: "TGT-001" });

/** The month, and a team and roles only when asked for: the backend reads none as everyone. */
function achievementQuery(params: AchievementParams): Record<string, string | undefined> {
  return {
    month: params.month,
    team_of: params.teamOf ?? undefined,
    roles: params.roles.length === 0 ? undefined : params.roles.join(","),
  };
}

/**
 * TGT-001 · GET /targets/achievement: you and everyone below you, with or without a target.
 * TGT-003 · Narrowed to a team (`team_of`) or roles (FS-107).
 */
export function getAchievement(
  params: AchievementParams,
  signal?: AbortSignal,
): Promise<Achievement> {
  return apiRequest({
    dataId: params.teamOf === null && params.roles.length === 0 ? "TGT-001" : "TGT-003",
    logger: log,
    fn: "getAchievement",
    path: "/targets/achievement",
    query: achievementQuery(params),
    schema: achievementSchema,
    signal,
  });
}

/**
 * TGT-003 · GET /targets/achievement?group_by=team (FS-107): your own row, a row per direct
 * report's team, and the others. Staff only.
 */
export function getTeamAchievement(
  params: AchievementParams,
  signal?: AbortSignal,
): Promise<TeamAchievement> {
  return apiRequest({
    dataId: "TGT-003",
    logger: log,
    fn: "getTeamAchievement",
    path: "/targets/achievement",
    query: { ...achievementQuery(params), group_by: "team" },
    schema: teamAchievementSchema,
    signal,
  });
}

/** TGT-002 · GET /targets: one person's targets for the month, with who changed what. */
export function getPersonTargets(
  userId: string,
  month: string,
  signal?: AbortSignal,
): Promise<PersonTargets> {
  return apiRequest({
    dataId: "TGT-002",
    logger: log,
    fn: "getPersonTargets",
    path: "/targets",
    query: { user_id: userId, month },
    schema: personTargetsSchema,
    signal,
  });
}

/** TGT-002 · PUT /targets: the measures that change; the others keep their value. */
export function setTargets({
  body,
  idempotencyKey,
}: {
  body: SetTargetsRequest;
  idempotencyKey: string;
}): Promise<PersonTargets> {
  return apiRequest({
    dataId: "TGT-002",
    logger: log,
    fn: "setTargets",
    method: "PUT",
    path: "/targets",
    body,
    idempotencyKey,
    schema: personTargetsSchema,
  });
}
