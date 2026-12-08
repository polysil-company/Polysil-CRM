"use client";

import { LinkSquare02Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { parseAsStringLiteral, useQueryState } from "nuqs";
import type * as React from "react";

import { Notice } from "@/components/patterns/notice";
import { QueryView } from "@/components/patterns/query-view";
import { buttonVariants } from "@/components/ui/button-variants";
import { Icon } from "@/components/ui/icon";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCan } from "@/features/session/hooks/use-session";
import { settingsQueryOptions } from "@/features/settings/api/settings.queries";
import { adminContentQueryOptions } from "@/features/website/api/website.queries";
import type { AdminContent } from "@/features/website/api/website.schemas";
import { itemsOfKind } from "@/features/website/lib/member-items";
import {
  pageInfoOf,
  SITE_PAGES,
  SITE_SECTIONS,
  type SitePage,
} from "@/features/website/lib/site-sections";
import { cn } from "@/lib/utils";

import { SiteSectionCard } from "./site-section-card";
import { SiteSettingsForm } from "./site-settings-form";

const TABS = ["settings", ...SITE_PAGES] as const;
type AdminTab = (typeof TABS)[number];

function tabLabel(tab: AdminTab): string {
  return tab === "settings" ? "Front page & SEO" : pageInfoOf(tab).label;
}

/**
 * SITE-008 · The Admin's "Public website" tab: everything on the website, editable in one
 * place. The first tab holds the front page, contact details and search settings; one tab per
 * website page holds its sections (vision, products, team, gallery…), each a list to add to,
 * reorder, hide or delete. Without `website` edit rights it reads only.
 */
export function WebsiteAdmin(): React.JSX.Element {
  const content = useQuery(adminContentQueryOptions());
  const canEdit = useCan("website", "edit");
  const [tab, setTab] = useQueryState("tab", parseAsStringLiteral(TABS).withDefault("settings"));

  return (
    <div className="flex flex-col gap-5">
      <PortalOffWarning />
      <QueryView
        query={content}
        pending={<WebsiteAdminSkeleton />}
        // The settings always exist, so the tab is never empty; an empty section says so itself.
        isEmpty={() => false}
        empty={null}
      >
        {(data) => (
          <Tabs
            value={tab}
            onValueChange={(next: AdminTab) => {
              void setTab(next === "settings" ? null : next);
            }}
            className="flex flex-col gap-5"
          >
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="-mx-4 scrollbar-none overflow-x-auto px-4 sm:mx-0 sm:px-0">
                <TabsList aria-label="Website pages" className="w-max">
                  {TABS.map((value) => (
                    <TabsTrigger key={value} value={value}>
                      {tabLabel(value)}
                    </TabsTrigger>
                  ))}
                </TabsList>
              </div>
              <a
                href="/"
                target="_blank"
                rel="noopener noreferrer"
                className={cn(buttonVariants({ variant: "outline" }), "self-start")}
              >
                View the website
                <Icon icon={LinkSquare02Icon} />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </div>
            <TabsContent value="settings">
              <SiteSettingsForm
                key={data.settings.updatedAt}
                settings={data.settings}
                canEdit={canEdit}
              />
            </TabsContent>
            {SITE_PAGES.map((page) => (
              <TabsContent key={page} value={page}>
                <PageSections page={page} content={data} canEdit={canEdit} />
              </TabsContent>
            ))}
          </Tabs>
        )}
      </QueryView>
    </div>
  );
}

function PageSections({
  page,
  content,
  canEdit,
}: {
  page: SitePage;
  content: AdminContent;
  canEdit: boolean;
}): React.JSX.Element {
  const groups = itemsOfKind(content.items, "team_group");
  const info = pageInfoOf(page);
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        {info.blurb} Farmers see this page after they sign in, at{" "}
        <span className="font-mono text-foreground">{info.href}</span>.
      </p>
      {SITE_SECTIONS.filter((section) => section.page === page).map((section) => (
        <SiteSectionCard
          key={section.kind}
          section={section}
          items={itemsOfKind(content.items, section.kind)}
          groups={groups}
          canEdit={canEdit}
        />
      ))}
    </div>
  );
}

/**
 * Farmers sign in to the website through the farmers' portal; while Company settings has it
 * off, they can't. Said here, where the website is edited, so nobody wonders why.
 */
function PortalOffWarning(): React.JSX.Element | null {
  const settings = useQuery(settingsQueryOptions());
  const portal = settings.data?.find((setting) => setting.key === "consumer_portal");
  if (portal?.kind !== "choice" || portal.value !== "off") return null;
  return (
    <Notice tone="warning">
      Farmers can&apos;t sign in to the website while the farmers&apos; portal is off. The public
      front page still shows.{" "}
      <Link href="/settings" className="font-medium underline underline-offset-4">
        Turn it on in Company settings
      </Link>
    </Notice>
  );
}

export function WebsiteAdminSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-label="Loading the website" className="flex flex-col gap-5">
      <Skeleton className="h-9 w-full max-w-2xl" />
      <Skeleton className="h-48 w-full rounded-xl" />
      <Skeleton className="h-48 w-full rounded-xl" />
    </div>
  );
}
