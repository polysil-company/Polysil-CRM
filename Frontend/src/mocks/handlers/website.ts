import { http, HttpResponse } from "msw";
import { z } from "zod";

import {
  SITE_ITEM_KINDS,
  SOCIAL_PLATFORMS,
  type MemberSiteWire,
  type PortalComplaintCreatedWire,
  type PortalEnquiryCreatedWire,
  type PublicSiteWire,
  type SiteItemWire,
  type SiteMediaWire,
  type SiteSettingsWire,
} from "@/features/website/api/website.schemas";
import {
  isChoiceField,
  MEDIA_LIMITS,
  sectionOf,
  type SiteTextField,
} from "@/features/website/lib/site-sections";
import { buildApiUrl } from "@/lib/api/url";
import { can, type PermissionAction } from "@/lib/auth/permissions";
import { isPartnerRole } from "@/lib/auth/roles";
import { readMockConsumerMobile, readMockRole } from "@/lib/dev/mock-settings";
import type { MockComplaint } from "@/mocks/data/complaints";
import { mockPermissionsFor } from "@/mocks/data/permissions";
import { MOCK_ID_SPACE, mockUuid } from "@/mocks/data/reference";
import { seedWebsite, type MockWebsite } from "@/mocks/data/website";
import { mockDb } from "@/mocks/db";

import { createLeadFrom } from "./leads";
import { portalGuard, portalMeOf } from "./portal";
import { applyScenario } from "./scenario";
import { errorResponse } from "./shared";

/**
 * SITE-001 … SITE-012 · The website for the mock backend, as BE-049 … BE-051 ask the backend to
 * build it. The admin routes check the `website` module; the portal routes refuse as the farmers'
 * portal does (`portal.ts`); `/public/site` needs no sign-in.
 */

function website(): MockWebsite {
  mockDb.website ??= seedWebsite();
  return mockDb.website;
}

function byPosition(left: SiteItemWire, right: SiteItemWire): number {
  return left.position - right.position;
}

function allowed(action: PermissionAction): boolean {
  const role = readMockRole();
  return !isPartnerRole(role) && can(mockPermissionsFor(role), "website", action);
}

function forbidden(): Response {
  return errorResponse(403, "forbidden", "Only an administrator edits the website.");
}

function needsKey(request: Request): Response | null {
  return request.headers.get("idempotency-key") === null
    ? errorResponse(400, "idempotency_key_required", "Send an Idempotency-Key.")
    : null;
}

function invalid(fields: Record<string, string>): Response {
  return errorResponse(422, "validation_error", "Some fields need correcting.", fields);
}

function fieldsOf(error: z.ZodError): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const issue of error.issues) {
    const key = issue.path.join(".") || "body";
    fields[key] ??= issue.message;
  }
  return fields;
}

/* ── Items ─────────────────────────────────────────────────────────────────── */

const listsSchema = z.object({
  sizes: z.array(z.string().trim().min(1).max(80)).max(40),
  features: z.array(z.string().trim().min(1).max(200)).max(40),
  benefits: z.array(z.string().trim().min(1).max(200)).max(40),
  advantages: z.array(z.string().trim().min(1).max(200)).max(40),
});

const itemFieldsSchema = z.object({
  title: z.string(),
  subtitle: z.string().nullable(),
  body: z.string().nullable(),
  group_id: z.string().nullable(),
  url: z.string().nullable(),
  media_ids: z.array(z.string()),
  lists: listsSchema,
  visible: z.boolean(),
  on_front_page: z.boolean(),
});

const itemCreateSchema = itemFieldsSchema.extend({ kind: z.enum(SITE_ITEM_KINDS) });
type ItemFields = z.output<typeof itemFieldsSchema>;

function checkText(
  fields: Record<string, string>,
  key: string,
  rule: SiteTextField | undefined,
  value: string | null,
): void {
  const text = value?.trim() ?? "";
  if (rule === undefined) return;
  if (rule.required && text === "") fields[key] = `${rule.label} is required.`;
  else if (text.length > rule.maxLength)
    fields[key] = `At most ${String(rule.maxLength)} characters.`;
}

/** The section's rules, as the backend would check them: a 422 with field errors, or the item. */
function validateItem(
  kind: SiteItemWire["kind"],
  input: ItemFields,
  existing: SiteItemWire | null,
): SiteItemWire | Response {
  const section = sectionOf(kind);
  const store = website();
  const fields: Record<string, string> = {};

  checkText(fields, "title", section.title, input.title);
  if (section.subtitle !== undefined) {
    if (isChoiceField(section.subtitle)) {
      if (!section.subtitle.options.some((option) => option.value === input.subtitle)) {
        fields.subtitle = `Choose a ${section.subtitle.label.toLowerCase()}.`;
      }
    } else {
      checkText(fields, "subtitle", section.subtitle, input.subtitle);
    }
  }
  checkText(fields, "body", section.body, input.body);
  checkText(fields, "url", section.url, input.url);
  if (section.url !== undefined && input.url !== null && input.url.trim() !== "") {
    if (!/^https?:\/\/\S+$/.test(input.url.trim())) fields.url = "A link starting with https://";
  }
  if (section.group === true) {
    const group = store.items.find(
      (item) => item.kind === "team_group" && item.id === input.group_id,
    );
    if (group === undefined) fields.group_id = "Choose a team group.";
  }

  const media: SiteMediaWire[] = [];
  for (const id of input.media_ids) {
    const file = store.media.get(id);
    if (file === undefined) {
      fields.media_ids = "A picture was not found. Upload it again.";
      break;
    }
    media.push(file);
  }
  const rule = section.media;
  if (rule === null && media.length > 0) fields.media_ids = "This section takes no pictures.";
  if (rule !== null) {
    if (media.length < rule.min) fields.media_ids = `Add at least ${String(rule.min)}.`;
    if (media.length > rule.max) fields.media_ids = `At most ${String(rule.max)}.`;
    if (rule.purpose === "image" && media.some((file) => file.kind !== "image")) {
      fields.media_ids = "Pictures only.";
    }
  }

  if (Object.keys(fields).length > 0) return invalid(fields);

  const blankToNull = (value: string | null): string | null => {
    const text = value?.trim() ?? "";
    return text === "" ? null : text;
  };
  const siblings = store.items.filter((item) => item.kind === kind);
  return {
    id: existing?.id ?? `site-item-${crypto.randomUUID()}`,
    kind,
    visible: input.visible,
    position: existing?.position ?? siblings.length,
    title: input.title.trim(),
    subtitle: section.subtitle === undefined ? null : blankToNull(input.subtitle),
    body: section.body === undefined ? null : blankToNull(input.body),
    group_id: section.group === true ? input.group_id : null,
    url: section.url === undefined ? null : blankToNull(input.url),
    media,
    lists:
      section.lists === true
        ? input.lists
        : { sizes: [], features: [], benefits: [], advantages: [] },
    on_front_page: section.frontPage === true && input.on_front_page,
    updated_at: new Date().toISOString(),
  };
}

function itemInput(item: SiteItemWire): ItemFields {
  return {
    title: item.title,
    subtitle: item.subtitle,
    body: item.body,
    group_id: item.group_id,
    url: item.url,
    media_ids: item.media.map((file) => file.id),
    lists: item.lists,
    visible: item.visible,
    on_front_page: item.on_front_page,
  };
}

/* ── Settings ──────────────────────────────────────────────────────────────── */

const optionalText = (max: number): z.ZodType<string | null> =>
  z
    .string()
    .trim()
    .max(max, `At most ${String(max)} characters.`)
    .transform((value) => (value === "" ? null : value))
    .nullable();

const settingsPatchSchema = z.object({
  welcome_message: z.string().trim().min(1, "Write a welcome message.").max(300).optional(),
  hero_headline: z.string().trim().min(1, "Write a headline.").max(90).optional(),
  hero_subline: z.string().trim().max(220).optional(),
  hero_image_id: z.string().nullable().optional(),
  intro: z.string().trim().max(600).optional(),
  contact: z
    .object({
      toll_free: z.string().trim().min(6, "Enter the toll-free number."),
      phone: optionalText(20),
      whatsapp: optionalText(20),
      email: z
        .string()
        .trim()
        .transform((value) => (value === "" ? null : value))
        .pipe(z.email("An email address like info@polysil.in").nullable())
        .nullable(),
      address: optionalText(300),
      map_url: optionalText(500),
    })
    .optional(),
  seo: z
    .object({
      title: z.string().trim().min(1, "Write a title.").max(70, "At most 70 characters."),
      description: z.string().trim().max(170, "At most 170 characters."),
      keywords: z.array(z.string().trim().min(1)).max(20),
      share_image_id: z.string().nullable(),
      site_url: z
        .string()
        .trim()
        .regex(/^https:\/\/[^\s/]+\.[^\s/]+\/?$/, "The site's address, like https://polysil.in")
        .nullable(),
      google_verification: optionalText(100),
    })
    .optional(),
});

function mediaById(
  id: string | null | undefined,
  fallback: SiteMediaWire | null,
): SiteMediaWire | null | Response {
  if (id === undefined) return fallback;
  if (id === null) return null;
  const file = website().media.get(id);
  return file ?? invalid({ media: "A picture was not found. Upload it again." });
}

/* ── Reads ─────────────────────────────────────────────────────────────────── */

function visibleItems(): SiteItemWire[] {
  return website()
    .items.filter((item) => item.visible)
    .sort(byPosition);
}

function publicSite(): PublicSiteWire {
  const { settings } = website();
  const visible = visibleItems();
  return {
    hero_headline: settings.hero_headline,
    hero_subline: settings.hero_subline,
    hero_image: settings.hero_image,
    intro: settings.intro,
    contact: settings.contact,
    seo: settings.seo,
    products: visible
      .filter((item) => item.kind === "product" && item.on_front_page)
      .map((item) => ({
        id: item.id,
        title: item.title,
        subtitle: item.subtitle,
        image: item.media[0] ?? null,
      })),
    socials: visible.flatMap((item) => {
      const platform = SOCIAL_PLATFORMS.find((candidate) => candidate === item.subtitle);
      return item.kind === "social" && platform !== undefined && item.url !== null
        ? [{ id: item.id, platform, title: item.title, url: item.url }]
        : [];
    }),
    updated_at: settings.updated_at,
  };
}

/* ── Media ─────────────────────────────────────────────────────────────────── */

async function imageSize(file: Blob): Promise<{ width: number; height: number } | null> {
  if (typeof createImageBitmap !== "function") return null;
  try {
    const bitmap = await createImageBitmap(file);
    const size = { width: bitmap.width, height: bitmap.height };
    bitmap.close();
    return size;
  } catch {
    return null;
  }
}

/* ── The farmer's actions ─────────────────────────────────────────────────── */

const profileSchema = z.object({
  name: z.string().trim().min(2, "Enter your name.").max(80),
  territory_id: z.string().min(1, "Choose your district or taluka."),
  village: optionalText(80),
  crops: z.array(z.string().trim().min(1)).max(10),
  note: optionalText(500),
});

const complaintSchema = z.object({
  order_no: z.string().min(1).nullable(),
  description: z.string().trim().min(1, "Tell us what went wrong.").max(2000),
});

const enquirySchema = z.object({
  product_ids: z.array(z.string()).max(20),
  land_hectares: z
    .string()
    .trim()
    .regex(/^\d{1,5}(\.\d{1,2})?$/, "Hectares, like 1.5")
    .nullable(),
  note: optionalText(1000),
});

const feedbackSchema = z.object({
  score: z.number().int().min(1, "1 to 5 stars.").max(5, "1 to 5 stars."),
  message: z.string().trim().min(1, "Write a few words.").max(1000),
});

let webComplaintSerial = 0;

/** FS-096 · Three of each a day from one farmer; past that, complaints and feedback get 429. */
const DAILY_LIMIT = 3;

function today(iso: string): boolean {
  return iso.slice(0, 10) === new Date().toISOString().slice(0, 10);
}

/** FS-096 · Every form answers 409 `profile_required` until the name and place are given. */
function profileMissing(customer: { readonly territory: unknown }): Response | null {
  return customer.territory === null
    ? errorResponse(409, "profile_required", "Tell us your name and place first.")
    : null;
}

export const websiteHandlers = [
  /* SITE-001 */
  http.get(buildApiUrl("/public/site"), async () => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    return HttpResponse.json({ data: publicSite() });
  }),

  /* SITE-004 · Anyone signed in; a farmer only while the portal is on. */
  http.get(buildApiUrl("/portal/site"), async () => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;
    if (readMockConsumerMobile() !== null) {
      const customer = portalGuard();
      if (customer instanceof Response) return customer;
    }
    const { settings } = website();
    const data: MemberSiteWire = {
      welcome_message: settings.welcome_message,
      contact: settings.contact,
      items: scenario === "empty" ? [] : visibleItems(),
    };
    return HttpResponse.json({ data });
  }),

  /* SITE-003 */
  http.post(buildApiUrl("/portal/profile"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const customer = portalGuard();
    if (customer instanceof Response) return customer;
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    if (customer.name.trim() !== "") {
      return errorResponse(409, "profile_complete", "Your details are already with us.");
    }
    const parsed = profileSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;
    const lead = createLeadFrom({
      farmer_name: body.name,
      mobile: customer.mobile,
      email: null,
      territory_id: body.territory_id,
      village: body.village,
      inquiry_type: "commercial",
      mis_system: "drip",
      source: "website",
      estimated_value: null,
      crops: [],
      land_hectares: null,
      note: body.note,
    });
    if (lead instanceof Response) return lead;
    lead.customer_id = customer.id;
    mockDb.leads = [lead, ...mockDb.leads];
    const now = new Date().toISOString();
    customer.name = body.name;
    customer.village = body.village;
    customer.territory = lead.territory;
    customer.lead_count += 1;
    customer.updated_at = now;
    return HttpResponse.json({ data: portalMeOf(customer) }, { status: 201 });
  }),

  /* SITE-005 */
  http.post(buildApiUrl("/portal/complaints"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const customer = portalGuard();
    if (customer instanceof Response) return customer;
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const noProfile = profileMissing(customer);
    if (noProfile) return noProfile;
    const parsed = complaintSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const { order_no: orderNo, description } = parsed.data;
    const sentToday = mockDb.complaints.filter(
      (item) => item.raised_by?.id === customer.id && today(item.created_at),
    ).length;
    if (sentToday >= DAILY_LIMIT) {
      return errorResponse(429, "too_many", "Three complaints a day at most.");
    }
    const leads = new Set(
      mockDb.leads.filter((lead) => lead.customer_id === customer.id).map((lead) => lead.id),
    );
    const order =
      orderNo === null
        ? undefined
        : mockDb.orders.find(
            (candidate) =>
              candidate.order_no === orderNo &&
              candidate.lead !== null &&
              leads.has(candidate.lead.id),
          );
    if (orderNo !== null && order === undefined) {
      return errorResponse(422, "order_not_yours", "That order isn't on your record.", {
        order_no: "Choose one of your orders.",
      });
    }
    const lead = mockDb.leads.find((candidate) => leads.has(candidate.id));
    const now = new Date().toISOString();
    webComplaintSerial += 1;
    const complaint: MockComplaint = {
      id: mockUuid(MOCK_ID_SPACE.complaint, 0x800 + webComplaintSerial),
      complaint_no: `Poly/Comp./2026-27/WEB/${String(webComplaintSerial).padStart(2, "0")}`,
      status: "submitted",
      complaint_type: { id: "web", code: "website", name: "Raised on the website" },
      severity: "medium",
      description,
      contact_name: customer.name,
      contact_mobile: customer.mobile,
      territory: {
        id: customer.territory?.id ?? "t-1",
        name: customer.territory?.name ?? "Vadodara",
      },
      partner: null,
      lead:
        lead === undefined
          ? null
          : { id: lead.id, hidden: false, inquiry_no: lead.inquiry_no, farmer_name: customer.name },
      sales_order:
        order === undefined ? null : { id: order.id, hidden: false, order_no: order.order_no },
      dc_no: null,
      supply_date: null,
      reg_no: null,
      pims_no: null,
      sample_courier_date: null,
      sample_courier_detail: null,
      attachments: [],
      check: null,
      quality: null,
      cancellation: null,
      sla: null,
      submit_count: 1,
      owner: null,
      owner_org_unit: { id: "ou-vadodara", name: "Vadodara District" },
      raised_by: { id: customer.id, full_name: customer.name },
      remedy: null,
      closed_at: null,
      created_at: now,
      updated_at: now,
      submitted_at: now,
      lines: [],
    };
    mockDb.complaints = [complaint, ...mockDb.complaints];
    const data: PortalComplaintCreatedWire = {
      complaint_no: complaint.complaint_no ?? "",
      status: "in_progress",
      raised_at: now,
    };
    return HttpResponse.json({ data }, { status: 201 });
  }),

  /* SITE-006 */
  http.post(buildApiUrl("/portal/enquiries"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const customer = portalGuard();
    if (customer instanceof Response) return customer;
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const parsed = enquirySchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const body = parsed.data;
    if (customer.territory === null) {
      return errorResponse(409, "profile_required", "Tell us your name and place first.");
    }
    // FS-096 · Past three leads a day (the profile's included): the latest, and nothing new.
    const todays = mockDb.leads.filter(
      (item) => item.customer_id === customer.id && today(item.created_at),
    );
    const latest = todays[0];
    if (todays.length >= DAILY_LIMIT && latest !== undefined) {
      const data: PortalEnquiryCreatedWire = {
        inquiry_no: latest.inquiry_no,
        status: "in_progress",
        created_at: latest.created_at,
        created: false,
      };
      return HttpResponse.json({ data });
    }
    const names = body.product_ids.flatMap((id) => {
      const product = website().items.find((item) => item.id === id && item.kind === "product");
      return product === undefined ? [] : [product.title];
    });
    const note = [names.length > 0 ? `Interested in: ${names.join(", ")}` : null, body.note]
      .filter((part) => part !== null)
      .join("\n");
    const lead = createLeadFrom({
      farmer_name: customer.name,
      mobile: customer.mobile,
      email: customer.email,
      territory_id: customer.territory.id,
      village: customer.village,
      inquiry_type: "commercial",
      mis_system: "drip",
      source: "website",
      estimated_value: null,
      crops: [],
      land_hectares: body.land_hectares,
      note: note === "" ? null : note,
    });
    if (lead instanceof Response) return lead;
    lead.customer_id = customer.id;
    mockDb.leads = [lead, ...mockDb.leads];
    customer.lead_count += 1;
    const data: PortalEnquiryCreatedWire = {
      inquiry_no: lead.inquiry_no,
      status: "in_progress",
      created_at: lead.created_at,
      created: true,
    };
    return HttpResponse.json({ data }, { status: 201 });
  }),

  /* SITE-007 */
  http.post(buildApiUrl("/portal/feedback"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    const customer = portalGuard();
    if (customer instanceof Response) return customer;
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const noProfile = profileMissing(customer);
    if (noProfile) return noProfile;
    const parsed = feedbackSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const sentToday = website().feedback.filter(
      (item) => item.mobile === customer.mobile && today(item.created_at),
    ).length;
    if (sentToday >= DAILY_LIMIT) {
      return errorResponse(429, "too_many", "Three a day at most.");
    }
    const entry = {
      id: crypto.randomUUID(),
      mobile: customer.mobile,
      score: parsed.data.score,
      message: parsed.data.message,
      created_at: new Date().toISOString(),
    };
    website().feedback.unshift(entry);
    /* FS-096 · The backend keeps it as a general rating, which staff read on the ratings page. */
    mockDb.ratings.unshift({
      id: entry.id,
      target: "general",
      score: entry.score,
      comment: entry.message,
      rated_by: "customer",
      entered_by: null,
      entered_via: "portal",
      partner: null,
      lead: null,
      order: null,
      complaint: null,
      product: null,
      customer: { name: customer.name ?? "", mobile: customer.mobile },
      created_at: entry.created_at,
    });
    return HttpResponse.json(
      { data: { id: entry.id, created_at: entry.created_at } },
      { status: 201 },
    );
  }),

  /* SITE-008 */
  http.get(buildApiUrl("/website/content"), async () => {
    const { scenario, failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("view")) return forbidden();
    const store = website();
    return HttpResponse.json({
      data: {
        settings: store.settings,
        items: scenario === "empty" ? [] : [...store.items].sort(byPosition),
      },
    });
  }),

  /* SITE-010 · Before /website/items/:id so "order" is not read as an id. */
  http.put(buildApiUrl("/website/items/order"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const parsed = z
      .object({ kind: z.enum(SITE_ITEM_KINDS), ids: z.array(z.string()) })
      .safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const store = website();
    const section = store.items.filter((item) => item.kind === parsed.data.kind);
    const sameSet =
      section.length === parsed.data.ids.length &&
      section.every((item) => parsed.data.ids.includes(item.id));
    if (!sameSet) {
      return errorResponse(
        409,
        "order_out_of_date",
        "Someone added or removed an item meanwhile. Reload and try again.",
      );
    }
    const now = new Date().toISOString();
    parsed.data.ids.forEach((id, position) => {
      const item = store.items.find((candidate) => candidate.id === id);
      if (item !== undefined) {
        item.position = position;
        item.updated_at = now;
      }
    });
    return HttpResponse.json({
      data: store.items.filter((item) => item.kind === parsed.data.kind).sort(byPosition),
    });
  }),

  /* SITE-009 */
  http.post(buildApiUrl("/website/items"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("create")) return forbidden();
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const parsed = itemCreateSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const { kind, ...input } = parsed.data;
    const item = validateItem(kind, input, null);
    if (item instanceof Response) return item;
    website().items.push(item);
    return HttpResponse.json({ data: item }, { status: 201 });
  }),

  http.patch(buildApiUrl("/website/items/:itemId"), async ({ request, params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const store = website();
    const index = store.items.findIndex((item) => item.id === params.itemId);
    const existing = store.items[index];
    if (existing === undefined) {
      return errorResponse(404, "not_found", "That item was deleted. Reload the list.");
    }
    const parsed = itemFieldsSchema.partial().safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const patch = Object.fromEntries(
      Object.entries(parsed.data).filter(([, value]) => value !== undefined),
    );
    const merged = itemFieldsSchema.safeParse({ ...itemInput(existing), ...patch });
    if (!merged.success) return invalid(fieldsOf(merged.error));
    const item = validateItem(existing.kind, merged.data, existing);
    if (item instanceof Response) return item;
    store.items[index] = item;
    return HttpResponse.json({ data: item });
  }),

  http.delete(buildApiUrl("/website/items/:itemId"), async ({ request, params }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("delete")) return forbidden();
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const store = website();
    const item = store.items.find((candidate) => candidate.id === params.itemId);
    if (item === undefined) {
      return errorResponse(404, "not_found", "That item was already deleted.");
    }
    if (
      item.kind === "team_group" &&
      store.items.some((candidate) => candidate.group_id === item.id)
    ) {
      return errorResponse(
        409,
        "group_has_members",
        "Move or delete the people in this group first.",
      );
    }
    store.items = store.items.filter((candidate) => candidate.id !== item.id);
    store.items
      .filter((candidate) => candidate.kind === item.kind)
      .sort(byPosition)
      .forEach((candidate, position) => {
        candidate.position = position;
      });
    return new HttpResponse(null, { status: 204 });
  }),

  /* SITE-011 */
  http.post(buildApiUrl("/website/media"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit") && !allowed("create")) return forbidden();
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const form = await request.formData();
    const file = form.get("file");
    const purpose = form.get("purpose") === "file" ? "file" : "image";
    if (!(file instanceof File)) return invalid({ file: "Choose a file." });
    const limits = MEDIA_LIMITS[purpose];
    if (file.size > limits.maxBytes) {
      return errorResponse(413, "file_too_large", `Too large: ${limits.label}.`);
    }
    if (!limits.types.some((type) => type === file.type)) {
      return errorResponse(415, "unsupported_type", `Not accepted: ${limits.label}.`);
    }
    const isImage = file.type.startsWith("image/");
    const size = isImage ? await imageSize(file) : null;
    const media: SiteMediaWire = {
      id: `media-${crypto.randomUUID()}`,
      url: URL.createObjectURL(file),
      kind: purpose === "image" || isImage ? "image" : "file",
      content_type: file.type,
      name: file.name,
      size_bytes: file.size,
      width: size?.width ?? null,
      height: size?.height ?? null,
      alt: null,
    };
    website().media.set(media.id, media);
    return HttpResponse.json({ data: media }, { status: 201 });
  }),

  /* SITE-012 */
  http.patch(buildApiUrl("/website/settings"), async ({ request }) => {
    const { failure } = await applyScenario();
    if (failure) return failure;
    if (!allowed("edit")) return forbidden();
    const missingKey = needsKey(request);
    if (missingKey) return missingKey;
    const parsed = settingsPatchSchema.safeParse(await request.json());
    if (!parsed.success) return invalid(fieldsOf(parsed.error));
    const store = website();
    const patch = parsed.data;
    const hero = mediaById(patch.hero_image_id, store.settings.hero_image);
    if (hero instanceof Response) return hero;
    const share = mediaById(patch.seo?.share_image_id, store.settings.seo.share_image);
    if (share instanceof Response) return share;
    const next: SiteSettingsWire = {
      welcome_message: patch.welcome_message ?? store.settings.welcome_message,
      hero_headline: patch.hero_headline ?? store.settings.hero_headline,
      hero_subline: patch.hero_subline ?? store.settings.hero_subline,
      hero_image: hero,
      intro: patch.intro ?? store.settings.intro,
      contact: patch.contact ?? store.settings.contact,
      seo:
        patch.seo === undefined
          ? store.settings.seo
          : {
              title: patch.seo.title,
              description: patch.seo.description,
              keywords: patch.seo.keywords,
              share_image: share,
              site_url: patch.seo.site_url,
              google_verification: patch.seo.google_verification,
            },
      updated_at: new Date().toISOString(),
    };
    store.settings = next;
    return HttpResponse.json({ data: next });
  }),
];
