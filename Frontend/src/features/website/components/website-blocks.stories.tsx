import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import type * as React from "react";

import type { PublicSocial, SiteMedia } from "@/features/website/api/website.schemas";
import { DEFAULT_CONTACT } from "@/features/website/lib/site-defaults";

import { ContactTiles } from "./contact-details";
import { DripLine } from "./drip-line";
import { SectionHeading } from "./section-heading";
import { SiteImage } from "./site-image";
import { SocialIconLinks } from "./social-links";

/**
 * SITE-001, SITE-004 · The public website's building blocks, in the CRM's tokens with the
 * website's display face. The pages compose these; the admin tab previews pictures with SiteImage.
 */
const meta = {
  title: "Website/Blocks",
  parameters: { layout: "padded" },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

function sample(file: string, width: number, height: number): SiteMedia {
  return {
    id: file,
    url: `/website-samples/${file}`,
    kind: "image",
    contentType: "image/svg+xml",
    name: file,
    sizeBytes: 4096,
    width,
    height,
    alt: null,
  };
}

const SOCIALS: readonly PublicSocial[] = [
  { id: "s1", platform: "facebook", title: "Facebook", url: "https://facebook.com/polysil" },
  { id: "s2", platform: "instagram", title: "Instagram", url: "https://instagram.com/polysil" },
  { id: "s3", platform: "youtube", title: "YouTube", url: "https://youtube.com/@polysil" },
  { id: "s4", platform: "linkedin", title: "LinkedIn", url: "https://linkedin.com/company/x" },
];

function Frame({ children }: { children: React.ReactNode }): React.JSX.Element {
  return <div className="flex max-w-4xl flex-col gap-8 bg-background p-6">{children}</div>;
}

/** A section's numbered overline, display title and intro. */
export const Heading: Story = {
  render: () => (
    <Frame>
      <SectionHeading
        index={2}
        overline="Products"
        title="The range"
        intro="Sizes, features and prices are listed after you sign in, with a button to call us."
      />
      <SectionHeading index={null} overline="Polysil" title="Products & services" level={1} />
    </Frame>
  ),
};

/** Every picture shape the admin uploads for, and the placeholder before a picture is added. */
export const PictureShapes: Story = {
  render: () => (
    <Frame>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <SiteImage
          media={sample("drip-closeup.svg", 1200, 1600)}
          shape="portrait"
          alt="A dripper on a lateral, watering a seedling"
          sizes="12rem"
          className="rounded-lg"
        />
        <SiteImage
          media={sample("field-rows.svg", 1600, 1200)}
          shape="landscape"
          alt="Laterals running down a field"
          sizes="12rem"
          className="rounded-lg"
        />
        <SiteImage
          media={sample("certificate-1.svg", 1240, 1754)}
          shape="document"
          alt="A certificate"
          sizes="12rem"
          className="rounded-lg"
        />
        <SiteImage media={null} shape="portrait" alt="" sizes="12rem" className="rounded-lg" />
      </div>
    </Frame>
  ),
};

/** The teal drip line that divides the website's sections. */
export const Divider: Story = {
  render: () => (
    <Frame>
      <DripLine />
    </Frame>
  ),
};

/** How to reach Polysil, and its channels. */
export const Contact: Story = {
  render: () => (
    <Frame>
      <ContactTiles contact={{ ...DEFAULT_CONTACT, whatsapp: "+91 9033210996", map_url: null }} />
      <SocialIconLinks socials={SOCIALS} />
    </Frame>
  ),
};
