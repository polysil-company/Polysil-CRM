import type { Metadata } from "next";

import type { PublicSite } from "@/features/website/api/website.schemas";

import { ORGANIZATION_NAME } from "./site-defaults";
import { isWebUrl } from "./site-links";

/**
 * SITE-013 · What search engines and link previews read about the website, from the SEO settings
 * the admin keeps in the Public Website tab (SITE-012). Only the front page is indexed: everything
 * else is behind sign-in, as the client asked.
 */

/** The site's own address as an absolute URL, when the admin has set it. */
export function siteBaseUrl(site: PublicSite): URL | null {
  const value = site.seo.siteUrl;
  return isWebUrl(value) ? new URL(value) : null;
}

/** FS-097 · The width the share picture is resized to; one of Next's default device sizes. */
const SHARE_WIDTH = 1200;

/**
 * FS-097 · The share picture, through Next's image optimiser: WhatsApp drops a preview over about
 * 300 KB, and an upload can be 8 MB. An SVG (the mock's samples) is left as it is, since the
 * optimiser refuses SVG.
 */
export function shareImageUrl(url: string): string {
  if (!isWebUrl(url) || new URL(url).pathname.toLowerCase().endsWith(".svg")) return url;
  return `/_next/image?url=${encodeURIComponent(url)}&w=${String(SHARE_WIDTH)}&q=75`;
}

/** The share picture's size once resized: never wider than SHARE_WIDTH, never enlarged. */
function shareSize(
  url: string,
  width: number | null,
  height: number | null,
): { width?: number; height?: number } {
  if (width === null || height === null) return {};
  if (shareImageUrl(url) === url || width <= SHARE_WIDTH) return { width, height };
  return { width: SHARE_WIDTH, height: Math.round((height * SHARE_WIDTH) / width) };
}

export function siteMetadata(site: PublicSite): Metadata {
  const { seo } = site;
  const base = siteBaseUrl(site);
  const shareImage = seo.shareImage;
  const images =
    shareImage === null
      ? undefined
      : [
          {
            url: shareImageUrl(shareImage.url),
            ...shareSize(shareImage.url, shareImage.width, shareImage.height),
            alt: shareImage.alt ?? ORGANIZATION_NAME,
          },
        ];

  return {
    // An absolute title: the CRM's "· Polysil Sarthi" template is for the app's own pages.
    title: { absolute: seo.title },
    description: seo.description,
    keywords: [...seo.keywords],
    applicationName: ORGANIZATION_NAME,
    ...(base === null ? {} : { metadataBase: base, alternates: { canonical: "/" } }),
    robots: { index: true, follow: true },
    openGraph: {
      type: "website",
      locale: "en_IN",
      siteName: ORGANIZATION_NAME,
      title: seo.title,
      description: seo.description,
      ...(images === undefined ? {} : { images }),
    },
    twitter: {
      card: images === undefined ? "summary" : "summary_large_image",
      title: seo.title,
      description: seo.description,
      ...(images === undefined ? {} : { images: images.map((image) => image.url) }),
    },
    ...(seo.googleVerification === null || seo.googleVerification === ""
      ? {}
      : { verification: { google: seo.googleVerification } }),
  };
}

/**
 * Schema.org data about the company, its contact point and its products, for search engines.
 * Returned as a string ready for a `<script type="application/ld+json">`: `<` is escaped so no
 * text the admin typed can close the script tag (the Next.js JSON-LD guide).
 */
export function organizationJsonLd(site: PublicSite): string {
  const base = siteBaseUrl(site);
  const sameAs = site.socials
    .map((social) => social.url)
    .filter((url) => isWebUrl(url) && (base === null || new URL(url).host !== base.host));
  const data = {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: ORGANIZATION_NAME,
    description: site.seo.description,
    ...(base === null ? {} : { url: base.href }),
    ...(site.contact.email === null ? {} : { email: site.contact.email }),
    ...(site.contact.address === null
      ? {}
      : {
          address: {
            "@type": "PostalAddress",
            streetAddress: site.contact.address,
            addressCountry: "IN",
          },
        }),
    contactPoint: {
      "@type": "ContactPoint",
      telephone: site.contact.toll_free,
      contactType: "customer service",
      areaServed: "IN",
      availableLanguage: ["English", "Gujarati", "Hindi"],
    },
    ...(sameAs.length === 0 ? {} : { sameAs }),
    makesOffer: site.products.map((product) => ({
      "@type": "Offer",
      itemOffered: {
        "@type": "Product",
        name: product.title,
        ...(product.subtitle === null ? {} : { category: product.subtitle }),
        ...(product.image === null ? {} : { image: product.image.url }),
      },
    })),
  };
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
