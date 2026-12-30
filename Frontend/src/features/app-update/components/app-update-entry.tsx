"use client";

import { Download04Icon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Icon } from "@/components/ui/icon";
import { showUpdateBanner, type AppUpdate } from "@/features/app-update/hooks/use-app-update";
import { APP_NAME } from "@/lib/brand";

/** APP-017 · "App version 0.1.4", for the user menu. */
export function describeInstalledVersion(update: AppUpdate): string | null {
  if (!update.native || update.installed === undefined) return null;
  return update.installed.versionName === null
    ? `${APP_NAME} app, before 0.1.4`
    : `${APP_NAME} app ${update.installed.versionName}`;
}

/**
 * APP-017 · The update in the notification panel: a row like a notification, which brings the
 * banner back. Shown while a newer version is out; installing it is the only way to clear it.
 */
export function AppUpdateBellItem({
  update,
  onOpen,
}: {
  update: AppUpdate;
  onOpen: () => void;
}): React.JSX.Element | null {
  const { state } = update;
  if (state.kind !== "available") return null;
  return (
    <button
      type="button"
      onClick={() => {
        showUpdateBanner();
        onOpen();
      }}
      className="flex w-full items-start gap-3 border-b border-border px-4 py-3 text-left transition-colors duration-fast ease-out outline-none hover:bg-accent focus-visible:bg-accent"
    >
      <Icon icon={Download04Icon} className="mt-0.5 size-4 shrink-0 text-primary" />
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-sm font-medium text-foreground">
          {state.required
            ? `App update ${state.release.versionName} is required`
            : `App update ${state.release.versionName} is ready`}
        </span>
        <span className="text-xs text-muted-foreground">Tap to install it.</span>
      </span>
    </button>
  );
}
