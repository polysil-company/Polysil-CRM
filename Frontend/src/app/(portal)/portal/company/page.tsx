import type { Metadata } from "next";
import type * as React from "react";

import { CompanyPage } from "@/features/website/components/company-page";

export const metadata: Metadata = { title: "About Polysil" };

/** SITE-004 · Vision, mission, values, milestones, brand story and certifications. */
export default function CompanyRoute(): React.JSX.Element {
  return <CompanyPage />;
}
