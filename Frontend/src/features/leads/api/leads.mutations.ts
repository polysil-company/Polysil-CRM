"use client";

import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { quotationKeys } from "@/features/quotations/api/quotations.queries";

import {
  addLeadNote,
  answerWinRequest,
  assignLead,
  createLead,
  deleteLead,
  dismissDuplicate,
  mergeLead,
  patchLead,
  reopenLead,
  restoreLead,
  transitionLead,
  withdrawWinRequest,
  type AddLeadNoteInput,
  type AssignLeadInput,
  type CreateLeadInput,
  type ReopenLeadInput,
  type TransitionLeadInput,
} from "./leads.api";
import { leadKeys, leadTimelineQueryOptions } from "./leads.queries";
import type { Lead, TimelineEvent } from "./leads.schemas";

/**
 * LEAD-002. On success the new lead is cached for its detail page, and every lead list and
 * the count refetch in the background (not awaited, so the button shows success at once).
 */
export function useCreateLead(): UseMutationResult<Lead, Error, CreateLeadInput> {
  const queryClient = useQueryClient();

  return useMutation({
    mutationKey: [...leadKeys.all, "create"],
    mutationFn: createLead,
    meta: { dataId: "LEAD-002" },
    onSuccess: (lead) => {
      queryClient.setQueryData(leadKeys.detail(lead.id), lead);
      void queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      void queryClient.invalidateQueries({ queryKey: leadKeys.stats() });
    },
  });
}

/**
 * LEAD-006. A note is a timeline entry and moves the lead's last activity and score, so the
 * timeline, the lead and the lists refetch in the background once it is saved.
 */
export function useAddLeadNote(): UseMutationResult<TimelineEvent, Error, AddLeadNoteInput> {
  const queryClient = useQueryClient();

  return useMutation({
    mutationKey: [...leadKeys.all, "note"],
    mutationFn: addLeadNote,
    meta: { dataId: "LEAD-006" },
    onSuccess: (event, { leadId }) => {
      // Shown at once at the top of the timeline; the refetch below confirms it.
      queryClient.setQueryData(leadTimelineQueryOptions(leadId).queryKey, (data) => {
        const [newest, ...older] = data?.pages ?? [];
        if (data === undefined || newest === undefined) {
          return data;
        }
        if (newest.items.some((item) => item.id === event.id)) {
          return data;
        }
        return { ...data, pages: [{ ...newest, items: [event, ...newest.items] }, ...older] };
      });
      // The detail key is a prefix of the timeline's, so this refreshes both.
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
      void queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
    },
  });
}

/**
 * After a stage change or an assignment: the lead on screen takes the backend's answer, and
 * its timeline, every list and the counts refetch in the background.
 */
function applyLeadChange(queryClient: QueryClient, lead: Lead): void {
  queryClient.setQueryData(leadKeys.detail(lead.id), lead);
  void queryClient.invalidateQueries({ queryKey: leadKeys.timeline(lead.id) });
  void queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
  void queryClient.invalidateQueries({ queryKey: leadKeys.stats() });
}

/** LEAD-007 · Contact, qualify, win or lose a lead. */
export function useTransitionLead(): UseMutationResult<Lead, Error, TransitionLeadInput> {
  const queryClient = useQueryClient();

  return useMutation({
    mutationKey: [...leadKeys.all, "transition"],
    mutationFn: transitionLead,
    meta: { dataId: "LEAD-007" },
    onSuccess: (lead) => {
      applyLeadChange(queryClient, lead);
    },
    onError: (_error, { leadId }) => {
      // A refusal usually means the lead moved on elsewhere: show the latest.
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
    },
  });
}

/** LEAD-007 · Bring a lost lead back. */
export function useReopenLead(): UseMutationResult<Lead, Error, ReopenLeadInput> {
  const queryClient = useQueryClient();

  return useMutation({
    mutationKey: [...leadKeys.all, "reopen"],
    mutationFn: reopenLead,
    meta: { dataId: "LEAD-007" },
    onSuccess: (lead) => {
      applyLeadChange(queryClient, lead);
    },
    onError: (_error, { leadId }) => {
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
    },
  });
}

/** LEAD-008 · Give the lead an owner or a channel partner, or clear either. */
export function useAssignLead(): UseMutationResult<Lead, Error, AssignLeadInput> {
  const queryClient = useQueryClient();

  return useMutation({
    mutationKey: [...leadKeys.all, "assign"],
    mutationFn: assignLead,
    meta: { dataId: "LEAD-008" },
    onSuccess: (lead, { body }) => {
      applyLeadChange(queryClient, lead);
      if (body.assigned_partner_id !== undefined) {
        // The lead's draft quotations take the new partner and its tier's prices (walk 10 Oct).
        void queryClient.invalidateQueries({ queryKey: quotationKeys.all });
      }
    },
    onError: (_error, { leadId }) => {
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
    },
  });
}

/** LEAD-010 · Correct the lead's own fields. */
export function usePatchLead(): UseMutationResult<Lead, Error, Parameters<typeof patchLead>[0]> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "patch"],
    mutationFn: patchLead,
    meta: { dataId: "LEAD-010" },
    onSuccess: (lead) => {
      applyLeadChange(queryClient, lead);
    },
  });
}

/** LEAD-011 · Delete a lead. The page leaves it, so the lists and counts refetch. */
export function useDeleteLead(): UseMutationResult<void, Error, Parameters<typeof deleteLead>[0]> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "delete"],
    mutationFn: deleteLead,
    meta: { dataId: "LEAD-011" },
    onSuccess: (_result, { leadId }) => {
      queryClient.removeQueries({ queryKey: leadKeys.detail(leadId) });
      void queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      void queryClient.invalidateQueries({ queryKey: leadKeys.stats() });
      void queryClient.invalidateQueries({ queryKey: leadKeys.duplicates() });
    },
  });
}

/** LEAD-020 · Bring a deleted lead back: it leaves the deleted list and rejoins the leads. */
export function useRestoreLead(): UseMutationResult<
  Lead,
  Error,
  Parameters<typeof restoreLead>[0]
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "restore"],
    mutationFn: restoreLead,
    meta: { dataId: "LEAD-020" },
    onSuccess: (lead) => {
      applyLeadChange(queryClient, lead);
      // The duplicate pairs the delete closed are open again.
      void queryClient.invalidateQueries({ queryKey: leadKeys.duplicates() });
    },
  });
}

/** LEAD-012 · Not a duplicate: the pair leaves the queue; both leads refetch. */
export function useDismissDuplicate(): UseMutationResult<
  { linkId: string },
  Error,
  Parameters<typeof dismissDuplicate>[0]
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "dismiss-duplicate"],
    mutationFn: dismissDuplicate,
    meta: { dataId: "LEAD-012" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: leadKeys.duplicates() });
      void queryClient.invalidateQueries({ queryKey: leadKeys.details() });
    },
  });
}

/** LEAD-012 · Merge one lead into another; the survivor comes back. */
export function useMergeLead(): UseMutationResult<Lead, Error, Parameters<typeof mergeLead>[0]> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "merge"],
    mutationFn: mergeLead,
    meta: { dataId: "LEAD-012" },
    onSuccess: (survivor, { leadId }) => {
      applyLeadChange(queryClient, survivor);
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
      void queryClient.invalidateQueries({ queryKey: leadKeys.duplicates() });
    },
  });
}

/**
 * LEAD-021 · The partner's answer to a win request: confirmed, the lead comes back won;
 * declined, it comes back at its stage with nothing waiting. On a refusal the lead refetches:
 * a 409 means the request on screen is out of date.
 */
export function useAnswerWinRequest(): UseMutationResult<
  Lead,
  Error,
  Parameters<typeof answerWinRequest>[0]
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "answer-win"],
    mutationFn: answerWinRequest,
    meta: { dataId: "LEAD-021" },
    onSuccess: (lead) => {
      applyLeadChange(queryClient, lead);
    },
    onError: (_error, { leadId }) => {
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
    },
  });
}

/** LEAD-021 · Staff take back a win request; the 204 has no body, so the lead refetches. */
export function useWithdrawWinRequest(): UseMutationResult<
  void,
  Error,
  Parameters<typeof withdrawWinRequest>[0]
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...leadKeys.all, "withdraw-win"],
    mutationFn: withdrawWinRequest,
    meta: { dataId: "LEAD-021" },
    onSettled: (_result, _error, { leadId }) => {
      void queryClient.invalidateQueries({ queryKey: leadKeys.detail(leadId) });
      void queryClient.invalidateQueries({ queryKey: leadKeys.timeline(leadId) });
      void queryClient.invalidateQueries({ queryKey: leadKeys.lists() });
      void queryClient.invalidateQueries({ queryKey: leadKeys.stats() });
    },
  });
}
