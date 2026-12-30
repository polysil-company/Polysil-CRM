import type { Metadata } from "next";
import { connection } from "next/server";
import type * as React from "react";

import { ThemeToggle } from "@/components/layout/theme-toggle";
import { readPublicSiteOnServer } from "@/features/website/api/website.server";
import { SiteSignInPage } from "@/features/website/components/site-sign-in-page";
import { DEFAULT_PUBLIC_SITE } from "@/features/website/lib/site-defaults";
import { organizationJsonLd, siteMetadata } from "@/features/website/lib/site-seo";
import { safeNextPath } from "@/lib/auth/redirects";

export async function generateMetadata(): Promise<Metadata> {
  await connection();
  return siteMetadata((await readPublicSiteOnServer()) ?? DEFAULT_PUBLIC_SITE);
}

function firstValue(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/**
 * SITE-001, SITE-002 · The website's address opens on its sign-in: the client wants every detail
 * shown only after login. Rendered for each request, from content the server reads from the
 * backend at most every five minutes, so search engines still read who Polysil is.
 * `?next=/portal/team` opens that member page after signing in.
 */
export default async function SiteSignInRoute({
  searchParams,
}: PageProps<"/">): Promise<React.JSX.Element> {
  await connection();
  const [site, params] = await Promise.all([readPublicSiteOnServer(), searchParams]);
  return (
    <>
      <script
        type="application/ld+json"
        // eslint-disable-next-line react/no-danger -- JSON-LD as the Next.js guide renders it; organizationJsonLd escapes "<".
        dangerouslySetInnerHTML={{ __html: organizationJsonLd(site ?? DEFAULT_PUBLIC_SITE) }}
      />
      <SiteSignInPage
        initialSite={site}
        next={safeNextPath(firstValue(params.next))}
        themeToggle={<ThemeToggle />}
      />
    </>
  );
}
