"use client";

import {
  ArrowRight01Icon,
  Call02Icon,
  ComplaintIcon,
  NoteAddIcon,
  StarIcon,
} from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import type * as React from "react";

import { ErrorState } from "@/components/patterns/error-state";
import { Notice } from "@/components/patterns/notice";
import { Icon, type IconGlyph } from "@/components/ui/icon";
import { portalMeQueryOptions } from "@/features/portal/api/portal.queries";
import type { PortalMe } from "@/features/portal/api/portal.schemas";
import {
  placeLineOf,
  PortalHomeSkeleton,
  PortalOff,
  PortalRecord,
} from "@/features/portal/components/portal-home";
import { isPortalOff } from "@/features/portal/lib/portal-labels";
import { useSession } from "@/features/session/hooks/use-session";
import { memberSiteQueryOptions } from "@/features/website/api/website.queries";
import type { SiteContact } from "@/features/website/api/website.schemas";
import { itemsOfKind, twoDigits } from "@/features/website/lib/member-items";
import { DEFAULT_CONTACT, DEFAULT_WELCOME_MESSAGE } from "@/features/website/lib/site-defaults";
import { telHref } from "@/features/website/lib/site-links";
import { SITE_PAGE_INFO } from "@/features/website/lib/site-sections";
import { formatIndianPhone } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DripLine } from "./drip-line";
import { FarmerActionDialogs, useFarmerAction, type FarmerAction } from "./farmer-actions";
import { ProfileForm } from "./profile-form";
import { Overline, SectionHeading } from "./section-heading";

/**
 * SITE-004 · The farmer's own page, first after sign-in: the welcome the client wrote, then
 *  - a new number: their name and place, once (SITE-003);
 *  - a farmer we know: what they can do (complaint, quote, feedback, call), their record
 *    (orders, quotations, complaints, enquiries — FARM-001) and the rest of the website;
 *  - staff or a dealer browsing the website: the website, and a word that the record is for
 *    farmers.
 */
export function MemberHome(): React.JSX.Element {
  const session = useSession();
  const site = useQuery(memberSiteQueryOptions());
  const consumer = session.data?.userType === "consumer";
  const me = useQuery({ ...portalMeQueryOptions(), enabled: consumer });
  const welcome = site.data?.welcomeMessage ?? DEFAULT_WELCOME_MESSAGE;
  const contact = site.data?.contact ?? DEFAULT_CONTACT;
  const products = site.data === undefined ? [] : itemsOfKind(site.data.items, "product");

  if (session.status === "pending" || (consumer && me.status === "pending")) {
    return (
      <Page>
        <PortalHomeSkeleton />
      </Page>
    );
  }

  return (
    <>
      <Welcome
        name={consumer && me.status === "success" && me.data.profileComplete ? me.data.name : null}
        line={consumer && me.status === "success" ? placeLineOf(me.data) : null}
        message={welcome}
      />
      <Page>
        {!consumer ? (
          <Notice tone="info">
            You&apos;re signed in as Polysil staff or a dealer: this is the website as farmers see
            it. A farmer&apos;s own record shows here for them.{" "}
            <Link href="/dashboard" className="font-medium underline underline-offset-4">
              Go to the main app
            </Link>
          </Notice>
        ) : me.status === "error" ? (
          isPortalOff(me.error) ? (
            <PortalOff />
          ) : (
            <ErrorState
              error={me.error}
              onRetry={() => {
                void me.refetch();
              }}
            />
          )
        ) : me.status === "success" ? (
          <FarmerSection me={me.data} contact={contact} />
        ) : null}
        <Explore />
      </Page>
      <FarmerActionDialogs products={products} />
    </>
  );
}

function Page({ children }: { children: React.ReactNode }): React.JSX.Element {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-12 px-4 py-10 sm:px-6 md:py-14 lg:px-8">
      {children}
    </div>
  );
}

function Welcome({
  name,
  line,
  message,
}: {
  name: string | null;
  line: string | null;
  message: string;
}): React.JSX.Element {
  return (
    <section aria-labelledby="welcome-title" className="border-b border-border bg-panel">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-4 px-4 pt-10 pb-8 sm:px-6 md:pt-14 lg:px-8">
        <Overline index={null} label="Your page" />
        <h1
          id="welcome-title"
          className="font-display text-3xl font-semibold text-balance text-foreground font-stretch-semi-expanded md:text-4xl"
        >
          {name === null ? "Welcome" : `Namaste, ${name}`}
        </h1>
        <p className="max-w-3xl text-md text-pretty text-muted-foreground md:text-lg">{message}</p>
        {line === null || line === "" ? null : (
          <p className="text-sm text-subtle-foreground tabular-nums">{line}</p>
        )}
      </div>
      <DripLine className="opacity-70" />
    </section>
  );
}

function FarmerSection({ me, contact }: { me: PortalMe; contact: SiteContact }): React.JSX.Element {
  if (!me.profileComplete) {
    return (
      <div className="rounded-2xl border border-border bg-card p-5 text-card-foreground shadow-sm sm:p-8">
        <ProfileForm me={me} />
      </div>
    );
  }
  return (
    <>
      <QuickActions contact={contact} />
      <PortalRecord me={me} greeting={false} />
    </>
  );
}

const ACTIONS: readonly {
  readonly action: FarmerAction;
  readonly icon: IconGlyph;
  readonly label: string;
  readonly detail: string;
}[] = [
  {
    action: "complaint",
    icon: ComplaintIcon,
    label: "Raise a complaint",
    detail: "Something not working? Get a complaint number now.",
  },
  {
    action: "request",
    icon: NoteAddIcon,
    label: "Ask for a quote",
    detail: "A new system, more land, or spares.",
  },
  {
    action: "feedback",
    icon: StarIcon,
    label: "Give feedback",
    detail: "Tell us how Polysil is doing.",
  },
];

const ACTION_TILE =
  "group flex min-h-24 items-start gap-3 rounded-xl border border-border bg-card p-4 text-left text-card-foreground transition-[border-color,box-shadow] duration-fast ease-out hover:border-primary hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring press-scale";

function QuickActions({ contact }: { contact: SiteContact }): React.JSX.Element {
  const { open } = useFarmerAction();
  return (
    <section aria-labelledby="actions-title" className="flex flex-col gap-4">
      <h2 id="actions-title" className="text-lg font-semibold text-foreground">
        What would you like to do?
      </h2>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {ACTIONS.map((item) => (
          <li key={item.action}>
            <button
              type="button"
              className={cn(ACTION_TILE, "w-full")}
              onClick={() => {
                open(item.action);
              }}
            >
              <ActionBody icon={item.icon} label={item.label} detail={item.detail} />
            </button>
          </li>
        ))}
        <li>
          <a href={telHref(contact.toll_free)} className={cn(ACTION_TILE, "w-full")}>
            <ActionBody
              icon={Call02Icon}
              label="Call toll free"
              detail={formatIndianPhone(contact.toll_free)}
            />
          </a>
        </li>
      </ul>
    </section>
  );
}

function ActionBody({
  icon,
  label,
  detail,
}: {
  icon: IconGlyph;
  label: string;
  detail: string;
}): React.JSX.Element {
  return (
    <>
      <span className="flex size-control-md shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-soft-foreground transition-colors duration-fast ease-out group-hover:bg-primary group-hover:text-primary-foreground">
        <Icon icon={icon} />
      </span>
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-sm font-semibold">{label}</span>
        <span className="text-xs text-muted-foreground tabular-nums">{detail}</span>
      </span>
    </>
  );
}

/** The website's other pages, as tiles. */
function Explore(): React.JSX.Element {
  return (
    <section aria-labelledby="explore-title" className="flex flex-col gap-6">
      <SectionHeading
        id="explore-title"
        index={null}
        overline="Explore"
        title="Get to know Polysil"
      />
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {SITE_PAGE_INFO.map((info, index) => (
          <li key={info.page}>
            <Link
              href={info.href}
              transitionTypes={["nav-forward"]}
              className="group flex h-full flex-col gap-2 rounded-xl border border-border bg-card p-5 text-card-foreground transition-[border-color,box-shadow] duration-fast ease-out hover:border-primary hover:shadow-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              <span className="flex items-center justify-between font-mono text-xs text-primary-text tabular-nums">
                {twoDigits(index + 1)}
                <Icon
                  icon={ArrowRight01Icon}
                  className="text-muted-foreground transition-transform duration-fast ease-out group-hover:translate-x-0.5 group-hover:text-primary"
                />
              </span>
              <span className="font-display text-md font-semibold font-stretch-semi-expanded">
                {info.label}
              </span>
              <span className="text-sm text-muted-foreground">{info.blurb}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
