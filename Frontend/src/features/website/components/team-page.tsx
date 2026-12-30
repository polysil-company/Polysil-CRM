"use client";

import type * as React from "react";

import type { SiteItem } from "@/features/website/api/website.schemas";
import { itemsOfKind } from "@/features/website/lib/member-items";

import { Lightbox, useLightbox } from "./lightbox";
import { MemberPage } from "./member-page";
import { RichText } from "./rich-text";
import { SectionHeading } from "./section-heading";
import { SiteImage } from "./site-image";

/**
 * SITE-004 · "Our team": every group the admin set up (CEO & MD, Promoters, Board of Directors,
 * Advisory Board, the teams, Manufacturing Units, Warehouse facility…), in order, each with its
 * people or places. A row of chips jumps to a group.
 */
export function TeamPage(): React.JSX.Element {
  return (
    <MemberPage page="team" kinds={["team_member"]}>
      {(site) => {
        const members = itemsOfKind(site.items, "team_member");
        const groups = itemsOfKind(site.items, "team_group")
          .map((group) => ({
            group,
            members: members.filter((member) => member.groupId === group.id),
          }))
          .filter((entry) => entry.members.length > 0);
        return (
          <>
            <nav aria-label="Team groups" className="-mx-4 scrollbar-none overflow-x-auto px-4">
              <ul className="flex w-max gap-2">
                {groups.map(({ group }) => (
                  <li key={group.id}>
                    <a
                      href={`#group-${group.id}`}
                      className="flex h-control-md items-center rounded-full border border-border bg-card px-3.5 text-sm font-medium whitespace-nowrap text-foreground transition-colors duration-fast ease-out hover:border-primary hover:text-primary-text focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                    >
                      {group.title}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
            {groups.map(({ group, members: people }, index) => (
              <TeamGroup key={group.id} group={group} people={people} index={index + 1} />
            ))}
          </>
        );
      }}
    </MemberPage>
  );
}

function TeamGroup({
  group,
  people,
  index,
}: {
  group: SiteItem;
  people: readonly SiteItem[];
  index: number;
}): React.JSX.Element {
  const id = `group-${group.id}`;
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex scroll-mt-24 flex-col gap-8">
      <SectionHeading
        id={`${id}-title`}
        index={index}
        overline="Team"
        title={group.title}
        intro={group.body}
      />
      <ul
        className={
          people.length === 1
            ? "grid max-w-3xl gap-6"
            : "grid grid-cols-2 gap-x-4 gap-y-8 sm:gap-x-6 md:grid-cols-3 lg:grid-cols-4"
        }
      >
        {people.map((person) => (
          <Person key={person.id} person={person} featured={people.length === 1} />
        ))}
      </ul>
    </section>
  );
}

/** One person or place: the first photo as their portrait; more photos open in the lightbox. */
function Person({ person, featured }: { person: SiteItem; featured: boolean }): React.JSX.Element {
  const lightbox = useLightbox();
  const portrait = person.media[0] ?? null;
  const more = person.media.length > 1;
  const picture = (
    <SiteImage
      media={portrait}
      shape="portrait"
      alt=""
      sizes={featured ? "(min-width: 640px) 16rem, 50vw" : "(min-width: 1024px) 18rem, 50vw"}
      className="rounded-xl"
    />
  );
  return (
    <li className={featured ? "grid items-start gap-6 sm:grid-cols-5" : "flex flex-col gap-3"}>
      <div className={featured ? "sm:col-span-2" : undefined}>
        {more ? (
          <button
            type="button"
            aria-label={`See ${String(person.media.length)} photos of ${person.title}`}
            className="block w-full rounded-xl focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            onClick={() => {
              lightbox.setIndex(0);
            }}
          >
            {picture}
          </button>
        ) : (
          picture
        )}
      </div>
      <div className={featured ? "flex flex-col gap-2 sm:col-span-3" : "flex flex-col gap-1"}>
        <h3
          className={
            featured
              ? "font-display text-xl font-semibold text-foreground font-stretch-semi-expanded"
              : "text-sm font-semibold text-foreground"
          }
        >
          {person.title}
        </h3>
        {person.subtitle === null ? null : (
          <p className="text-xs font-medium text-primary-text">{person.subtitle}</p>
        )}
        <RichText
          text={person.body}
          className={featured ? "text-sm text-muted-foreground" : "text-xs text-muted-foreground"}
        />
      </div>
      {more ? (
        <Lightbox
          title={person.title}
          photos={person.media}
          index={lightbox.index}
          onIndexChange={lightbox.setIndex}
        />
      ) : null}
    </li>
  );
}
