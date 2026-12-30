import { apiRequest } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import { latestReleaseResponseSchema, type LatestRelease } from "./app-update.schemas";

/** FS-101 · The backend answers from a cache at once; a launch never waits longer than this. */
const LATEST_TIMEOUT_MS = 5_000;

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
    timeoutMs: LATEST_TIMEOUT_MS,
    schema: latestReleaseResponseSchema,
    signal,
  });
}
