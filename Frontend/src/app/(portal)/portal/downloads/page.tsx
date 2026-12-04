import type { Metadata } from "next";
import type * as React from "react";

import { DownloadsPage } from "@/features/website/components/downloads-page";

export const metadata: Metadata = { title: "Downloads" };

/** SITE-004 · Company profile, brochures and other files. */
export default function DownloadsRoute(): React.JSX.Element {
  return <DownloadsPage />;
}
