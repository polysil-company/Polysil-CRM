import type { Metadata } from "next";
import type * as React from "react";

import { PageTransition } from "@/components/layout/page-transition";
import { PageContainer } from "@/components/patterns/page-container";
import { WebsiteAdmin } from "@/features/website/components/admin/website-admin";

export const metadata: Metadata = { title: "Public website" };

/** SITE-008 · The title and description sit in the top bar, from the navigation map. */
export default function PublicWebsitePage(): React.JSX.Element {
  return (
    <PageTransition>
      <PageContainer>
        <WebsiteAdmin />
      </PageContainer>
    </PageTransition>
  );
}
