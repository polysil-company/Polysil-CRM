import { queryOptions } from "@tanstack/react-query";

import { getInstalledApp } from "@/features/app-update/native/updater-bridge";
import { isApiError } from "@/lib/api/errors";

import { getLatestRelease } from "./app-update.api";

export const appUpdateKeys = {
  all: ["app-update"] as const,
  installed: () => [...appUpdateKeys.all, "installed"] as const,
  latest: (versionCode: number | null) => [...appUpdateKeys.all, "latest", versionCode] as const,
};

/** APP-017 · The installed app's version. It can't change while the app runs. */
export function installedAppQueryOptions() {
  return queryOptions({
    queryKey: appUpdateKeys.installed(),
    queryFn: getInstalledApp,
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
    retry: false,
    meta: { dataId: "APP-017" },
  });
}

/**
 * APP-017 · The latest release, checked once per launch (the client's choice, 3 Dec 2026): never
 * refetched on focus or on a timer. Updates are rare. FS-101: the app carries on whatever goes
 * wrong; a dropped connection is tried once more, but `503 releases_unavailable` (Retry-After 60)
 * and `429` are not, as the backend asks.
 */
export function latestReleaseQueryOptions(versionCode: number | null) {
  return queryOptions({
    queryKey: appUpdateKeys.latest(versionCode),
    queryFn: ({ signal }) => getLatestRelease(versionCode, signal),
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: (failures, error) =>
      failures < 1 && isApiError(error) && (error.kind === "network" || error.kind === "timeout"),
    meta: { dataId: "APP-017" },
  });
}
