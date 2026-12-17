"use client";

import type * as React from "react";

import { Button } from "@/components/ui/button";
import {
  allowInstalls,
  startInstall,
  type AppUpdate,
} from "@/features/app-update/hooks/use-app-update";
import type { UpdateState } from "@/features/app-update/lib/update-state";
import { formatFileSize } from "@/lib/format";

type Available = Extract<UpdateState, { kind: "available" }>;

/**
 * APP-017 · Install, and what happens next: Android's permission, the download, Android's own
 * "Update?" step, or what went wrong. Never during a duty: replacing the app stops the tracker.
 */
export function InstallControls({
  update,
  available,
}: {
  update: AppUpdate;
  available: Available;
}): React.JSX.Element {
  const { install, onDuty } = update;
  const size = formatFileSize(available.release.sizeBytes);

  if (onDuty) {
    return (
      <p className="text-sm text-muted-foreground">
        You&apos;re on duty. Install after your duty ends: the update restarts the app, which would
        stop your route.
      </p>
    );
  }

  const installButton = (label: string): React.JSX.Element => (
    <Button
      size="sm"
      onClick={() => {
        void startInstall(available);
      }}
    >
      {label}
    </Button>
  );

  switch (install.phase) {
    case "needs_permission":
      return (
        <div className="flex flex-col gap-2">
          <p role="status" className="text-sm text-muted-foreground">
            Android asks once: tap Open settings, switch on <strong>Allow from this source</strong>,
            then come back and tap Install.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              onClick={() => {
                void allowInstalls();
              }}
            >
              Open settings
            </Button>
            {installButton("Install")}
          </div>
        </div>
      );
    case "downloading":
      return (
        <Button
          size="sm"
          state="loading"
          progress={install.percent < 0 ? undefined : install.percent}
          loadingLabel={
            install.percent < 0 ? "Downloading…" : `Downloading ${String(install.percent)}%`
          }
        >
          Install
        </Button>
      );
    case "installing":
      return (
        <p role="status" className="text-sm text-muted-foreground">
          Installing. If Android asks, tap <strong>Update</strong>; the app restarts as the new
          version.
        </p>
      );
    case "failed":
      return (
        <div className="flex flex-col gap-2">
          <p role="alert" className="text-sm text-danger">
            {install.message}
          </p>
          <div>{installButton("Try again")}</div>
        </div>
      );
    case "idle":
      return (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {installButton(available.legacy ? "Download" : "Install")}
          <span className="text-xs text-muted-foreground">
            {available.legacy
              ? `${size}. Open the file once it downloads, and tap Update.`
              : `${size}, downloaded when you tap Install.`}
          </span>
        </div>
      );
  }
}
