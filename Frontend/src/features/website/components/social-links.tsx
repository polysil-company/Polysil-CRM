"use client";

import {
  Facebook01Icon,
  Globe02Icon,
  InstagramIcon,
  Linkedin01Icon,
  Link01Icon,
  WhatsappIcon,
  YoutubeIcon,
} from "@hugeicons/core-free-icons";
import { QRCodeSVG } from "qrcode.react";
import type * as React from "react";

import { Icon, type IconGlyph } from "@/components/ui/icon";
import {
  SOCIAL_PLATFORMS,
  type PublicSocial,
  type SiteItem,
  type SocialPlatform,
} from "@/features/website/api/website.schemas";
import { isWebUrl } from "@/features/website/lib/site-links";
import { SOCIAL_PLATFORM_LABELS } from "@/features/website/lib/site-sections";
import { cn } from "@/lib/utils";

import { SiteImage } from "./site-image";

const SOCIAL_ICONS: Readonly<Record<SocialPlatform, IconGlyph>> = {
  facebook: Facebook01Icon,
  instagram: InstagramIcon,
  youtube: YoutubeIcon,
  linkedin: Linkedin01Icon,
  whatsapp: WhatsappIcon,
  website: Globe02Icon,
  other: Link01Icon,
};

/** A social item's platform, kept in its subtitle; anything unknown shows as "Other". */
export function platformOf(value: string | null): SocialPlatform {
  return SOCIAL_PLATFORMS.find((platform) => platform === value) ?? "other";
}

/**
 * SITE-001 · "Join us": a row of round links to Polysil's channels, each named for a screen
 * reader. Links that are not web links are left out.
 */
export function SocialIconLinks({
  socials,
  className,
}: {
  socials: readonly PublicSocial[];
  className?: string;
}): React.JSX.Element | null {
  const links = socials.filter((social) => isWebUrl(social.url));
  if (links.length === 0) return null;
  return (
    <ul aria-label="Polysil on social media" className={cn("flex flex-wrap gap-2", className)}>
      {links.map((social) => (
        <li key={social.id}>
          <a
            href={social.url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`${SOCIAL_PLATFORM_LABELS[social.platform]}: ${social.title} (opens in a new tab)`}
            className="flex size-control-lg press-scale items-center justify-center rounded-full border border-border bg-card text-foreground transition-colors duration-fast ease-out hover:border-primary hover:text-primary-text focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            <Icon icon={SOCIAL_ICONS[social.platform]} />
          </a>
        </li>
      ))}
    </ul>
  );
}

/**
 * SITE-004 · "Join us and explore more": each channel with its QR code to scan from another
 * phone, and its link to tap. The QR code is the one the admin uploaded, or drawn from the link.
 */
export function SocialQrCards({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {items.map((item) => {
        const platform = platformOf(item.subtitle);
        const qr = item.media[0] ?? null;
        const url = isWebUrl(item.url) ? item.url : null;
        return (
          <li
            key={item.id}
            className="flex flex-col gap-3 rounded-xl border border-border bg-card p-3 text-card-foreground"
          >
            <div className="flex items-center gap-2 text-sm font-medium">
              <Icon icon={SOCIAL_ICONS[platform]} className="text-primary" />
              {SOCIAL_PLATFORM_LABELS[platform]}
            </div>
            {qr === null ? (
              url === null ? null : (
                <div className="flex aspect-square items-center justify-center rounded-lg bg-scan-surface p-3">
                  <QRCodeSVG
                    value={url}
                    level="M"
                    className="size-full"
                    title={`QR code for ${item.title}`}
                  />
                </div>
              )
            ) : (
              <SiteImage
                media={qr}
                shape="square"
                alt={`QR code for ${item.title}`}
                sizes="(min-width: 1024px) 12rem, 45vw"
                className="rounded-lg bg-scan-surface"
              />
            )}
            {url === null ? (
              <span className="text-sm wrap-break-word text-muted-foreground">{item.title}</span>
            ) : (
              <a
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sm font-medium wrap-break-word text-primary-text underline-offset-4 hover:underline"
              >
                {item.title}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
          </li>
        );
      })}
    </ul>
  );
}
