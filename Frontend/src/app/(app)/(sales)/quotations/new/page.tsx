import type { Metadata } from "next";
import type * as React from "react";

import { PageTransition } from "@/components/layout/page-transition";
import { NewQuotation } from "@/features/quotations/components/quotation-builder-pages";

export const metadata: Metadata = { title: "New quotation" };

/**
 * `?lead=<id>` names the lead the quotation is for; `?partner=<id>` the dealer buying stock with
 * no lead (QUOT-019). With neither, the page asks who it is for. `&application=<id>` takes the items
 * from the lead's subsidy application (SUBS-023).
 */
export default async function NewQuotationPage({
  searchParams,
}: PageProps<"/quotations/new">): Promise<React.JSX.Element> {
  const { lead, partner, application } = await searchParams;

  return (
    <PageTransition>
      <section aria-label="New quotation" className="flex flex-col">
        <NewQuotation
          leadId={typeof lead === "string" && lead !== "" ? lead : null}
          partnerId={typeof partner === "string" && partner !== "" ? partner : null}
          applicationId={typeof application === "string" && application !== "" ? application : null}
        />
      </section>
    </PageTransition>
  );
}
