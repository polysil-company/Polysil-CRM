"use client";

import { Image01Icon } from "@hugeicons/core-free-icons";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { Icon } from "@/components/ui/icon";
import { marketingKeys } from "@/features/marketing/api/marketing.queries";
import type { Material } from "@/features/marketing/api/marketing.schemas";
import { createLogger } from "@/lib/logger";
import { cn } from "@/lib/utils";

const log = createLogger({
  file: "features/marketing/components/material-picture.tsx",
  dataId: "MKT-007",
});

const SIZES = {
  sm: "size-12",
  md: "size-20",
} as const;

/**
 * MKT-007 · An item's picture (FS-100): the thumbnail, opening the full picture in a new tab,
 * or a placeholder when it has none. The links are signed for about an hour; when one fails to
 * load — expired, or the phone's clock drifted past `image_expires_at` — the catalogue is fetched
 * again for fresh links, once, and the placeholder shows if the new one fails too.
 */
export function MaterialPicture({
  material,
  size = "md",
}: {
  material: Pick<Material, "id" | "name" | "picture">;
  size?: keyof typeof SIZES;
}): React.JSX.Element {
  const queryClient = useQueryClient();
  const [failed, setFailed] = useState<string | null>(null);
  // One refetch per picture on screen: a store that can't serve the file mustn't loop.
  const [refetched, setRefetched] = useState(false);
  const picture = material.picture;
  const box = cn(
    "flex shrink-0 items-center justify-center overflow-hidden rounded-lg border border-border bg-muted",
    SIZES[size],
  );

  if (picture === null || failed === picture.thumbUrl) {
    return (
      <span className={box}>
        <Icon icon={Image01Icon} className="text-muted-foreground" />
        <span className="sr-only">
          {picture === null ? "No picture" : "The picture couldn't be loaded"}
        </span>
      </span>
    );
  }

  return (
    <a
      href={picture.url}
      target="_blank"
      rel="noopener noreferrer"
      className={cn(box, "press-scale focus-visible:ring-2 focus-visible:ring-ring")}
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- an hour-long signed link from the file store; next/image would cache it past expiry */}
      <img
        src={picture.thumbUrl}
        alt={material.name}
        loading="lazy"
        className="size-full object-cover"
        onError={() => {
          setFailed(picture.thumbUrl);
          if (refetched) {
            log.warn("handlePictureError", "A fresh picture link failed too", {
              context: { materialId: material.id },
            });
            return;
          }
          setRefetched(true);
          log.info("handlePictureError", "A picture link failed; fetching fresh links", {
            context: { materialId: material.id },
          });
          // Fresh links for every item; a link that fails again stays a placeholder.
          void queryClient.invalidateQueries({ queryKey: [...marketingKeys.all, "materials"] });
        }}
      />
    </a>
  );
}
