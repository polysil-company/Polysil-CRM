"use client";

import { Call02Icon, Location01Icon, Mail01Icon, WhatsappIcon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Icon, type IconGlyph } from "@/components/ui/icon";
import type { SiteContact } from "@/features/website/api/website.schemas";
import { isWebUrl, mailHref, telHref, whatsappHref } from "@/features/website/lib/site-links";
import { formatIndianPhone } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * SITE-001, SITE-004 · How to reach Polysil, as tiles a phone can act on: toll free (dials),
 * WhatsApp (opens a chat), email, and the works' address (opens the map). Details the admin left
 * empty are left out.
 */
export function ContactTiles({ contact }: { contact: SiteContact }): React.JSX.Element {
  return (
    <>
      <ContactTile
        icon={Call02Icon}
        label="Toll free"
        value={formatIndianPhone(contact.toll_free)}
        href={telHref(contact.toll_free)}
        mono
      />
      {contact.phone === null ? null : (
        <ContactTile
          icon={Call02Icon}
          label="Phone"
          value={formatIndianPhone(contact.phone)}
          href={telHref(contact.phone)}
          mono
        />
      )}
      {contact.whatsapp === null ? null : (
        <ContactTile
          icon={WhatsappIcon}
          label="WhatsApp"
          value={formatIndianPhone(contact.whatsapp)}
          href={whatsappHref(contact.whatsapp)}
          external
          mono
        />
      )}
      {contact.email === null ? null : (
        <ContactTile
          icon={Mail01Icon}
          label="Email"
          value={contact.email}
          href={mailHref(contact.email)}
        />
      )}
      {contact.address === null ? null : (
        <ContactTile
          icon={Location01Icon}
          label="Works"
          value={contact.address}
          href={isWebUrl(contact.map_url) ? contact.map_url : null}
          external
          className="sm:col-span-2"
        />
      )}
    </>
  );
}

export function ContactTile({
  icon,
  label,
  value,
  href,
  external = false,
  mono = false,
  className,
}: {
  icon: IconGlyph;
  label: string;
  value: string;
  href: string | null;
  external?: boolean;
  mono?: boolean;
  className?: string;
}): React.JSX.Element {
  const body = (
    <>
      <span className="flex size-control-md shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-soft-foreground">
        <Icon icon={icon} />
      </span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-2xs font-medium tracking-wider text-muted-foreground uppercase">
          {label}
        </span>
        <span
          className={cn(
            "text-sm font-medium wrap-break-word text-foreground",
            mono && "font-mono tabular-nums",
          )}
        >
          {value}
        </span>
      </span>
    </>
  );
  const tile = cn(
    "flex items-start gap-3 rounded-xl border border-border bg-card p-4 text-card-foreground",
    className,
  );
  if (href === null) return <div className={tile}>{body}</div>;
  return (
    <a
      href={href}
      {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
      className={cn(
        tile,
        "transition-colors duration-fast ease-out hover:border-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
      )}
    >
      {body}
      {external ? <span className="sr-only">(opens in a new tab)</span> : null}
    </a>
  );
}
