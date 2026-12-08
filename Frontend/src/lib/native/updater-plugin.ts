import { registerPlugin, type PluginListenerHandle } from "@capacitor/core";

/**
 * APP-017 · The Android app's updater (`mobile/android/…/updates/UpdaterPlugin.kt`). Answers are
 * `unknown` until `features/app-update/native` checks them with Zod. An app before 0.1.4 has no
 * updater: its calls reject with Capacitor's `UNIMPLEMENTED`. Not called in a browser.
 */
export interface PolysilUpdaterPlugin {
  getVersion(): Promise<unknown>;
  canInstall(): Promise<unknown>;
  openInstallSettings(): Promise<void>;
  install(options: {
    readonly url: string;
    readonly sha256: string;
    readonly versionCode: number;
  }): Promise<unknown>;
  addListener(
    eventName: "progress" | "installResult",
    listener: (event: unknown) => void,
  ): Promise<PluginListenerHandle>;
}

export const PolysilUpdater = registerPlugin<PolysilUpdaterPlugin>("PolysilUpdater");
