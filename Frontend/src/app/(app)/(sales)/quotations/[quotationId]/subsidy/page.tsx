import type { Metadata } from "next";
import type * as React from "react";

import { PageTransition } from "@/components/layout/page-transition";
import { QuotationSubsidyStep } from "@/features/quotations/components/quotation-subsidy";

export const metadata: Metadata = { title: "Quotation subsidy" };

/** `?application=<id>` fills the calculator from the lead's subsidy application (SUBS-023). */
export default async function QuotationSubsidyPage({
  params,
  searchParams,
}: PageProps<"/quotations/[quotationId]/subsidy">): Promise<React.JSX.Element> {
  const [{ quotationId }, { application }] = await Promise.all([params, searchParams]);

  return (
    <PageTransition>
      <section aria-label="Quotation subsidy" className="flex flex-col">
        <QuotationSubsidyStep
          quotationId={quotationId}
          applicationId={typeof application === "string" && application !== "" ? application : null}
        />
      </section>
    </PageTransition>
  );
}
