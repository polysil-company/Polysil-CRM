import { http, HttpResponse } from "msw";

import type { ReleaseWire } from "@/features/app-update/api/app-update.schemas";
import { buildApiUrl } from "@/lib/api/url";

import { applyScenario } from "./scenario";

/**
 * APP-017 · `GET /app/android/latest` (BE-048), until the backend serves it. A version newer than
 * any built so far, optional, so the banner can be seen inside the app against mocks.
 */
export const MOCK_RELEASE: ReleaseWire = {
  version_code: 6,
  version_name: "0.1.5",
  apk_url:
    "https://github.com/polysil-company/Polysil-CRM/releases/download/android-v0.1.5/polysil-tracking-0.1.5-staging.apk",
  sha256: "0".repeat(64),
  size_bytes: 9_437_184,
  notes: "Download Excel works in the app, and the app tells you when an update is out.",
  published_at: "2026-12-03T10:00:00+05:30",
  min_version_code: 0,
};

export const appUpdateHandlers = [
  http.get(buildApiUrl("/app/android/latest"), async () => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    return HttpResponse.json({ data: MOCK_RELEASE });
  }),
];
