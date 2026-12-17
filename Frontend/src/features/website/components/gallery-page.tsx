"use client";

import type * as React from "react";

import type { SiteItem } from "@/features/website/api/website.schemas";
import { itemsOfKind } from "@/features/website/lib/member-items";

import { PhotoGrid } from "./lightbox";
import { MemberPage, MemberSection } from "./member-page";
import { RichText } from "./rich-text";

/**
 * SITE-004 · "Gallery & CSR": each activity as an album (its name, when and where, a few words,
 * its photos), then Polysil's work for the community the same way.
 */
export function GalleryPage(): React.JSX.Element {
  return (
    <MemberPage page="gallery" kinds={["gallery", "csr"]}>
      {(site) => {
        const albums = itemsOfKind(site.items, "gallery");
        const csr = itemsOfKind(site.items, "csr");
        return (
          <>
            {albums.length === 0 ? null : (
              <MemberSection id="gallery" index={null} overline="Gallery" title="In the field">
                <Albums items={albums} />
              </MemberSection>
            )}
            {csr.length === 0 ? null : (
              <MemberSection id="csr" index={null} overline="CSR" title="For our community">
                <Albums items={csr} />
              </MemberSection>
            )}
          </>
        );
      }}
    </MemberPage>
  );
}

function Albums({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  return (
    <ul className="flex flex-col gap-12">
      {items.map((item) => (
        <li key={item.id} className="flex flex-col gap-4 border-t border-border pt-6">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:justify-between sm:gap-6">
            <h3 className="font-display text-lg font-semibold text-foreground font-stretch-semi-expanded">
              {item.title}
            </h3>
            <span className="shrink-0 font-mono text-xs text-muted-foreground tabular-nums">
              {item.subtitle === null ? "" : `${item.subtitle} · `}
              {item.media.length === 1 ? "1 photo" : `${String(item.media.length)} photos`}
            </span>
          </div>
          <RichText text={item.body} className="max-w-3xl text-sm text-muted-foreground" />
          <PhotoGrid
            title={item.title}
            photos={item.media}
            limit={8}
            columns="grid-cols-2 sm:grid-cols-3 lg:grid-cols-4"
          />
        </li>
      ))}
    </ul>
  );
}
