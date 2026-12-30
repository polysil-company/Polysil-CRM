"use client";

import { Delete02Icon, ImageUploadIcon } from "@hugeicons/core-free-icons";
import { useRef, useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import {
  useRemoveMaterialImage,
  useUploadMaterialImage,
} from "@/features/marketing/api/marketing.mutations";
import type { Material } from "@/features/marketing/api/marketing.schemas";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";

import { MaterialPicture } from "./material-picture";

const log = createLogger({
  file: "features/marketing/components/material-picture-field.tsx",
  dataId: "MKT-007",
});

/** What the backend takes (FS-100): JPEG, PNG or WebP, up to 10 MB. It decides; this helps. */
const ACCEPT = "image/jpeg,image/png,image/webp";
const ACCEPTED_TYPES: readonly string[] = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;

/** A refusal of the picture, in the words the handover gives. */
export function pictureRefusal(error: unknown): string {
  if (isApiError(error)) {
    if (error.status === 413 || error.code === "attachment_too_large") return "Up to 10 MB.";
    if (error.code === "attachment_type") return error.message;
    if (error.code === "storage_unavailable") {
      return "Pictures cannot be stored right now; try again later.";
    }
    if (error.status === 404) return "This item is gone, or you may not change it.";
  }
  return toUserFacingError(error).title;
}

/** Checks the backend repeats; a courtesy so a wrong file isn't sent over a slow line. */
function localProblem(file: File): string | null {
  if (file.size > MAX_BYTES) return "Up to 10 MB.";
  if (!ACCEPTED_TYPES.includes(file.type)) return "Choose a JPEG, PNG or WebP picture.";
  return null;
}

/**
 * MKT-007 · An item's picture in its edit dialog (FS-100, marketing_material.edit): the current
 * one, a file to add or replace it, and Remove. Each acts at once, apart from the item's other
 * fields. Every picked file gets its own `Idempotency-Key`; the backend answers 409 to the same
 * key with another file.
 */
export function MaterialPictureField({ material }: { material: Material }): React.JSX.Element {
  const upload = useUploadMaterialImage();
  const remove = useRemoveMaterialImage();
  const uploadKeys = useIdempotencyKey();
  const removeKeys = useIdempotencyKey();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const hasPicture = material.picture !== null;

  const send = useAsyncAction({
    action: (picked: File) =>
      upload.mutateAsync({
        materialId: material.id,
        file: picked,
        idempotencyKey: uploadKeys.keyFor({
          id: material.id,
          name: picked.name,
          size: picked.size,
          lastModified: picked.lastModified,
        }),
      }),
    logger: log,
    fn: "handleUploadPicture",
    dataId: "MKT-007",
    onSuccess: (saved) => {
      uploadKeys.reset();
      setFile(null);
      if (input.current !== null) input.current.value = "";
      toast.success(`${saved.name}: picture saved`);
    },
    onError: (error) => {
      // A 409 is the same key with another file: the next try needs a new one.
      if (isApiError(error) && error.status === 409) uploadKeys.reset();
      setProblem(pictureRefusal(error));
    },
  });

  const drop = useAsyncAction({
    action: () =>
      remove.mutateAsync({
        materialId: material.id,
        idempotencyKey: removeKeys.keyFor({ id: material.id, remove: "image" }),
      }),
    logger: log,
    fn: "handleRemovePicture",
    dataId: "MKT-007",
    onSuccess: () => {
      removeKeys.reset();
      toast.success(`${material.name}: picture removed`);
    },
    onError: (error) => {
      if (isApiError(error) && error.status === 409) removeKeys.reset();
      setProblem(pictureRefusal(error));
    },
  });

  return (
    <Field data-invalid={problem === null ? undefined : true}>
      <FieldLabel htmlFor="material-picture">Picture</FieldLabel>
      <div className="flex items-start gap-3">
        <MaterialPicture material={material} />
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <Input
            ref={input}
            id="material-picture"
            type="file"
            accept={ACCEPT}
            aria-invalid={problem === null ? undefined : true}
            aria-describedby={problem === null ? "material-picture-hint" : "material-picture-error"}
            onChange={(event) => {
              const picked = event.target.files?.[0] ?? null;
              setFile(picked);
              setProblem(picked === null ? null : localProblem(picked));
            }}
          />
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={file === null || problem !== null}
              state={send.state}
              loadingLabel="Uploading…"
              successLabel="Saved"
              errorLabel="Not saved"
              onClick={() => {
                if (file !== null) void send.run(file);
              }}
            >
              <Icon icon={ImageUploadIcon} />
              {hasPicture ? "Replace picture" : "Upload picture"}
            </Button>
            {hasPicture ? (
              <Button
                size="sm"
                variant="ghost"
                state={drop.state}
                loadingLabel="Removing…"
                successLabel="Removed"
                errorLabel="Not removed"
                onClick={() => {
                  setProblem(null);
                  void drop.run();
                }}
              >
                <Icon icon={Delete02Icon} />
                Remove picture
              </Button>
            ) : null}
          </div>
        </div>
      </div>
      {problem === null ? (
        <FieldDescription id="material-picture-hint">
          JPEG, PNG or WebP, up to 10 MB. Dealers and field staff see it when they order.
        </FieldDescription>
      ) : null}
      <FieldError id="material-picture-error">{problem}</FieldError>
    </Field>
  );
}
