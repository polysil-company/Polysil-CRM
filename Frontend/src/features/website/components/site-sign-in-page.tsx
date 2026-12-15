"use client";

import {
  ArrowRight01Icon,
  Call02Icon,
  CheckmarkCircle02Icon,
  Location01Icon,
  Mail01Icon,
  UserCircleIcon,
} from "@hugeicons/core-free-icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { Route } from "next";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { BrandLogo } from "@/components/patterns/brand-mark";
import { FarmScene } from "@/components/patterns/farm-scene";
import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button-variants";
import { Icon } from "@/components/ui/icon";
import { MobileSignIn } from "@/features/auth/components/mobile-sign-in";
import { publicSiteQueryOptions } from "@/features/website/api/website.queries";
import type { PublicProduct, PublicSite } from "@/features/website/api/website.schemas";
import { DEFAULT_PUBLIC_SITE, ORGANIZATION_NAME } from "@/features/website/lib/site-defaults";
import { mailHref, telHref } from "@/features/website/lib/site-links";
import { useHasSessionHint } from "@/hooks/use-has-session-hint";
import { WEBSITE_MEMBER_PATH } from "@/lib/auth/redirects";
import { acceptSessionTokens } from "@/lib/auth/session-store";
import type { SessionTokens } from "@/lib/auth/tokens";
import { MOCK_OTP_CODE } from "@/lib/dev/mock-settings";
import { clientEnv } from "@/lib/env/client";
import { formatIndianPhone } from "@/lib/format";
import { cn } from "@/lib/utils";

import { RichText } from "./rich-text";
import { SiteImage } from "./site-image";
import { SocialIconLinks } from "./social-links";

export interface SiteSignInPageProps {
  /** What the server read while rendering (SITE-001), or null when it couldn't. */
  initialSite: PublicSite | null;
  /** A member page to open after signing in (`/?next=%2Fportal%2Fteam`), already made safe. */
  next: Route | null;
  /** The theme switch. It lives in the app shell, which this feature can't import. */
  themeToggle: React.ReactNode;
}

/**
 * SITE-001, SITE-002 · The website's address opens on its sign-in, as the client asked: every
 * detail in their sheet is for signed-in visitors. The sign-in comes first; beside it (below it
 * on a phone) a panel the admin words says who Polysil is, so the page still tells a stranger
 * and a search engine what the company does. Contact details sit at the foot for anyone who
 * would rather call.
 */
export function SiteSignInPage({
  initialSite,
  next,
  themeToggle,
}: SiteSignInPageProps): React.JSX.Element {
  const query = useQuery({
    ...publicSiteQueryOptions(initialSite ?? undefined),
    placeholderData: DEFAULT_PUBLIC_SITE,
  });
  const site = query.data ?? DEFAULT_PUBLIC_SITE;

  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground lg:grid lg:grid-cols-12">
      {/* On a phone this column dissolves, so the brand panel can sit between the form and the
          contact details; from lg it is the left column and the panel stands beside it. */}
      <div className="contents lg:col-span-6 lg:flex lg:min-h-dvh lg:flex-col lg:px-12 lg:py-8 xl:col-span-5">
        <div className="order-1 flex flex-col px-4 pt-5 sm:px-8 lg:flex-1 lg:px-0 lg:pt-0">
          <header className="flex items-center justify-between gap-4">
            <BrandLogo className="h-10 sm:h-11" priority />
            {themeToggle}
          </header>
          <main
            id="main-content"
            tabIndex={-1}
            className="flex flex-1 items-center py-10 outline-none lg:py-12"
          >
            <SignInColumn next={next} tollFree={site.contact.toll_free} />
          </main>
        </div>
        <SiteContactFooter site={site} className="order-3 px-4 pb-6 sm:px-8 lg:px-0 lg:pb-0" />
      </div>
      <BrandPanel site={site} className="order-2 lg:col-span-6 xl:col-span-7" />
    </div>
  );
}

/** What a signed-in visitor finds, so a farmer knows why the code is worth waiting for. */
const INSIDE = [
  "Your orders, complaints and service visits",
  "Raise a complaint or ask for a quote",
  "Every product, with sizes and features",
  "Our team, gallery, CSR work and downloads",
] as const;

function SignInColumn({
  next,
  tollFree,
}: {
  next: Route | null;
  tollFree: string;
}): React.JSX.Element {
  const signedIn = useHasSessionHint();
  const [anotherNumber, setAnotherNumber] = useState(false);

  return (
    <div className="mx-auto flex w-full max-w-md flex-col gap-8 transition-[opacity,translate] duration-slow ease-out starting:translate-y-2 starting:opacity-0">
      <div className="flex flex-col gap-3">
        <p className="text-xs font-medium tracking-wider text-primary-text uppercase">
          For farmers and customers
        </p>
        <h1 className="font-display text-3xl font-semibold text-balance text-foreground font-stretch-semi-expanded sm:text-4xl">
          Sign in to Polysil
        </h1>
        <p className="text-base text-pretty text-muted-foreground">
          Enter your mobile number and we&apos;ll send you a code. New to Polysil? You&apos;re
          registered as you sign in.
        </p>
      </div>

      {signedIn && !anotherNumber ? (
        <SignedInCard
          onAnotherNumber={() => {
            setAnotherNumber(true);
          }}
        />
      ) : (
        <SignInForm next={next} />
      )}

      <div className="flex flex-col gap-3 border-t border-border pt-6">
        <h2 className="text-sm font-semibold text-foreground">After you sign in</h2>
        <ul className="flex flex-col gap-2.5">
          {INSIDE.map((line) => (
            <li key={line} className="flex items-start gap-2.5 text-sm text-muted-foreground">
              <Icon icon={CheckmarkCircle02Icon} className="mt-1 shrink-0 text-primary" />
              {line}
            </li>
          ))}
        </ul>
      </div>

      <p className="text-sm text-muted-foreground">
        Trouble signing in? Call toll free{" "}
        <a
          href={telHref(tollFree)}
          className="font-medium whitespace-nowrap text-primary-text tabular-nums underline-offset-4 hover:underline"
        >
          {formatIndianPhone(tollFree)}
        </a>
      </p>
    </div>
  );
}

function SignInForm({ next }: { next: Route | null }): React.JSX.Element {
  const router = useRouter();
  const queryClient = useQueryClient();

  const finishSignIn = (tokens: SessionTokens): void => {
    // Nothing cached or shown before sign-in belongs to this visitor.
    queryClient.clear();
    toast.dismiss();
    acceptSessionTokens(tokens);
    router.replace(next ?? WEBSITE_MEMBER_PATH);
  };

  return (
    <div className="flex flex-col gap-4">
      <MobileSignIn purpose="website" onSignedIn={finishSignIn} />
      {clientEnv.apiMocking === "enabled" ? (
        <p className="rounded-md border border-dashed border-border-strong bg-muted px-3 py-2 text-xs text-muted-foreground">
          <span className="font-medium text-foreground">Mock backend · </span>
          Any 10-digit mobile works; the code is{" "}
          <code className="font-mono text-foreground">{MOCK_OTP_CODE}</code>.
        </p>
      ) : null}
    </div>
  );
}

/** This browser signed in before: offer the way back in, or a different number. */
function SignedInCard({ onAnotherNumber }: { onAnotherNumber: () => void }): React.JSX.Element {
  return (
    <div className="flex flex-col gap-4 rounded-xl border border-border bg-card p-5 text-card-foreground shadow-xs">
      <p className="flex items-center gap-2.5 text-base font-medium">
        <Icon icon={UserCircleIcon} className="text-primary" />
        You&apos;re signed in on this device.
      </p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Link
          href={WEBSITE_MEMBER_PATH}
          className={cn(buttonVariants({ variant: "primary", size: "lg" }), "sm:flex-1")}
        >
          Go to my page
          <Icon icon={ArrowRight01Icon} />
        </Link>
        <Button variant="outline" size="lg" onClick={onAnotherNumber}>
          Use another number
        </Button>
      </div>
    </div>
  );
}

/**
 * Who Polysil is, in the admin's words: the headline, the line under it and the front-page
 * picture (SITE-012), with the products the admin marked for the public page by name. A teal
 * card under the form on a phone; the full-height panel beside it from lg.
 */
function BrandPanel({
  site,
  className,
}: {
  site: PublicSite;
  className?: string;
}): React.JSX.Element {
  const hasImage = site.heroImage !== null;
  return (
    <section
      aria-labelledby="brand-title"
      className={cn("px-4 pb-10 sm:px-8 lg:sticky lg:top-0 lg:h-dvh lg:p-3", className)}
    >
      <div className="relative flex h-full flex-col justify-end overflow-hidden rounded-2xl bg-primary text-primary-foreground">
        {hasImage ? (
          <SiteImage
            media={site.heroImage}
            shape="portrait"
            alt={site.heroImage?.alt ?? ""}
            sizes="(min-width: 1280px) 58vw, (min-width: 1024px) 50vw, 100vw"
            priority
            className="absolute inset-0 aspect-auto size-full"
          />
        ) : (
          <FarmScene className="absolute inset-x-0 top-0 aspect-4/5 w-full lg:inset-0 lg:aspect-auto lg:size-full" />
        )}
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-linear-to-t from-primary from-32% via-primary/80 via-44% to-transparent to-58%"
        />
        <div className="relative flex flex-col gap-8 p-6 pt-72 sm:p-10 sm:pt-112 lg:pt-32 xl:p-14">
          <div className="flex max-w-2xl flex-col gap-4">
            <p className="text-xs font-medium tracking-wider text-primary-foreground/80 uppercase">
              {ORGANIZATION_NAME}
            </p>
            <h2
              id="brand-title"
              className="font-display text-3xl font-semibold text-balance font-stretch-semi-expanded md:text-4xl"
            >
              {site.heroHeadline}
            </h2>
            <p className="text-md text-pretty text-primary-foreground/90">{site.heroSubline}</p>
          </div>
          <ProductNames products={site.products} />
        </div>
      </div>
    </section>
  );
}

function ProductNames({
  products,
}: {
  products: readonly PublicProduct[];
}): React.JSX.Element | null {
  if (products.length === 0) return null;
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-xs font-medium tracking-wider text-primary-foreground/80 uppercase">
        Our range
      </h3>
      <ul className="flex flex-wrap gap-2">
        {products.map((product) => (
          <li
            key={product.id}
            className="rounded-full border border-primary-foreground/30 px-3 py-1 text-sm"
          >
            {product.title}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * The page's foot: the admin's paragraph about Polysil, how to reach it, the social channels,
 * and the way in for staff and dealers, who sign in to the CRM instead.
 */
function SiteContactFooter({
  site,
  className,
}: {
  site: PublicSite;
  className?: string;
}): React.JSX.Element {
  const { contact } = site;
  return (
    <footer className={cn("flex flex-col gap-5", className)}>
      <div className="mx-auto flex w-full max-w-md flex-col gap-5 border-t border-border pt-6 lg:max-w-none">
        <RichText text={site.intro} className="text-sm text-muted-foreground" />
        <address className="flex flex-col gap-2.5 text-sm not-italic">
          <a
            href={telHref(contact.toll_free)}
            className="flex items-center gap-2.5 font-medium text-foreground tabular-nums hover:text-primary-text"
          >
            <Icon icon={Call02Icon} className="text-primary" />
            {formatIndianPhone(contact.toll_free)}
            <span className="text-xs font-normal text-muted-foreground">toll free</span>
          </a>
          {contact.email === null ? null : (
            <a
              href={mailHref(contact.email)}
              className="flex items-center gap-2.5 break-all text-foreground hover:text-primary-text"
            >
              <Icon icon={Mail01Icon} className="text-primary" />
              {contact.email}
            </a>
          )}
          {contact.address === null ? null : (
            <p className="flex items-start gap-2.5 text-muted-foreground">
              <Icon icon={Location01Icon} className="mt-1 shrink-0 text-primary" />
              {contact.address}
            </p>
          )}
        </address>
        <SocialIconLinks socials={site.socials} />
        <div className="flex flex-col gap-1 text-xs text-subtle-foreground sm:flex-row sm:items-center sm:justify-between">
          <p>© {ORGANIZATION_NAME}</p>
          <Link href="/sign-in" className="hover:text-foreground">
            Staff and dealer sign-in
          </Link>
        </div>
      </div>
    </footer>
  );
}
