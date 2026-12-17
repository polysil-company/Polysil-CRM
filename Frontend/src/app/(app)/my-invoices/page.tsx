import type { Metadata } from "next";
import type * as React from "react";

import { PageTransition } from "@/components/layout/page-transition";
import { PageContainer } from "@/components/patterns/page-container";
import { MyInvoicesPage } from "@/features/partner-stock/components/my-stock-page";

export const metadata: Metadata = { title: "My invoices" };

/** CHNL-011 · A partner user's own invoices to its buyers. The title sits in the top bar (APP-005). */
export default function MyInvoicesRoute(): React.JSX.Element {
  return (
    <PageTransition>
      <PageContainer>
        <MyInvoicesPage />
      </PageContainer>
    </PageTransition>
  );
}
