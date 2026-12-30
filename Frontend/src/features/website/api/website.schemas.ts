import { z } from "zod";

/**
 * SITE-001 … SITE-012 · The Polysil website's content (BE-049). Every section in the client's
 * sheet (`Customer_relationship_app_flow.xlsx`) is a list of **items** that can be added many
 * times, edited, hidden, reordered and deleted. The front page's words, the welcome message, the
 * contact details and the SEO fields are **settings**: one of each.
 *
 * One item shape serves every section. Which fields a section uses, what they are called and what
 * image size suits it live in `features/website/lib/site-sections.ts`, so the admin form, the
 * website and the mock backend read the same rules.
 */

const isoDateTime = z.iso.datetime({ offset: true });

/** Every kind of item, one per section of the client's sheet. */
export const SITE_ITEM_KINDS = [
  "vision",
  "mission",
  "core_value",
  "milestone",
  "brand_story",
  "certification",
  "team_group",
  "team_member",
  "service",
  "product",
  "gallery",
  "download",
  "csr",
  "social",
] as const;
export type SiteItemKind = (typeof SITE_ITEM_KINDS)[number];

/** The download categories the client listed. */
export const DOWNLOAD_CATEGORIES = [
  "company_profile",
  "brochure",
  "pamphlet",
  "marketing_material",
  "crop_detail",
  "product_brochure",
  "company_activity",
  "csr_activity",
  "certification",
  "other",
] as const;
export type DownloadCategory = (typeof DOWNLOAD_CATEGORIES)[number];

/** The social channels the client listed; `other` takes any link with its own name. */
export const SOCIAL_PLATFORMS = [
  "facebook",
  "instagram",
  "youtube",
  "linkedin",
  "whatsapp",
  "website",
  "other",
] as const;
export type SocialPlatform = (typeof SOCIAL_PLATFORMS)[number];

/* ── Media ─────────────────────────────────────────────────────────────────── */

const mediaWireSchema = z.object({
  id: z.string(),
  /** A public, cacheable URL (not a ten-minute link): the website is cached for minutes. */
  url: z.string().min(1),
  /** `image` for photos, certificates and QR codes; `file` for brochures and other PDFs. */
  kind: z.enum(["image", "file"]),
  content_type: z.string(),
  /** The file name as uploaded, shown on downloads. */
  name: z.string(),
  size_bytes: z.number().int().nonnegative(),
  /** Pixels, for images; null for files. */
  width: z.number().int().positive().nullable(),
  height: z.number().int().positive().nullable(),
  /** Read aloud for a photo; null falls back to the item's title. */
  alt: z.string().nullable().optional(),
});
export type SiteMediaWire = z.input<typeof mediaWireSchema>;

export interface SiteMedia {
  readonly id: string;
  readonly url: string;
  readonly kind: "image" | "file";
  readonly contentType: string;
  readonly name: string;
  readonly sizeBytes: number;
  readonly width: number | null;
  readonly height: number | null;
  readonly alt: string | null;
}

function mediaOf(media: z.output<typeof mediaWireSchema>): SiteMedia {
  return {
    id: media.id,
    url: media.url,
    kind: media.kind,
    contentType: media.content_type,
    name: media.name,
    sizeBytes: media.size_bytes,
    width: media.width,
    height: media.height,
    alt: media.alt ?? null,
  };
}

export const siteMediaResponseSchema = z
  .object({ data: mediaWireSchema })
  .transform(({ data }) => mediaOf(data));

/* ── Items ─────────────────────────────────────────────────────────────────── */

const listsWireSchema = z.object({
  sizes: z.array(z.string()),
  features: z.array(z.string()),
  benefits: z.array(z.string()),
  advantages: z.array(z.string()),
});
export type SiteItemListsWire = z.input<typeof listsWireSchema>;
export type SiteItemLists = z.output<typeof listsWireSchema>;
export const SITE_ITEM_LIST_KEYS = ["sizes", "features", "benefits", "advantages"] as const;
export type SiteItemListKey = (typeof SITE_ITEM_LIST_KEYS)[number];

const itemWireSchema = z.object({
  id: z.string(),
  kind: z.enum(SITE_ITEM_KINDS),
  /** Hidden items stay in the admin tab and never reach the website. */
  visible: z.boolean(),
  /** Order within the section, from 0. */
  position: z.number().int().nonnegative(),
  /** Name, statement title, certificate name, activity name, the person's name… */
  title: z.string(),
  /**
   * The short line beside the title: a person's role, a milestone's year, a product's family,
   * a download's category, a social channel's platform.
   */
  subtitle: z.string().nullable(),
  /** The statement or detail. Plain text; blank lines separate paragraphs. */
  body: z.string().nullable(),
  /** A team member's group (a `team_group` item). */
  group_id: z.string().nullable(),
  /** A social channel's link. */
  url: z.string().nullable(),
  /** Photos in order; a download's file; a social channel's QR code. */
  media: z.array(mediaWireSchema),
  /** A product's sizes, features, benefits and advantages. Empty lists elsewhere. */
  lists: listsWireSchema,
  /** A product named on the public sign-in page as well (`on_front_page`). */
  on_front_page: z.boolean(),
  updated_at: isoDateTime,
});
export type SiteItemWire = z.input<typeof itemWireSchema>;

export interface SiteItem {
  readonly id: string;
  readonly kind: SiteItemKind;
  readonly visible: boolean;
  readonly position: number;
  readonly title: string;
  readonly subtitle: string | null;
  readonly body: string | null;
  readonly groupId: string | null;
  readonly url: string | null;
  readonly media: readonly SiteMedia[];
  readonly lists: SiteItemLists;
  readonly onFrontPage: boolean;
  readonly updatedAt: string;
}

function itemOf(item: z.output<typeof itemWireSchema>): SiteItem {
  return {
    id: item.id,
    kind: item.kind,
    visible: item.visible,
    position: item.position,
    title: item.title,
    subtitle: item.subtitle,
    body: item.body,
    groupId: item.group_id,
    url: item.url,
    media: item.media.map(mediaOf),
    lists: item.lists,
    onFrontPage: item.on_front_page,
    updatedAt: item.updated_at,
  };
}

export const siteItemResponseSchema = z
  .object({ data: itemWireSchema })
  .transform(({ data }) => itemOf(data));

export const siteItemListResponseSchema = z
  .object({ data: z.array(itemWireSchema) })
  .transform(({ data }) => data.map(itemOf));

/* ── Settings ──────────────────────────────────────────────────────────────── */

const contactWireSchema = z.object({
  /** "Call us now", toll free: every product's "Want to buy?" calls it. */
  toll_free: z.string(),
  phone: z.string().nullable(),
  whatsapp: z.string().nullable(),
  email: z.string().nullable(),
  address: z.string().nullable(),
  /** A Google Maps link to the works. */
  map_url: z.string().nullable(),
});
export type SiteContact = z.output<typeof contactWireSchema>;

const seoWireSchema = z.object({
  /** The browser tab and the search result's headline; 60 characters is what Google shows. */
  title: z.string(),
  /** The search result's snippet; about 155 characters. */
  description: z.string(),
  keywords: z.array(z.string()),
  /** The picture shown when the link is shared on WhatsApp or Facebook (1200 × 630). */
  share_image: mediaWireSchema.nullable(),
  /** The site's own address, e.g. https://polysil.in, for links that must be absolute. */
  site_url: z.string().nullable(),
  /** Google Search Console's verification code, when the client sets one up. */
  google_verification: z.string().nullable(),
});

export interface SiteSeo {
  readonly title: string;
  readonly description: string;
  readonly keywords: readonly string[];
  readonly shareImage: SiteMedia | null;
  readonly siteUrl: string | null;
  readonly googleVerification: string | null;
}

function seoOf(seo: z.output<typeof seoWireSchema>): SiteSeo {
  return {
    title: seo.title,
    description: seo.description,
    keywords: seo.keywords,
    shareImage: seo.share_image === null ? null : mediaOf(seo.share_image),
    siteUrl: seo.site_url,
    googleVerification: seo.google_verification,
  };
}

const settingsWireSchema = z.object({
  /** Shown after sign-in, above everything else (the sheet's first line). */
  welcome_message: z.string(),
  hero_headline: z.string(),
  hero_subline: z.string(),
  hero_image: mediaWireSchema.nullable(),
  /** A short paragraph about Polysil at the foot of the public sign-in page. */
  intro: z.string(),
  contact: contactWireSchema,
  seo: seoWireSchema,
  updated_at: isoDateTime,
});
export type SiteSettingsWire = z.input<typeof settingsWireSchema>;

export interface SiteSettings {
  readonly welcomeMessage: string;
  readonly heroHeadline: string;
  readonly heroSubline: string;
  readonly heroImage: SiteMedia | null;
  readonly intro: string;
  readonly contact: SiteContact;
  readonly seo: SiteSeo;
  readonly updatedAt: string;
}

function settingsOf(settings: z.output<typeof settingsWireSchema>): SiteSettings {
  return {
    welcomeMessage: settings.welcome_message,
    heroHeadline: settings.hero_headline,
    heroSubline: settings.hero_subline,
    heroImage: settings.hero_image === null ? null : mediaOf(settings.hero_image),
    intro: settings.intro,
    contact: settings.contact,
    seo: seoOf(settings.seo),
    updatedAt: settings.updated_at,
  };
}

export const siteSettingsResponseSchema = z
  .object({ data: settingsWireSchema })
  .transform(({ data }) => settingsOf(data));

/* ── SITE-001 · GET /public/site — the front page, no sign-in ─────────────── */

const publicProductWireSchema = z.object({
  id: z.string(),
  title: z.string(),
  subtitle: z.string().nullable(),
  image: mediaWireSchema.nullable(),
});

const publicSocialWireSchema = z.object({
  id: z.string(),
  platform: z.enum(SOCIAL_PLATFORMS),
  /** The channel's name as shown: "Polysil on YouTube". */
  title: z.string(),
  url: z.string(),
});

const publicSiteWireSchema = z.object({
  hero_headline: z.string(),
  hero_subline: z.string(),
  hero_image: mediaWireSchema.nullable(),
  intro: z.string(),
  contact: contactWireSchema,
  seo: seoWireSchema,
  /** Products marked for the front page: name, family and first photo only. */
  products: z.array(publicProductWireSchema),
  socials: z.array(publicSocialWireSchema),
  updated_at: isoDateTime,
});
export type PublicSiteWire = z.input<typeof publicSiteWireSchema>;

export interface PublicProduct {
  readonly id: string;
  readonly title: string;
  readonly subtitle: string | null;
  readonly image: SiteMedia | null;
}

export interface PublicSocial {
  readonly id: string;
  readonly platform: SocialPlatform;
  readonly title: string;
  readonly url: string;
}

export interface PublicSite {
  readonly heroHeadline: string;
  readonly heroSubline: string;
  readonly heroImage: SiteMedia | null;
  readonly intro: string;
  readonly contact: SiteContact;
  readonly seo: SiteSeo;
  readonly products: readonly PublicProduct[];
  readonly socials: readonly PublicSocial[];
  readonly updatedAt: string;
}

export const publicSiteResponseSchema = z
  .object({ data: publicSiteWireSchema })
  .transform(({ data }): PublicSite => ({
    heroHeadline: data.hero_headline,
    heroSubline: data.hero_subline,
    heroImage: data.hero_image === null ? null : mediaOf(data.hero_image),
    intro: data.intro,
    contact: data.contact,
    seo: seoOf(data.seo),
    products: data.products.map((product) => ({
      id: product.id,
      title: product.title,
      subtitle: product.subtitle,
      image: product.image === null ? null : mediaOf(product.image),
    })),
    socials: data.socials,
    updatedAt: data.updated_at,
  }));

/* ── SITE-004 · GET /portal/site — everything, after sign-in ─────────────── */

const memberSiteWireSchema = z.object({
  welcome_message: z.string(),
  contact: contactWireSchema,
  /** Visible items only, each section in its order. */
  items: z.array(itemWireSchema),
});
export type MemberSiteWire = z.input<typeof memberSiteWireSchema>;

export interface MemberSite {
  readonly welcomeMessage: string;
  readonly contact: SiteContact;
  readonly items: readonly SiteItem[];
}

export const memberSiteResponseSchema = z
  .object({ data: memberSiteWireSchema })
  .transform(({ data }): MemberSite => ({
    welcomeMessage: data.welcome_message,
    contact: data.contact,
    items: data.items.map(itemOf),
  }));

/* ── SITE-008 · GET /website/content — the admin's view ───────────────────── */

const adminContentWireSchema = z.object({
  settings: settingsWireSchema,
  /** Every item, hidden ones included. */
  items: z.array(itemWireSchema),
});

export interface AdminContent {
  readonly settings: SiteSettings;
  readonly items: readonly SiteItem[];
}

export const adminContentResponseSchema = z
  .object({ data: adminContentWireSchema })
  .transform(({ data }): AdminContent => ({
    settings: settingsOf(data.settings),
    items: data.items.map(itemOf),
  }));

/* ── SITE-009 … SITE-012 · Requests ──────────────────────────────────────── */

/** POST /website/items. Media are uploaded first (SITE-011) and sent by id, in order. */
export interface SiteItemCreateRequest {
  readonly kind: SiteItemKind;
  readonly title: string;
  readonly subtitle: string | null;
  readonly body: string | null;
  readonly group_id: string | null;
  readonly url: string | null;
  readonly media_ids: readonly string[];
  readonly lists: SiteItemLists;
  readonly visible: boolean;
  readonly on_front_page: boolean;
}

/** PATCH /website/items/{id}: any of the create fields but the kind. */
export type SiteItemPatchRequest = Partial<Omit<SiteItemCreateRequest, "kind">>;

/** PUT /website/items/order: one section's ids, in their new order. */
export interface SiteItemOrderRequest {
  readonly kind: SiteItemKind;
  readonly ids: readonly string[];
}

/** PATCH /website/settings: any of the settings; images by media id, null to remove. */
export interface SiteSettingsPatchRequest {
  readonly welcome_message?: string;
  readonly hero_headline?: string;
  readonly hero_subline?: string;
  readonly hero_image_id?: string | null;
  readonly intro?: string;
  readonly contact?: SiteContact;
  readonly seo?: {
    readonly title: string;
    readonly description: string;
    readonly keywords: readonly string[];
    readonly share_image_id: string | null;
    readonly site_url: string | null;
    readonly google_verification: string | null;
  };
}

/** POST /website/media: which rules the file is checked against. */
export type SiteMediaPurpose = "image" | "file";

/* ── SITE-003, SITE-005 … SITE-007 · The farmer's actions ──────────────────── */

/** POST /portal/profile: a new visitor's details, once. */
export interface PortalProfileRequest {
  readonly name: string;
  readonly territory_id: string;
  readonly village: string | null;
  readonly crops: readonly string[];
  readonly note: string | null;
}

/** POST /portal/complaints. */
export interface PortalComplaintRequest {
  /** The order it is about, when the farmer picks one. */
  readonly order_no: string | null;
  readonly description: string;
}

const portalComplaintCreatedWireSchema = z.object({
  complaint_no: z.string(),
  status: z.string(),
  raised_at: isoDateTime.nullable(),
});
export type PortalComplaintCreatedWire = z.input<typeof portalComplaintCreatedWireSchema>;

export const portalComplaintCreatedSchema = z
  .object({ data: portalComplaintCreatedWireSchema })
  .transform(({ data }) => ({ number: data.complaint_no, status: data.status }));
export type PortalComplaintCreated = z.output<typeof portalComplaintCreatedSchema>;

/** POST /portal/enquiries: a new request. Products are website product item ids. */
export interface PortalEnquiryRequest {
  readonly product_ids: readonly string[];
  /** Hectares, as the CRM's lead forms ask (FS-052); null when not given. */
  readonly land_hectares: string | null;
  readonly note: string | null;
}

const portalEnquiryCreatedWireSchema = z.object({
  inquiry_no: z.string(),
  status: z.string(),
  created_at: isoDateTime,
  /** FS-096 · False past three leads a day: the answer is the latest, and nothing new is made. */
  created: z.boolean().nullish(),
});
export type PortalEnquiryCreatedWire = z.input<typeof portalEnquiryCreatedWireSchema>;

export const portalEnquiryCreatedSchema = z
  .object({ data: portalEnquiryCreatedWireSchema })
  .transform(({ data }) => ({
    code: data.inquiry_no,
    status: data.status,
    created: data.created !== false,
  }));
export type PortalEnquiryCreated = z.output<typeof portalEnquiryCreatedSchema>;

/** POST /portal/feedback: about Polysil in general, not one order (that is FARM-003). */
export interface PortalFeedbackRequest {
  readonly score: number;
  readonly message: string;
}

const portalFeedbackWireSchema = z.object({ id: z.string(), created_at: isoDateTime });

export const portalFeedbackSchema = z
  .object({ data: portalFeedbackWireSchema })
  .transform(({ data }) => ({ id: data.id, createdAt: data.created_at }));
export type PortalFeedback = z.output<typeof portalFeedbackSchema>;
