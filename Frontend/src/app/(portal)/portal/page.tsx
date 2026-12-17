import type { Metadata } from "next";
import type * as React from "react";

import { MemberHome } from "@/features/website/components/member-home";

export const metadata: Metadata = { title: "My page" };

/** FARM-001, SITE-004 · The farmer's own page: welcome, actions, their record, the website. */
export default function PortalPage(): React.JSX.Element {
  return <MemberHome />;
}
