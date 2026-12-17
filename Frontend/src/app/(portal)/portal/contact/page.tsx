import type { Metadata } from "next";
import type * as React from "react";

import { ContactPage } from "@/features/website/components/contact-page";

export const metadata: Metadata = { title: "Contact us" };

/** SITE-004 · How to reach Polysil, and its social channels. */
export default function ContactRoute(): React.JSX.Element {
  return <ContactPage />;
}
