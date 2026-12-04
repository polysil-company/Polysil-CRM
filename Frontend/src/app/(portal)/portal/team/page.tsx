import type { Metadata } from "next";
import type * as React from "react";

import { TeamPage } from "@/features/website/components/team-page";

export const metadata: Metadata = { title: "Our team" };

/** SITE-004 · Leadership, teams, plants and warehouses. */
export default function TeamRoute(): React.JSX.Element {
  return <TeamPage />;
}
