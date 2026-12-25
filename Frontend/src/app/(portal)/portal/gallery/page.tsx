import type { Metadata } from "next";
import type * as React from "react";

import { GalleryPage } from "@/features/website/components/gallery-page";

export const metadata: Metadata = { title: "Gallery & CSR" };

/** SITE-004 · Activities and community work, in photos. */
export default function GalleryRoute(): React.JSX.Element {
  return <GalleryPage />;
}
