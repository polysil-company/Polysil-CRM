"use client";

import { FileAttachmentIcon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DialogBody,
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useUploadDocument } from "@/features/documents/api/documents.mutations";
import { documentTypesQueryOptions } from "@/features/documents/api/documents.queries";
import {
  DOCUMENT_NAME_MAX,
  type RecordDocument,
  type RecordType,
} from "@/features/documents/api/documents.schemas";
import {
  acceptFor,
  documentTitle,
  fileProblem,
  fileTypesLine,
  takesSeveralFiles,
} from "@/features/documents/lib/document-files";
import { documentRefusal } from "@/features/documents/lib/document-refusals";
import { useAsyncAction } from "@/hooks/use-async-action";
import { createRequestId } from "@/lib/api/request-id";
import { createLogger } from "@/lib/logger";

import { ChosenFiles, type ChosenFile } from "./chosen-files";

const log = createLogger({
  file: "features/documents/components/attach-form.tsx",
  dataId: "DOC-002",
});

const NO_REFUSAL = { message: null, name: null } as const;

function countOf(files: number): string {
  return `${String(files)} file${files === 1 ? "" : "s"}`;
}

/** Some files, or none, were attached; the form already shows why for each. */
class NotAllAttached extends Error {}

/**
 * DOC-002 · The type, a name for "Other" (a note otherwise) and the file, checked here first. A
 * sales order takes several files under one type and note (BE-065): each is sent on its own, one
 * after another. Those attached leave the form; a refused one stays with its reason.
 */
export function AttachForm({
  recordType,
  recordId,
  existing,
  room,
  onSending,
  onClose,
}: {
  recordType: RecordType;
  recordId: string;
  existing: readonly RecordDocument[];
  /** How many more documents the record takes. */
  room: number;
  /** Whether files are on their way: the dialog stays open meanwhile. */
  onSending: (sending: boolean) => void;
  onClose: () => void;
}): React.JSX.Element {
  const types = useQuery(documentTypesQueryOptions(recordType));
  const upload = useUploadDocument();
  /** One Idempotency-Key per file and details, so trying again never attaches a file twice. */
  const keys = useRef(new Map<string, string>());
  const inputRef = useRef<HTMLInputElement>(null);
  const chooseRef = useRef<HTMLButtonElement>(null);
  const several = takesSeveralFiles(recordType);
  const [docType, setDocType] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [files, setFiles] = useState<readonly ChosenFile[]>([]);
  const [progress, setProgress] = useState<string | null>(null);
  const [shown, setShown] = useState(false);
  const [refusal, setRefusal] = useState<{ message: string | null; name: string | null }>(
    NO_REFUSAL,
  );
  const chosen = (types.data ?? []).find((type) => type.code === docType) ?? null;
  const needsName = chosen?.needsName ?? false;
  const title = several ? "Attach files" : "Attach a file";

  const problems = {
    type: docType === null ? "Choose what it is." : null,
    name:
      needsName && name.trim() === ""
        ? "Name the document."
        : name.trim().length > DOCUMENT_NAME_MAX
          ? `At most ${String(DOCUMENT_NAME_MAX)} characters.`
          : null,
    file:
      files.length === 0
        ? "Choose a file."
        : files.length > room
          ? `This record takes ${countOf(room)} more. Leave ${String(files.length - room)} out.`
          : files.some((item) => item.badFile)
            ? "Leave out the marked files, or choose others."
            : null,
  };
  const visible = shown
    ? { ...problems, name: refusal.name ?? problems.name }
    : { type: null, name: refusal.name, file: null };
  const blocked = problems.type !== null || problems.name !== null || problems.file !== null;

  const choose = (picked: readonly File[]): void => {
    if (picked.length === 0) return;
    setRefusal(NO_REFUSAL);
    setFiles((current) => {
      const kept = several ? current.filter((item) => !item.badFile) : [];
      const isNew = (file: File): boolean =>
        !kept.some(
          ({ file: other }) =>
            other.name === file.name &&
            other.size === file.size &&
            other.lastModified === file.lastModified,
        );
      return [
        ...kept,
        ...picked.filter(isNew).map((file) => {
          const problem = fileProblem(file, recordType);
          return { id: createRequestId(), file, problem, badFile: problem !== null };
        }),
      ];
    });
  };

  const submit = useAsyncAction({
    action: async () => {
      const body = {
        recordType,
        recordId,
        docType: docType ?? "",
        name: name.trim() === "" ? null : name.trim(),
      };
      const attached: RecordDocument[] = [];
      let refused = 0;
      for (const [index, item] of files.entries()) {
        setProgress(
          files.length === 1 ? null : `Attaching ${String(index + 1)} of ${String(files.length)}…`,
        );
        const details = JSON.stringify([item.id, body]);
        const idempotencyKey = keys.current.get(details) ?? createRequestId();
        keys.current.set(details, idempotencyKey);
        try {
          attached.push(await upload.mutateAsync({ ...body, file: item.file, idempotencyKey }));
          setFiles((current) => current.filter((other) => other.id !== item.id));
        } catch (error) {
          const view = documentRefusal(error, recordType);
          if (view.stale) {
            toast.error(view.message ?? "This record changed", {
              description:
                attached.length === 0
                  ? undefined
                  : `${countOf(attached.length)} attached before that.`,
            });
            onClose();
            throw error;
          }
          if (view.name !== null) {
            // The name goes with every file, so the rest would be refused too.
            setRefusal({ message: view.message, name: view.name });
            throw error;
          }
          refused += 1;
          setFiles((current) =>
            current.map((other) =>
              other.id === item.id
                ? { ...other, problem: view.message, badFile: view.badFile }
                : other,
            ),
          );
        }
      }
      if (refused > 0) {
        setRefusal({
          message:
            attached.length === 0
              ? `Not attached. The reason is under ${refused === 1 ? "the file" : "each file"}.`
              : `${countOf(attached.length)} attached, ${String(refused)} not. The reason is under each one left here.`,
          name: null,
        });
        throw new NotAllAttached("Some files were not attached");
      }
      return attached;
    },
    logger: log,
    fn: "handleAttachDocument",
    dataId: "DOC-002",
    onSuccess: (attached) => {
      onSending(false);
      const already = attached.filter((document) =>
        existing.some((item) => item.id === document.id),
      ).length;
      const [first] = attached;
      if (attached.length === 1 && first !== undefined) {
        toast.success(already === 1 ? "That file is already attached" : "Attached", {
          description: documentTitle(first),
        });
      } else {
        toast.success(`${countOf(attached.length)} attached`, {
          description:
            already === 0 ? undefined : `${countOf(already)} of these were already there.`,
        });
      }
      onClose();
    },
    onError: () => {
      onSending(false);
      setProgress(null);
    },
  });

  return (
    <form
      noValidate
      aria-label={title}
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        setRefusal(NO_REFUSAL);
        // Once sent, what the backend refuses says it all.
        setShown(blocked);
        if (blocked || submit.isBusy) return;
        onSending(true);
        void submit.run();
      }}
    >
      <DialogHeader>
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{fileTypesLine(recordType)}</DialogDescription>
      </DialogHeader>
      <DialogBody className="flex flex-col gap-4">
        <Field data-invalid={visible.type === null ? undefined : true}>
          <FieldLabel htmlFor="document-type">What it is</FieldLabel>
          <Select
            items={(types.data ?? []).map((type) => ({ value: type.code, label: type.label }))}
            value={docType}
            disabled={submit.isBusy}
            onValueChange={(next) => {
              setDocType(next);
            }}
          >
            <SelectTrigger
              id="document-type"
              className="w-full"
              aria-invalid={visible.type === null ? undefined : true}
              aria-describedby={visible.type === null ? undefined : "document-type-error"}
            >
              <SelectValue
                placeholder={
                  types.isPending
                    ? "Loading the types…"
                    : types.isError
                      ? "The types couldn't be loaded"
                      : "Choose a type"
                }
              />
            </SelectTrigger>
            <SelectContent>
              {(types.data ?? []).map((type) => (
                <SelectItem key={type.code} value={type.code}>
                  {type.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {types.isError ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="self-start"
              onClick={() => {
                void types.refetch();
              }}
            >
              Load the types again
            </Button>
          ) : null}
          <FieldError id="document-type-error">{visible.type}</FieldError>
        </Field>

        <Field data-invalid={visible.name === null ? undefined : true}>
          <FieldLabel htmlFor="document-name">{needsName ? "Name" : "Note (optional)"}</FieldLabel>
          <Input
            id="document-name"
            autoComplete="off"
            maxLength={DOCUMENT_NAME_MAX}
            value={name}
            disabled={submit.isBusy}
            aria-invalid={visible.name === null ? undefined : true}
            aria-describedby={visible.name === null ? "document-name-help" : "document-name-error"}
            onChange={(event) => {
              setName(event.target.value);
              setRefusal((current) => ({ ...current, name: null }));
            }}
          />
          {visible.name === null ? (
            <FieldDescription id="document-name-help">
              {needsName
                ? "What this file is, in a few words."
                : "Shown instead of the type, such as “PO 4471 from Patel Farms”."}
              {files.length > 1 ? " Every file gets the same one." : ""}
            </FieldDescription>
          ) : null}
          <FieldError id="document-name-error">{visible.name}</FieldError>
        </Field>

        <Field data-invalid={visible.file === null ? undefined : true}>
          <FieldLabel htmlFor="document-file-button">{several ? "Files" : "File"}</FieldLabel>
          <input
            ref={inputRef}
            type="file"
            data-testid="document-file-input"
            accept={acceptFor(recordType)}
            multiple={several}
            className="sr-only"
            tabIndex={-1}
            aria-hidden="true"
            onChange={(event) => {
              choose([...(event.target.files ?? [])]);
              event.target.value = "";
            }}
          />
          <ChosenFiles
            files={files}
            disabled={submit.isBusy}
            onRemove={(id) => {
              setFiles((current) => current.filter((item) => item.id !== id));
              setRefusal(NO_REFUSAL);
              chooseRef.current?.focus();
            }}
          />
          <Button
            ref={chooseRef}
            id="document-file-button"
            type="button"
            variant="outline"
            className="self-start"
            disabled={submit.isBusy}
            aria-describedby={visible.file === null ? undefined : "document-file-error"}
            onClick={() => {
              inputRef.current?.click();
            }}
          >
            <Icon icon={FileAttachmentIcon} />
            {several
              ? files.length === 0
                ? "Choose files"
                : "Add more files"
              : files.length === 0
                ? "Choose a file"
                : "Choose another"}
          </Button>
          <FieldError id="document-file-error">{visible.file}</FieldError>
        </Field>

        {refusal.message === null ? null : (
          <p role="alert" className="rounded-md bg-danger-soft p-3 text-sm text-danger">
            {refusal.message}
          </p>
        )}
      </DialogBody>
      <DialogFooter>
        <DialogClose render={<Button type="button" variant="outline" disabled={submit.isBusy} />}>
          Cancel
        </DialogClose>
        <Button
          type="submit"
          state={submit.state}
          loadingLabel={progress ?? "Attaching…"}
          successLabel="Attached"
          errorLabel="Not attached"
        >
          {files.length > 1 ? `Attach ${countOf(files.length)}` : "Attach"}
        </Button>
      </DialogFooter>
    </form>
  );
}
