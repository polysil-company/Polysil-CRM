"use client";

import { ArrowLeft01Icon, ArrowRight01Icon } from "@hugeicons/core-free-icons";
import Image from "next/image";
import { useState } from "react";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Icon } from "@/components/ui/icon";
import type { SiteMedia } from "@/features/website/api/website.schemas";
import { cn } from "@/lib/utils";

import { isOptimisable } from "./site-image";

export interface LightboxProps {
  /** The album's name, read as the dialog's title. */
  title: string;
  photos: readonly SiteMedia[];
  /** The photo open, or null when the lightbox is closed. */
  index: number | null;
  onIndexChange: (index: number | null) => void;
}

/**
 * SITE-004 · A photo at full size, with the album's other photos a tap or an arrow key away.
 * On a phone it fills the bottom sheet; on a desktop a wide dialog. The picture keeps its own
 * shape (contain), so a certificate is never cropped.
 */
export function Lightbox({
  title,
  photos,
  index,
  onIndexChange,
}: LightboxProps): React.JSX.Element {
  const photo = index === null ? null : (photos[index] ?? null);
  const count = photos.length;
  const step = (delta: number): void => {
    if (index === null || count === 0) return;
    onIndexChange((index + delta + count) % count);
  };

  return (
    <Dialog
      open={photo !== null}
      onOpenChange={(open) => {
        if (!open) onIndexChange(null);
      }}
    >
      <DialogContent
        size="lg"
        className="sm:max-w-5xl"
        onKeyDown={(event) => {
          if (event.key === "ArrowRight") step(1);
          if (event.key === "ArrowLeft") step(-1);
        }}
      >
        <div className="flex flex-col gap-3 p-4 pt-12 sm:p-5 sm:pt-12">
          <DialogTitle className="sr-only">{title}</DialogTitle>
          <div className="relative h-[60dvh] w-full overflow-hidden rounded-lg bg-muted">
            {photo === null ? null : (
              <Image
                src={photo.url}
                alt={photo.alt ?? title}
                fill
                sizes="(min-width: 1024px) 64rem, 100vw"
                unoptimized={!isOptimisable(photo.url)}
                className="object-contain"
              />
            )}
          </div>
          <div className="flex items-center justify-between gap-3">
            <DialogDescription
              className="text-sm text-muted-foreground tabular-nums"
              aria-live="polite"
            >
              {title} · {index === null ? 0 : index + 1} of {count}
            </DialogDescription>
            {count > 1 ? (
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="icon-md"
                  aria-label="Previous photo"
                  onClick={() => {
                    step(-1);
                  }}
                >
                  <Icon icon={ArrowLeft01Icon} />
                </Button>
                <Button
                  variant="outline"
                  size="icon-md"
                  aria-label="Next photo"
                  onClick={() => {
                    step(1);
                  }}
                >
                  <Icon icon={ArrowRight01Icon} />
                </Button>
              </div>
            ) : null}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** Opens the lightbox at a photo; keeps which one is open. */
export function useLightbox(): {
  readonly index: number | null;
  readonly setIndex: (index: number | null) => void;
} {
  const [index, setIndex] = useState<number | null>(null);
  return { index, setIndex };
}

/**
 * SITE-004 · A strip of photos that open in the lightbox. Shows `limit` and a "+N" on the last
 * one when there are more.
 */
export function PhotoGrid({
  title,
  photos,
  limit = 6,
  columns = "grid-cols-2 sm:grid-cols-3",
  className,
}: {
  title: string;
  photos: readonly SiteMedia[];
  limit?: number;
  columns?: string;
  className?: string;
}): React.JSX.Element | null {
  const lightbox = useLightbox();
  if (photos.length === 0) return null;
  const shown = photos.slice(0, limit);
  const hidden = photos.length - shown.length;
  return (
    <>
      <ul
        aria-label={`Photos of ${title}`}
        className={cn("grid gap-2 sm:gap-3", columns, className)}
      >
        {shown.map((photo, index) => {
          const more = hidden > 0 && index === shown.length - 1;
          return (
            <li key={photo.id}>
              <button
                type="button"
                aria-label={
                  more
                    ? `See all ${String(photos.length)} photos of ${title}`
                    : `Open photo ${String(index + 1)} of ${title}`
                }
                className="group relative block aspect-4/3 w-full overflow-hidden rounded-lg bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                onClick={() => {
                  lightbox.setIndex(index);
                }}
              >
                <Image
                  src={photo.url}
                  alt=""
                  fill
                  sizes="(min-width: 1024px) 20rem, 50vw"
                  unoptimized={!isOptimisable(photo.url)}
                  className="object-cover transition-transform duration-slow ease-out group-hover:scale-105 motion-reduce:transition-none"
                />
                {more ? (
                  <span className="absolute inset-0 flex items-center justify-center bg-foreground/60 text-lg font-semibold text-background tabular-nums">
                    +{hidden}
                  </span>
                ) : null}
              </button>
            </li>
          );
        })}
      </ul>
      <Lightbox
        title={title}
        photos={photos}
        index={lightbox.index}
        onIndexChange={lightbox.setIndex}
      />
    </>
  );
}
