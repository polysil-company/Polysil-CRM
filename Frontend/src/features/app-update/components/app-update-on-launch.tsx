"use client";

import { Download04Icon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Icon } from "@/components/ui/icon";
import { hideUpdateBanner, useAppUpdate } from "@/features/app-update/hooks/use-app-update";
import { APP_NAME } from "@/lib/brand";

import { InstallControls } from "./install-controls";

/**
 * APP-017 · Inside the Android app, once per launch: a banner when a newer version is out, which
 * "Later" hides until the next launch (the menu and the bell bring it back). A required update
 * instead covers the app with "Update to continue", except during a duty, when the banner stays
 * up and the install waits for the duty to end. Renders nothing in a browser.
 */
export function AppUpdateOnLaunch(): React.JSX.Element | null {
  const update = useAppUpdate();
  const { state } = update;
  if (state.kind !== "available") return null;
  const { release } = state;

  if (state.required && !update.onDuty) {
    return (
      <Dialog open disablePointerDismissal onOpenChange={() => undefined}>
        <DialogContent showCloseButton={false} size="sm">
          <DialogHeader>
            <DialogTitle>Update to continue</DialogTitle>
            <DialogDescription>
              Version {release.versionName} of {APP_NAME} is required. Install it to keep using the
              app.
            </DialogDescription>
          </DialogHeader>
          <DialogBody className="flex flex-col gap-3 pb-5">
            {release.notes === null ? null : (
              <p className="text-sm text-foreground">{release.notes}</p>
            )}
            <InstallControls update={update} available={state} />
          </DialogBody>
        </DialogContent>
      </Dialog>
    );
  }

  if (update.bannerHidden && !state.required) return null;

  return (
    <section
      aria-label="App update"
      className="fixed inset-x-3 bottom-3 layer-toast flex flex-col gap-3 rounded-xl border border-border bg-popover p-4 safe-bottom text-popover-foreground shadow-lg"
    >
      <div className="flex items-start gap-3">
        <Icon icon={Download04Icon} className="mt-0.5 size-5 shrink-0 text-primary" />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h2 className="text-sm font-semibold">
            {state.required
              ? `Version ${release.versionName} is required`
              : `Version ${release.versionName} is ready`}
          </h2>
          {release.notes === null ? null : (
            <p className="text-sm text-muted-foreground">{release.notes}</p>
          )}
        </div>
        {state.required ? null : (
          <Button variant="ghost" size="xs" onClick={hideUpdateBanner}>
            Later
          </Button>
        )}
      </div>
      <InstallControls update={update} available={state} />
    </section>
  );
}
