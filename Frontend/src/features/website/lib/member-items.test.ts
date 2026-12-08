import { describe, expect, it } from "vitest";

import { siteItemListResponseSchema } from "@/features/website/api/website.schemas";
import { seedWebsite } from "@/mocks/data/website";

import { itemsOfKind, twoDigits } from "./member-items";

describe("[SITE-004] The website's sections, in the admin's order", () => {
  it("keeps one kind and sorts it by position", () => {
    const items = siteItemListResponseSchema.parse({ data: seedWebsite().items });
    const products = itemsOfKind(items, "product");
    expect(products.length).toBeGreaterThan(1);
    expect(products.every((item) => item.kind === "product")).toBe(true);
    const positions = products.map((item) => item.position);
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
  });

  it("counts with two digits", () => {
    expect(twoDigits(1)).toBe("01");
    expect(twoDigits(12)).toBe("12");
  });
});
