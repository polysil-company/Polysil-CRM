import type { SiteItem, SiteItemKind } from "@/features/website/api/website.schemas";

/** SITE-004 · One section's items, in the order the admin set. */
export function itemsOfKind(items: readonly SiteItem[], kind: SiteItemKind): SiteItem[] {
  return items.filter((item) => item.kind === kind).sort((a, b) => a.position - b.position);
}

/** "01", "02"…: the numbers the website counts items with. */
export function twoDigits(value: number): string {
  return String(value).padStart(2, "0");
}
