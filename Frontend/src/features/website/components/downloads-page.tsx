"use client";

import { Download04Icon, File01Icon, Pdf01Icon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Icon } from "@/components/ui/icon";
import { DOWNLOAD_CATEGORIES, type SiteItem } from "@/features/website/api/website.schemas";
import { itemsOfKind } from "@/features/website/lib/member-items";
import { DOWNLOAD_CATEGORY_LABELS } from "@/features/website/lib/site-sections";
import { formatFileSize } from "@/lib/format";

import { MemberPage, MemberSection } from "./member-page";

/**
 * SITE-004 · "Downloads": files grouped by the client's categories (company profile, brochures,
 * pamphlets, marketing materials, crop details…), each with its size so a farmer on mobile data
 * knows what they are fetching.
 */
export function DownloadsPage(): React.JSX.Element {
  return (
    <MemberPage page="downloads" kinds={["download"]}>
      {(site) => {
        const downloads = itemsOfKind(site.items, "download");
        const groups = DOWNLOAD_CATEGORIES.map((category) => ({
          category,
          files: downloads.filter((item) => categoryOf(item) === category),
        })).filter((group) => group.files.length > 0);
        return groups.map(({ category, files }) => (
          <MemberSection
            key={category}
            id={`downloads-${category}`}
            index={null}
            overline="Downloads"
            title={DOWNLOAD_CATEGORY_LABELS[category]}
          >
            <ul className="grid gap-3 md:grid-cols-2">
              {files.map((item) => (
                <DownloadRow key={item.id} item={item} />
              ))}
            </ul>
          </MemberSection>
        ));
      }}
    </MemberPage>
  );
}

/** An item's category; anything unknown counts as "Others". */
function categoryOf(item: SiteItem): (typeof DOWNLOAD_CATEGORIES)[number] {
  return DOWNLOAD_CATEGORIES.find((category) => category === item.subtitle) ?? "other";
}

function DownloadRow({ item }: { item: SiteItem }): React.JSX.Element | null {
  const file = item.media[0];
  if (file === undefined) return null;
  const pdf = file.contentType === "application/pdf";
  return (
    <li>
      <a
        href={file.url}
        target="_blank"
        rel="noopener noreferrer"
        download={file.name}
        className="group flex items-center gap-4 rounded-xl border border-border bg-card p-4 text-card-foreground transition-[border-color,box-shadow] duration-fast ease-out hover:border-primary hover:shadow-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <span className="flex size-control-lg shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary-soft-foreground">
          <Icon icon={pdf ? Pdf01Icon : File01Icon} size="lg" />
        </span>
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-sm font-semibold wrap-break-word">{item.title}</span>
          {item.body === null || item.body === "" ? null : (
            <span className="line-clamp-2 text-xs text-muted-foreground">{item.body}</span>
          )}
          <span className="font-mono text-2xs text-subtle-foreground uppercase tabular-nums">
            {pdf ? "PDF" : (file.contentType.split("/")[1] ?? "File")} ·{" "}
            {formatFileSize(file.sizeBytes)}
          </span>
        </span>
        <Icon
          icon={Download04Icon}
          className="text-muted-foreground transition-colors duration-fast ease-out group-hover:text-primary"
        />
        <span className="sr-only">(downloads, or opens in a new tab)</span>
      </a>
    </li>
  );
}
