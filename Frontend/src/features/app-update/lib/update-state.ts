import type { LatestRelease } from "@/features/app-update/api/app-update.schemas";
import type { InstalledApp } from "@/features/app-update/native/updater-bridge";

/**
 * APP-017 · An app before 0.1.4 can't say its version (it has no updater). 0.1.3 was versionCode 4,
 * so it stands in for all of them: any newer release is offered.
 */
export const LEGACY_VERSION_CODE = 4;

export type UpdateState =
  | { readonly kind: "none" }
  | {
      readonly kind: "available";
      readonly release: LatestRelease;
      /** Below the release's minimum: the app may not be used until it updates. */
      readonly required: boolean;
      /** An app before 0.1.4: the APK is downloaded in the phone's browser instead. */
      readonly legacy: boolean;
    };

const NONE: UpdateState = { kind: "none" };

/** Whether a newer release is out for this app, and whether it must be installed. */
export function updateStateOf(
  installed: InstalledApp | undefined,
  release: LatestRelease | null | undefined,
): UpdateState {
  if (installed === undefined || release === undefined || release === null) return NONE;
  const current = installed.versionCode ?? LEGACY_VERSION_CODE;
  if (release.versionCode <= current) return NONE;
  return {
    kind: "available",
    release,
    required: current < release.minVersionCode,
    legacy: !installed.updater,
  };
}
