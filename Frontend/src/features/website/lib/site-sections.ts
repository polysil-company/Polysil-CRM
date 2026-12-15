import type { Route } from "next";

import {
  DOWNLOAD_CATEGORIES,
  SOCIAL_PLATFORMS,
  type DownloadCategory,
  type SiteItemKind,
  type SocialPlatform,
} from "@/features/website/api/website.schemas";

/**
 * SITE-004, SITE-009 · What each section of the website holds, in one place: its name, the
 * fields its items use, how many pictures it takes and at what shape. The admin tab builds its
 * form from this, the website lays its pages out by it, and the mock backend validates with it,
 * so the three never disagree.
 */

/** The shapes a picture is shown at. The admin tab says the size to upload for each. */
export const IMAGE_SHAPES = {
  portrait: {
    label: "Portrait 3:4",
    pixels: "1200 × 1600 px",
    ratio: 3 / 4,
    aspectClass: "aspect-3/4",
  },
  landscape: {
    label: "Landscape 4:3",
    pixels: "1600 × 1200 px",
    ratio: 4 / 3,
    aspectClass: "aspect-4/3",
  },
  document: {
    label: "A4 portrait",
    pixels: "1240 × 1754 px",
    ratio: 210 / 297,
    aspectClass: "aspect-210/297",
  },
  square: { label: "Square 1:1", pixels: "600 × 600 px", ratio: 1, aspectClass: "aspect-square" },
  share: {
    label: "Link preview 1.91:1",
    pixels: "1200 × 630 px",
    ratio: 1200 / 630,
    aspectClass: "aspect-1200/630",
  },
} as const;
export type ImageShape = keyof typeof IMAGE_SHAPES;

/** Upload limits, matching what BE-049 asks the backend to enforce. */
export const MEDIA_LIMITS = {
  image: {
    maxBytes: 8 * 1024 * 1024,
    types: ["image/jpeg", "image/png", "image/webp"],
    accept: "image/jpeg,image/png,image/webp",
    label: "JPEG, PNG or WebP, up to 8 MB",
  },
  file: {
    maxBytes: 20 * 1024 * 1024,
    types: ["application/pdf", "image/jpeg", "image/png", "image/webp"],
    accept: "application/pdf,image/jpeg,image/png,image/webp",
    label: "PDF, JPEG, PNG or WebP, up to 20 MB",
  },
} as const;

/** One text field of an item, as the admin form shows it. */
export interface SiteTextField {
  readonly label: string;
  readonly required: boolean;
  readonly maxLength: number;
  readonly placeholder?: string;
  readonly hint?: string;
}

/** A field picked from a fixed list rather than typed. */
export interface SiteChoiceField {
  readonly label: string;
  readonly required: true;
  readonly options: readonly { readonly value: string; readonly label: string }[];
}

export interface SiteMediaRule {
  /** `image`: photos; `file`: a PDF or image to download. */
  readonly purpose: "image" | "file";
  readonly shape: ImageShape;
  readonly min: number;
  readonly max: number;
  readonly label: string;
}

/** The website's signed-in pages; each shows some sections. */
export const SITE_PAGES = [
  "company",
  "team",
  "products",
  "gallery",
  "downloads",
  "contact",
] as const;
export type SitePage = (typeof SITE_PAGES)[number];

export interface SiteSection {
  readonly kind: SiteItemKind;
  /** The section's name: a tab in the admin, a heading on the website. */
  readonly label: string;
  /** One item, in a sentence: "Add a core value". */
  readonly singular: string;
  /** One line under the section's name in the admin tab. */
  readonly description: string;
  readonly page: SitePage;
  readonly title: SiteTextField;
  /** Absent: the section has no subtitle. A choice field: picked from a list. */
  readonly subtitle?: SiteTextField | SiteChoiceField;
  readonly body?: SiteTextField;
  readonly url?: SiteTextField;
  /** A team member belongs to a team group. */
  readonly group?: true;
  /** A product's sizes, features, benefits and advantages. */
  readonly lists?: true;
  /** A product may also be named on the public sign-in page (`on_front_page`). */
  readonly frontPage?: true;
  readonly media: SiteMediaRule | null;
}

export const DOWNLOAD_CATEGORY_LABELS: Readonly<Record<DownloadCategory, string>> = {
  company_profile: "Company profile",
  brochure: "Brochures",
  pamphlet: "Pamphlets",
  marketing_material: "Marketing materials",
  crop_detail: "Crop details",
  product_brochure: "Product brochures",
  company_activity: "Company activities",
  csr_activity: "CSR activities",
  certification: "Certification",
  other: "Others",
};

export const SOCIAL_PLATFORM_LABELS: Readonly<Record<SocialPlatform, string>> = {
  facebook: "Facebook",
  instagram: "Instagram",
  youtube: "YouTube",
  linkedin: "LinkedIn",
  whatsapp: "WhatsApp",
  website: "Website",
  other: "Other",
};

export const SITE_ITEM_LIST_LABELS = {
  sizes: { label: "Available sizes", placeholder: "12 mm, 16 mm, 20 mm" },
  features: { label: "Features", placeholder: "UV-stabilised LLDPE" },
  benefits: { label: "Benefits", placeholder: "Saves up to 60% water" },
  advantages: { label: "Advantages", placeholder: "BIS certified" },
} as const;

const STATEMENT: SiteTextField = {
  label: "Statement",
  required: true,
  maxLength: 1200,
  placeholder: "What Polysil stands for, in one or two sentences.",
};

const DETAIL: SiteTextField = {
  label: "Detail",
  required: false,
  maxLength: 4000,
  hint: "Plain text. Leave a blank line between paragraphs.",
};

/**
 * Every section, in the order the website and the admin tab show them. The client's sheet says
 * every section can hold many items ("All add multiple times"), each editable and deletable.
 */
export const SITE_SECTIONS: readonly SiteSection[] = [
  {
    kind: "vision",
    label: "Vision",
    singular: "vision statement",
    description: "Where Polysil is going. A photo and a statement.",
    page: "company",
    title: { label: "Heading", required: true, maxLength: 80, placeholder: "Our vision" },
    body: STATEMENT,
    media: { purpose: "image", shape: "portrait", min: 0, max: 1, label: "Photo" },
  },
  {
    kind: "mission",
    label: "Mission",
    singular: "mission statement",
    description: "How Polysil gets there. A photo and a statement.",
    page: "company",
    title: { label: "Heading", required: true, maxLength: 80, placeholder: "Our mission" },
    body: STATEMENT,
    media: { purpose: "image", shape: "portrait", min: 0, max: 1, label: "Photo" },
  },
  {
    kind: "core_value",
    label: "Core values",
    singular: "core value",
    description: "What Polysil believes in. Each value has a photo and a statement.",
    page: "company",
    title: { label: "Value", required: true, maxLength: 60, placeholder: "Integrity" },
    body: STATEMENT,
    media: { purpose: "image", shape: "portrait", min: 0, max: 1, label: "Photo" },
  },
  {
    kind: "milestone",
    label: "What we are · Milestones",
    singular: "milestone",
    description: "The company's journey, year by year, with photos.",
    page: "company",
    subtitle: { label: "Year", required: true, maxLength: 12, placeholder: "2004" },
    title: {
      label: "Milestone",
      required: true,
      maxLength: 120,
      placeholder: "First drip line plant at Savli",
    },
    body: DETAIL,
    media: { purpose: "image", shape: "landscape", min: 0, max: 6, label: "Photos" },
  },
  {
    kind: "brand_story",
    label: "Brand story",
    singular: "chapter of the brand story",
    description: "How Polysil began and grew, told in chapters with photos.",
    page: "company",
    title: { label: "Chapter heading", required: true, maxLength: 120 },
    body: { ...DETAIL, required: true },
    media: { purpose: "image", shape: "landscape", min: 0, max: 6, label: "Photos" },
  },
  {
    kind: "certification",
    label: "Certifications",
    singular: "certificate",
    description: "BIS, ISO and other certificates, with a picture of each.",
    page: "company",
    title: {
      label: "Certificate name",
      required: true,
      maxLength: 120,
      placeholder: "ISO 9001:2015",
    },
    body: DETAIL,
    media: { purpose: "image", shape: "document", min: 1, max: 1, label: "Certificate image" },
  },
  {
    kind: "team_group",
    label: "Team groups",
    singular: "team group",
    description:
      "The groups people are shown under: CEO & MD, Promoters, Board of Directors, Sales, and so on.",
    page: "team",
    title: {
      label: "Group name",
      required: true,
      maxLength: 60,
      placeholder: "Board of Directors",
    },
    body: { label: "Introduction", required: false, maxLength: 600 },
    media: null,
  },
  {
    kind: "team_member",
    label: "Our team",
    singular: "person or unit",
    description:
      "People, and the manufacturing units and warehouses, each under a team group, with a photo.",
    page: "team",
    group: true,
    title: { label: "Name", required: true, maxLength: 80 },
    subtitle: {
      label: "Designation",
      required: false,
      maxLength: 80,
      placeholder: "Managing Director",
    },
    body: DETAIL,
    media: {
      purpose: "image",
      shape: "portrait",
      min: 0,
      max: 4,
      label: "Photos (the first is the profile photo)",
    },
  },
  {
    kind: "product",
    label: "Products",
    singular: "product",
    description:
      "The range, with photos, sizes, features, benefits and advantages. Every product has a “Want to buy? Call us” button.",
    page: "products",
    lists: true,
    frontPage: true,
    title: {
      label: "Product name",
      required: true,
      maxLength: 120,
      placeholder: "Inline drip lateral",
    },
    subtitle: {
      label: "Product family",
      required: false,
      maxLength: 60,
      placeholder: "Drip irrigation",
    },
    body: { label: "Description", required: false, maxLength: 2000 },
    media: { purpose: "image", shape: "portrait", min: 0, max: 8, label: "Photos" },
  },
  {
    kind: "service",
    label: "Services",
    singular: "service",
    description:
      "What Polysil does besides selling: design, installation, after-sales, subsidy help.",
    page: "products",
    title: { label: "Service name", required: true, maxLength: 120 },
    body: DETAIL,
    media: { purpose: "image", shape: "landscape", min: 0, max: 6, label: "Photos" },
  },
  {
    kind: "gallery",
    label: "Gallery",
    singular: "activity",
    description: "Photos of activities: farmer meets, field days, exhibitions, installations.",
    page: "gallery",
    title: {
      label: "Activity name",
      required: true,
      maxLength: 120,
      placeholder: "Kisan Mela, Anand",
    },
    subtitle: {
      label: "When and where",
      required: false,
      maxLength: 80,
      placeholder: "March 2026",
    },
    body: DETAIL,
    media: { purpose: "image", shape: "landscape", min: 1, max: 24, label: "Photos" },
  },
  {
    kind: "csr",
    label: "CSR",
    singular: "CSR activity",
    description: "Polysil's work for the community, with photos.",
    page: "gallery",
    title: { label: "Activity name", required: true, maxLength: 120 },
    body: DETAIL,
    media: { purpose: "image", shape: "landscape", min: 0, max: 12, label: "Photos" },
  },
  {
    kind: "download",
    label: "Downloads",
    singular: "download",
    description: "Company profile, brochures, pamphlets, crop details and other files to download.",
    page: "downloads",
    title: {
      label: "File name",
      required: true,
      maxLength: 120,
      placeholder: "Drip irrigation brochure 2026",
    },
    subtitle: {
      label: "Category",
      required: true,
      options: DOWNLOAD_CATEGORIES.map((value) => ({
        value,
        label: DOWNLOAD_CATEGORY_LABELS[value],
      })),
    },
    body: { label: "Description", required: false, maxLength: 400 },
    media: { purpose: "file", shape: "document", min: 1, max: 1, label: "File" },
  },
  {
    kind: "social",
    label: "Social links & QR codes",
    singular: "social channel",
    description: "“Join us and explore more”: each channel with its link and a QR code to scan.",
    page: "contact",
    subtitle: {
      label: "Platform",
      required: true,
      options: SOCIAL_PLATFORMS.map((value) => ({ value, label: SOCIAL_PLATFORM_LABELS[value] })),
    },
    title: {
      label: "Shown as",
      required: true,
      maxLength: 60,
      placeholder: "Polysil Irrigation on YouTube",
    },
    url: {
      label: "Link",
      required: true,
      maxLength: 500,
      placeholder: "https://www.youtube.com/@polysil",
    },
    media: { purpose: "image", shape: "square", min: 0, max: 1, label: "QR code" },
  },
];

/** The rules for one kind. Every kind has a section, so this never misses. */
export function sectionOf(kind: SiteItemKind): SiteSection {
  const section = SITE_SECTIONS.find((candidate) => candidate.kind === kind);
  if (section === undefined) {
    // Unreachable: SITE_SECTIONS lists every kind (checked by site-sections.test.ts).
    throw new Error(`No website section for ${kind}`);
  }
  return section;
}

export function isChoiceField(field: SiteTextField | SiteChoiceField): field is SiteChoiceField {
  return "options" in field;
}

/** The label of a choice field's value, or the value itself when it is not in the list. */
export function choiceLabel(field: SiteChoiceField, value: string | null): string | null {
  if (value === null) return null;
  return field.options.find((option) => option.value === value)?.label ?? value;
}

export interface SitePageInfo {
  readonly page: SitePage;
  readonly href: Route;
  readonly label: string;
  /** One line on the page's card on the signed-in home. */
  readonly blurb: string;
}

/** The signed-in website's pages, in menu order. */
export const SITE_PAGE_INFO: readonly SitePageInfo[] = [
  {
    page: "company",
    href: "/portal/company",
    label: "About Polysil",
    blurb: "Vision, mission, values, milestones, our story and certifications.",
  },
  {
    page: "products",
    href: "/portal/products",
    label: "Products & services",
    blurb: "The full range with sizes and features, and what we do for you.",
  },
  {
    page: "team",
    href: "/portal/team",
    label: "Our team",
    blurb: "Leadership, the teams behind your system, our plants and warehouses.",
  },
  {
    page: "gallery",
    href: "/portal/gallery",
    label: "Gallery & CSR",
    blurb: "Field days, farmer meets, installations and our work in the community.",
  },
  {
    page: "downloads",
    href: "/portal/downloads",
    label: "Downloads",
    blurb: "Company profile, brochures, crop guides and certificates.",
  },
  {
    page: "contact",
    href: "/portal/contact",
    label: "Contact us",
    blurb: "Call toll free, write to us, visit the works, follow us.",
  },
];

export function pageInfoOf(page: SitePage): SitePageInfo {
  const info = SITE_PAGE_INFO.find((candidate) => candidate.page === page);
  if (info === undefined) {
    // Unreachable: SITE_PAGE_INFO lists every page (checked by site-sections.test.ts).
    throw new Error(`No website page ${page}`);
  }
  return info;
}
