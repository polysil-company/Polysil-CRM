"use client";

import {
  ArrowLeft01Icon,
  ArrowRight01Icon,
  Delete02Icon,
  File01Icon,
  ImageUpload01Icon,
} from "@hugeicons/core-free-icons";
import { useId, useRef, useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Spinner } from "@/components/ui/spinner";
import { useUploadSiteMedia } from "@/features/website/api/website.mutations";
import type { SiteMedia } from "@/features/website/api/website.schemas";
import { SiteImage } from "@/features/website/components/site-image";
import {
  IMAGE_SHAPES,
  MEDIA_LIMITS,
  type SiteMediaRule,
} from "@/features/website/lib/site-sections";
import { toUserFacingError } from "@/lib/api/error-messages";
import { createRequestId } from "@/lib/api/request-id";
import { formatFileSize } from "@/lib/format";
import { createLogger } from "@/lib/logger";
import { cn } from "@/lib/utils";

const log = createLogger({
  file: "features/website/components/admin/media-field.tsx",
  dataId: "SITE-011",
});

/** How far a picture's shape may stray from its section's before the admin is warned. */
const RATIO_TOLERANCE = 0.08;

/**
 * Whether a picture is noticeably a different shape from the one it is shown at (so the website
 * will crop it). Null when its size isn't known (files, or the backend didn't say).
 */
export function shapeMismatch(media: SiteMedia, ratio: number): boolean | null {
  if (media.width === null || media.height === null || media.kind !== "image") return null;
  const actual = media.width / media.height;
  return Math.abs(actual - ratio) / ratio > RATIO_TOLERANCE;
}

/** Why a file can't be uploaded here, before it is sent; null when it can. */
export function fileRefusal(file: File, purpose: SiteMediaRule["purpose"]): string | null {
  const limits = MEDIA_LIMITS[purpose];
  if (!limits.types.some((type) => type === file.type)) {
    return `${file.name} isn't a ${limits.label.split(",")[0] ?? "supported file"}. Use ${limits.label}.`;
  }
  if (file.size > limits.maxBytes) {
    return `${file.name} is ${formatFileSize(file.size)}; the most is ${formatFileSize(limits.maxBytes)}.`;
  }
  return null;
}

export interface MediaFieldProps {
  /** The field's label, e.g. "Photos". */
  label: string;
  rule: SiteMediaRule;
  value: readonly SiteMedia[];
  onChange: (next: SiteMedia[]) => void;
  /** A message from validation or the backend. */
  error?: string | undefined;
  disabled?: boolean;
}

/**
 * SITE-011 · Pictures or a file for one item, in the shape the website shows them at. Says the
 * size to upload (3:4, 1200 × 1600 px…), previews each upload in that frame, warns when a picture
 * is a different shape and will be cropped, and lets the admin reorder and remove them. Files
 * upload one by one as they are chosen; the item keeps their ids.
 */
export function MediaField({
  label,
  rule,
  value,
  onChange,
  error,
  disabled = false,
}: MediaFieldProps): React.JSX.Element {
  const inputId = useId();
  const helpId = useId();
  const errorId = useId();
  const input = useRef<HTMLInputElement>(null);
  const upload = useUploadSiteMedia();
  const [pending, setPending] = useState<readonly string[]>([]);
  const shape = IMAGE_SHAPES[rule.shape];
  const limits = MEDIA_LIMITS[rule.purpose];
  const room = rule.max - value.length - pending.length;
  const isFile = rule.purpose === "file";

  const addFiles = async (files: readonly File[]): Promise<void> => {
    let current = [...value];
    for (const file of files.slice(0, Math.max(room, 0))) {
      const refusal = fileRefusal(file, rule.purpose);
      if (refusal !== null) {
        toast.error("That file can't be used", { description: refusal });
        continue;
      }
      setPending((before) => [...before, file.name]);
      try {
        const media = await log.trace(
          "handleUploadSiteMedia",
          () =>
            upload.mutateAsync({ file, purpose: rule.purpose, idempotencyKey: createRequestId() }),
          { dataId: "SITE-011" },
        );
        current = rule.max === 1 ? [media] : [...current, media];
        onChange(current);
        if (shapeMismatch(media, shape.ratio) === true) {
          toast.warning(`${file.name} is a different shape`, {
            description: `It will be cropped to ${shape.label}. For the best look, upload ${shape.pixels}.`,
          });
        }
      } catch (caught) {
        toast.error(`${file.name} didn't upload`, {
          description: toUserFacingError(caught).description,
        });
      } finally {
        setPending((before) => {
          const index = before.indexOf(file.name);
          return index === -1 ? before : [...before.slice(0, index), ...before.slice(index + 1)];
        });
      }
    }
    if (files.length > room && rule.max > 1) {
      toast.info(`Only ${String(rule.max)} allowed here`, {
        description: "The extra files were left out.",
      });
    }
  };

  const move = (index: number, delta: number): void => {
    const target = index + delta;
    if (target < 0 || target >= value.length) return;
    const next = [...value];
    const [moved] = next.splice(index, 1);
    if (moved === undefined) return;
    next.splice(target, 0, moved);
    onChange(next);
  };

  const canAdd = !disabled && (rule.max === 1 ? pending.length === 0 : room > 0);

  return (
    <div className="flex flex-col gap-2" role="group" aria-labelledby={`${inputId}-label`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span id={`${inputId}-label`} className="text-sm font-medium text-foreground">
          {label}
          {rule.min === 0 ? (
            <span className="font-normal text-subtle-foreground"> (optional)</span>
          ) : null}
        </span>
        {rule.max > 1 ? (
          <span className="text-xs text-muted-foreground tabular-nums">
            {value.length} of {rule.max}
          </span>
        ) : null}
      </div>

      <div
        id={helpId}
        className="flex items-center gap-3 rounded-md border border-dashed border-border-strong bg-muted px-3 py-2"
      >
        <span
          aria-hidden="true"
          className={cn("w-6 shrink-0 rounded-xs border-2 border-primary", shape.aspectClass)}
        />
        <p className="text-xs text-muted-foreground">
          {isFile ? (
            <>
              <span className="font-medium text-foreground">A file to download.</span>{" "}
              {limits.label}. A picture of the cover, if you add one, looks best at {shape.pixels}.
            </>
          ) : (
            <>
              <span className="font-medium text-foreground">
                {shape.label} · {shape.pixels}
              </span>{" "}
              · {limits.label}. Other shapes are cropped to fit.
            </>
          )}
        </p>
      </div>

      {value.length === 0 && pending.length === 0 ? null : (
        <ul
          aria-label={`${label}: uploaded`}
          className={cn("grid gap-3", isFile ? "grid-cols-1" : "grid-cols-3 sm:grid-cols-4")}
        >
          {value.map((media, index) =>
            media.kind === "file" && media.contentType === "application/pdf" ? (
              <li
                key={media.id}
                className="flex items-center gap-3 rounded-md border border-border bg-card p-3"
              >
                <Icon icon={File01Icon} className="text-primary" size="lg" />
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate text-sm font-medium text-foreground">{media.name}</span>
                  <span className="text-xs text-muted-foreground tabular-nums">
                    PDF · {formatFileSize(media.sizeBytes)}
                  </span>
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Remove ${media.name}`}
                  disabled={disabled}
                  onClick={() => {
                    onChange(value.filter((other) => other.id !== media.id));
                  }}
                >
                  <Icon icon={Delete02Icon} />
                </Button>
              </li>
            ) : (
              <li key={media.id} className="flex flex-col gap-1.5">
                <div className="relative">
                  <SiteImage
                    media={media}
                    shape={rule.shape}
                    alt={media.alt ?? media.name}
                    sizes="8rem"
                    className="rounded-md border border-border"
                  />
                  {index === 0 && rule.max > 1 ? (
                    <span className="absolute top-1 left-1 rounded-xs bg-popover px-1.5 py-0.5 text-2xs font-medium text-foreground shadow-sm">
                      First
                    </span>
                  ) : null}
                </div>
                {shapeMismatch(media, shape.ratio) === true ? (
                  <span className="text-2xs text-warning">Cropped to fit</span>
                ) : null}
                <div className="flex items-center justify-between gap-1">
                  {rule.max > 1 ? (
                    <span className="flex gap-0.5">
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Move ${media.name} earlier`}
                        disabled={disabled || index === 0}
                        onClick={() => {
                          move(index, -1);
                        }}
                      >
                        <Icon icon={ArrowLeft01Icon} />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-xs"
                        aria-label={`Move ${media.name} later`}
                        disabled={disabled || index === value.length - 1}
                        onClick={() => {
                          move(index, 1);
                        }}
                      >
                        <Icon icon={ArrowRight01Icon} />
                      </Button>
                    </span>
                  ) : (
                    <span />
                  )}
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Remove ${media.name}`}
                    disabled={disabled}
                    onClick={() => {
                      onChange(value.filter((other) => other.id !== media.id));
                    }}
                  >
                    <Icon icon={Delete02Icon} />
                  </Button>
                </div>
              </li>
            ),
          )}
          {pending.map((name) => (
            <li
              key={`pending-${name}`}
              aria-label={`Uploading ${name}`}
              className={cn(
                "flex items-center justify-center rounded-md border border-border bg-muted",
                isFile ? "h-16" : shape.aspectClass,
              )}
            >
              <Spinner />
            </li>
          ))}
        </ul>
      )}

      <input
        ref={input}
        id={inputId}
        type="file"
        className="sr-only"
        accept={limits.accept}
        multiple={rule.max > 1}
        disabled={!canAdd}
        aria-describedby={cn(helpId, error === undefined ? "" : errorId)}
        onChange={(event) => {
          const files = [...(event.target.files ?? [])];
          event.target.value = "";
          void addFiles(files);
        }}
      />
      <Button
        type="button"
        variant="outline"
        className="self-start"
        disabled={!canAdd}
        onClick={() => input.current?.click()}
      >
        <Icon icon={ImageUpload01Icon} />
        {value.length > 0 && rule.max === 1
          ? `Replace ${isFile ? "file" : "picture"}`
          : isFile
            ? "Choose a file"
            : rule.max === 1
              ? "Choose a picture"
              : "Add photos"}
      </Button>
      {error === undefined ? null : (
        <p id={errorId} role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
