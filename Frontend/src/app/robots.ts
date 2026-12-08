import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { readPublicSiteOnServer } from "@/features/website/api/website.server";
import { DEFAULT_PUBLIC_SITE } from "@/features/website/lib/site-defaults";
import { siteBaseUrl } from "@/features/website/lib/site-seo";

/**
 * SITE-013 · Search engines may read the website's front page and the files it needs to render;
 * nothing else. Every other page is behind sign-in, and the CRM says `noindex` as well.
 */
export default async function robots(): Promise<MetadataRoute.Robots> {
  await connection();
  const base = siteBaseUrl((await readPublicSiteOnServer()) ?? DEFAULT_PUBLIC_SITE);
  return {
    rules: {
      userAgent: "*",
      allow: ["/$", "/_next/", "/website-samples/"],
      disallow: "/",
    },
    ...(base === null ? {} : { sitemap: new URL("/sitemap.xml", base).href }),
  };
}
