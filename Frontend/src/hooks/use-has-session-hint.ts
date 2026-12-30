import { useSyncExternalStore } from "react";

import { hasSessionHint } from "@/lib/auth/session-hint";

function subscribe(): () => void {
  // The marker changes only on sign-in and sign-out, which navigate: nothing to listen to.
  return () => undefined;
}

/**
 * SITE-001 · Whether this browser has signed in before (the session marker, AUTH-006), for a
 * public page that offers "My account" instead of "Sign in". False on the server and during
 * hydration, so the first paint always matches the server's HTML.
 */
export function useHasSessionHint(): boolean {
  return useSyncExternalStore(subscribe, hasSessionHint, () => false);
}
