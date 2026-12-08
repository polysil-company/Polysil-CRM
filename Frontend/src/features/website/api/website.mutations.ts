"use client";

import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { portalKeys } from "@/features/portal/api/portal.queries";
import type { PortalMe } from "@/features/portal/api/portal.schemas";

import {
  createPortalComplaint,
  createPortalEnquiry,
  createPortalFeedback,
  createPortalProfile,
  createSiteItem,
  deleteSiteItem,
  reorderSiteItems,
  updateSiteItem,
  updateSiteSettings,
  uploadSiteMedia,
} from "./website.api";
import { websiteKeys } from "./website.queries";
import type {
  AdminContent,
  PortalComplaintCreated,
  PortalComplaintRequest,
  PortalEnquiryCreated,
  PortalEnquiryRequest,
  PortalFeedback,
  PortalFeedbackRequest,
  PortalProfileRequest,
  SiteItem,
  SiteItemCreateRequest,
  SiteItemOrderRequest,
  SiteItemPatchRequest,
  SiteMedia,
  SiteMediaPurpose,
  SiteSettings,
  SiteSettingsPatchRequest,
} from "./website.schemas";

/** The website itself re-reads after an admin change, so a preview shows it at once. */
function refreshWebsite(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: websiteKeys.memberSite() });
  void queryClient.invalidateQueries({ queryKey: websiteKeys.publicSite() });
}

/** Writes one item into the admin's cached content: replaced in place, or added at the end. */
function putItem(queryClient: QueryClient, item: SiteItem): void {
  queryClient.setQueryData<AdminContent>(websiteKeys.admin(), (content) => {
    if (content === undefined) return content;
    const exists = content.items.some((candidate) => candidate.id === item.id);
    return {
      ...content,
      items: exists
        ? content.items.map((candidate) => (candidate.id === item.id ? item : candidate))
        : [...content.items, item],
    };
  });
}

/* ── The farmer's actions ─────────────────────────────────────────────────── */

/** SITE-003 · A new visitor's details; the answer is their record as it now stands. */
export function useCreatePortalProfile(): UseMutationResult<
  PortalMe,
  Error,
  { readonly body: PortalProfileRequest; readonly idempotencyKey: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...portalKeys.all, "profile"],
    mutationFn: createPortalProfile,
    meta: { dataId: "SITE-003" },
    onSuccess: (me) => {
      queryClient.setQueryData(portalKeys.me(), me);
      void queryClient.invalidateQueries({ queryKey: portalKeys.enquiries() });
    },
  });
}

/** SITE-005 · Raise a complaint; refreshes their complaints. */
export function useCreatePortalComplaint(): UseMutationResult<
  PortalComplaintCreated,
  Error,
  { readonly body: PortalComplaintRequest; readonly idempotencyKey: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...portalKeys.all, "complaint"],
    mutationFn: createPortalComplaint,
    meta: { dataId: "SITE-005" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: portalKeys.complaints() });
    },
  });
}

/** SITE-006 · Send a new request; refreshes their enquiries. */
export function useCreatePortalEnquiry(): UseMutationResult<
  PortalEnquiryCreated,
  Error,
  { readonly body: PortalEnquiryRequest; readonly idempotencyKey: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...portalKeys.all, "enquiry"],
    mutationFn: createPortalEnquiry,
    meta: { dataId: "SITE-006" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: portalKeys.enquiries() });
    },
  });
}

/** SITE-007 · General feedback. Nothing on screen lists it, so nothing to refresh. */
export function useCreatePortalFeedback(): UseMutationResult<
  PortalFeedback,
  Error,
  { readonly body: PortalFeedbackRequest; readonly idempotencyKey: string }
> {
  return useMutation({
    mutationKey: [...portalKeys.all, "feedback"],
    mutationFn: createPortalFeedback,
    meta: { dataId: "SITE-007" },
  });
}

/* ── The admin tab ────────────────────────────────────────────────────────── */

/** SITE-009 · Add an item. */
export function useCreateSiteItem(): UseMutationResult<
  SiteItem,
  Error,
  { readonly body: SiteItemCreateRequest; readonly idempotencyKey: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...websiteKeys.all, "create"],
    mutationFn: createSiteItem,
    meta: { dataId: "SITE-009" },
    onSuccess: (item) => {
      putItem(queryClient, item);
      refreshWebsite(queryClient);
    },
  });
}

/** SITE-009 · Edit, hide or show an item. */
export function useUpdateSiteItem(): UseMutationResult<
  SiteItem,
  Error,
  {
    readonly itemId: string;
    readonly body: SiteItemPatchRequest;
    readonly idempotencyKey: string;
  }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...websiteKeys.all, "update"],
    mutationFn: updateSiteItem,
    meta: { dataId: "SITE-009" },
    onSuccess: (item) => {
      putItem(queryClient, item);
      refreshWebsite(queryClient);
    },
  });
}

/** SITE-009 · Delete an item. A 404 means it was already gone: the list is re-read either way. */
export function useDeleteSiteItem(): UseMutationResult<
  void,
  Error,
  { readonly itemId: string; readonly idempotencyKey: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...websiteKeys.all, "delete"],
    mutationFn: deleteSiteItem,
    meta: { dataId: "SITE-009" },
    onSuccess: (_, { itemId }) => {
      queryClient.setQueryData<AdminContent>(websiteKeys.admin(), (content) =>
        content === undefined
          ? content
          : { ...content, items: content.items.filter((item) => item.id !== itemId) },
      );
      refreshWebsite(queryClient);
    },
    onError: () => {
      void queryClient.invalidateQueries({ queryKey: websiteKeys.admin() });
    },
  });
}

/**
 * SITE-010 · Reorder a section. The new order shows at once; if the save fails the list goes
 * back to what the server holds.
 */
export function useReorderSiteItems(): UseMutationResult<
  SiteItem[],
  Error,
  { readonly body: SiteItemOrderRequest; readonly idempotencyKey: string },
  { readonly previous: AdminContent | undefined }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...websiteKeys.all, "reorder"],
    mutationFn: reorderSiteItems,
    meta: { dataId: "SITE-010" },
    onMutate: async ({ body }) => {
      await queryClient.cancelQueries({ queryKey: websiteKeys.admin() });
      const previous = queryClient.getQueryData<AdminContent>(websiteKeys.admin());
      queryClient.setQueryData<AdminContent>(websiteKeys.admin(), (content) => {
        if (content === undefined) return content;
        const rank = new Map(body.ids.map((id, index) => [id, index]));
        return {
          ...content,
          items: content.items.map((item) => {
            const position = rank.get(item.id);
            return position === undefined ? item : { ...item, position };
          }),
        };
      });
      return { previous };
    },
    onError: (_error, _variables, context) => {
      if (context?.previous !== undefined) {
        queryClient.setQueryData(websiteKeys.admin(), context.previous);
      }
    },
    onSuccess: (items) => {
      for (const item of items) putItem(queryClient, item);
      refreshWebsite(queryClient);
    },
  });
}

/** SITE-011 · Upload one image or file; the caller attaches it to an item or a setting. */
export function useUploadSiteMedia(): UseMutationResult<
  SiteMedia,
  Error,
  {
    readonly file: Blob & { readonly name: string };
    readonly purpose: SiteMediaPurpose;
    readonly idempotencyKey: string;
  }
> {
  return useMutation({
    mutationKey: [...websiteKeys.all, "upload"],
    mutationFn: uploadSiteMedia,
    meta: { dataId: "SITE-011" },
  });
}

/** SITE-012 · Save settings. */
export function useUpdateSiteSettings(): UseMutationResult<
  SiteSettings,
  Error,
  { readonly body: SiteSettingsPatchRequest; readonly idempotencyKey: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: [...websiteKeys.all, "settings"],
    mutationFn: updateSiteSettings,
    meta: { dataId: "SITE-012" },
    onSuccess: (settings) => {
      queryClient.setQueryData<AdminContent>(websiteKeys.admin(), (content) =>
        content === undefined ? content : { ...content, settings },
      );
      refreshWebsite(queryClient);
    },
  });
}
