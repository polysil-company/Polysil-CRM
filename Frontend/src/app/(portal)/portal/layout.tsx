import type * as React from "react";

import { displayFontVariable } from "@/app/fonts";
import { WebsiteShell } from "@/components/layout/website-shell";
import { AuthGate } from "@/features/auth/components/auth-gate";
import { cn } from "@/lib/utils";

/**
 * FARM-001, SITE-004 · The website's pages behind sign-in: a farmer's own record and everything
 * the client listed about Polysil, at the website's larger reading sizes. A signed-out visitor
 * signs in at "/".
 */
export default function PortalLayout({
  children,
}: {
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <div className={cn(displayFontVariable, "type-reading")}>
      <AuthGate signIn="website">
        <WebsiteShell>{children}</WebsiteShell>
      </AuthGate>
    </div>
  );
}
