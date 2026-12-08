import type {
  SiteItemKind,
  SiteItemListsWire,
  SiteItemWire,
  SiteMediaWire,
  SiteSettingsWire,
} from "@/features/website/api/website.schemas";

/**
 * SITE-001 … SITE-012 · The mock backend's website content. The welcome message, contact
 * details and section names come from the client's sheet (`Customer_relationship_app_flow.xlsx`);
 * everything else is **sample copy** for previews and screenshots, to be replaced by the client
 * from the admin tab. Pictures are brand-coloured illustrations in `public/website-samples/`.
 */

export interface MockWebsite {
  settings: SiteSettingsWire;
  items: SiteItemWire[];
  /** Every uploaded file, by id: what an item's `media_ids` point at. */
  media: Map<string, SiteMediaWire>;
  /** SITE-007 · General feedback from farmers, newest first. */
  feedback: { id: string; mobile: string; score: number; message: string; created_at: string }[];
}

const SEEDED_AT = "2026-11-20T06:30:00.000Z";

const SAMPLE_SIZES: Readonly<Record<string, readonly [number, number]>> = {
  "hero.svg": [1200, 1600],
  "drip-closeup.svg": [1200, 1600],
  "pipes-stack.svg": [1200, 1600],
  "sprinkler.svg": [1200, 1600],
  "field-rows.svg": [1600, 1200],
  "field-sunrise.svg": [1600, 1200],
  "factory.svg": [1600, 1200],
  "warehouse.svg": [1600, 1200],
  "farmer-meet.svg": [1600, 1200],
  "exhibition.svg": [1600, 1200],
  "csr-trees.svg": [1600, 1200],
  "installation.svg": [1600, 1200],
  "share.svg": [1200, 630],
  "certificate-1.svg": [1240, 1754],
  "certificate-2.svg": [1240, 1754],
  "certificate-3.svg": [1240, 1754],
  "person-1.svg": [1200, 1600],
  "person-2.svg": [1200, 1600],
  "person-3.svg": [1200, 1600],
  "person-4.svg": [1200, 1600],
  "person-5.svg": [1200, 1600],
  "person-6.svg": [1200, 1600],
};

/** A sample picture, as an upload of it would come back. */
export function sampleImage(file: string, alt: string | null = null): SiteMediaWire {
  const [width, height] = SAMPLE_SIZES[file] ?? [1200, 1600];
  return {
    id: `media-${file.replace(/\.\w+$/, "")}`,
    url: `/website-samples/${file}`,
    kind: "image",
    content_type: "image/svg+xml",
    name: file,
    size_bytes: 4096,
    width,
    height,
    alt,
  };
}

function sampleFile(name: string): SiteMediaWire {
  return {
    id: `media-file-${name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`,
    url: "/website-samples/sample-brochure.pdf",
    kind: "file",
    content_type: "application/pdf",
    name: `${name}.pdf`,
    size_bytes: 1_843_200,
    width: null,
    height: null,
    alt: null,
  };
}

const NO_LISTS: SiteItemListsWire = { sizes: [], features: [], benefits: [], advantages: [] };

interface SeedItem {
  readonly kind: SiteItemKind;
  readonly title: string;
  readonly subtitle?: string;
  readonly body?: string;
  readonly group?: string;
  readonly url?: string;
  readonly media?: readonly SiteMediaWire[];
  readonly lists?: SiteItemListsWire;
  readonly visible?: boolean;
  readonly frontPage?: boolean;
  /** A fixed id, for items others point at (team groups). */
  readonly id?: string;
}

const SEED: readonly SeedItem[] = [
  {
    kind: "vision",
    title: "Our vision",
    body: "To be the Sa₹thi of farmer's success: every acre in India watered by exactly what it needs, no more and no less.",
    media: [sampleImage("field-sunrise.svg", "Sunrise over a drip-irrigated field")],
  },
  {
    kind: "mission",
    title: "Our mission",
    body: "To design, make and service irrigation systems that pay for themselves within a few seasons, and to stand beside the farmer from the first survey to the last harvest.",
    media: [sampleImage("drip-closeup.svg", "A drip emitter releasing a drop")],
  },
  {
    kind: "core_value",
    title: "Integrity",
    body: "We quote what we deliver and deliver what we quote.",
    media: [sampleImage("person-2.svg")],
  },
  {
    kind: "core_value",
    title: "Farmer first",
    body: "Every design starts in the field, with the crop, the soil and the water the farmer has.",
    media: [sampleImage("field-rows.svg")],
  },
  {
    kind: "core_value",
    title: "Quality",
    body: "Every coil and fitting is tested before it leaves our plant at Savli.",
    media: [sampleImage("pipes-stack.svg")],
  },
  {
    kind: "core_value",
    title: "Service",
    body: "After-sales teams in every district we sell in, reachable on one toll-free number.",
    media: [sampleImage("installation.svg")],
  },
  {
    kind: "milestone",
    subtitle: "2008",
    title: "The plant at Raniya, Savli",
    body: "Our first extrusion line for drip laterals starts production.",
    media: [sampleImage("factory.svg")],
  },
  {
    kind: "milestone",
    subtitle: "2014",
    title: "Sprinklers and HDPE pipes join the range",
    body: "From one product to a complete irrigation system.",
    media: [sampleImage("sprinkler.svg")],
  },
  {
    kind: "milestone",
    subtitle: "2021",
    title: "A dealer network across Gujarat",
    body: "Dealers and service teams in every major district.",
    media: [sampleImage("farmer-meet.svg")],
  },
  {
    kind: "milestone",
    subtitle: "2026",
    title: "Polysil Sarthi goes live",
    body: "Farmers track their orders, complaints and requests online.",
    media: [],
  },
  {
    kind: "brand_story",
    title: "It started with one field",
    body: "Polysil began with a simple question from a farmer near Vadodara: why does water cost more than the seed?\n\nThe answer was a system that puts water at the root, drop by drop.",
    media: [sampleImage("field-rows.svg"), sampleImage("drip-closeup.svg")],
  },
  {
    kind: "certification",
    title: "ISO 9001:2015",
    body: "Quality management system for the design and manufacture of micro-irrigation systems.",
    media: [sampleImage("certificate-1.svg")],
  },
  {
    kind: "certification",
    title: "BIS · IS 13488",
    body: "Emitting pipe systems, licensed by the Bureau of Indian Standards.",
    media: [sampleImage("certificate-2.svg")],
  },
  {
    kind: "certification",
    title: "ISO 14001:2015",
    body: "Environmental management.",
    media: [sampleImage("certificate-3.svg")],
  },
  { kind: "team_group", id: "group-ceo", title: "CEO & MD" },
  { kind: "team_group", id: "group-promoters", title: "Promoters" },
  { kind: "team_group", id: "group-board", title: "Board of Directors" },
  { kind: "team_group", id: "group-advisory", title: "Advisory Board" },
  { kind: "team_group", id: "group-technical", title: "Technical Team" },
  { kind: "team_group", id: "group-quality", title: "Quality Checking Team" },
  {
    kind: "team_group",
    id: "group-units",
    title: "Manufacturing Units",
    body: "Where every coil, emitter and fitting is made.",
  },
  { kind: "team_group", id: "group-warehouse", title: "Warehouse facility" },
  { kind: "team_group", id: "group-sales", title: "Sales Teams" },
  { kind: "team_group", id: "group-after-sales", title: "After Sales Services Teams" },
  { kind: "team_group", id: "group-marketing", title: "Marketing Teams" },
  { kind: "team_group", id: "group-back-office", title: "Back Office · Support" },
  {
    kind: "team_member",
    group: "group-ceo",
    title: "Sample Name",
    subtitle: "Chief Executive Officer & Managing Director",
    body: "Two decades in micro-irrigation, from the shop floor to the boardroom.",
    media: [sampleImage("person-1.svg")],
  },
  {
    kind: "team_member",
    group: "group-promoters",
    title: "Promoter One",
    subtitle: "Promoter",
    media: [sampleImage("person-3.svg")],
  },
  {
    kind: "team_member",
    group: "group-promoters",
    title: "Promoter Two",
    subtitle: "Promoter",
    media: [sampleImage("person-4.svg")],
  },
  {
    kind: "team_member",
    group: "group-board",
    title: "Director One",
    subtitle: "Independent Director",
    media: [sampleImage("person-5.svg")],
  },
  {
    kind: "team_member",
    group: "group-board",
    title: "Director Two",
    subtitle: "Whole-time Director",
    media: [sampleImage("person-6.svg")],
  },
  {
    kind: "team_member",
    group: "group-technical",
    title: "Agronomy & design cell",
    subtitle: "Field surveys and system design",
    media: [sampleImage("installation.svg")],
  },
  {
    kind: "team_member",
    group: "group-units",
    title: "Raniya plant, Savli",
    subtitle: "Drip laterals, sprinklers, HDPE pipes",
    body: "Survey No-340/1, Sakarda-Bhadrava Road.",
    media: [sampleImage("factory.svg")],
  },
  {
    kind: "team_member",
    group: "group-warehouse",
    title: "Central warehouse",
    subtitle: "Dispatch to every district",
    media: [sampleImage("warehouse.svg")],
  },
  {
    kind: "team_member",
    group: "group-sales",
    title: "Sales · North Gujarat",
    subtitle: "Area team",
    media: [sampleImage("person-2.svg")],
  },
  {
    kind: "product",
    title: "Inline drip lateral",
    subtitle: "Drip irrigation",
    body: "Round emitters built into the pipe, for row crops, vegetables and sugarcane.",
    frontPage: true,
    media: [sampleImage("drip-closeup.svg", "Inline drip lateral with an emitter")],
    lists: {
      sizes: ["12 mm", "16 mm", "20 mm"],
      features: ["UV-stabilised LLDPE", "Emitters every 30 to 60 cm", "Turbulent flow path"],
      benefits: ["Saves up to 60% water", "Fertiliser straight to the root"],
      advantages: ["BIS certified", "Rolls of 500 m for fewer joints"],
    },
  },
  {
    kind: "product",
    title: "Online dripper",
    subtitle: "Drip irrigation",
    body: "Pressure-compensating drippers for orchards and plantations.",
    frontPage: true,
    media: [sampleImage("field-rows.svg")],
    lists: {
      sizes: ["2 lph", "4 lph", "8 lph"],
      features: ["Pressure compensating", "Self-flushing"],
      benefits: ["Even flow on slopes"],
      advantages: ["Easy to clean and replace"],
    },
  },
  {
    kind: "product",
    title: "Rain-gun & sprinklers",
    subtitle: "Sprinkler irrigation",
    body: "Portable sprinkler sets for groundnut, wheat and fodder.",
    frontPage: true,
    media: [sampleImage("sprinkler.svg", "A sprinkler throwing water")],
    lists: {
      sizes: ["63 mm", "75 mm", "90 mm"],
      features: ["Quick-coupled pipes", "Brass and plastic nozzles"],
      benefits: ["Covers large fields with little labour"],
      advantages: ["Moves from field to field"],
    },
  },
  {
    kind: "product",
    title: "HDPE pipes",
    subtitle: "Pipes & fittings",
    body: "Mains and sub-mains for every system.",
    frontPage: true,
    media: [sampleImage("pipes-stack.svg", "A stack of HDPE pipes")],
    lists: {
      sizes: ["40 mm", "50 mm", "63 mm", "75 mm", "90 mm", "110 mm"],
      features: ["PE 100 grade", "Pressure classes 4 to 10 kg/cm²"],
      benefits: ["Fifty-year design life"],
      advantages: ["Light to carry, fast to lay"],
    },
  },
  {
    kind: "product",
    title: "Screen & disc filters",
    subtitle: "Filtration",
    media: [],
    lists: NO_LISTS,
    visible: false,
  },
  {
    kind: "service",
    title: "Field survey and system design",
    body: "Our agronomists walk the field, test the water and design the layout for your crop.",
    media: [sampleImage("installation.svg")],
  },
  {
    kind: "service",
    title: "Installation and after-sales service",
    body: "Trained teams install, flush and hand over your system, and come back when you call.",
    media: [sampleImage("field-rows.svg")],
  },
  {
    kind: "service",
    title: "Subsidy paperwork",
    body: "We prepare and follow up your state's micro-irrigation subsidy file.",
    media: [],
  },
  {
    kind: "gallery",
    title: "Kisan Mela, Anand",
    subtitle: "February 2026",
    media: [sampleImage("farmer-meet.svg"), sampleImage("exhibition.svg")],
  },
  {
    kind: "gallery",
    title: "Field day at a pomegranate farm",
    subtitle: "October 2025",
    media: [sampleImage("field-sunrise.svg"), sampleImage("installation.svg")],
  },
  {
    kind: "csr",
    title: "Trees for every village we sell in",
    body: "Saplings planted and watered by drip at schools and temples.",
    media: [sampleImage("csr-trees.svg")],
  },
  {
    kind: "download",
    title: "Company profile",
    subtitle: "company_profile",
    media: [sampleFile("Polysil company profile")],
  },
  {
    kind: "download",
    title: "Drip irrigation brochure",
    subtitle: "product_brochure",
    media: [sampleFile("Drip irrigation brochure")],
  },
  {
    kind: "download",
    title: "Crop guide: cotton on drip",
    subtitle: "crop_detail",
    media: [sampleFile("Cotton on drip")],
  },
  {
    kind: "social",
    subtitle: "facebook",
    title: "Polysil Irrigation",
    url: "https://www.facebook.com/",
    media: [],
  },
  {
    kind: "social",
    subtitle: "instagram",
    title: "@polysilirrigation",
    url: "https://www.instagram.com/",
    media: [],
  },
  {
    kind: "social",
    subtitle: "youtube",
    title: "Polysil on YouTube",
    url: "https://www.youtube.com/",
    media: [],
  },
  {
    kind: "social",
    subtitle: "linkedin",
    title: "Polysil Irrigation Systems Ltd",
    url: "https://www.linkedin.com/",
    media: [],
  },
  {
    kind: "social",
    subtitle: "website",
    title: "polysilirrigation.com",
    url: "https://www.polysilirrigation.com/",
    media: [],
  },
];

export function seedWebsite(): MockWebsite {
  const positions = new Map<SiteItemKind, number>();
  const items = SEED.map((seed, index): SiteItemWire => {
    const position = positions.get(seed.kind) ?? 0;
    positions.set(seed.kind, position + 1);
    return {
      id: seed.id ?? `site-item-${String(index + 1).padStart(3, "0")}`,
      kind: seed.kind,
      visible: seed.visible ?? true,
      position,
      title: seed.title,
      subtitle: seed.subtitle ?? null,
      body: seed.body ?? null,
      group_id: seed.group ?? null,
      url: seed.url ?? null,
      media: [...(seed.media ?? [])],
      lists: seed.lists ?? NO_LISTS,
      on_front_page: seed.frontPage ?? false,
      updated_at: SEEDED_AT,
    };
  });
  const media = new Map<string, SiteMediaWire>();
  for (const item of items) for (const file of item.media) media.set(file.id, file);
  const hero = sampleImage("hero.svg", "A drip-irrigated field at sunrise");
  const share = sampleImage("share.svg");
  media.set(hero.id, hero);
  media.set(share.id, share);

  return {
    settings: {
      welcome_message:
        "Welcome to Polysil Irrigation Systems Limited, Leading Industrial and Farm Water Management Company in India",
      hero_headline: "Water every root. Waste no drop.",
      hero_subline:
        "Drip and sprinkler systems, pipes and service for Indian farms and industry, made in Vadodara, Gujarat.",
      hero_image: hero,
      intro:
        "Polysil Irrigation Systems Limited designs, makes and services micro-irrigation systems. From a survey of your field to the last fitting, one team, one toll-free number.",
      contact: {
        toll_free: "+91 9033210996",
        phone: null,
        whatsapp: "+91 9033210996",
        email: "info@polysilirrigation.com",
        address:
          "Survey No-340/1, At-Post-Raniya, Sakarda-Bhadrava Road, Ta-Savli, Dist-Vadodara 391780, Gujarat.",
        map_url: "https://maps.google.com/?q=Raniya+Savli+Vadodara",
      },
      seo: {
        title: "Polysil Irrigation Systems · Drip & sprinkler irrigation, Vadodara",
        description:
          "Drip irrigation, sprinklers and HDPE pipes made in Vadodara, Gujarat. Survey, design, installation, subsidy help and service. Call +91 9033210996.",
        keywords: ["drip irrigation", "sprinkler", "HDPE pipe", "micro irrigation Gujarat"],
        share_image: share,
        site_url: null,
        google_verification: null,
      },
      updated_at: SEEDED_AT,
    },
    items,
    media,
    feedback: [],
  };
}
