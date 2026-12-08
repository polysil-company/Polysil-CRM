"use client";

import { Clock01Icon } from "@hugeicons/core-free-icons";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { RelativeDate } from "@/components/patterns/relative-date";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Textarea } from "@/components/ui/textarea";
import { useAnswerWinRequest, useWithdrawWinRequest } from "@/features/leads/api/leads.mutations";
import type { Lead } from "@/features/leads/api/leads.schemas";
import { WIN_REQUEST_VIA_LABELS, winRequestRefusal } from "@/features/leads/lib/win-request";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useCloseAfterSuccess } from "@/hooks/use-close-after-success";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/leads/components/win-request-banner.tsx",
  dataId: "LEAD-021",
});

type WinRequest = NonNullable<Lead["winRequest"]>;

/** What the banner reads from a lead. */
type BannerLead = Pick<Lead, "id" | "customerName" | "channelPartner" | "winRequest">;

export interface WinRequestBannerProps {
  lead: BannerLead;
  /** Staff withdraw the request; a dealer or distributor confirms or declines it. */
  staff: boolean;
  /** Staff may withdraw only when they may edit the lead. */
  canEdit: boolean;
}

/**
 * LEAD-021 · A partner's lead staff marked won waits for the partner (FS-105). Staff see who
 * it waits for and can withdraw; the partner confirms the win, or says it is not won and why.
 * A partner is never told who asked.
 */
export function WinRequestBanner({
  lead,
  staff,
  canEdit,
}: WinRequestBannerProps): React.JSX.Element | null {
  const request = lead.winRequest;
  if (request === null) {
    return null;
  }
  const partner = lead.channelPartner?.name ?? "the partner";

  return (
    <section
      aria-label="Win waiting for the partner"
      className="flex flex-col gap-3 rounded-lg border border-border bg-info-soft p-3 text-sm text-foreground sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <Icon icon={Clock01Icon} className="mt-0.5 text-info" />
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="font-medium">
            {staff
              ? `Waiting for ${partner} to confirm the win`
              : "Waiting for you to confirm the win"}
          </p>
          <p className="text-muted-foreground">
            {staff
              ? "The lead keeps its stage until they answer. Lost, delete and merge wait too."
              : "Polysil marked this lead won. Confirm it if the customer bought, or say why not."}{" "}
            Asked <RelativeDate value={request.requestedAt} />
            {request.requestedBy === null ? null : <> by {request.requestedBy.name}</>} ·{" "}
            {WIN_REQUEST_VIA_LABELS[request.via]}.
          </p>
        </div>
      </div>
      {staff ? (
        canEdit ? (
          <WithdrawButton lead={lead} />
        ) : null
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <DeclineDialog lead={lead} request={request} />
          <ConfirmButton lead={lead} request={request} />
        </div>
      )}
    </section>
  );
}

function WithdrawButton({ lead }: { lead: BannerLead }): React.JSX.Element {
  const withdraw = useWithdrawWinRequest();
  const idempotency = useIdempotencyKey();
  const run = useAsyncAction({
    action: () =>
      withdraw.mutateAsync({
        leadId: lead.id,
        idempotencyKey: idempotency.keyFor({ withdraw: lead.id, at: lead.winRequest?.requestedAt }),
      }),
    logger: log,
    fn: "handleWithdrawWin",
    dataId: "LEAD-021",
    onSuccess: () => {
      idempotency.reset();
      toast.success("Win request withdrawn", {
        description: `${lead.customerName} can be worked again.`,
      });
    },
    onError: (error) => {
      const refusal = winRequestRefusal(error);
      toast.error(refusal.title, { description: refusal.description });
    },
  });
  return (
    <Button
      variant="outline"
      state={run.state}
      loadingLabel="Withdrawing…"
      successLabel="Withdrawn"
      errorLabel="Not withdrawn"
      onClick={() => {
        void run.run();
      }}
    >
      Withdraw
    </Button>
  );
}

function ConfirmButton({
  lead,
  request,
}: {
  lead: BannerLead;
  request: WinRequest;
}): React.JSX.Element {
  const answer = useAnswerWinRequest();
  const idempotency = useIdempotencyKey();
  const run = useAsyncAction({
    action: () => {
      const body = { decision: "confirm" as const, requested_at: request.requestedAt };
      return answer.mutateAsync({
        leadId: lead.id,
        body,
        idempotencyKey: idempotency.keyFor({ leadId: lead.id, ...body }),
      });
    },
    logger: log,
    fn: "handleConfirmWin",
    dataId: "LEAD-021",
    onSuccess: () => {
      idempotency.reset();
      toast.success("Lead won", { description: lead.customerName });
    },
    onError: (error) => {
      const refusal = winRequestRefusal(error);
      toast.error(refusal.title, { description: refusal.description });
    },
  });
  return (
    <Button
      state={run.state}
      loadingLabel="Confirming…"
      successLabel="Won"
      errorLabel="Not saved"
      onClick={() => {
        void run.run();
      }}
    >
      Confirm win
    </Button>
  );
}

function DeclineDialog({
  lead,
  request,
}: {
  lead: BannerLead;
  request: WinRequest;
}): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const [remark, setRemark] = useState("");
  const [remarkError, setRemarkError] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<{ title: string; description: string } | null>(null);
  const answer = useAnswerWinRequest();
  const idempotency = useIdempotencyKey();
  const close = (): void => {
    setOpen(false);
  };
  const closeSoon = useCloseAfterSuccess(close);

  const run = useAsyncAction({
    action: (text: string) => {
      const body = {
        decision: "decline" as const,
        requested_at: request.requestedAt,
        remark: text,
      };
      return answer.mutateAsync({
        leadId: lead.id,
        body,
        idempotencyKey: idempotency.keyFor({ leadId: lead.id, ...body }),
      });
    },
    logger: log,
    fn: "handleDeclineWin",
    dataId: "LEAD-021",
    onSuccess: () => {
      idempotency.reset();
      toast.success("Told Polysil it is not won", { description: lead.customerName });
      closeSoon();
    },
    onError: (error) => {
      const view = winRequestRefusal(error);
      if (view.stale) {
        toast.error(view.title, { description: view.description });
        close();
        return;
      }
      if (view.remark) {
        setRemarkError(view.description);
        return;
      }
      setRefusal({ title: view.title, description: view.description });
    },
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (run.isBusy) return;
        if (next) {
          setRemark("");
          setRemarkError(null);
          setRefusal(null);
        }
        setOpen(next);
      }}
    >
      <DialogTrigger render={<Button variant="outline" />}>Not won</DialogTrigger>
      <DialogContent size="sm">
        <form
          noValidate
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(event) => {
            event.preventDefault();
            const text = remark.trim();
            if (text === "") {
              setRemarkError("Say why it is not won");
              return;
            }
            setRemarkError(null);
            setRefusal(null);
            void run.run(text);
          }}
        >
          <DialogHeader>
            <DialogTitle>Not won</DialogTitle>
            <DialogDescription>
              {lead.customerName} stays at its stage, and the staff who asked are told why.
            </DialogDescription>
          </DialogHeader>
          <DialogBody>
            <Field data-invalid={remarkError === null ? undefined : true}>
              <FieldLabel htmlFor="win-decline-remark">Why is it not won?</FieldLabel>
              <Textarea
                id="win-decline-remark"
                rows={3}
                value={remark}
                aria-invalid={remarkError === null ? undefined : true}
                aria-describedby={
                  remarkError === null
                    ? "win-decline-remark-description"
                    : "win-decline-remark-error"
                }
                onChange={(event) => {
                  setRemark(event.target.value);
                }}
              />
              {remarkError === null ? (
                <FieldDescription id="win-decline-remark-description">
                  For example, the farmer bought elsewhere.
                </FieldDescription>
              ) : null}
              <FieldError id="win-decline-remark-error">{remarkError ?? undefined}</FieldError>
            </Field>
            {refusal === null ? null : (
              <p
                role="alert"
                className="mt-4 rounded-md border border-border bg-danger-soft p-3 text-sm text-danger"
              >
                <span className="font-medium">{refusal.title}.</span> {refusal.description}
              </p>
            )}
          </DialogBody>
          <DialogFooter>
            <DialogClose render={<Button type="button" variant="outline" disabled={run.isBusy} />}>
              Cancel
            </DialogClose>
            <Button
              type="submit"
              variant="destructive"
              state={run.state}
              loadingLabel="Sending…"
              successLabel="Sent"
              errorLabel="Not sent"
            >
              Not won
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
