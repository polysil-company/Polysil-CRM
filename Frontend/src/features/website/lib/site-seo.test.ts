import { describe, expect, it } from "vitest";

import type { PublicSite } from "@/features/website/api/website.schemas";

import { DEFAULT_PUBLIC_SITE } from "./site-defaults";
import { organizationJsonLd, shareImageUrl, siteBaseUrl, siteMetadata } from "./site-seo";

function siteWith(seo: Partial<PublicSite["seo"]>, rest: Partial<PublicSite> = {}): PublicSite {
  return { ...DEFAULT_PUBLIC_SITE, ...rest, seo: { ...DEFAULT_PUBLIC_SITE.seo, ...seo } };
}

describe("[SITE-013] The website's search and link-preview data", () => {
  it("uses the admin's title as is, not the CRM's title template", () => {
    const metadata = siteMetadata(siteWith({ title: "Polysil · Drip irrigation" }));
    expect(metadata.title).toEqual({ absolute: "Polysil · Drip irrigation" });
    expect(metadata.robots).toEqual({ index: true, follow: true });
  });

  it("sets the canonical address only once the site's address is a web link", () => {
    expect(siteBaseUrl(siteWith({ siteUrl: null }))).toBeNull();
    expect(siteBaseUrl(siteWith({ siteUrl: "javascript:alert(1)" }))).toBeNull();
    expect(siteMetadata(siteWith({ siteUrl: null })).alternates).toBeUndefined();

    const metadata = siteMetadata(siteWith({ siteUrl: "https://polysilirrigation.com" }));
    expect(String(metadata.metadataBase)).toBe("https://polysilirrigation.com/");
    expect(metadata.alternates).toEqual({ canonical: "/" });
  });

  it("shows a large preview only with a share picture, and adds Google's code when given", () => {
    expect(siteMetadata(siteWith({})).twitter).toMatchObject({ card: "summary" });
    expect(siteMetadata(siteWith({})).verification).toBeUndefined();

    const metadata = siteMetadata(
      siteWith({
        googleVerification: "abc123",
        shareImage: {
          id: "m1",
          url: "https://cdn.example/share.jpg",
          kind: "image",
          contentType: "image/jpeg",
          name: "share.jpg",
          sizeBytes: 1000,
          width: 1200,
          height: 630,
          alt: null,
        },
      }),
    );
    expect(metadata.twitter).toMatchObject({ card: "summary_large_image" });
    expect(metadata.verification).toEqual({ google: "abc123" });
  });

  it("sends the share picture through the image optimiser at 1200 wide, but not an SVG (FS-097)", () => {
    expect(shareImageUrl("https://polysil.example/api/v1/public/media/m1")).toBe(
      "/_next/image?url=https%3A%2F%2Fpolysil.example%2Fapi%2Fv1%2Fpublic%2Fmedia%2Fm1&w=1200&q=75",
    );
    expect(shareImageUrl("/website-samples/share.svg")).toBe("/website-samples/share.svg");
    expect(shareImageUrl("https://cdn.example/share.svg")).toBe("https://cdn.example/share.svg");

    const metadata = siteMetadata(
      siteWith({
        shareImage: {
          id: "m2",
          url: "https://polysil.example/api/v1/public/media/m2",
          kind: "image",
          contentType: "image/jpeg",
          name: "big.jpg",
          sizeBytes: 6_000_000,
          width: 4000,
          height: 3000,
          alt: null,
        },
      }),
    );
    expect(metadata.openGraph?.images).toEqual([
      expect.objectContaining({
        url: expect.stringContaining("/_next/image?url="),
        width: 1200,
        height: 900,
      }),
    ]);
  });

  it("describes the company for search engines, and no typed text can close the script", () => {
    const json = organizationJsonLd(
      siteWith(
        { description: "</script><script>alert(1)</script>" },
        {
          socials: [
            {
              id: "s1",
              platform: "youtube",
              title: "YouTube",
              url: "https://youtube.com/@polysil",
            },
            { id: "s2", platform: "website", title: "Site", url: "mailto:info@polysil.in" },
          ],
        },
      ),
    );
    expect(json).not.toContain("</script>");
    const parsed: unknown = JSON.parse(json);
    expect(parsed).toMatchObject({
      "@type": "Organization",
      name: "Polysil Irrigation Systems Limited",
      description: "</script><script>alert(1)</script>",
      contactPoint: { telephone: "+91 9033210996" },
      sameAs: ["https://youtube.com/@polysil"],
    });
  });
});
