"use client";

import type * as React from "react";

import { itemsOfKind } from "@/features/website/lib/member-items";

import { ContactTiles } from "./contact-details";
import { MemberPage, MemberSection } from "./member-page";
import { SocialQrCards } from "./social-links";

/**
 * SITE-004 · "Contact us": toll free, WhatsApp, email and the works' address, then "Join us
 * and explore more": each social channel with its QR code and link.
 */
export function ContactPage(): React.JSX.Element {
  return (
    // The contact details always show; the page is never "empty".
    <MemberPage page="contact" kinds={["social"]} alwaysShow>
      {(site) => {
        const socials = itemsOfKind(site.items, "social");
        return (
          <>
            <MemberSection id="reach" index={null} overline="Contact" title="Reach us">
              <div className="grid gap-4 sm:grid-cols-2 lg:max-w-4xl">
                <ContactTiles contact={site.contact} />
              </div>
            </MemberSection>
            {socials.length === 0 ? null : (
              <MemberSection
                id="join"
                index={null}
                overline="Join us"
                title="Join us and explore more"
                intro="Scan a code with another phone, or tap a link."
              >
                <SocialQrCards items={socials} />
              </MemberSection>
            )}
          </>
        );
      }}
    </MemberPage>
  );
}
