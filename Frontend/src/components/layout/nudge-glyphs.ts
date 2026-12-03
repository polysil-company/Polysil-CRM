import { DiscountTag01Icon, GiftIcon } from "@hugeicons/core-free-icons";

import type { IconGlyph } from "@/components/ui/icon";

/**
 * APP-014 · The Schemes and Rewards icons, with their parts named so `nudge-gift` and
 * `nudge-tag` (tokens.css) can move them: the gift's lid and bow lift and it turns red and gold;
 * the tag swings on its hole. Same Hugeicons glyphs, same size and stroke as the rest.
 */
export type NudgeKind = "gift" | "tag";

function withParts(glyph: IconGlyph, partOf: (index: number) => string): IconGlyph {
  return glyph.map(([tag, attributes], index) => [
    tag,
    { ...attributes, className: `nudge-part-${partOf(index)}` },
  ]);
}

/** GiftIcon: 0 the box, 1 the lid, 2 and 3 the bow, 4 the ribbon down the box. */
const GIFT = withParts(GiftIcon, (index) =>
  index === 1 ? "lid" : index === 2 || index === 3 ? "bow" : index === 4 ? "ribbon" : "box",
);

/** DiscountTag01Icon: 0 the tag, 1 its hole, 2 to 4 the per cent sign. */
const TAG = withParts(DiscountTag01Icon, (index) =>
  index === 0 ? "tag" : index === 1 ? "hole" : "mark",
);

export const NUDGE_GLYPHS: Readonly<Record<NudgeKind, IconGlyph>> = { gift: GIFT, tag: TAG };

export const NUDGE_ICON_CLASSES: Readonly<Record<NudgeKind, string>> = {
  gift: "nudge-gift",
  tag: "nudge-tag",
};
