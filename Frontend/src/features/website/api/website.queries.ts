import { queryOptions } from "@tanstack/react-query";

import { getAdminContent, getMemberSite, getPublicSite } from "./website.api";
import type { PublicSite } from "./website.schemas";

/** Query keys for the website. `websiteKeys.all` covers everything the site and its admin read. */
export const websiteKeys = {
  all: ["website"] as const,
  publicSite: () => [...websiteKeys.all, "public"] as const,
  memberSite: () => [...websiteKeys.all, "member"] as const,
  admin: () => [...websiteKeys.all, "admin"] as const,
};

/**
 * SITE-001 · The front page. `initialData` is what the server rendered (when it could reach the
 * API), so the page shows at once and the browser refreshes it quietly.
 */
export function publicSiteQueryOptions(initialData?: PublicSite) {
  return queryOptions({
    queryKey: websiteKeys.publicSite(),
    queryFn: ({ signal }) => getPublicSite(signal),
    meta: { dataId: "SITE-001" },
    staleTime: 5 * 60_000,
    ...(initialData === undefined ? {} : { initialData }),
  });
}

/** SITE-004 · The signed-in website. Changes rarely: five minutes before it is re-read. */
export function memberSiteQueryOptions() {
  return queryOptions({
    queryKey: websiteKeys.memberSite(),
    queryFn: ({ signal }) => getMemberSite(signal),
    meta: { dataId: "SITE-004" },
    staleTime: 5 * 60_000,
  });
}

/** SITE-008 · The admin tab: every item and the settings. */
export function adminContentQueryOptions() {
  return queryOptions({
    queryKey: websiteKeys.admin(),
    queryFn: ({ signal }) => getAdminContent(signal),
    meta: { dataId: "SITE-008" },
  });
}
