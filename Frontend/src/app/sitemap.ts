import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { readPublicSiteOnServer } from "@/features/website/api/website.server";
import { siteBaseUrl } from "@/features/website/lib/site-seo";

/**
 * SITE-013 · The one public page, at the address the admin set in the SEO settings. Empty until
 * that address is set: a sitemap needs absolute links.
 */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection();
  const site = await readPublicSiteOnServer();
  const base = site === null ? null : siteBaseUrl(site);
  if (site === null || base === null) return [];
  return [
    {
      url: base.href,
      lastModified: site.updatedAt,
      changeFrequency: "weekly",
      priority: 1,
    },
  ];
}
