"use client";

import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useUpdateSiteSettings } from "@/features/website/api/website.mutations";
import type {
  SiteMedia,
  SiteSettings,
  SiteSettingsPatchRequest,
} from "@/features/website/api/website.schemas";
import { isWebUrl } from "@/features/website/lib/site-links";
import type { SiteMediaRule } from "@/features/website/lib/site-sections";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { readFieldErrors } from "@/lib/api/errors";
import { normalizeIndianMobile } from "@/lib/format";
import { createLogger } from "@/lib/logger";
import { cn } from "@/lib/utils";

import { MediaField } from "./media-field";

const log = createLogger({
  file: "features/website/components/admin/site-settings-form.tsx",
  dataId: "SITE-012",
});

/** What Google shows of a title and a description before it cuts them off. */
export const SEO_TITLE_LIMIT = 60;
export const SEO_DESCRIPTION_LIMIT = 155;

const HERO_RULE: SiteMediaRule = {
  purpose: "image",
  shape: "portrait",
  min: 0,
  max: 1,
  label: "Sign-in page picture",
};
const SHARE_RULE: SiteMediaRule = {
  purpose: "image",
  shape: "share",
  min: 0,
  max: 1,
  label: "Link preview picture",
};

interface SettingsDraft {
  welcomeMessage: string;
  heroHeadline: string;
  heroSubline: string;
  heroImage: SiteMedia[];
  intro: string;
  tollFree: string;
  phone: string;
  whatsapp: string;
  email: string;
  address: string;
  mapUrl: string;
  seoTitle: string;
  seoDescription: string;
  keywords: string;
  shareImage: SiteMedia[];
  siteUrl: string;
  googleVerification: string;
}

type SettingsErrors = Partial<Record<keyof SettingsDraft, string>>;

function draftOf(settings: SiteSettings): SettingsDraft {
  return {
    welcomeMessage: settings.welcomeMessage,
    heroHeadline: settings.heroHeadline,
    heroSubline: settings.heroSubline,
    heroImage: settings.heroImage === null ? [] : [settings.heroImage],
    intro: settings.intro,
    tollFree: settings.contact.toll_free,
    phone: settings.contact.phone ?? "",
    whatsapp: settings.contact.whatsapp ?? "",
    email: settings.contact.email ?? "",
    address: settings.contact.address ?? "",
    mapUrl: settings.contact.map_url ?? "",
    seoTitle: settings.seo.title,
    seoDescription: settings.seo.description,
    keywords: settings.seo.keywords.join(", "),
    shareImage: settings.seo.shareImage === null ? [] : [settings.seo.shareImage],
    siteUrl: settings.seo.siteUrl ?? "",
    googleVerification: settings.seo.googleVerification ?? "",
  };
}

function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

function isPhone(value: string): boolean {
  // Toll-free numbers (1800…) aren't mobiles: accept 10 to 13 digits with an optional +.
  return normalizeIndianMobile(value) !== null || /^\+?[\d\s-]{10,16}$/.test(value.trim());
}

function validate(draft: SettingsDraft): SettingsErrors {
  const errors: SettingsErrors = {};
  const required: readonly [keyof SettingsDraft, string][] = [
    ["welcomeMessage", "Enter the welcome message."],
    ["heroHeadline", "Enter the headline."],
    ["heroSubline", "Enter the line under the headline."],
    ["intro", "Enter a few words about Polysil."],
    ["tollFree", "Enter the toll-free number."],
    ["seoTitle", "Enter the title search engines show."],
    ["seoDescription", "Enter the description search engines show."],
  ];
  for (const [key, message] of required) {
    const value = draft[key];
    if (typeof value === "string" && value.trim() === "") errors[key] = message;
  }
  if (draft.tollFree.trim() !== "" && !isPhone(draft.tollFree)) {
    errors.tollFree = "Enter a phone number, like +91 90332 10996.";
  }
  for (const key of ["phone", "whatsapp"] as const) {
    if (draft[key].trim() !== "" && !isPhone(draft[key])) errors[key] = "Enter a phone number.";
  }
  if (draft.email.trim() !== "" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(draft.email.trim())) {
    errors.email = "Enter an email address.";
  }
  for (const key of ["mapUrl", "siteUrl"] as const) {
    if (draft[key].trim() !== "" && !isWebUrl(draft[key].trim())) {
      errors[key] = "Enter a full link starting with https://";
    }
  }
  return errors;
}

function requestOf(draft: SettingsDraft): SiteSettingsPatchRequest {
  return {
    welcome_message: draft.welcomeMessage.trim(),
    hero_headline: draft.heroHeadline.trim(),
    hero_subline: draft.heroSubline.trim(),
    hero_image_id: draft.heroImage[0]?.id ?? null,
    intro: draft.intro.trim(),
    contact: {
      toll_free: draft.tollFree.trim(),
      phone: orNull(draft.phone),
      whatsapp: orNull(draft.whatsapp),
      email: orNull(draft.email),
      address: orNull(draft.address),
      map_url: orNull(draft.mapUrl),
    },
    seo: {
      title: draft.seoTitle.trim(),
      description: draft.seoDescription.trim(),
      keywords: draft.keywords
        .split(",")
        .map((keyword) => keyword.trim())
        .filter((keyword) => keyword !== ""),
      share_image_id: draft.shareImage[0]?.id ?? null,
      site_url: orNull(draft.siteUrl),
      google_verification: orNull(draft.googleVerification),
    },
  };
}

/** The backend's 422 field names (dotted for nested ones), on the form's fields. */
const WIRE_FIELDS: Readonly<Record<string, keyof SettingsDraft>> = {
  welcome_message: "welcomeMessage",
  hero_headline: "heroHeadline",
  hero_subline: "heroSubline",
  hero_image_id: "heroImage",
  intro: "intro",
  "contact.toll_free": "tollFree",
  "contact.phone": "phone",
  "contact.whatsapp": "whatsapp",
  "contact.email": "email",
  "contact.address": "address",
  "contact.map_url": "mapUrl",
  "seo.title": "seoTitle",
  "seo.description": "seoDescription",
  "seo.keywords": "keywords",
  "seo.share_image_id": "shareImage",
  "seo.site_url": "siteUrl",
  "seo.google_verification": "googleVerification",
};

/**
 * SITE-012, SITE-013 · Everything about the website that isn't a section: the welcome after
 * sign-in, the words and picture beside the sign-in at the website's address, the contact details,
 * and
 * what search engines and link previews read, with a preview of the search result.
 */
export function SiteSettingsForm({
  settings,
  canEdit,
}: {
  settings: SiteSettings;
  canEdit: boolean;
}): React.JSX.Element {
  const [draft, setDraft] = useState<SettingsDraft>(() => draftOf(settings));
  const [errors, setErrors] = useState<SettingsErrors>({});
  const mutation = useUpdateSiteSettings();
  const idempotency = useIdempotencyKey();

  const set = <TKey extends keyof SettingsDraft>(key: TKey, value: SettingsDraft[TKey]): void => {
    setDraft((before) => ({ ...before, [key]: value }));
  };

  const save = useAsyncAction({
    action: () => {
      const body = requestOf(draft);
      return mutation.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
    },
    logger: log,
    fn: "handleSaveSiteSettings",
    dataId: "SITE-012",
    onSuccess: () => {
      idempotency.reset();
      toast.success("Website settings saved", {
        description: "The website shows them within a few minutes.",
      });
    },
    onError: (error) => {
      const fields = readFieldErrors(error);
      if (fields !== null) {
        const mapped: SettingsErrors = {};
        for (const [wire, message] of Object.entries(fields)) {
          const name = WIRE_FIELDS[wire];
          if (name !== undefined) mapped[name] = message;
        }
        setErrors(mapped);
        return;
      }
      toast.error("Settings weren't saved", { description: toUserFacingError(error).description });
    },
  });

  const text = (
    key: keyof SettingsDraft,
    label: string,
    options: {
      optional?: boolean;
      multiline?: boolean;
      hint?: string;
      limit?: number;
      placeholder?: string;
      type?: "text" | "url" | "email" | "tel";
      className?: string;
    } = {},
  ): React.JSX.Element => {
    const value = draft[key];
    const current = typeof value === "string" ? value : "";
    const id = `site-settings-${key}`;
    const error = errors[key];
    const over = options.limit !== undefined && current.length > options.limit;
    const shared = {
      id,
      value: current,
      disabled: !canEdit,
      placeholder: options.placeholder,
      "aria-invalid": error === undefined ? undefined : true,
      "aria-describedby": `${id}-hint ${id}-error`,
    };
    return (
      <Field data-invalid={error === undefined ? undefined : true} className={options.className}>
        <FieldLabel htmlFor={id}>
          {label}
          {options.optional === true ? (
            <span className="font-normal text-subtle-foreground"> (optional)</span>
          ) : null}
        </FieldLabel>
        {options.multiline === true ? (
          <Textarea
            {...shared}
            rows={3}
            onChange={(event) => {
              set(key, event.target.value);
            }}
          />
        ) : (
          <Input
            {...shared}
            type={options.type ?? "text"}
            onChange={(event) => {
              set(key, event.target.value);
            }}
          />
        )}
        <div className="flex justify-between gap-3">
          <FieldDescription id={`${id}-hint`}>{options.hint}</FieldDescription>
          {options.limit === undefined ? null : (
            <span
              className={cn(
                "shrink-0 text-2xs tabular-nums",
                over ? "text-warning" : "text-subtle-foreground",
              )}
            >
              {current.length} / {options.limit}
            </span>
          )}
        </div>
        <FieldError id={`${id}-error`}>{error}</FieldError>
      </Field>
    );
  };

  return (
    <form
      noValidate
      aria-label="Website settings"
      className="flex flex-col gap-8"
      onSubmit={(event) => {
        event.preventDefault();
        const found = validate(draft);
        setErrors(found);
        if (Object.keys(found).length === 0) void save.run();
        else toast.error("Some details need a look", { description: "They're marked below." });
      }}
    >
      <SettingsGroup
        title="After sign-in"
        description="The first words a farmer reads once they have signed in."
      >
        {text("welcomeMessage", "Welcome message", { multiline: true })}
      </SettingsGroup>

      <SettingsGroup
        title="Sign-in page"
        description="What anyone sees beside the sign-in at the website's address, before signing in."
      >
        {text("heroHeadline", "Headline", { hint: "Short and bold: 4 to 8 words." })}
        {text("heroSubline", "Line under the headline", { multiline: true })}
        <MediaField
          label={HERO_RULE.label}
          rule={HERO_RULE}
          value={draft.heroImage}
          error={errors.heroImage}
          disabled={!canEdit}
          onChange={(media) => {
            set("heroImage", media);
          }}
        />
        {text("intro", "About Polysil", {
          multiline: true,
          hint: "A short paragraph at the foot of the sign-in page. Leave a blank line between paragraphs.",
        })}
      </SettingsGroup>

      <SettingsGroup
        title="Contact details"
        description="On every page's footer, the contact page, and every product's “Call us”."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          {text("tollFree", "Toll-free number", { type: "tel", placeholder: "+91 90332 10996" })}
          {text("phone", "Office phone", { type: "tel", optional: true })}
          {text("whatsapp", "WhatsApp number", {
            type: "tel",
            optional: true,
            hint: "Opens a WhatsApp chat.",
          })}
          {text("email", "Email", { type: "email", optional: true })}
        </div>
        {text("address", "Address", { multiline: true, optional: true })}
        {text("mapUrl", "Google Maps link", {
          type: "url",
          optional: true,
          hint: "Tapping the address opens it.",
        })}
      </SettingsGroup>

      <SettingsGroup
        title="Search engines & sharing"
        description="How the website appears on Google and when its link is shared on WhatsApp or Facebook. Only the sign-in page is shown to search engines; everything else is behind sign-in."
      >
        <SearchPreview draft={draft} />
        {text("seoTitle", "Title", {
          limit: SEO_TITLE_LIMIT,
          hint: "Google shows about 60 characters.",
        })}
        {text("seoDescription", "Description", {
          multiline: true,
          limit: SEO_DESCRIPTION_LIMIT,
          hint: "Google shows about 155 characters. Say what Polysil does, where, and how to reach you.",
        })}
        {text("keywords", "Keywords", {
          optional: true,
          hint: "Separate with commas: drip irrigation, sprinkler, HDPE pipe.",
        })}
        <MediaField
          label={SHARE_RULE.label}
          rule={SHARE_RULE}
          value={draft.shareImage}
          error={errors.shareImage}
          disabled={!canEdit}
          onChange={(media) => {
            set("shareImage", media);
          }}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          {text("siteUrl", "Website address", {
            type: "url",
            optional: true,
            placeholder: "https://www.polysilirrigation.com",
            hint: "Needed for the sitemap and for link previews.",
          })}
          {text("googleVerification", "Google Search Console code", {
            optional: true,
            hint: "The content of Google's “HTML tag” verification.",
          })}
        </div>
      </SettingsGroup>

      {canEdit ? (
        <div className="sticky bottom-0 layer-sticky -mx-4 flex justify-end border-t border-border bg-panel/95 px-4 py-3 backdrop-blur-sm sm:mx-0 sm:rounded-lg sm:border">
          <Button
            type="submit"
            state={save.state}
            loadingLabel="Saving…"
            successLabel="Saved"
            errorLabel="Not saved"
          >
            Save settings
          </Button>
        </div>
      ) : null}
    </form>
  );
}

function SettingsGroup({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}): React.JSX.Element {
  const id = `settings-${title.toLowerCase().replace(/[^a-z]+/g, "-")}`;
  return (
    <section
      aria-labelledby={id}
      className="grid gap-4 rounded-xl border border-border bg-card p-4 text-card-foreground sm:p-5 lg:grid-cols-3 lg:gap-8"
    >
      <div className="flex flex-col gap-1">
        <h3 id={id} className="text-base font-semibold">
          {title}
        </h3>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      <FieldGroup className="lg:col-span-2">{children}</FieldGroup>
    </section>
  );
}

/** Roughly how the sign-in page shows in Google's results, cut where Google cuts. */
function SearchPreview({ draft }: { draft: SettingsDraft }): React.JSX.Element {
  const address = isWebUrl(draft.siteUrl.trim()) ? draft.siteUrl.trim() : "https://your-website";
  const cut = (value: string, limit: number): string =>
    value.length > limit ? `${value.slice(0, limit - 1).trimEnd()}…` : value;
  return (
    <figure className="flex flex-col gap-1 rounded-lg border border-border bg-background p-4">
      <figcaption className="mb-1 text-2xs font-medium tracking-wider text-subtle-foreground uppercase">
        Search result preview
      </figcaption>
      <span className="truncate text-xs text-muted-foreground">{address}</span>
      <span className="text-md font-medium text-primary-text">
        {cut(draft.seoTitle.trim() || "Your title", SEO_TITLE_LIMIT)}
      </span>
      <span className="text-sm text-muted-foreground">
        {cut(draft.seoDescription.trim() || "Your description", SEO_DESCRIPTION_LIMIT)}
      </span>
    </figure>
  );
}
