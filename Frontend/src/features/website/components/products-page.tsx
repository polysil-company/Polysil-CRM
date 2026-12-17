"use client";

import { Call02Icon, NoteAddIcon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button-variants";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Icon } from "@/components/ui/icon";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useSession } from "@/features/session/hooks/use-session";
import { memberSiteQueryOptions } from "@/features/website/api/website.queries";
import {
  SITE_ITEM_LIST_KEYS,
  type SiteContact,
  type SiteItem,
} from "@/features/website/api/website.schemas";
import { itemsOfKind, twoDigits } from "@/features/website/lib/member-items";
import { telHref } from "@/features/website/lib/site-links";
import { SITE_ITEM_LIST_LABELS } from "@/features/website/lib/site-sections";
import { formatIndianPhone } from "@/lib/format";
import { cn } from "@/lib/utils";

import { FarmerActionDialogs, useFarmerAction } from "./farmer-actions";
import { PhotoGrid } from "./lightbox";
import { MemberPage, MemberSection } from "./member-page";
import { RichText } from "./rich-text";
import { SiteImage } from "./site-image";

const ALL = "all";

/**
 * SITE-004 · "Products & services": the range with photos, sizes, features, benefits and
 * advantages, each with "Want to buy? Call us"; then the services.
 */
export function ProductsPage(): React.JSX.Element {
  const site = useQuery(memberSiteQueryOptions());
  const products = site.data === undefined ? [] : itemsOfKind(site.data.items, "product");
  return (
    <>
      <MemberPage page="products" kinds={["product", "service"]}>
        {(content) => {
          const services = itemsOfKind(content.items, "service");
          return (
            <>
              {products.length === 0 ? null : (
                <Products items={products} contact={content.contact} />
              )}
              {services.length === 0 ? null : <Services items={services} />}
            </>
          );
        }}
      </MemberPage>
      <FarmerActionDialogs products={products} />
    </>
  );
}

function Products({
  items,
  contact,
}: {
  items: readonly SiteItem[];
  contact: SiteContact;
}): React.JSX.Element {
  const families = [
    ...new Set(items.map((item) => item.subtitle).filter((family) => family !== null)),
  ];
  const [family, setFamily] = useState<string>(ALL);
  const [openId, setOpenId] = useState<string | null>(null);
  const shown = family === ALL ? items : items.filter((item) => item.subtitle === family);
  const open = items.find((item) => item.id === openId) ?? null;

  return (
    <MemberSection id="products" index={null} overline="Products" title="Our range">
      {families.length > 1 ? (
        <ToggleGroup
          aria-label="Product family"
          value={[family]}
          onValueChange={(values) => {
            const next = values[0];
            if (typeof next === "string") setFamily(next);
          }}
          className="flex-wrap justify-start"
        >
          <ToggleGroupItem value={ALL}>All</ToggleGroupItem>
          {families.map((name) => (
            <ToggleGroupItem key={name} value={name}>
              {name}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      ) : null}
      <ul className="grid grid-cols-2 gap-x-4 gap-y-8 sm:gap-x-6 lg:grid-cols-4">
        {shown.map((item, index) => (
          <li key={item.id}>
            <button
              type="button"
              aria-label={`${item.title}: sizes, features and how to buy`}
              className="group flex w-full flex-col gap-3 text-left focus-visible:outline-none"
              onClick={() => {
                setOpenId(item.id);
              }}
            >
              <SiteImage
                media={item.media[0] ?? null}
                shape="portrait"
                alt=""
                sizes="(min-width: 1024px) 18rem, 50vw"
                className="rounded-xl ring-ring ring-offset-2 ring-offset-background group-focus-visible:ring-2"
                imageClassName="transition-transform duration-slow ease-out group-hover:scale-105 motion-reduce:transition-none"
              />
              <span className="flex flex-col gap-0.5">
                <span className="font-mono text-2xs tracking-wider text-primary-text uppercase">
                  {twoDigits(index + 1)}
                  {item.subtitle === null ? "" : ` · ${item.subtitle}`}
                </span>
                <span className="font-display text-md font-semibold text-foreground font-stretch-semi-expanded group-hover:text-primary-text">
                  {item.title}
                </span>
                {item.lists.sizes.length === 0 ? null : (
                  <span className="text-xs text-muted-foreground">
                    {item.lists.sizes.length === 1
                      ? item.lists.sizes[0]
                      : `${String(item.lists.sizes.length)} sizes`}
                  </span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <ProductDialog
        product={open}
        contact={contact}
        onClose={() => {
          setOpenId(null);
        }}
      />
    </MemberSection>
  );
}

/** A product in full: photos, description, the four lists and the ways to buy it. */
function ProductDialog({
  product,
  contact,
  onClose,
}: {
  product: SiteItem | null;
  contact: SiteContact;
  onClose: () => void;
}): React.JSX.Element {
  const [photo, setPhoto] = useState(0);
  const farmer = useSession().data?.userType === "consumer";
  const { open } = useFarmerAction();
  const photos = product?.media ?? [];
  const current = photos[Math.min(photo, Math.max(photos.length - 1, 0))] ?? null;

  return (
    <Dialog
      open={product !== null}
      onOpenChange={(next) => {
        if (!next) {
          onClose();
          setPhoto(0);
        }
      }}
    >
      <DialogContent size="lg" className="sm:max-w-4xl">
        {product === null ? null : (
          <>
            <DialogHeader>
              {product.subtitle === null ? null : (
                <span className="font-mono text-2xs tracking-wider text-primary-text uppercase">
                  {product.subtitle}
                </span>
              )}
              <DialogTitle className="text-xl">{product.title}</DialogTitle>
              <DialogDescription className="sr-only">
                Photos, sizes, features, benefits and advantages of {product.title}.
              </DialogDescription>
            </DialogHeader>
            <DialogBody className="grid gap-6 pb-4 md:grid-cols-2">
              <div className="flex flex-col gap-3">
                <SiteImage
                  media={current}
                  shape="portrait"
                  alt={current?.alt ?? product.title}
                  sizes="(min-width: 768px) 24rem, 100vw"
                  className="rounded-xl max-md:aspect-4/3"
                />
                {photos.length > 1 ? (
                  <ul
                    aria-label="Photos"
                    className="flex scrollbar-thin gap-2 overflow-x-auto pb-1"
                  >
                    {photos.map((media, index) => (
                      <li key={media.id} className="shrink-0">
                        <button
                          type="button"
                          aria-label={`Photo ${String(index + 1)}`}
                          aria-pressed={media === current}
                          className={cn(
                            "block w-14 overflow-hidden rounded-md border-2 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                            media === current ? "border-primary" : "border-transparent",
                          )}
                          onClick={() => {
                            setPhoto(index);
                          }}
                        >
                          <SiteImage media={media} shape="portrait" alt="" sizes="3.5rem" />
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
              <div className="flex flex-col gap-5">
                <RichText text={product.body} className="text-sm text-muted-foreground" />
                {SITE_ITEM_LIST_KEYS.map((key) => {
                  const values = product.lists[key];
                  if (values.length === 0) return null;
                  return (
                    <section
                      key={key}
                      aria-label={SITE_ITEM_LIST_LABELS[key].label}
                      className="flex flex-col gap-2"
                    >
                      <h3 className="text-2xs font-medium tracking-wider text-subtle-foreground uppercase">
                        {SITE_ITEM_LIST_LABELS[key].label}
                      </h3>
                      {key === "sizes" ? (
                        <ul className="flex flex-wrap gap-1.5">
                          {values.map((value) => (
                            <li
                              key={value}
                              className="rounded-md border border-border bg-muted px-2 py-1 font-mono text-xs text-foreground"
                            >
                              {value}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <ul className="flex flex-col gap-1.5 text-sm text-foreground">
                          {values.map((value) => (
                            <li key={value} className="flex gap-2">
                              <span
                                aria-hidden="true"
                                className="mt-2 size-1.5 shrink-0 rounded-full bg-primary"
                              />
                              {value}
                            </li>
                          ))}
                        </ul>
                      )}
                    </section>
                  );
                })}
              </div>
            </DialogBody>
            <DialogFooter className="flex-col items-stretch gap-3 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-sm font-medium text-foreground">Want to buy?</span>
              <div className="flex flex-col gap-2 sm:flex-row">
                {farmer ? (
                  <Button
                    variant="outline"
                    onClick={() => {
                      const id = product.id;
                      onClose();
                      open("request", id);
                    }}
                  >
                    <Icon icon={NoteAddIcon} />
                    Ask for a quote
                  </Button>
                ) : null}
                <a
                  href={telHref(contact.toll_free)}
                  className={buttonVariants({ variant: "primary" })}
                >
                  <Icon icon={Call02Icon} />
                  Call us · {formatIndianPhone(contact.toll_free)}
                </a>
              </div>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Services({ items }: { items: readonly SiteItem[] }): React.JSX.Element {
  return (
    <MemberSection id="services" index={null} overline="Services" title="What we do for you">
      <ul className="flex flex-col gap-10">
        {items.map((item, index) => (
          <li
            key={item.id}
            className="grid gap-5 border-t border-border pt-8 md:grid-cols-12 md:gap-10"
          >
            <div className="flex flex-col gap-2 md:col-span-5">
              <span className="font-mono text-xs text-primary-text tabular-nums">
                {twoDigits(index + 1)}
              </span>
              <h3 className="font-display text-lg font-semibold text-foreground font-stretch-semi-expanded">
                {item.title}
              </h3>
              <RichText text={item.body} className="text-sm text-muted-foreground" />
            </div>
            <PhotoGrid
              title={item.title}
              photos={item.media}
              limit={3}
              columns="grid-cols-3"
              className="md:col-span-7"
            />
          </li>
        ))}
      </ul>
    </MemberSection>
  );
}
