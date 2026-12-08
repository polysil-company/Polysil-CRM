import type { Metadata } from "next";
import { connection } from "next/server";
import type * as React from "react";

import { readPublicSiteOnServer } from "@/features/website/api/website.server";
import { SiteFrontPage } from "@/features/website/components/site-front-page";
import { DEFAULT_PUBLIC_SITE } from "@/features/website/lib/site-defaults";
import { organizationJsonLd, siteMetadata } from "@/features/website/lib/site-seo";

export async function generateMetadata(): Promise<Metadata> {
  await connection();
  return siteMetadata((await readPublicSiteOnServer()) ?? DEFAULT_PUBLIC_SITE);
}

/**
 * SITE-001 · The website's front page at "/". Rendered for each request (the sign-in dialog
 * reads the URL), from content the server reads from the backend at most every five minutes.
 */
export default async function SiteFrontRoute(): Promise<React.JSX.Element> {
  await connection();
  const site = await readPublicSiteOnServer();
  return (
    <>
      <script
        type="application/ld+json"
        // eslint-disable-next-line react/no-danger -- JSON-LD as the Next.js guide renders it; organizationJsonLd escapes "<".
        dangerouslySetInnerHTML={{ __html: organizationJsonLd(site ?? DEFAULT_PUBLIC_SITE) }}
      />
      <SiteFrontPage initialSite={site} />
    </>
  );
}
