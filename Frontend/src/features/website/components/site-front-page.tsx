"use client";

import { ArrowRight01Icon, Call02Icon, LockIcon, UserCircleIcon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Suspense } from "react";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button-variants";
import { Icon } from "@/components/ui/icon";
import { publicSiteQueryOptions } from "@/features/website/api/website.queries";
import type { PublicProduct, PublicSite } from "@/features/website/api/website.schemas";
import { DEFAULT_PUBLIC_SITE } from "@/features/website/lib/site-defaults";
import { telHref } from "@/features/website/lib/site-links";
import { SITE_PAGE_INFO } from "@/features/website/lib/site-sections";
import { useHasSessionHint } from "@/hooks/use-has-session-hint";
import { formatIndianPhone } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ContactTiles } from "./contact-details";
import { DripLine } from "./drip-line";
import { RichText } from "./rich-text";
import { Overline, SectionHeading } from "./section-heading";
import { SiteImage } from "./site-image";
import { SocialIconLinks } from "./social-links";
import { useWebsiteSignIn, WebsiteSignInDialog } from "./website-sign-in-dialog";

export interface SiteFrontPageProps {
  /** What the server read while rendering (SITE-001), or null when it couldn't. */
  initialSite: PublicSite | null;
}

/**
 * SITE-001 · The website's front page, for anyone: who Polysil is, the product families, how to
 * reach us, and the way in. Everything else the client listed is behind sign-in, so this page
 * says what a visitor finds there and opens the sign-in from every call to action.
 */
export function SiteFrontPage({ initialSite }: SiteFrontPageProps): React.JSX.Element {
  const query = useQuery({
    ...publicSiteQueryOptions(initialSite ?? undefined),
    placeholderData: DEFAULT_PUBLIC_SITE,
  });
  const site = query.data ?? DEFAULT_PUBLIC_SITE;

  return (
    <>
      <Hero site={site} />
      <About site={site} />
      <Products products={site.products} />
      <MemberBand />
      <Contact site={site} />
      {/* The dialog reads its open state from the URL, which needs a Suspense boundary. */}
      <Suspense fallback={null}>
        <WebsiteSignInDialog />
      </Suspense>
    </>
  );
}

interface SignInCtaProps {
  children: React.ReactNode;
  variant?: "primary" | "outline" | "secondary";
  size?: "md" | "lg";
  className?: string | undefined;
}

/**
 * A button that opens the sign-in, or goes to the visitor's page once they have signed in. The
 * sign-in's open state lives in the URL, which needs a Suspense boundary; until the URL is read
 * (only while the page loads) the same button shows, so nothing shifts.
 */
function SignInCta({
  children,
  variant = "primary",
  size = "lg",
  className,
}: SignInCtaProps): React.JSX.Element {
  return (
    <Suspense
      fallback={
        <Button variant={variant} size={size} className={cn(className)}>
          {children}
        </Button>
      }
    >
      <UrlSignInCta variant={variant} size={size} className={className}>
        {children}
      </UrlSignInCta>
    </Suspense>
  );
}

function UrlSignInCta({
  children,
  variant,
  size,
  className,
}: Required<SignInCtaProps>): React.JSX.Element {
  const signedIn = useHasSessionHint();
  const { setOpen } = useWebsiteSignIn();
  if (signedIn) {
    return (
      <Link href="/portal" className={cn(buttonVariants({ variant, size }), className)}>
        <Icon icon={UserCircleIcon} />
        Go to my page
      </Link>
    );
  }
  return (
    <Button
      variant={variant}
      size={size}
      className={cn(className)}
      onClick={() => {
        setOpen(true);
      }}
    >
      {children}
    </Button>
  );
}

const PROMISES = [
  { label: "Survey & design", detail: "Your field measured, the system drawn for your crop." },
  { label: "Make & install", detail: "Pipes and drippers from our own plant, fitted by our team." },
  { label: "Service & subsidy", detail: "After-sales visits, and help with the subsidy papers." },
] as const;

function Hero({ site }: { site: PublicSite }): React.JSX.Element {
  return (
    <section aria-labelledby="hero-title" className="relative overflow-hidden">
      <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 pt-10 pb-14 sm:px-6 md:pt-16 lg:grid-cols-12 lg:gap-12 lg:px-8 lg:py-20">
        <div className="flex flex-col justify-center gap-6 transition-[opacity,translate] duration-slow ease-out lg:col-span-7 starting:translate-y-2 starting:opacity-0">
          <Overline index={null} label="Farm & industrial water management" />
          <h1
            id="hero-title"
            className="font-display text-4xl font-semibold text-balance text-foreground font-stretch-semi-expanded md:text-5xl"
          >
            {site.heroHeadline}
          </h1>
          <p className="max-w-xl text-lg text-pretty text-muted-foreground">{site.heroSubline}</p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <SignInCta>
              Sign in with mobile
              <Icon icon={ArrowRight01Icon} />
            </SignInCta>
            <a
              href={telHref(site.contact.toll_free)}
              className={buttonVariants({ variant: "outline", size: "lg" })}
            >
              <Icon icon={Call02Icon} />
              Call {formatIndianPhone(site.contact.toll_free)}
            </a>
          </div>
          <ol className="mt-4 grid gap-4 border-t border-border pt-6 sm:grid-cols-3">
            {PROMISES.map((promise, index) => (
              <li key={promise.label} className="flex flex-col gap-1">
                <span className="font-mono text-xs text-primary-text tabular-nums">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span className="text-sm font-semibold text-foreground">{promise.label}</span>
                <span className="text-sm text-muted-foreground">{promise.detail}</span>
              </li>
            ))}
          </ol>
        </div>
        <div className="relative lg:col-span-5">
          <SiteImage
            media={site.heroImage}
            shape="portrait"
            alt={site.heroImage?.alt ?? ""}
            sizes="(min-width: 1024px) 36rem, 100vw"
            priority
            className="rounded-2xl shadow-lg max-lg:aspect-4/3"
          />
          <div className="absolute bottom-4 left-4 flex items-center gap-3 rounded-xl border border-border bg-popover/95 px-4 py-3 shadow-md backdrop-blur-sm">
            <span className="flex size-control-md items-center justify-center rounded-full bg-primary text-primary-foreground">
              <Icon icon={Call02Icon} />
            </span>
            <span className="flex flex-col leading-tight">
              <span className="text-2xs font-medium tracking-wider text-muted-foreground uppercase">
                Toll free
              </span>
              <a
                href={telHref(site.contact.toll_free)}
                className="font-mono text-sm font-semibold text-foreground tabular-nums"
              >
                {formatIndianPhone(site.contact.toll_free)}
              </a>
            </span>
          </div>
        </div>
      </div>
      <DripLine />
    </section>
  );
}

function About({ site }: { site: PublicSite }): React.JSX.Element {
  return (
    <section
      id="about"
      aria-labelledby="about-title"
      className="mx-auto grid w-full max-w-7xl scroll-mt-20 gap-10 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:px-8 lg:py-24"
    >
      <div className="flex flex-col gap-5 lg:col-span-5">
        <SectionHeading id="about-title" index={1} overline="About" title="Who we are" />
        <RichText text={site.intro} className="text-md text-muted-foreground" />
      </div>
      <div className="flex flex-col gap-4 lg:col-span-7">
        <p className="flex items-center gap-2 text-sm font-medium text-foreground">
          <Icon icon={LockIcon} className="text-primary" />
          After you sign in
        </p>
        <ul className="grid gap-3 sm:grid-cols-2">
          {SITE_PAGE_INFO.map((info, index) => (
            <li
              key={info.page}
              className="flex flex-col gap-1.5 rounded-xl border border-border bg-card p-4 text-card-foreground"
            >
              <span className="font-mono text-xs text-subtle-foreground tabular-nums">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="text-sm font-semibold">{info.label}</span>
              <span className="text-sm text-muted-foreground">{info.blurb}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Products({ products }: { products: readonly PublicProduct[] }): React.JSX.Element {
  return (
    <section
      id="products"
      aria-labelledby="products-title"
      className="scroll-mt-20 border-y border-border bg-panel"
    >
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-10 px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
        <div className="flex flex-col justify-between gap-6 md:flex-row md:items-end">
          <SectionHeading
            id="products-title"
            index={2}
            overline="Products"
            title="The range"
            intro="Sizes, features and prices are listed after you sign in, with a button to call us about any of them."
          />
          <SignInCta variant="outline" size="md" className="self-start md:self-auto">
            See the full range
            <Icon icon={ArrowRight01Icon} />
          </SignInCta>
        </div>
        {products.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border-strong px-4 py-10 text-center text-sm text-muted-foreground">
            Our full range of drip, sprinkler and pipe systems is listed after you sign in.
          </p>
        ) : (
          <ul className="grid grid-cols-2 gap-4 sm:gap-6 lg:grid-cols-4">
            {products.map((product, index) => (
              <li key={product.id} className="group flex flex-col gap-3">
                <SiteImage
                  media={product.image}
                  shape="portrait"
                  alt={product.image?.alt ?? product.title}
                  sizes="(min-width: 1024px) 18rem, 50vw"
                  className="rounded-xl"
                  imageClassName="transition-transform duration-slow ease-out group-hover:scale-105 motion-reduce:transition-none"
                />
                <div className="flex flex-col gap-0.5">
                  <span className="font-mono text-2xs tracking-wider text-primary-text uppercase">
                    {String(index + 1).padStart(2, "0")}
                    {product.subtitle === null ? "" : ` · ${product.subtitle}`}
                  </span>
                  <h3 className="font-display text-md font-semibold text-foreground font-stretch-semi-expanded">
                    {product.title}
                  </h3>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function MemberBand(): React.JSX.Element {
  return (
    <section aria-labelledby="member-title" className="bg-primary text-primary-foreground">
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-12 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
        <div className="flex max-w-2xl flex-col gap-2">
          <h2
            id="member-title"
            className="font-display text-2xl font-semibold text-balance font-stretch-semi-expanded"
          >
            Already bought from Polysil? Or planning to?
          </h2>
          <p className="text-md text-pretty opacity-90">
            Sign in with your mobile to see your orders and complaints, raise a complaint, ask for a
            quote or tell us how we did. New here? You&apos;re registered as you sign in.
          </p>
        </div>
        <SignInCta variant="outline" className="shrink-0">
          Sign in with mobile
          <Icon icon={ArrowRight01Icon} />
        </SignInCta>
      </div>
    </section>
  );
}

function Contact({ site }: { site: PublicSite }): React.JSX.Element {
  const { contact } = site;
  return (
    <section
      id="contact"
      aria-labelledby="contact-title"
      className="mx-auto grid w-full max-w-7xl scroll-mt-20 gap-10 px-4 pt-16 sm:px-6 lg:grid-cols-12 lg:px-8 lg:pt-24"
    >
      <SectionHeading
        id="contact-title"
        index={3}
        overline="Contact"
        title="Talk to us"
        intro="Call toll free for a survey, a quote or service."
        className="lg:col-span-5"
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:col-span-7">
        <ContactTiles contact={contact} />
        {site.socials.length === 0 ? null : (
          <div className="flex flex-col gap-3 sm:col-span-2">
            <span className="text-2xs font-medium tracking-wider text-subtle-foreground uppercase">
              Join us and explore more
            </span>
            <SocialIconLinks socials={site.socials} />
          </div>
        )}
      </div>
    </section>
  );
}
