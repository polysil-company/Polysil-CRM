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
      // CHNL-009 … CHNL-011 · Served since BE-046.
      "/partner-stock",
      "/partner-invoices",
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

  it("mocks only the app's update check in partial mode, until BE-048 ships", () => {
    const unbuilt = paths(unbuiltHandlers);
    expect(unbuilt.length).toBeGreaterThan(0);
    for (const path of unbuilt) {
      const allowed = ["/app/android/latest"];
      expect(
        allowed.some((fragment) => path.includes(fragment)),
        path,
      ).toBe(true);
    }
  });
});
