import { describe, expect, it } from "vitest";

import { handlers, unbuiltHandlers } from "./index";

function paths(list: typeof handlers): string[] {
  return list.map((handler) => String(handler.info.path));
}

describe("[APP-004] mock handler sets", () => {
  it("leaves every connected module to the real API in partial mode", () => {
    for (const fragment of [
      "/auth/",
      "/leads",
      "/lookups/",
      "/dashboard/",
      "/notifications",
      "/conversations",
      "/staff-directory",
    ]) {
      expect(
        paths(unbuiltHandlers).some((path) => path.includes(fragment)),
        fragment,
      ).toBe(false);
      expect(
        paths(handlers).some((path) => path.includes(fragment)),
        fragment,
      ).toBe(true);
    }
  });

  it("mocks only a partner's own books, the app's update check and the website in partial mode, until BE-046, BE-048 and BE-049…051 ship", () => {
    const unbuilt = paths(unbuiltHandlers);
    expect(unbuilt.length).toBeGreaterThan(0);
    for (const path of unbuilt) {
      const allowed = [
        "/partner-stock",
        "/partner-invoices",
        "/app/android/latest",
        // SITE-001 … SITE-012: the website's content, and the farmer's new requests from it.
        "/public/site",
        "/portal/site",
        "/portal/profile",
        "/portal/complaints",
        "/portal/enquiries",
        "/portal/feedback",
        "/website/",
      ];
      expect(
        allowed.some((fragment) => path.includes(fragment)),
        path,
      ).toBe(true);
    }
  });
});
