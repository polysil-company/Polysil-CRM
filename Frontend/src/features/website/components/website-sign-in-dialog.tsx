"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { parseAsString, parseAsStringLiteral, useQueryStates } from "nuqs";
import type * as React from "react";
import { toast } from "sonner";

import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { MobileSignIn } from "@/features/auth/components/mobile-sign-in";
import { safeNextPath, WEBSITE_MEMBER_PATH, WEBSITE_SIGN_IN_PARAM } from "@/lib/auth/redirects";
import { acceptSessionTokens } from "@/lib/auth/session-store";
import type { SessionTokens } from "@/lib/auth/tokens";
import { MOCK_OTP_CODE } from "@/lib/dev/mock-settings";
import { clientEnv } from "@/lib/env/client";

/** The dialog's state lives in the URL, so a link (or proxy.ts) can open it: `/?sign-in=1`. */
const signInParams = {
  [WEBSITE_SIGN_IN_PARAM]: parseAsStringLiteral(["1"]),
  next: parseAsString,
};

/** Opens and closes the website's sign-in dialog. */
export function useWebsiteSignIn(): {
  readonly open: boolean;
  readonly setOpen: (open: boolean) => void;
  readonly next: string | null;
} {
  const [params, setParams] = useQueryStates(signInParams);
  return {
    open: params[WEBSITE_SIGN_IN_PARAM] === "1",
    next: params.next,
    setOpen: (open) => {
      void setParams(
        open ? { [WEBSITE_SIGN_IN_PARAM]: "1" } : { [WEBSITE_SIGN_IN_PARAM]: null, next: null },
      );
    },
  };
}

/**
 * SITE-002 · Signing in to the website: a mobile number and the code sent to it. Any number
 * works: a new one is registered as it signs in (BE-050) and asked for a name and place next.
 * Afterwards the visitor goes where they were headed, or to their own page.
 */
export function WebsiteSignInDialog(): React.JSX.Element {
  const { open, setOpen, next } = useWebsiteSignIn();
  const router = useRouter();
  const queryClient = useQueryClient();

  const finishSignIn = (tokens: SessionTokens): void => {
    // Nothing cached or shown before sign-in belongs to this visitor.
    queryClient.clear();
    toast.dismiss();
    acceptSessionTokens(tokens);
    router.replace(safeNextPath(next) ?? WEBSITE_MEMBER_PATH);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Sign in to Polysil</DialogTitle>
          <DialogDescription>
            See your orders and complaints, raise a request, and explore our products, team and
            downloads.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="pb-5">
          <MobileSignIn purpose="website" onSignedIn={finishSignIn} />
          {clientEnv.apiMocking === "enabled" ? (
            <p className="mt-4 rounded-md bg-muted px-3 py-2 text-xs text-muted-foreground">
              Demo: any 10-digit mobile works; the code is{" "}
              <span className="font-mono text-foreground">{MOCK_OTP_CODE}</span>.
            </p>
          ) : null}
        </DialogBody>
      </DialogContent>
    </Dialog>
  );
}
