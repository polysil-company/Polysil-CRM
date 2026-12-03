import { apiRequest } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import { latestReleaseResponseSchema, type LatestRelease } from "./app-update.schemas";

const log = createLogger({ file: "features/app-update/api/app-update.api.ts", dataId: "APP-017" });

/**
 * APP-017 · The newest Android release for this site, and the oldest version still allowed. No
 * sign-in: a required update must show on the sign-in screen too. `versionCode` is the app's own,
 * for the backend's records only.
 */
export function getLatestRelease(
  versionCode: number | null,
  signal?: AbortSignal,
): Promise<LatestRelease | null> {
  return apiRequest({
    dataId: "APP-017",
    logger: log,
    fn: "getLatestRelease",
    path: "/app/android/latest",
    query: { version_code: versionCode === null ? undefined : String(versionCode) },
    auth: "none",
    schema: latestReleaseResponseSchema,
    signal,
  });
}
