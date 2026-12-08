import type * as React from "react";

import { displayFontVariable } from "@/app/fonts";
import { WebsiteShell } from "@/components/layout/website-shell";
import { AuthGate } from "@/features/auth/components/auth-gate";

/**
 * FARM-001, SITE-004 · The website's pages behind sign-in: a farmer's own record and everything
 * the client listed about Polysil. A signed-out visitor signs in on the front page.
 */
export default function PortalLayout({
  children,
}: {
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <div className={displayFontVariable}>
      <AuthGate signIn="website">
        <WebsiteShell variant="member">{children}</WebsiteShell>
      </AuthGate>
    </div>
  );
}
