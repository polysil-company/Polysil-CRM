"use client";

import type * as React from "react";

import type { SiteItem } from "@/features/website/api/website.schemas";
import { itemsOfKind, twoDigits } from "@/features/website/lib/member-items";
import { cn } from "@/lib/utils";

import { Lightbox, PhotoGrid, useLightbox } from "./lightbox";
import { MemberPage, MemberSection } from "./member-page";
import { RichText } from "./rich-text";
import { Overline } from "./section-heading";
import { SiteImage } from "./site-image";

/**
 * SITE-004 · "About Polysil": vision, mission, core values, milestones (what we are), the brand
 * story and certifications, each as the client's sheet lists them.
 */
export function CompanyPage(): React.JSX.Element {
  return (
    <MemberPage
      page="company"
      kinds={["vision", "mission", "core_value", "milestone", "brand_story", "certification"]}
    >
      {(site) => {
        const statements = [
          ...itemsOfKind(site.items, "vision").map((item) => ({ item, label: "Vision" })),
          ...itemsOfKind(site.items, "mission").map((item) => ({ item, label: "Mission" })),
        ];
        const values = itemsOfKind(site.items, "core_value");
        const milestones = itemsOfKind(site.items, "milestone");
        const story = itemsOfKind(site.items, "brand_story");
        const certificates = itemsOfKind(site.items, "certification");
        return (
          <>
            {statements.length === 0 ? null : (
              <div className="flex flex-col gap-16 md:gap-24">
                {statements.map(({ item, label }, index) => (
                  <Statement key={item.id} item={item} label={label} flip={index % 2 === 1} />
                ))}
              </div>
            )}
            {values.length === 0 ? null : <CoreValues items={values} />}
            {milestones.length === 0 ? null : <Milestones items={milestones} />}
            {story.length === 0 ? null : <BrandStory items={story} />}
            {certificates.length === 0 ? null : <Certifications items={certificates} />}
          </>
        );
      }}
    </MemberPage>
  );
}

/** A vision or mission: a tall photo beside the statement, set large. */
function Statement({
  item,
  label,
  flip,
}: {
  item: SiteItem;
  label: string;
  flip: boolean;
}): React.JSX.Element {
  const photo = item.media[0] ?? null;
  return (
    <section
      aria-labelledby={`statement-${item.id}`}
      className="grid items-center gap-8 md:grid-cols-12 md:gap-12"
    >
      {photo === null ? null : (
        <SiteImage
          media={photo}
          shape="portrait"
          alt={photo.alt ?? ""}
          sizes="(min-width: 768px) 28rem, 100vw"
          className={cn("rounded-2xl max-md:aspect-4/3 md:col-span-5", flip && "md:order-last")}
        />
      )}
      <div
        className={cn("flex flex-col gap-5", photo === null ? "md:col-span-10" : "md:col-span-7")}
      >
        <Overline index={null} label={label} />
        <h2
          id={`statement-${item.id}`}
          className="font-display text-2xl font-semibold text-foreground font-stretch-semi-expanded md:text-3xl"
        >
          {item.title}
        </h2>
        <RichText
          text={item.body}
          className="border-l-2 border-primary pl-5 text-lg text-pretty text-foreground md:text-xl"
        />
      </div>
    </section>
  );
}

function CoreValues({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  return (
    <MemberSection id="values" index={null} overline="Core values" title="What we believe in">
      <ul className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {items.map((item, index) => {
          const photo = item.media[0] ?? null;
          return (
            <li key={item.id} className="flex flex-col gap-4">
              {photo === null ? null : (
                <SiteImage
                  media={photo}
                  shape="portrait"
                  alt={photo.alt ?? ""}
                  sizes="(min-width: 1024px) 18rem, (min-width: 640px) 50vw, 100vw"
                  className="rounded-xl"
                />
              )}
              <div className="flex flex-col gap-2">
                <span className="font-mono text-xs text-primary-text tabular-nums">
                  {twoDigits(index + 1)}
                </span>
                <h3 className="font-display text-lg font-semibold text-foreground font-stretch-semi-expanded">
                  {item.title}
                </h3>
                <RichText text={item.body} className="text-sm text-muted-foreground" />
              </div>
            </li>
          );
        })}
      </ul>
    </MemberSection>
  );
}

/** The journey, year by year, down a drip line with an emitter at each year. */
function Milestones({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  return (
    <MemberSection id="milestones" index={null} overline="What we are" title="Milestones">
      <ol className="relative flex flex-col gap-12 border-l-2 border-primary/35 pl-6 md:ml-32 md:pl-10">
        {items.map((item) => (
          <li key={item.id} className="relative flex flex-col gap-3">
            <span
              aria-hidden="true"
              className="absolute top-1.5 -left-8 size-3.5 rounded-full border-2 border-background bg-primary md:-left-12"
            />
            {item.subtitle === null ? null : (
              <span className="font-mono text-xl font-semibold text-primary-text tabular-nums md:absolute md:top-0 md:-left-44 md:w-28 md:text-right">
                {item.subtitle}
              </span>
            )}
            <h3 className="font-display text-lg font-semibold text-foreground font-stretch-semi-expanded">
              {item.title}
            </h3>
            <RichText text={item.body} className="max-w-2xl text-sm text-muted-foreground" />
            <PhotoGrid
              title={item.title}
              photos={item.media}
              limit={3}
              columns="grid-cols-3"
              className="max-w-2xl"
            />
          </li>
        ))}
      </ol>
    </MemberSection>
  );
}

function BrandStory({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  return (
    <MemberSection id="story" index={null} overline="Brand story" title="How Polysil grew">
      <div className="flex flex-col gap-12">
        {items.map((item, index) => (
          <article key={item.id} className="grid gap-6 lg:grid-cols-12 lg:gap-12">
            <div className="flex flex-col gap-3 lg:col-span-5">
              <span className="font-mono text-xs text-primary-text tabular-nums">
                Chapter {twoDigits(index + 1)}
              </span>
              <h3 className="font-display text-xl font-semibold text-foreground font-stretch-semi-expanded">
                {item.title}
              </h3>
              <RichText text={item.body} className="text-md text-muted-foreground" />
            </div>
            <PhotoGrid
              title={item.title}
              photos={item.media}
              limit={4}
              columns="grid-cols-2"
              className="lg:col-span-7"
            />
          </article>
        ))}
      </div>
    </MemberSection>
  );
}

function Certifications({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  const photos = items.flatMap((item) => item.media.slice(0, 1));
  const lightbox = useLightbox();
  return (
    <MemberSection
      id="certifications"
      index={null}
      overline="Certifications"
      title="Certified quality"
    >
      <ul className="grid grid-cols-2 gap-4 sm:gap-6 md:grid-cols-3 lg:grid-cols-4">
        {items.map((item) => {
          const certificate = item.media[0] ?? null;
          const photoIndex = certificate === null ? -1 : photos.indexOf(certificate);
          return (
            <li key={item.id} className="flex flex-col gap-3">
              {certificate === null ? null : (
                <button
                  type="button"
                  aria-label={`Open the certificate: ${item.title}`}
                  className="group block overflow-hidden rounded-lg border border-border bg-card shadow-sm transition-shadow duration-fast ease-out hover:shadow-md focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                  onClick={() => {
                    lightbox.setIndex(photoIndex);
                  }}
                >
                  <SiteImage
                    media={certificate}
                    shape="document"
                    alt=""
                    sizes="(min-width: 1024px) 18rem, 50vw"
                    imageClassName="object-contain p-2"
                  />
                </button>
              )}
              <div className="flex flex-col gap-1">
                <h3 className="text-sm font-semibold text-foreground">{item.title}</h3>
                <RichText text={item.body} className="text-xs text-muted-foreground" />
              </div>
            </li>
          );
        })}
      </ul>
      <Lightbox
        title="Certificates"
        photos={photos}
        index={lightbox.index}
        onIndexChange={lightbox.setIndex}
      />
    </MemberSection>
  );
}
