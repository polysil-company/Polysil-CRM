"use client";

import { Image01Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import type * as React from "react";

import { EmptyState } from "@/components/patterns/empty-state";
import { ErrorState } from "@/components/patterns/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { PortalOff } from "@/features/portal/components/portal-home";
import { isPortalOff } from "@/features/portal/lib/portal-labels";
import { memberSiteQueryOptions } from "@/features/website/api/website.queries";
import type { MemberSite, SiteItemKind } from "@/features/website/api/website.schemas";
import { pageInfoOf, SITE_PAGE_INFO, type SitePage } from "@/features/website/lib/site-sections";

import { DripLine } from "./drip-line";
import { SectionHeading } from "./section-heading";

export interface MemberPageProps {
  page: SitePage;
  /** The kinds this page shows: when none of them has an item, the page says so. */
  kinds: readonly SiteItemKind[];
  /** Show the sections even when none of `kinds` has an item (the contact page). */
  alwaysShow?: boolean;
  children: (site: MemberSite) => React.ReactNode;
}

/**
 * SITE-004 · One of the website's pages behind sign-in: its heading, then its sections once the
 * content has loaded, with a skeleton, an error with a retry, the portal-off notice, or a short
 * "nothing here yet" in their place.
 */
export function MemberPage({
  page,
  kinds,
  alwaysShow = false,
  children,
}: MemberPageProps): React.JSX.Element {
  const info = pageInfoOf(page);
  const index = SITE_PAGE_INFO.findIndex((candidate) => candidate.page === page) + 1;
  const site = useQuery(memberSiteQueryOptions());

  return (
    <div className="flex flex-col">
      <header className="mx-auto w-full max-w-7xl px-4 pt-10 pb-8 sm:px-6 md:pt-14 lg:px-8">
        <SectionHeading
          level={1}
          index={index}
          overline="Polysil"
          title={info.label}
          intro={info.blurb}
        />
      </header>
      <DripLine className="opacity-70" />
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-16 px-4 py-10 sm:px-6 md:gap-24 md:py-14 lg:px-8">
        {site.status === "pending" ? (
          <MemberPageSkeleton />
        ) : site.status === "error" ? (
          isPortalOff(site.error) ? (
            <PortalOff />
          ) : (
            <ErrorState
              error={site.error}
              onRetry={() => {
                void site.refetch();
              }}
            />
          )
        ) : alwaysShow || site.data.items.some((item) => kinds.includes(item.kind)) ? (
          children(site.data)
        ) : (
          <EmptyState
            icon={Image01Icon}
            level={2}
            title="Nothing here yet"
            description="Polysil is putting this page together. Please look again soon."
          />
        )}
      </div>
    </div>
  );
}

/** Mirrors a page's first section: a heading and a row of cards. */
export function MemberPageSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-label="Loading" className="flex flex-col gap-6">
      <Skeleton className="h-4 w-32" />
      <Skeleton className="h-8 w-72 max-w-full" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="aspect-3/4 w-full rounded-xl" />
        <Skeleton className="aspect-3/4 w-full rounded-xl" />
        <Skeleton className="aspect-3/4 w-full rounded-xl max-sm:hidden" />
        <Skeleton className="aspect-3/4 w-full rounded-xl max-lg:hidden" />
      </div>
    </div>
  );
}

/** A section within a member page, named by its heading for screen readers. */
export function MemberSection({
  id,
  index,
  overline,
  title,
  intro,
  children,
}: {
  id: string;
  index: number | null;
  overline: string;
  title: string;
  intro?: string | null;
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex scroll-mt-24 flex-col gap-8">
      <SectionHeading
        id={`${id}-title`}
        index={index}
        overline={overline}
        title={title}
        intro={intro}
      />
      {children}
    </section>
  );
}
