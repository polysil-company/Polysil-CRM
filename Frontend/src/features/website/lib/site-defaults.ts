import type { PublicSite, SiteContact } from "@/features/website/api/website.schemas";

/**
 * SITE-001 · What the front page says when the backend can't be reached while it renders (and
 * for the moment before the browser's first read): the contact details and welcome line from the
 * client's sheet of 4 Dec 2026. The admin tab overrides every word of it (SITE-012).
 */

export const DEFAULT_CONTACT: SiteContact = {
  toll_free: "+91 9033210996",
  phone: null,
  whatsapp: null,
  email: "info@polysilirrigation.com",
  address:
    "Survey No-340/1, At-Post-Raniya, Sakarda-Bhadrava Road, Ta-Savli, Dist-Vadodara 391780, Gujarat.",
  map_url: null,
};

export const DEFAULT_WELCOME_MESSAGE =
  "Welcome to Polysil Irrigation Systems Limited, Leading Industrial and Farm Water Management Company in India";

/** The company's name as search engines and link previews show it. */
export const ORGANIZATION_NAME = "Polysil Irrigation Systems Limited";

export const DEFAULT_PUBLIC_SITE: PublicSite = {
  heroHeadline: "Water every root. Waste no drop.",
  heroSubline:
    "Drip and sprinkler systems, pipes and service for Indian farms and industry, made in Vadodara, Gujarat.",
  heroImage: null,
  intro:
    "Polysil Irrigation Systems Limited designs, makes and services micro-irrigation systems. From a survey of your field to the last fitting, one team, one toll-free number.",
  contact: DEFAULT_CONTACT,
  seo: {
    title: "Polysil Irrigation Systems · Drip & sprinkler irrigation, Vadodara",
    description:
      "Drip irrigation, sprinklers and HDPE pipes made in Vadodara, Gujarat. Survey, design, installation, subsidy help and service.",
    keywords: ["drip irrigation", "sprinkler irrigation", "HDPE pipe", "micro irrigation Gujarat"],
    shareImage: null,
    siteUrl: null,
    googleVerification: null,
  },
  products: [],
  socials: [],
  updatedAt: "2026-12-04T00:00:00.000Z",
};
