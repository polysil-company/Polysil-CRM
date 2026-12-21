"use client";

import { Edit02Icon } from "@hugeicons/core-free-icons";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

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
import { Icon } from "@/components/ui/icon";
import { PctField } from "@/features/commission/components/commission-parts";
import { commissionPctProblem, formatPct } from "@/features/commission/lib/commission-labels";
import { usePatchLead } from "@/features/leads/api/leads.mutations";
import type { Lead } from "@/features/leads/api/leads.schemas";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/leads/components/lead-commission-pct.tsx",
  dataId: "LEAD-010",
});

/** The refusals that say all there is to know, so they carry no reference to copy. */
const REFUSALS: Readonly<Record<string, { title: string; description: string }>> = {
  commission_pct_staff_only: {
    title: "Only Polysil staff set this",
    description: "The dealer's commission is set by whoever handles the lead at Polysil.",
  },
  commission_dealer_mismatch: {
    title: "The dealers don't match",
    description:
      "The lead's dealer is not the dealer on its subsidy application. Correct the dealer first.",
  },
  commission_settled: {
    title: "The commission is settled",
    description: "It is already approved or paid, so its % can't change.",
  },
};

/** What the field reads of a lead; the lead page passes the whole lead. */
export type CommissionPctLead = Pick<
  Lead,
  "id" | "stage" | "commissionPct" | "customerName" | "channelPartner"
>;

/** The stages whose commission % can still change: a won lead takes this field alone. */
function mayChange(lead: CommissionPctLead): boolean {
  return lead.stage !== "lost" && lead.stage !== "merged";
}

/**
 * LEAD-010 · FS-110 Part D: the dealer's commission on this lead, once a dealer is assigned. The
 * subsidy co-ordinator records stage 18 at this %, unless they type another. Staff who may edit
 * leads set or clear it; everyone else reads it.
 */
export function LeadCommissionPct({
  lead,
  canChange,
}: {
  lead: CommissionPctLead;
  /** Staff with leads.edit. A dealer login is refused by the backend anyway. */
  canChange: boolean;
}): React.JSX.Element {
  return (
    <span className="flex flex-wrap items-center gap-2">
      {lead.commissionPct === null ? (
        <span className="text-muted-foreground">Not set yet</span>
      ) : (
        <span className="font-medium tabular-nums">{formatPct(lead.commissionPct)}</span>
      )}
      {canChange && mayChange(lead) ? <CommissionPctDialog lead={lead} /> : null}
    </span>
  );
}

function CommissionPctDialog({ lead }: { lead: CommissionPctLead }): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<{ title: string; description: string } | null>(null);
  const patch = usePatchLead();
  const idempotency = useIdempotencyKey();
  const current = lead.commissionPct;

  const save = useAsyncAction({
    action: (pct: string | null) =>
      patch.mutateAsync({
        leadId: lead.id,
        body: { commission_pct: pct },
        idempotencyKey: idempotency.keyFor({ id: lead.id, commission_pct: pct }),
      }),
    logger: log,
    fn: "handleSetCommissionPct",
    dataId: "LEAD-010",
    onSuccess: (saved) => {
      idempotency.reset();
      toast.success(
        saved.commissionPct === null ? "Commission % cleared" : "Commission % saved",
        {
          description:
            saved.commissionPct === null
              ? `${saved.customerName} · ${saved.code}`
              : `${formatPct(saved.commissionPct)} to ${saved.channelPartner?.name ?? "the dealer"}.`,
        },
      );
      setOpen(false);
    },
    onError: (error) => {
      const field = readFieldErrors(error)?.commission_pct;
      if (field !== undefined) {
        setFieldError(field);
        return;
      }
      const known = isApiError(error) && error.code !== undefined ? REFUSALS[error.code] : undefined;
      const view = known ?? toUserFacingError(error);
      setRefusal({ title: view.title, description: view.description });
    },
  });

  function submit(event: React.FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    setRefusal(null);
    const trimmed = value.trim();
    const problem =
      trimmed === "" ? "Enter a %, like 5 or 4.5." : commissionPctProblem(trimmed);
    if (problem !== null) {
      setFieldError(problem);
      return;
    }
    void save.run(trimmed);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (save.isBusy) return;
        if (next) {
          setValue(current === null ? "" : String(Number(current)));
          setFieldError(null);
          setRefusal(null);
          save.reset();
        }
        setOpen(next);
      }}
    >
      <DialogTrigger
        render={
          <Button
            variant="ghost"
            size="sm"
            aria-label={
              current === null
                ? `Set the dealer's commission on ${lead.customerName}'s lead`
                : `Change the dealer's commission on ${lead.customerName}'s lead`
            }
          />
        }
      >
        <Icon icon={Edit02Icon} />
        {current === null ? "Set" : "Change"}
      </DialogTrigger>
      <DialogContent>
        <form noValidate className="flex min-h-0 flex-1 flex-col" onSubmit={submit}>
          <DialogHeader>
            <DialogTitle>Dealer commission</DialogTitle>
            <DialogDescription>
              {lead.channelPartner?.name ?? "The dealer"}&apos;s commission on this lead, 0 to 25%.
              Stage 18 is recorded at this % unless the co-ordinator types another.
            </DialogDescription>
          </DialogHeader>
          <DialogBody className="flex flex-col gap-4">
            <PctField
              id="lead-commission-pct"
              label="Commission %"
              value={value}
              error={fieldError}
              disabled={save.isBusy}
              onChange={(next) => {
                setValue(next);
                setFieldError(null);
              }}
            />
            {refusal === null ? null : (
              <div
                role="alert"
                className="flex flex-col gap-1 rounded-md border border-border bg-danger-soft p-3 text-sm"
              >
                <p className="font-medium text-danger">{refusal.title}</p>
                <p className="text-muted-foreground">{refusal.description}</p>
              </div>
            )}
          </DialogBody>
          <DialogFooter>
            {current === null ? null : (
              <Button
                type="button"
                variant="ghost"
                className="sm:mr-auto"
                disabled={save.isBusy}
                onClick={() => {
                  setRefusal(null);
                  void save.run(null);
                }}
              >
                Clear it
              </Button>
            )}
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
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
