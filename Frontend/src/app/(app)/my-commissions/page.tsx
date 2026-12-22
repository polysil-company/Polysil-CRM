import type { Metadata } from "next";
import type * as React from "react";

import { PageTransition } from "@/components/layout/page-transition";
import { PageContainer } from "@/components/patterns/page-container";
import { MyCommissions } from "@/features/commission/components/my-commissions";

export const metadata: Metadata = { title: "My commissions" };

/** SUBS-022 · A dealer's own subsidy commissions (FS-110). The title sits in the top bar (APP-005). */
export default function MyCommissionsRoute(): React.JSX.Element {
  return (
    <PageTransition>
      <PageContainer>
        <MyCommissions />
      </PageContainer>
    </PageTransition>
  );
}
