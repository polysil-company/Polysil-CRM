"use client";

import {
  Call02Icon,
  Location01Icon,
  Logout01Icon,
  Mail01Icon,
  Menu01Icon,
} from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import type { Route } from "next";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import type * as React from "react";

import { BrandLogo } from "@/components/patterns/brand-mark";
import { Button } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { useSignOut } from "@/features/auth/hooks/use-sign-out";
import { publicSiteQueryOptions } from "@/features/website/api/website.queries";
import { DripLine } from "@/features/website/components/drip-line";
import { SocialIconLinks } from "@/features/website/components/social-links";
import { DEFAULT_PUBLIC_SITE, ORGANIZATION_NAME } from "@/features/website/lib/site-defaults";
import { mailHref, telHref } from "@/features/website/lib/site-links";
import { SITE_PAGE_INFO } from "@/features/website/lib/site-sections";
import { formatIndianPhone } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ThemeToggle } from "./theme-toggle";

interface NavLink {
  readonly label: string;
  readonly route: Route;
}

/** The member pages: their own record first, then the company's pages. */
const MEMBER_LINKS: readonly NavLink[] = [
  { label: "My page", route: "/portal" },
  ...SITE_PAGE_INFO.map((info) => ({ label: info.label, route: info.href })),
];

export interface WebsiteShellProps {
  children: React.ReactNode;
}

/**
 * SITE-004 · The frame of the website's signed-in pages: the logo, the pages, the theme,
 * sign-out, and a footer with the toll-free number and address on every page. One column on a
 * phone, with the pages in a menu; a full bar on a desktop. Signing in happens at "/".
 */
export function WebsiteShell({ children }: WebsiteShellProps): React.JSX.Element {
  const links = MEMBER_LINKS;
  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:layer-toast focus:rounded-md focus:bg-popover focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-foreground focus:shadow-md"
      >
        Skip to content
      </a>
      <header className="sticky top-0 layer-sticky border-b border-border bg-background/90 backdrop-blur-sm">
        <div className="mx-auto flex h-16 w-full max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link
            href="/portal"
            aria-label="My page"
            className="shrink-0 rounded-lg focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            <BrandLogo className="h-9 sm:h-10" priority />
          </Link>
          <SiteNav links={links} className="hidden lg:flex" />
          <div className="flex items-center gap-1">
            <ThemeToggle />
            <SignOutButton />
            <MobileMenu links={links} />
          </div>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="flex flex-1 flex-col outline-none">
        {children}
      </main>
      <SiteFooter />
    </div>
  );
}

function isActive(link: NavLink, pathname: string): boolean {
  return link.route === "/portal" ? pathname === "/portal" : pathname.startsWith(link.route);
}

function SiteNav({
  links,
  className,
  onNavigate,
  vertical = false,
}: {
  links: readonly NavLink[];
  className?: string;
  onNavigate?: (() => void) | undefined;
  vertical?: boolean;
}): React.JSX.Element {
  const pathname = usePathname();
  return (
    <nav aria-label="Website" className={className}>
      <ul className={cn("flex gap-1", vertical ? "flex-col" : "items-center")}>
        {links.map((link) => {
          const active = isActive(link, pathname);
          const className = cn(
            "flex items-center rounded-md px-3 text-sm font-medium transition-colors duration-fast ease-out focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
            vertical ? "h-control-lg text-base" : "h-control-md",
            active
              ? "bg-primary-soft text-primary-soft-foreground"
              : "text-muted-foreground hover:bg-muted hover:text-foreground",
          );
          return (
            <li key={link.route}>
              <Link
                href={link.route}
                aria-current={active ? "page" : undefined}
                className={className}
                onClick={() => onNavigate?.()}
              >
                {link.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function SignOutButton(): React.JSX.Element {
  const { signOut, isSigningOut } = useSignOut();
  return (
    <Button
      variant="ghost"
      state={isSigningOut ? "loading" : "idle"}
      loadingLabel="Signing out…"
      className="max-lg:hidden"
      onClick={() => {
        void signOut();
      }}
    >
      <Icon icon={Logout01Icon} />
      Sign out
    </Button>
  );
}

function MobileMenu({ links }: { links: readonly NavLink[] }): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const { signOut, isSigningOut } = useSignOut();
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger
        render={
          <Button variant="ghost" size="icon-md" aria-label="Open menu" className="lg:hidden" />
        }
      >
        <Icon icon={Menu01Icon} />
      </SheetTrigger>
      <SheetContent side="right" className="w-full max-w-xs">
        <SheetHeader>
          <SheetTitle>Menu</SheetTitle>
        </SheetHeader>
        <div className="flex flex-1 flex-col gap-6 overflow-y-auto px-4 pb-6">
          <SiteNav
            links={links}
            vertical
            onNavigate={() => {
              setOpen(false);
            }}
          />
          <Button
            variant="outline"
            size="lg"
            state={isSigningOut ? "loading" : "idle"}
            loadingLabel="Signing out…"
            onClick={() => {
              void signOut();
            }}
          >
            <Icon icon={Logout01Icon} />
            Sign out
          </Button>
        </div>
      </SheetContent>
    </Sheet>
  );
}

/**
 * The footer: how to reach Polysil, on every page. Reads the public content (the same cache as
 * the front page), and shows the built-in details until it arrives.
 */
function SiteFooter(): React.JSX.Element {
  const site = useQuery({
    ...publicSiteQueryOptions(),
    placeholderData: DEFAULT_PUBLIC_SITE,
  });
  const { contact, socials } = site.data ?? DEFAULT_PUBLIC_SITE;

  return (
    <footer className="mt-16 border-t border-border bg-panel text-panel-foreground">
      <DripLine className="h-3 opacity-60" />
      <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-2 lg:grid-cols-4 lg:px-8">
        <div className="flex flex-col gap-4 lg:col-span-2">
          <BrandLogo className="h-10 self-start" />
          <p className="max-w-sm text-sm text-muted-foreground">
            {ORGANIZATION_NAME}. Drip and sprinkler irrigation, pipes and service, made in Vadodara,
            Gujarat.
          </p>
          <SocialIconLinks socials={socials} />
        </div>
        <address className="flex flex-col gap-3 text-sm not-italic">
          <h2 className="text-2xs font-medium tracking-wider text-subtle-foreground uppercase">
            Reach us
          </h2>
          <a
            href={telHref(contact.toll_free)}
            className="flex items-center gap-2 font-medium text-foreground tabular-nums hover:text-primary-text"
          >
            <Icon icon={Call02Icon} className="text-primary" />
            {formatIndianPhone(contact.toll_free)}
            <span className="text-xs font-normal text-muted-foreground">toll free</span>
          </a>
          {contact.email === null ? null : (
            <a
              href={mailHref(contact.email)}
              className="flex items-center gap-2 break-all text-foreground hover:text-primary-text"
            >
              <Icon icon={Mail01Icon} className="text-primary" />
              {contact.email}
            </a>
          )}
          {contact.address === null ? null : (
            <p className="flex items-start gap-2 text-muted-foreground">
              <Icon icon={Location01Icon} className="mt-0.5 text-primary" />
              {contact.address}
            </p>
          )}
        </address>
        <div className="flex flex-col gap-3 text-sm">
          <h2 className="text-2xs font-medium tracking-wider text-subtle-foreground uppercase">
            Explore
          </h2>
          <ul className="flex flex-col gap-2">
            {SITE_PAGE_INFO.map((info) => (
              <li key={info.page}>
                <Link href={info.href} className="text-foreground hover:text-primary-text">
                  {info.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="border-t border-border">
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-2 px-4 py-5 text-xs text-subtle-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <p>© {ORGANIZATION_NAME}</p>
          <Link href="/sign-in" className="hover:text-foreground">
            Staff and dealer sign-in
          </Link>
        </div>
      </div>
    </footer>
  );
}
