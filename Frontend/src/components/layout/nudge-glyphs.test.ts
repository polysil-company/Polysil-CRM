import { DiscountTag01Icon, GiftIcon } from "@hugeicons/core-free-icons";
import { describe, expect, it } from "vitest";

import { NUDGE_GLYPHS } from "./nudge-glyphs";

function partsOf(glyph: (typeof NUDGE_GLYPHS)["gift"]): unknown[] {
  return glyph.map(([, attributes]) => attributes.className);
}

describe("[APP-014] nudge glyphs", () => {
  it("names the gift's box, lid, bow and ribbon, keeping its shapes", () => {
    expect(partsOf(NUDGE_GLYPHS.gift)).toEqual([
      "nudge-part-box",
      "nudge-part-lid",
      "nudge-part-bow",
      "nudge-part-bow",
      "nudge-part-ribbon",
    ]);
    expect(NUDGE_GLYPHS.gift.map(([tag]) => tag)).toEqual(GiftIcon.map(([tag]) => tag));
  });

  it("names the tag, its hole and the per cent sign", () => {
    expect(partsOf(NUDGE_GLYPHS.tag)).toEqual([
      "nudge-part-tag",
      "nudge-part-hole",
      "nudge-part-mark",
      "nudge-part-mark",
      "nudge-part-mark",
    ]);
    expect(NUDGE_GLYPHS.tag).toHaveLength(DiscountTag01Icon.length);
  });
});
