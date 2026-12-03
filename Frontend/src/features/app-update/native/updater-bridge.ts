import type { PluginListenerHandle } from "@capacitor/core";
import { z } from "zod";

import { PolysilUpdater } from "@/lib/native/updater-plugin";

/**
 * APP-017 · The update screens' handle on the native updater: every answer checked with Zod, as at
 * the API boundary. Only called inside the Android app.
 */

/** The installed app. `updater` is false before 0.1.4, which can't install an update itself. */
export interface InstalledApp {
  readonly versionCode: number | null;
  readonly versionName: string | null;
  readonly updater: boolean;
}

const versionSchema = z.object({
  versionCode: z.number().int().positive(),
  versionName: z.string(),
});
const allowedSchema = z.object({ allowed: z.boolean() });
const committedSchema = z.object({ status: z.literal("committed") });
const errorCodeSchema = z.object({ code: z.string() });

export const progressEventSchema = z.object({ percent: z.number().int().min(-1).max(100) });
export const installResultSchema = z.object({
  status: z.enum(["confirming", "installed", "cancelled", "failed"]),
  message: z.string().optional(),
});
export type InstallResult = z.output<typeof installResultSchema>;

/** Capacitor's code on a rejected call: ours (`needs_permission` …) or `UNIMPLEMENTED`. */
export function errorCodeOf(error: unknown): string | null {
  const parsed = errorCodeSchema.safeParse(error);
  return parsed.success ? parsed.data.code : null;
}

const LEGACY: InstalledApp = { versionCode: null, versionName: null, updater: false };

export async function getInstalledApp(): Promise<InstalledApp> {
  try {
    const version = versionSchema.parse(await PolysilUpdater.getVersion());
    return { versionCode: version.versionCode, versionName: version.versionName, updater: true };
  } catch (error: unknown) {
    if (errorCodeOf(error) === "UNIMPLEMENTED") return LEGACY;
    throw error;
  }
}

export async function canInstallUpdates(): Promise<boolean> {
  return allowedSchema.parse(await PolysilUpdater.canInstall()).allowed;
}

export function openInstallSettings(): Promise<void> {
  return PolysilUpdater.openInstallSettings();
}

export async function installUpdate(options: {
  readonly url: string;
  readonly sha256: string;
  readonly versionCode: number;
}): Promise<void> {
  committedSchema.parse(await PolysilUpdater.install(options));
}

export function onUpdateProgress(
  listener: (percent: number) => void,
): Promise<PluginListenerHandle> {
  return PolysilUpdater.addListener("progress", (event) => {
    const parsed = progressEventSchema.safeParse(event);
    if (parsed.success) listener(parsed.data.percent);
  });
}

export function onInstallResult(
  listener: (result: InstallResult) => void,
): Promise<PluginListenerHandle> {
  return PolysilUpdater.addListener("installResult", (event) => {
    const parsed = installResultSchema.safeParse(event);
    if (parsed.success) listener(parsed.data);
  });
}
