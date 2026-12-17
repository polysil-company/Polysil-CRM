import type { Metadata } from "next";
import type * as React from "react";

import { PageTransition } from "@/components/layout/page-transition";
import { PageContainer } from "@/components/patterns/page-container";
import { MyStockPage } from "@/features/partner-stock/components/my-stock-page";

export const metadata: Metadata = { title: "My stock" };

/** CHNL-009, CHNL-010 · A partner user's own stock. The title sits in the top bar (APP-005). */
export default function MyStockRoute(): React.JSX.Element {
  return (
    <PageTransition>
      <PageContainer>
        <MyStockPage />
      </PageContainer>
    </PageTransition>
  );
}
