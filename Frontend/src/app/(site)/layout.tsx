import type * as React from "react";

import { displayFontVariable } from "@/app/fonts";
import { WebsiteShell } from "@/components/layout/website-shell";

/**
 * SITE-001 · The public website's front page, open to anyone. Loads the display face (Archivo)
 * here only, so the CRM never downloads it.
 */
export default function SiteLayout({ children }: { children: React.ReactNode }): React.JSX.Element {
  return (
    <div className={displayFontVariable}>
      <WebsiteShell variant="public">{children}</WebsiteShell>
    </div>
  );
}
