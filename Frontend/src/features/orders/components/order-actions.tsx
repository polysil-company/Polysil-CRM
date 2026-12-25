"use client";

import {
  PackageIcon,
  Cancel01Icon,
  Delete02Icon,
  DeliveryTruck01Icon,
  Edit02Icon,
  FileEditIcon,
  MoreVerticalIcon,
  PackageRemoveIcon,
  SentIcon,
} from "@hugeicons/core-free-icons";
import Link from "next/link";
import { parseAsStringLiteral, useQueryState } from "nuqs";
import { useState } from "react";
import type * as React from "react";

import { PdfLinkButton } from "@/components/patterns/pdf-link-button";
import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button-variants";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Icon } from "@/components/ui/icon";
import { getOrderPdf } from "@/features/orders/api/orders.api";
import type { Order } from "@/features/orders/api/orders.schemas";
import { useOrderActions } from "@/features/orders/hooks/use-order-actions";
import { createLogger } from "@/lib/logger";

import { OrderActionDialog, type OrderDialog } from "./order-action-dialog";

const log = createLogger({
  file: "features/orders/components/order-actions.tsx",
  dataId: "SO-002",
});

/**
 * SO-002, SO-014 · The order's PDF at every stage (FS-095). A draft or submitted order's PDF is
 * made on the click, marked as not approved, so it keys on `status`: `pdf_state` stays `none`
 * until approval. After approval the stored copy follows `pdf_state`. Staff also get the
 * internal copy with the approval trail (FS-091): `pdf_internal_state` is null for a dealer, and
 * a copy that failed is hidden. A cancelled order has no PDF.
 */
function OrderPdfButtons({ order }: { order: Order }): React.JSX.Element | null {
  if (order.status === "cancelled") return null;
  const beforeApproval = order.status === "draft" || order.status === "submitted";
  if (!beforeApproval && order.approvedAt === null) return null;
  const internal = order.pdfInternalState;
  const showInternal =
    internal !== null && (beforeApproval || internal === "ready" || internal === "pending");
  return (
    <>
      <PdfLinkButton
        getLink={() => getOrderPdf(order.id)}
        pdfState={beforeApproval ? "ready" : order.pdfState}
        logger={log}
        dataId="SO-002"
        label={
          order.status === "draft"
            ? "Download draft PDF"
            : order.status === "submitted"
              ? "Download PDF (pending approval)"
              : "Download PDF"
        }
      />
      {showInternal ? (
        <PdfLinkButton
          getLink={() => getOrderPdf(order.id, "internal")}
          pdfState={beforeApproval ? "ready" : internal}
          logger={log}
          dataId="SO-014"
          label="Download internal copy"
          pendingLabel="Preparing internal copy…"
        />
      ) : null}
    </>
  );
}

/**
 * SO-002 … SO-004, SO-007, DISP-002 · The order's actions, by its status and the user's
 * permissions. A draft is edited and submitted; an approved order opens its PDF, and Dispatch
 * records what leaves or closes the rest short. Amending, cancelling and deleting sit in the
 * "more" menu.
 * `?record=dispatch` opens "Record a dispatch" at once — the Dispatch queue links here so.
 */
export function OrderActions({ order }: { order: Order }): React.JSX.Element {
  const actions = useOrderActions(order);
  const [chosen, setDialog] = useState<OrderDialog | null>(null);
  const [record, setRecord] = useQueryState("record", parseAsStringLiteral(["dispatch"]));
  // A link's request counts only where the user may record one, on an order that can ship.
  const dialog: OrderDialog | null =
    chosen ?? (record === "dispatch" && actions.recordDispatch ? { kind: "dispatch" } : null);
  const hasMore = actions.closeShort || actions.amend || actions.cancel || actions.delete;
  const open = (next: OrderDialog): void => {
    setDialog(next);
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <OrderPdfButtons order={order} />
      {actions.editHeader ? (
        <Link
          href={`/sales-orders/${order.id}/edit`}
          className={buttonVariants({ variant: "outline" })}
        >
          <Icon icon={PackageIcon} />
          Edit items
        </Link>
      ) : null}
      {actions.editHeader ? (
        <Button
          variant="outline"
          onClick={() => {
            open({ kind: "edit" });
          }}
        >
          <Icon icon={Edit02Icon} />
          Edit delivery and terms
        </Button>
      ) : null}
      {actions.submit ? (
        <Button
          onClick={() => {
            open({ kind: "submit" });
          }}
        >
          <Icon icon={SentIcon} />
          {order.lastRejection === null ? "Submit for approval" : "Submit again"}
        </Button>
      ) : null}
      {actions.recordDispatch ? (
        <Button
          onClick={() => {
            open({ kind: "dispatch" });
          }}
        >
          <Icon icon={DeliveryTruck01Icon} />
          Record dispatch
        </Button>
      ) : null}

      {hasMore ? (
        <DropdownMenu>
          <DropdownMenuTrigger
            render={<Button variant="ghost" size="icon-md" aria-label="More actions" />}
          >
            <Icon icon={MoreVerticalIcon} />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-52">
            {actions.closeShort ? (
              <DropdownMenuItem
                onClick={() => {
                  open({ kind: "close-short" });
                }}
              >
                <Icon icon={PackageRemoveIcon} />
                Close short…
              </DropdownMenuItem>
            ) : null}
            {actions.amend ? (
              <DropdownMenuItem
                onClick={() => {
                  open({ kind: "amend" });
                }}
              >
                <Icon icon={FileEditIcon} />
                Amend order…
              </DropdownMenuItem>
            ) : null}
            {actions.cancel ? (
              <DropdownMenuItem
                variant="destructive"
                onClick={() => {
                  open({ kind: "cancel" });
                }}
              >
                <Icon icon={Cancel01Icon} />
                Cancel order…
              </DropdownMenuItem>
            ) : null}
            {actions.delete ? (
              <DropdownMenuItem
                variant="destructive"
                onClick={() => {
                  open({ kind: "delete" });
                }}
              >
                <Icon icon={Delete02Icon} />
                Delete draft…
              </DropdownMenuItem>
            ) : null}
          </DropdownMenuContent>
        </DropdownMenu>
      ) : null}

      <OrderActionDialog
        order={order}
        dialog={dialog}
        onClose={() => {
          setDialog(null);
          if (record !== null) void setRecord(null);
        }}
      />
    </div>
  );
}
