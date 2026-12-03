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

  it("mocks only a partner's own stock and invoices in partial mode, until BE-046 ships", () => {
    const unbuilt = paths(unbuiltHandlers);
    expect(unbuilt.length).toBeGreaterThan(0);
    for (const path of unbuilt) {
      expect(path.includes("/partner-stock") || path.includes("/partner-invoices"), path).toBe(
        true,
      );
    }
  });
});
