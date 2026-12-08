import Image from "next/image";
import type * as React from "react";

import type { SiteMedia } from "@/features/website/api/website.schemas";
import { IMAGE_SHAPES, type ImageShape } from "@/features/website/lib/site-sections";
import { clientEnv } from "@/lib/env/client";
import { cn } from "@/lib/utils";

/**
 * Whether Next.js may optimise this picture: only from the website's media host
 * (NEXT_PUBLIC_SITE_MEDIA_ORIGIN, allowed in next.config.ts). Mock uploads (`blob:`) and the
 * sample artwork (SVG) are shown as they are.
 */
export function isOptimisable(url: string): boolean {
  const origin = clientEnv.siteMediaOrigin;
  return origin !== null && url.startsWith(`${origin}/`) && !url.endsWith(".svg");
}

export interface SiteImageProps {
  /** Null shows a quiet drip-line placeholder of the same shape. */
  media: SiteMedia | null;
  shape: ImageShape;
  /** What the picture shows. Empty for a decorative one, read beside its own caption. */
  alt: string;
  /** The `sizes` attribute: how wide the picture is drawn at each screen width. */
  sizes: string;
  /** Above the fold on the first page a visitor sees: the hero. */
  priority?: boolean;
  className?: string;
  /** Classes for the picture itself, e.g. a hover zoom from a parent group. */
  imageClassName?: string;
}

/**
 * SITE-001, SITE-004 · A website picture at its section's shape (3:4, 4:3, A4, square). The frame
 * keeps its shape before the picture loads, so nothing jumps; the picture covers it.
 */
export function SiteImage({
  media,
  shape,
  alt,
  sizes,
  priority = false,
  className,
  imageClassName,
}: SiteImageProps): React.JSX.Element {
  const frame = cn(
    "relative isolate overflow-hidden bg-muted",
    IMAGE_SHAPES[shape].aspectClass,
    className,
  );

  if (media === null) {
    return (
      <div className={frame}>
        <ImagePlaceholder />
      </div>
    );
  }

  return (
    <div className={frame}>
      <Image
        src={media.url}
        alt={alt}
        fill
        sizes={sizes}
        priority={priority}
        unoptimized={!isOptimisable(media.url)}
        className={cn("object-cover", imageClassName)}
      />
    </div>
  );
}

/** Laterals and emitters, quietly, where a picture hasn't been added yet. */
function ImagePlaceholder(): React.JSX.Element {
  const rows = [20, 40, 60, 80];
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      className="absolute inset-0 size-full text-border-strong"
    >
      {rows.map((y) => (
        <g key={y}>
          <line x1={0} x2={100} y1={y} y2={y} stroke="currentColor" strokeWidth={0.6} />
          {[10, 30, 50, 70, 90].map((x) => (
            <circle key={x} cx={x + (y % 40 === 0 ? 0 : 10)} cy={y} r={1.2} fill="currentColor" />
          ))}
        </g>
      ))}
    </svg>
  );
}
