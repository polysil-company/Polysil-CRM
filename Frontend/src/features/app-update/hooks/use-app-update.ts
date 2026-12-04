"use client";

import { useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import {
  installedAppQueryOptions,
  latestReleaseQueryOptions,
} from "@/features/app-update/api/app-update.queries";
import { updateStateOf, type UpdateState } from "@/features/app-update/lib/update-state";
import {
  canInstallUpdates,
  errorCodeOf,
  installUpdate,
  onInstallResult,
  onUpdateProgress,
  openInstallSettings,
  type InstalledApp,
} from "@/features/app-update/native/updater-bridge";
import { nativeStatusQueryOptions } from "@/features/tracking/api/native.queries";
import { useIsNativeApp } from "@/features/tracking/native/use-native-app";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/app-update/hooks/use-app-update.ts",
  dataId: "APP-017",
});

export type InstallPhase =
  | { readonly phase: "idle" }
  /** "Install unknown apps" is off for this app. */
  | { readonly phase: "needs_permission" }
  /** -1 while the size isn't known. */
  | { readonly phase: "downloading"; readonly percent: number }
  /** Android has the file: its own "Update?" step, then the app restarts as the new version. */
  | { readonly phase: "installing" }
  | { readonly phase: "failed"; readonly message: string };

interface Snapshot {
  readonly install: InstallPhase;
  /** "Later" hides the banner until the next launch, or until the menu or bell asks for it. */
  readonly bannerHidden: boolean;
}

const MESSAGES: Readonly<Record<string, string>> = {
  checksum_mismatch: "The download was damaged on the way. Try again.",
  not_an_upgrade:
    "That file isn't a newer version of this app, so it wasn't installed. Tell your administrator.",
  bad_release:
    "This update's details aren't valid, so it wasn't installed. Tell your administrator.",
  install_failed: "The update couldn't be downloaded. Check your connection and try again.",
};
const FALLBACK_MESSAGE = "The update couldn't be installed. Try again.";

let snapshot: Snapshot = { install: { phase: "idle" }, bannerHidden: false };
const subscribers = new Set<() => void>();
let listening = false;

function set(next: Partial<Snapshot>): void {
  snapshot = { ...snapshot, ...next };
  for (const notify of subscribers) notify();
}

function subscribe(notify: () => void): () => void {
  subscribers.add(notify);
  return () => {
    subscribers.delete(notify);
  };
}

function getSnapshot(): Snapshot {
  return snapshot;
}

/** The native events, heard once for the life of the page. */
async function listenOnce(): Promise<void> {
  if (listening) return;
  listening = true;
  await onUpdateProgress((percent) => {
    if (snapshot.install.phase === "downloading")
      set({ install: { phase: "downloading", percent } });
  });
  await onInstallResult((result) => {
    log.info("installResult", "Android answered the update", {
      context: { status: result.status },
    });
    switch (result.status) {
      case "confirming":
      case "installed":
        set({ install: { phase: "installing" } });
        return;
      case "cancelled":
        set({ install: { phase: "idle" } });
        return;
      case "failed":
        set({
          install: {
            phase: "failed",
            message: `Android couldn't install the update: ${result.message ?? "no reason given"}.`,
          },
        });
        return;
    }
  });
}

export function hideUpdateBanner(): void {
  set({ bannerHidden: true });
}

export function showUpdateBanner(): void {
  set({ bannerHidden: false });
}

/** Opens Android's "Install unknown apps" switch; the user comes back and taps Install again. */
export async function allowInstalls(): Promise<void> {
  await openInstallSettings();
  set({ install: { phase: "idle" } });
}

/**
 * Downloads and installs the release. The caller never offers it during a duty. An app before
 * 0.1.4 can't install itself: the phone's browser downloads the APK instead.
 */
export async function startInstall(
  state: Extract<UpdateState, { kind: "available" }>,
): Promise<void> {
  const { release } = state;
  if (state.legacy) {
    log.info("startInstall", "No updater in this app: the browser downloads the APK");
    window.location.assign(release.apkUrl);
    return;
  }
  try {
    if (!(await canInstallUpdates())) {
      set({ install: { phase: "needs_permission" } });
      return;
    }
    await listenOnce();
    set({ install: { phase: "downloading", percent: 0 } });
    await installUpdate({
      url: release.apkUrl,
      sha256: release.sha256,
      versionCode: release.versionCode,
    });
    set({ install: { phase: "installing" } });
  } catch (error: unknown) {
    const code = errorCodeOf(error);
    if (code === "needs_permission") {
      set({ install: { phase: "needs_permission" } });
      return;
    }
    log.error("startInstall", "The update didn't install", { error });
    set({
      install: {
        phase: "failed",
        message: (code === null ? undefined : MESSAGES[code]) ?? FALLBACK_MESSAGE,
      },
    });
  }
}

export interface AppUpdate {
  /** Inside the Android app; false in a browser, where nothing here shows. */
  readonly native: boolean;
  readonly installed: InstalledApp | undefined;
  readonly state: UpdateState;
  readonly onDuty: boolean;
  readonly install: InstallPhase;
  readonly bannerHidden: boolean;
}

/** APP-017 · Whether a newer app is out, checked once per launch, and how its install is going. */
export function useAppUpdate(): AppUpdate {
  const native = useIsNativeApp();
  const installed = useQuery({ ...installedAppQueryOptions(), enabled: native });
  const latest = useQuery({
    ...latestReleaseQueryOptions(installed.data?.versionCode ?? null),
    enabled: native && installed.data !== undefined,
  });
  const duty = useQuery({ ...nativeStatusQueryOptions(), enabled: native });
  const current = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);

  return {
    native,
    installed: installed.data,
    state: native ? updateStateOf(installed.data, latest.data) : { kind: "none" },
    onDuty: duty.data?.onDuty === true,
    install: current.install,
    bannerHidden: current.bannerHidden,
  };
}

/** Tests only: back to a fresh launch. */
export function resetAppUpdateForTests(): void {
  snapshot = { install: { phase: "idle" }, bannerHidden: false };
  listening = false;
}
