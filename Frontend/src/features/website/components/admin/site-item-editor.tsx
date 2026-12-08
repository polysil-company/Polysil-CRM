"use client";

import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DialogBody,
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useCreateSiteItem, useUpdateSiteItem } from "@/features/website/api/website.mutations";
import {
  SITE_ITEM_LIST_KEYS,
  type SiteItem,
  type SiteItemCreateRequest,
  type SiteItemListKey,
  type SiteMedia,
} from "@/features/website/api/website.schemas";
import { isWebUrl } from "@/features/website/lib/site-links";
import {
  isChoiceField,
  SITE_ITEM_LIST_LABELS,
  type SiteChoiceField,
  type SiteSection,
  type SiteTextField,
} from "@/features/website/lib/site-sections";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { readFieldErrors } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";

import { MediaField } from "./media-field";

const log = createLogger({
  file: "features/website/components/admin/site-item-editor.tsx",
  dataId: "SITE-009",
});

/** The editor's state: text as typed, lists one entry per line. */
export interface ItemDraft {
  title: string;
  subtitle: string;
  body: string;
  groupId: string;
  url: string;
  lists: Record<SiteItemListKey, string>;
  media: SiteMedia[];
  visible: boolean;
  onFrontPage: boolean;
}

type DraftErrors = Partial<
  Record<"title" | "subtitle" | "body" | "groupId" | "url" | "media", string>
>;

export function draftOf(item: SiteItem | null): ItemDraft {
  return {
    title: item?.title ?? "",
    subtitle: item?.subtitle ?? "",
    body: item?.body ?? "",
    groupId: item?.groupId ?? "",
    url: item?.url ?? "",
    lists: {
      sizes: item?.lists.sizes.join("\n") ?? "",
      features: item?.lists.features.join("\n") ?? "",
      benefits: item?.lists.benefits.join("\n") ?? "",
      advantages: item?.lists.advantages.join("\n") ?? "",
    },
    media: [...(item?.media ?? [])],
    visible: item?.visible ?? true,
    onFrontPage: item?.onFrontPage ?? false,
  };
}

function linesOf(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line !== "");
}

function textOrNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

function checkText(field: SiteTextField | undefined, value: string): string | undefined {
  if (field === undefined) return undefined;
  const trimmed = value.trim();
  if (field.required && trimmed === "") return `Enter the ${field.label.toLowerCase()}.`;
  if (trimmed.length > field.maxLength) {
    return `Keep it under ${String(field.maxLength)} characters.`;
  }
  return undefined;
}

/** The section's rules applied to a draft, the same ones the backend applies (BE-049). */
export function validateDraft(section: SiteSection, draft: ItemDraft): DraftErrors {
  const errors: DraftErrors = {};
  const title = checkText(section.title, draft.title);
  if (title !== undefined) errors.title = title;
  if (section.subtitle !== undefined) {
    const subtitle = isChoiceField(section.subtitle)
      ? draft.subtitle === ""
        ? `Choose the ${section.subtitle.label.toLowerCase()}.`
        : undefined
      : checkText(section.subtitle, draft.subtitle);
    if (subtitle !== undefined) errors.subtitle = subtitle;
  }
  const body = checkText(section.body, draft.body);
  if (body !== undefined) errors.body = body;
  if (section.url !== undefined) {
    const url = checkText(section.url, draft.url);
    if (url !== undefined) errors.url = url;
    else if (draft.url.trim() !== "" && !isWebUrl(draft.url.trim())) {
      errors.url = "Enter a full link starting with https://";
    }
  }
  if (section.group === true && draft.groupId === "") errors.groupId = "Choose the team group.";
  if (section.media !== null && draft.media.length < section.media.min) {
    errors.media =
      section.media.min === 1
        ? `Add the ${section.media.label.toLowerCase()}.`
        : `Add at least ${String(section.media.min)}.`;
  }
  return errors;
}

export function requestOf(section: SiteSection, draft: ItemDraft): SiteItemCreateRequest {
  return {
    kind: section.kind,
    title: draft.title.trim(),
    subtitle: section.subtitle === undefined ? null : textOrNull(draft.subtitle),
    body: section.body === undefined ? null : textOrNull(draft.body),
    group_id: section.group === true ? textOrNull(draft.groupId) : null,
    url: section.url === undefined ? null : textOrNull(draft.url),
    media_ids: draft.media.map((media) => media.id),
    lists: {
      sizes: section.lists === true ? linesOf(draft.lists.sizes) : [],
      features: section.lists === true ? linesOf(draft.lists.features) : [],
      benefits: section.lists === true ? linesOf(draft.lists.benefits) : [],
      advantages: section.lists === true ? linesOf(draft.lists.advantages) : [],
    },
    visible: draft.visible,
    on_front_page: section.frontPage === true && draft.onFrontPage,
  };
}

/** The backend's 422 field names, on the editor's fields. */
const WIRE_FIELDS: Readonly<Record<string, keyof DraftErrors>> = {
  title: "title",
  subtitle: "subtitle",
  body: "body",
  group_id: "groupId",
  url: "url",
  media_ids: "media",
};

export interface SiteItemEditorProps {
  section: SiteSection;
  /** Null adds a new item. */
  item: SiteItem | null;
  /** The team groups, for a team member. */
  groups: readonly SiteItem[];
  onDone: () => void;
}

/**
 * SITE-009 · Adds or edits one item of a section: only the fields that section has (from
 * `site-sections.ts`), its pictures at their shape, and whether it shows on the website.
 */
export function SiteItemEditor({
  section,
  item,
  groups,
  onDone,
}: SiteItemEditorProps): React.JSX.Element {
  const [draft, setDraft] = useState<ItemDraft>(() => draftOf(item));
  const [errors, setErrors] = useState<DraftErrors>({});
  const create = useCreateSiteItem();
  const update = useUpdateSiteItem();
  const idempotency = useIdempotencyKey();
  const idPrefix = `site-item-${section.kind}`;

  const set = <TKey extends keyof ItemDraft>(key: TKey, value: ItemDraft[TKey]): void => {
    setDraft((before) => ({ ...before, [key]: value }));
  };

  const save = useAsyncAction({
    action: () => {
      const body = requestOf(section, draft);
      const idempotencyKey = idempotency.keyFor(body);
      if (item === null) return create.mutateAsync({ body, idempotencyKey });
      const { kind: _kind, ...patch } = body;
      return update.mutateAsync({ itemId: item.id, body: patch, idempotencyKey });
    },
    logger: log,
    fn: item === null ? "handleCreateSiteItem" : "handleUpdateSiteItem",
    dataId: "SITE-009",
    onSuccess: () => {
      idempotency.reset();
      toast.success(item === null ? `${capitalised(section.singular)} added` : "Changes saved", {
        description: draft.visible ? "It shows on the website." : "It's hidden from the website.",
      });
      onDone();
    },
    onError: (error) => {
      const fields = readFieldErrors(error);
      if (fields !== null) {
        const mapped: DraftErrors = {};
        for (const [wire, message] of Object.entries(fields)) {
          const name = WIRE_FIELDS[wire];
          if (name !== undefined) mapped[name] = message;
        }
        setErrors(mapped);
        return;
      }
      toast.error("That didn't save", { description: toUserFacingError(error).description });
    },
  });

  return (
    <form
      noValidate
      aria-labelledby={`${idPrefix}-title`}
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        const found = validateDraft(section, draft);
        setErrors(found);
        if (Object.keys(found).length === 0) void save.run();
      }}
    >
      <DialogHeader>
        <DialogTitle id={`${idPrefix}-title`}>
          {item === null ? `Add a ${section.singular}` : `Edit ${item.title}`}
        </DialogTitle>
        <DialogDescription>
          {section.label}: {section.description}
        </DialogDescription>
      </DialogHeader>
      <DialogBody>
        <FieldGroup>
          {section.subtitle !== undefined && isChoiceField(section.subtitle) ? (
            <ChoiceInput
              id={`${idPrefix}-subtitle`}
              field={section.subtitle}
              value={draft.subtitle}
              error={errors.subtitle}
              onChange={(value) => {
                set("subtitle", value);
              }}
            />
          ) : null}
          <TextInput
            id={`${idPrefix}-name`}
            field={section.title}
            value={draft.title}
            error={errors.title}
            onChange={(value) => {
              set("title", value);
            }}
          />
          {section.subtitle !== undefined && !isChoiceField(section.subtitle) ? (
            <TextInput
              id={`${idPrefix}-subtitle`}
              field={section.subtitle}
              value={draft.subtitle}
              error={errors.subtitle}
              onChange={(value) => {
                set("subtitle", value);
              }}
            />
          ) : null}
          {section.group === true ? (
            <ChoiceInput
              id={`${idPrefix}-group`}
              field={{
                label: "Team group",
                required: true,
                options: groups.map((group) => ({ value: group.id, label: group.title })),
              }}
              value={draft.groupId}
              error={errors.groupId}
              hint={
                groups.length === 0 ? "Add a team group first, in Team groups above." : undefined
              }
              onChange={(value) => {
                set("groupId", value);
              }}
            />
          ) : null}
          {section.url === undefined ? null : (
            <TextInput
              id={`${idPrefix}-url`}
              field={section.url}
              value={draft.url}
              error={errors.url}
              type="url"
              onChange={(value) => {
                set("url", value);
              }}
            />
          )}
          {section.body === undefined ? null : (
            <TextInput
              id={`${idPrefix}-body`}
              field={section.body}
              value={draft.body}
              error={errors.body}
              multiline
              onChange={(value) => {
                set("body", value);
              }}
            />
          )}
          {section.lists === true
            ? SITE_ITEM_LIST_KEYS.map((key) => (
                <Field key={key}>
                  <FieldLabel htmlFor={`${idPrefix}-${key}`}>
                    {SITE_ITEM_LIST_LABELS[key].label}{" "}
                    <span className="font-normal text-subtle-foreground">(one per line)</span>
                  </FieldLabel>
                  <Textarea
                    id={`${idPrefix}-${key}`}
                    rows={3}
                    placeholder={SITE_ITEM_LIST_LABELS[key].placeholder}
                    value={draft.lists[key]}
                    onChange={(event) => {
                      set("lists", { ...draft.lists, [key]: event.target.value });
                    }}
                  />
                </Field>
              ))
            : null}
          {section.media === null ? null : (
            <MediaField
              label={section.media.label}
              rule={section.media}
              value={draft.media}
              error={errors.media}
              disabled={save.isBusy}
              onChange={(media) => {
                set("media", media);
              }}
            />
          )}
          <div className="flex flex-col gap-3 rounded-md border border-border p-3">
            <CheckRow
              id={`${idPrefix}-visible`}
              checked={draft.visible}
              label="Show on the website"
              hint="Hidden items stay here, ready for later."
              onChange={(checked) => {
                set("visible", checked);
              }}
            />
            {section.frontPage === true ? (
              <CheckRow
                id={`${idPrefix}-front`}
                checked={draft.onFrontPage}
                label="Also on the public front page"
                hint="Anyone sees its name and first photo; the rest stays behind sign-in."
                onChange={(checked) => {
                  set("onFrontPage", checked);
                }}
              />
            ) : null}
          </div>
        </FieldGroup>
      </DialogBody>
      <DialogFooter>
        <DialogClose render={<Button type="button" variant="outline" disabled={save.isBusy} />}>
          Cancel
        </DialogClose>
        <Button
          type="submit"
          state={save.state}
          loadingLabel="Saving…"
          successLabel="Saved"
          errorLabel="Not saved"
        >
          {item === null ? `Add ${section.singular}` : "Save changes"}
        </Button>
      </DialogFooter>
    </form>
  );
}

function capitalised(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function TextInput({
  id,
  field,
  value,
  error,
  multiline = false,
  type = "text",
  onChange,
}: {
  id: string;
  field: SiteTextField;
  value: string;
  error: string | undefined;
  multiline?: boolean;
  type?: "text" | "url";
  onChange: (value: string) => void;
}): React.JSX.Element {
  const describedBy = [
    field.hint === undefined ? null : `${id}-hint`,
    error === undefined ? null : `${id}-error`,
  ]
    .filter((part) => part !== null)
    .join(" ");
  const shared = {
    id,
    value,
    placeholder: field.placeholder,
    maxLength: field.maxLength,
    "aria-invalid": error === undefined ? undefined : true,
    "aria-describedby": describedBy === "" ? undefined : describedBy,
  };
  return (
    <Field data-invalid={error === undefined ? undefined : true}>
      <FieldLabel htmlFor={id}>
        {field.label}
        {field.required ? null : (
          <span className="font-normal text-subtle-foreground"> (optional)</span>
        )}
      </FieldLabel>
      {multiline ? (
        <Textarea
          {...shared}
          rows={5}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      ) : (
        <Input
          {...shared}
          type={type}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      )}
      <div className="flex justify-between gap-3">
        {field.hint === undefined ? (
          <span />
        ) : (
          <FieldDescription id={`${id}-hint`}>{field.hint}</FieldDescription>
        )}
        {multiline ? (
          <span className="text-2xs text-subtle-foreground tabular-nums">
            {value.length} / {field.maxLength}
          </span>
        ) : null}
      </div>
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </Field>
  );
}

function ChoiceInput({
  id,
  field,
  value,
  error,
  hint,
  onChange,
}: {
  id: string;
  field: SiteChoiceField;
  value: string;
  error: string | undefined;
  hint?: string | undefined;
  onChange: (value: string) => void;
}): React.JSX.Element {
  return (
    <Field data-invalid={error === undefined ? undefined : true}>
      <FieldLabel htmlFor={id}>{field.label}</FieldLabel>
      <Select
        items={[...field.options]}
        value={value === "" ? null : value}
        onValueChange={(next) => {
          if (typeof next === "string") onChange(next);
        }}
      >
        <SelectTrigger
          id={id}
          aria-invalid={error === undefined ? undefined : true}
          aria-describedby={error === undefined ? undefined : `${id}-error`}
        >
          <SelectValue placeholder={`Choose the ${field.label.toLowerCase()}`} />
        </SelectTrigger>
        <SelectContent>
          {field.options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {hint === undefined ? null : <FieldDescription>{hint}</FieldDescription>}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </Field>
  );
}

function CheckRow({
  id,
  checked,
  label,
  hint,
  onChange,
}: {
  id: string;
  checked: boolean;
  label: string;
  hint: string;
  onChange: (checked: boolean) => void;
}): React.JSX.Element {
  return (
    <div className="flex items-start gap-3">
      <Checkbox
        id={id}
        checked={checked}
        aria-describedby={`${id}-hint`}
        onCheckedChange={(next) => {
          onChange(next === true);
        }}
      />
      <div className="flex flex-col gap-0.5">
        <label htmlFor={id} className="text-sm font-medium text-foreground">
          {label}
        </label>
        <span id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </span>
      </div>
    </div>
  );
}
