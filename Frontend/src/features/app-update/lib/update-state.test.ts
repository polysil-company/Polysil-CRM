import { describe, expect, it } from "vitest";

import type { LatestRelease } from "@/features/app-update/api/app-update.schemas";

import { updateStateOf } from "./update-state";

const release: LatestRelease = {
  versionCode: 6,
  versionName: "0.1.5",
  apkUrl: "https://example.com/app.apk",
  sha256: "a".repeat(64),
  sizeBytes: 1000,
  notes: null,
  publishedAt: "2026-12-03T10:00:00+05:30",
  minVersionCode: 0,
};
const app = { versionCode: 5, versionName: "0.1.4", updater: true };

describe("[APP-017] updateStateOf", () => {
  it("offers a newer release, optional while the app is at or above the minimum", () => {
    expect(updateStateOf(app, release)).toEqual({
      kind: "available",
      release,
      required: false,
      legacy: false,
    });
  });

  it("requires it when the app is below the release's minimum", () => {
    const state = updateStateOf(app, { ...release, minVersionCode: 6 });
    expect(state.kind === "available" && state.required).toBe(true);
  });

  it("offers nothing when the app is current, or no release is out, or before the check", () => {
    expect(updateStateOf({ ...app, versionCode: 6 }, release).kind).toBe("none");
    expect(updateStateOf(app, null).kind).toBe("none");
    expect(updateStateOf(undefined, release).kind).toBe("none");
    expect(updateStateOf(app, undefined).kind).toBe("none");
  });

  it("takes an app with no updater for 0.1.3, downloaded through the browser", () => {
    const legacy = { versionCode: null, versionName: null, updater: false };
    const state = updateStateOf(legacy, { ...release, minVersionCode: 5 });
    expect(state).toEqual({
      kind: "available",
      release: { ...release, minVersionCode: 5 },
      required: true,
      legacy: true,
    });
  });
});
