import { z } from "zod";

import { portalMeSchema, type PortalMe } from "@/features/portal/api/portal.schemas";
import { apiRequest } from "@/lib/api/client";
import { createLogger } from "@/lib/logger";

import {
  adminContentResponseSchema,
  memberSiteResponseSchema,
  portalComplaintCreatedSchema,
  portalEnquiryCreatedSchema,
  portalFeedbackSchema,
  publicSiteResponseSchema,
  siteItemListResponseSchema,
  siteItemResponseSchema,
  siteMediaResponseSchema,
  siteSettingsResponseSchema,
  type AdminContent,
  type MemberSite,
  type PortalComplaintCreated,
  type PortalComplaintRequest,
  type PortalEnquiryCreated,
  type PortalEnquiryRequest,
  type PortalFeedback,
  type PortalFeedbackRequest,
  type PortalProfileRequest,
  type PublicSite,
  type SiteItem,
  type SiteItemCreateRequest,
  type SiteItemOrderRequest,
  type SiteItemPatchRequest,
  type SiteMedia,
  type SiteMediaPurpose,
  type SiteSettings,
  type SiteSettingsPatchRequest,
} from "./website.schemas";

const log = createLogger({ file: "features/website/api/website.api.ts", dataId: "SITE-001" });

/** Uploads over a field connection take longer than a JSON call. */
const UPLOAD_TIMEOUT_MS = 120_000;

function itemPath(itemId: string): `/website/items/${string}` {
  return `/website/items/${encodeURIComponent(itemId)}`;
}

/* ── The website's own reads ──────────────────────────────────────────────── */

/** SITE-001 · GET /public/site — the front page. No sign-in. */
export function getPublicSite(signal?: AbortSignal): Promise<PublicSite> {
  return apiRequest({
    dataId: "SITE-001",
    logger: log,
    fn: "getPublicSite",
    path: "/public/site",
    schema: publicSiteResponseSchema,
    auth: "none",
    signal,
  });
}

/** SITE-004 · GET /portal/site — everything the client's sheet lists, for anyone signed in. */
export function getMemberSite(signal?: AbortSignal): Promise<MemberSite> {
  return apiRequest({
    dataId: "SITE-004",
    logger: log,
    fn: "getMemberSite",
    path: "/portal/site",
    schema: memberSiteResponseSchema,
    signal,
  });
}

/* ── The farmer's actions ─────────────────────────────────────────────────── */

/** SITE-003 · POST /portal/profile — a new visitor's name and place. 409 `profile_complete`. */
export function createPortalProfile({
  body,
  idempotencyKey,
}: {
  readonly body: PortalProfileRequest;
  readonly idempotencyKey: string;
}): Promise<PortalMe> {
  return apiRequest({
    dataId: "SITE-003",
    logger: log,
    fn: "createPortalProfile",
    method: "POST",
    path: "/portal/profile",
    body,
    idempotencyKey,
    schema: portalMeSchema,
  });
}

/**
 * SITE-005 · POST /portal/complaints (FS-096). 409 `profile_required`; 422 `order_not_yours`,
 * `no_territory`, a field; 503 `no_checker`; 429 `too_many`.
 */
export function createPortalComplaint({
  body,
  idempotencyKey,
}: {
  readonly body: PortalComplaintRequest;
  readonly idempotencyKey: string;
}): Promise<PortalComplaintCreated> {
  return apiRequest({
    dataId: "SITE-005",
    logger: log,
    fn: "createPortalComplaint",
    method: "POST",
    path: "/portal/complaints",
    body,
    idempotencyKey,
    schema: portalComplaintCreatedSchema,
  });
}

/**
 * SITE-006 · POST /portal/enquiries — a new request, which becomes a lead. `product_ids` are
 * website product item ids (FS-097). Past three a day: 200 with the latest, `created: false`.
 */
export function createPortalEnquiry({
  body,
  idempotencyKey,
}: {
  readonly body: PortalEnquiryRequest;
  readonly idempotencyKey: string;
}): Promise<PortalEnquiryCreated> {
  return apiRequest({
    dataId: "SITE-006",
    logger: log,
    fn: "createPortalEnquiry",
    method: "POST",
    path: "/portal/enquiries",
    body,
    idempotencyKey,
    schema: portalEnquiryCreatedSchema,
  });
}

/** SITE-007 · POST /portal/feedback. 409 `profile_required`; 429 `too_many` past three a day. */
export function createPortalFeedback({
  body,
  idempotencyKey,
}: {
  readonly body: PortalFeedbackRequest;
  readonly idempotencyKey: string;
}): Promise<PortalFeedback> {
  return apiRequest({
    dataId: "SITE-007",
    logger: log,
    fn: "createPortalFeedback",
    method: "POST",
    path: "/portal/feedback",
    body,
    idempotencyKey,
    schema: portalFeedbackSchema,
  });
}

/* ── The admin tab ────────────────────────────────────────────────────────── */

/** SITE-008 · GET /website/content — every item, hidden ones included, and the settings. */
export function getAdminContent(signal?: AbortSignal): Promise<AdminContent> {
  return apiRequest({
    dataId: "SITE-008",
    logger: log,
    fn: "getAdminContent",
    path: "/website/content",
    schema: adminContentResponseSchema,
    signal,
  });
}

/** SITE-009 · POST /website/items. 422 with `fields` (`group_id`, `media_ids` among them). */
export function createSiteItem({
  body,
  idempotencyKey,
}: {
  readonly body: SiteItemCreateRequest;
  readonly idempotencyKey: string;
}): Promise<SiteItem> {
  return apiRequest({
    dataId: "SITE-009",
    logger: log,
    fn: "createSiteItem",
    method: "POST",
    path: "/website/items",
    body,
    idempotencyKey,
    schema: siteItemResponseSchema,
  });
}

/** SITE-009 · PATCH /website/items/{id}. 404 when someone else deleted it. */
export function updateSiteItem({
  itemId,
  body,
  idempotencyKey,
}: {
  readonly itemId: string;
  readonly body: SiteItemPatchRequest;
  readonly idempotencyKey: string;
}): Promise<SiteItem> {
  return apiRequest({
    dataId: "SITE-009",
    logger: log,
    fn: "updateSiteItem",
    method: "PATCH",
    path: itemPath(itemId),
    body,
    idempotencyKey,
    schema: siteItemResponseSchema,
  });
}

/** SITE-009 · DELETE /website/items/{id}. 409 `group_has_members` for a team group in use. */
export async function deleteSiteItem({
  itemId,
  idempotencyKey,
}: {
  readonly itemId: string;
  readonly idempotencyKey: string;
}): Promise<void> {
  await apiRequest({
    dataId: "SITE-009",
    logger: log,
    fn: "deleteSiteItem",
    method: "DELETE",
    path: itemPath(itemId),
    idempotencyKey,
    schema: z.undefined(),
  });
}

/** SITE-010 · PUT /website/items/order — the section's items as they now stand. */
export function reorderSiteItems({
  body,
  idempotencyKey,
}: {
  readonly body: SiteItemOrderRequest;
  readonly idempotencyKey: string;
}): Promise<SiteItem[]> {
  return apiRequest({
    dataId: "SITE-010",
    logger: log,
    fn: "reorderSiteItems",
    method: "PUT",
    path: "/website/items/order",
    body,
    idempotencyKey,
    schema: siteItemListResponseSchema,
  });
}

/**
 * SITE-011 · POST /website/media — one file, multipart. 413 too large; 415 a type the purpose
 * doesn't take. The same file again answers with the one already stored.
 */
export function uploadSiteMedia({
  file,
  purpose,
  idempotencyKey,
}: {
  /** A picked `File`, or any named Blob. */
  readonly file: Blob & { readonly name: string };
  readonly purpose: SiteMediaPurpose;
  readonly idempotencyKey: string;
}): Promise<SiteMedia> {
  const body = new FormData();
  body.append("file", file, file.name);
  body.append("purpose", purpose);
  return apiRequest({
    dataId: "SITE-011",
    logger: log,
    fn: "uploadSiteMedia",
    method: "POST",
    path: "/website/media",
    body,
    idempotencyKey,
    timeoutMs: UPLOAD_TIMEOUT_MS,
    schema: siteMediaResponseSchema,
  });
}

/** SITE-012 · PATCH /website/settings — the settings as they now stand. */
export function updateSiteSettings({
  body,
  idempotencyKey,
}: {
  readonly body: SiteSettingsPatchRequest;
  readonly idempotencyKey: string;
}): Promise<SiteSettings> {
  return apiRequest({
    dataId: "SITE-012",
    logger: log,
    fn: "updateSiteSettings",
    method: "PATCH",
    path: "/website/settings",
    body,
    idempotencyKey,
    schema: siteSettingsResponseSchema,
  });
}
