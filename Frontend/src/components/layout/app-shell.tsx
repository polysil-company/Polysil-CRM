"use client";

import { useState } from "react";
import type * as React from "react";

import { DeviceTokenOnLaunch } from "@/features/tracking/components/device-token-on-launch";
import { useKeyboardShortcut } from "@/hooks/use-keyboard-shortcut";

import { AppHeader } from "./app-header";
import { AppSidebar } from "./app-sidebar";
import { CommandMenu } from "./command-menu";
import { CommandMenuContext } from "./command-menu-context";
import { RouteGuard } from "./route-guard";

/**
 * APP-001 · The signed-in application frame: sidebar on the canvas, content in
 * an inset panel. The sidebar and header carry view-transition names so they
 * stay still while pages slide underneath.
 */
export function AppShell({ children }: { children: React.ReactNode }): React.JSX.Element {
  const [commandOpen, setCommandOpen] = useState(false);

  useKeyboardShortcut({ key: "k", mod: true, allowInEditable: true }, () => {
    setCommandOpen((open) => !open);
  });
  useKeyboardShortcut({ key: "/" }, () => {
    setCommandOpen(true);
  });

  const commandMenu = {
    open: () => {
      setCommandOpen(true);
    },
  };

  return (
    <CommandMenuContext value={commandMenu}>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:layer-toast focus:rounded-md focus:bg-popover focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-foreground focus:shadow-md"
      >
        Skip to content
      </a>
      <div className="flex h-dvh overflow-hidden bg-background">
        {/* Width is the one animated layout property: a single element, 200ms, so the panel follows the rail. */}
        <AppSidebar className="hidden w-sidebar shrink-0 transition-[width] duration-base ease-in-out vt-app-sidebar motion-reduce:transition-none lg:flex sidebar-collapsed:w-sidebar-rail" />
        <div className="flex min-w-0 flex-1 flex-col lg:py-2 lg:pr-2">
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-panel text-panel-foreground lg:rounded-2xl lg:shadow-panel">
            <AppHeader className="vt-app-header" />
            {/* `relative` makes the scroller the containing block of absolutely placed children,
                such as `sr-only` labels: without it they are placed against <body>, escape the
                scroller's clipping and stretch the page below the shell (blank overscroll). */}
            <main
              id="main-content"
              tabIndex={-1}
              className="relative min-h-0 flex-1 scrollbar-thin overflow-y-auto overscroll-y-none outline-none"
            >
              <RouteGuard>{children}</RouteGuard>
            </main>
          </div>
        </div>
      </div>
      <CommandMenu open={commandOpen} onOpenChange={setCommandOpen} />
      <DeviceTokenOnLaunch />
    </CommandMenuContext>
  );
}
