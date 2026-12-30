"use client";

import {
  Add01Icon,
  ArrowDown01Icon,
  ArrowUp01Icon,
  Delete02Icon,
  File01Icon,
  PencilEdit02Icon,
  ViewIcon,
  ViewOffIcon,
} from "@hugeicons/core-free-icons";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Icon } from "@/components/ui/icon";
import {
  useDeleteSiteItem,
  useReorderSiteItems,
  useUpdateSiteItem,
} from "@/features/website/api/website.mutations";
import type { SiteItem } from "@/features/website/api/website.schemas";
import { SiteImage } from "@/features/website/components/site-image";
import {
  choiceLabel,
  IMAGE_SHAPES,
  isChoiceField,
  type SiteSection,
} from "@/features/website/lib/site-sections";
import { useAsyncAction } from "@/hooks/use-async-action";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError } from "@/lib/api/errors";
import { createRequestId } from "@/lib/api/request-id";
import { createLogger } from "@/lib/logger";

import { SiteItemEditor } from "./site-item-editor";

const log = createLogger({
  file: "features/website/components/admin/site-section-card.tsx",
  dataId: "SITE-009",
});

export interface SiteSectionCardProps {
  section: SiteSection;
  /** This section's items, hidden ones included, in order. */
  items: readonly SiteItem[];
  /** Every team group, for team members. */
  groups: readonly SiteItem[];
  /** False for a viewer without `website` edit rights: the list is read-only. */
  canEdit: boolean;
}

type Editing = { readonly item: SiteItem | null } | null;

/**
 * SITE-009, SITE-010 · One section of the website in the admin tab: what it holds, the shape
 * its pictures are shown at, its items in order (move up and down, show or hide, edit,
 * delete), and the button to add another.
 */
export function SiteSectionCard({
  section,
  items,
  groups,
  canEdit,
}: SiteSectionCardProps): React.JSX.Element {
  const [editing, setEditing] = useState<Editing>(null);
  const [deleting, setDeleting] = useState<SiteItem | null>(null);
  const reorder = useReorderSiteItems();
  const headingId = `section-${section.kind}`;

  const move = (index: number, delta: number): void => {
    const ids = items.map((item) => item.id);
    const target = index + delta;
    const moved = ids[index];
    if (moved === undefined || target < 0 || target >= ids.length) return;
    ids.splice(index, 1);
    ids.splice(target, 0, moved);
    void log
      .trace(
        "handleReorderSiteItems",
        () =>
          reorder.mutateAsync({
            body: { kind: section.kind, ids },
            idempotencyKey: createRequestId(),
          }),
        { dataId: "SITE-010" },
      )
      .catch((error: unknown) => {
        toast.error("The new order wasn't saved", {
          description:
            isApiError(error) && error.status === 409
              ? "Someone else changed this section. It shows their order now."
              : toUserFacingError(error).description,
        });
      });
  };

  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-4 rounded-xl border border-border bg-card p-4 text-card-foreground sm:p-5"
    >
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex flex-col gap-1">
          <h3 id={headingId} className="flex items-center gap-2 text-base font-semibold">
            {section.label}
            <span className="text-sm font-normal text-muted-foreground tabular-nums">
              {items.length}
            </span>
          </h3>
          <p className="text-sm text-muted-foreground">{section.description}</p>
          {section.media === null ? null : (
            <p className="text-xs text-subtle-foreground">
              {section.media.purpose === "file"
                ? "A PDF or picture to download"
                : `Pictures: ${IMAGE_SHAPES[section.media.shape].label}, ${IMAGE_SHAPES[section.media.shape].pixels}`}
              {section.media.max > 1 ? `, up to ${String(section.media.max)}` : ""}
            </p>
          )}
        </div>
        {canEdit ? (
          <Button
            variant="outline"
            className="shrink-0 self-start"
            onClick={() => {
              setEditing({ item: null });
            }}
          >
            <Icon icon={Add01Icon} />
            Add {section.singular}
          </Button>
        ) : null}
      </header>

      {items.length === 0 ? (
        <p className="rounded-md border border-dashed border-border-strong px-4 py-6 text-center text-sm text-muted-foreground">
          Nothing in {section.label.toLowerCase()} yet.
          {canEdit ? ` Add a ${section.singular} to show it on the website.` : ""}
        </p>
      ) : (
        <ol aria-label={section.label} className="flex flex-col divide-y divide-border">
          {items.map((item, index) => (
            <ItemRow
              key={item.id}
              section={section}
              item={item}
              group={groups.find((group) => group.id === item.groupId) ?? null}
              first={index === 0}
              last={index === items.length - 1}
              canEdit={canEdit}
              busy={reorder.isPending}
              onMove={(delta) => {
                move(index, delta);
              }}
              onEdit={() => {
                setEditing({ item });
              }}
              onDelete={() => {
                setDeleting(item);
              }}
            />
          ))}
        </ol>
      )}

      <Dialog
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
      >
        <DialogContent size="lg">
          {editing === null ? null : (
            <SiteItemEditor
              key={editing.item?.id ?? "new"}
              section={section}
              item={editing.item}
              groups={groups}
              onDone={() => {
                setEditing(null);
              }}
            />
          )}
        </DialogContent>
      </Dialog>
      <DeleteDialog
        section={section}
        item={deleting}
        onClose={() => {
          setDeleting(null);
        }}
      />
    </section>
  );
}

function ItemRow({
  section,
  item,
  group,
  first,
  last,
  canEdit,
  busy,
  onMove,
  onEdit,
  onDelete,
}: {
  section: SiteSection;
  item: SiteItem;
  group: SiteItem | null;
  first: boolean;
  last: boolean;
  canEdit: boolean;
  busy: boolean;
  onMove: (delta: number) => void;
  onEdit: () => void;
  onDelete: () => void;
}): React.JSX.Element {
  const update = useUpdateSiteItem();
  const toggle = useAsyncAction({
    action: () =>
      update.mutateAsync({
        itemId: item.id,
        body: { visible: !item.visible },
        idempotencyKey: createRequestId(),
      }),
    logger: log,
    fn: item.visible ? "handleHideSiteItem" : "handleShowSiteItem",
    dataId: "SITE-009",
    onSuccess: (saved) => {
      toast.success(
        saved.visible ? `${saved.title} shows on the website` : `${saved.title} is hidden`,
      );
    },
    onError: (error) => {
      toast.error("That didn't save", { description: toUserFacingError(error).description });
    },
  });
  const subtitle =
    section.subtitle !== undefined && isChoiceField(section.subtitle)
      ? choiceLabel(section.subtitle, item.subtitle)
      : item.subtitle;
  const cover = item.media[0] ?? null;

  return (
    <li className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0 sm:flex-nowrap">
      {section.media === null ? null : cover !== null &&
        cover.kind === "file" &&
        cover.contentType === "application/pdf" ? (
        <span className="flex size-12 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary-soft-foreground">
          <Icon icon={File01Icon} />
        </span>
      ) : (
        <SiteImage
          media={cover}
          shape={section.media.shape === "share" ? "landscape" : section.media.shape}
          alt=""
          sizes="3rem"
          className="w-12 shrink-0 rounded-md"
        />
      )}
      {/* At least 12rem for the name: on a phone the buttons move to their own line instead. */}
      <div className="flex min-w-0 flex-1 basis-48 flex-col gap-0.5">
        <span className="flex flex-wrap items-center gap-2">
          <span className="truncate text-sm font-medium text-foreground">{item.title}</span>
          {item.visible ? null : (
            <Badge variant="neutral" size="sm">
              Hidden
            </Badge>
          )}
          {item.onFrontPage ? (
            <Badge variant="info" size="sm">
              On sign-in page
            </Badge>
          ) : null}
        </span>
        <span className="truncate text-xs text-muted-foreground">
          {[
            subtitle,
            group?.title ?? null,
            item.media.length > 1 ? `${String(item.media.length)} photos` : null,
          ]
            .filter((part) => part !== null && part !== "")
            .join(" · ")}
        </span>
      </div>
      {canEdit ? (
        <div className="ms-auto flex shrink-0 items-center gap-0.5">
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={`Move ${item.title} up`}
            disabled={first || busy}
            onClick={() => {
              onMove(-1);
            }}
          >
            <Icon icon={ArrowUp01Icon} />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={`Move ${item.title} down`}
            disabled={last || busy}
            onClick={() => {
              onMove(1);
            }}
          >
            <Icon icon={ArrowDown01Icon} />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={item.visible ? `Hide ${item.title}` : `Show ${item.title}`}
            aria-pressed={!item.visible}
            state={toggle.state}
            onClick={() => {
              void toggle.run();
            }}
          >
            <Icon icon={item.visible ? ViewIcon : ViewOffIcon} />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label={`Edit ${item.title}`} onClick={onEdit}>
            <Icon icon={PencilEdit02Icon} />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={`Delete ${item.title}`}
            className="hover:text-danger"
            onClick={onDelete}
          >
            <Icon icon={Delete02Icon} />
          </Button>
        </div>
      ) : null}
    </li>
  );
}

function DeleteDialog({
  section,
  item,
  onClose,
}: {
  section: SiteSection;
  item: SiteItem | null;
  onClose: () => void;
}): React.JSX.Element {
  const remove = useDeleteSiteItem();
  const run = useAsyncAction({
    action: () => remove.mutateAsync({ itemId: item?.id ?? "", idempotencyKey: createRequestId() }),
    logger: log,
    fn: "handleDeleteSiteItem",
    dataId: "SITE-009",
    onSuccess: () => {
      toast.success(`${item?.title ?? "It"} was deleted`);
      onClose();
    },
    onError: (error) => {
      toast.error("It wasn't deleted", {
        description:
          isApiError(error) && error.code === "group_has_members"
            ? "People are still in this group. Move or delete them first."
            : toUserFacingError(error).description,
      });
    },
  });
  return (
    <Dialog
      open={item !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Delete {item?.title ?? section.singular}?</DialogTitle>
          <DialogDescription>
            It leaves the website at once and can&apos;t be brought back. To take it off the website
            for a while, hide it instead.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <DialogClose render={<Button variant="outline" disabled={run.isBusy} />}>
            Keep it
          </DialogClose>
          <Button
            variant="destructive"
            state={run.state}
            loadingLabel="Deleting…"
            successLabel="Deleted"
            errorLabel="Not deleted"
            onClick={() => {
              void run.run();
            }}
          >
            Delete
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
