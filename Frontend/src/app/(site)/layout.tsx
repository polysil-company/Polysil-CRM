import type * as React from "react";

import { displayFontVariable } from "@/app/fonts";
import { cn } from "@/lib/utils";

/**
 * SITE-001 · The website's sign-in at "/", open to anyone. Loads the display face (Archivo) here
 * only, so the CRM never downloads it, and the website's larger reading sizes (`type-reading`).
 */
export default function SiteLayout({ children }: { children: React.ReactNode }): React.JSX.Element {
  return <div className={cn(displayFontVariable, "type-reading")}>{children}</div>;
}
