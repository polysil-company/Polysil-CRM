"use client";

import { ArrowRight01Icon, Store01Icon, TractorIcon } from "@hugeicons/core-free-icons";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button-variants";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { type Choice, PartnerSearchField } from "@/features/leads/components/choice-picker";
import { useIsStaff } from "@/features/session/hooks/use-session";
import { cn } from "@/lib/utils";

/** The picker's empty state: its name is the placeholder until a dealer is chosen. */
const NO_DEALER: Choice = { id: "", name: "Dealer name, code or contact person", detail: null };

/**
 * QUOT-004, QUOT-019 · Where a new quotation starts when nothing says who it is for: a farmer's,
 * from their lead, or a dealer or distributor buying stock with no lead (FS-109). Picking the
 * dealer opens the builder at `/quotations/new?partner=<id>`, so the address can be shared.
 */
export function QuotationStart(): React.JSX.Element {
  const router = useRouter();
  const staff = useIsStaff();
  const [dealer, setDealer] = useState<Choice>(NO_DEALER);
  const [mine, setMine] = useState(false);

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <h2 className="text-xl font-semibold text-foreground">New quotation</h2>
        <p className="text-sm text-muted-foreground">Who is it for?</p>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-start gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                <Icon icon={TractorIcon} />
              </span>
              <div className="flex flex-col gap-0.5">
                <CardTitle level={3}>A farmer</CardTitle>
                <CardDescription>
                  A farmer&apos;s quotation belongs to their lead. Open a qualified lead and choose
                  New quotation.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <Link href="/leads" className={cn(buttonVariants({ variant: "outline" }), "w-full")}>
              Go to leads
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-start gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary-text">
                <Icon icon={Store01Icon} />
              </span>
              <div className="flex flex-col gap-0.5">
                <CardTitle level={3}>A dealer or distributor</CardTitle>
                <CardDescription>
                  When the dealer buys stock for themselves, with no farmer involved. It is priced
                  at their rates, and their details fill in.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <form
              aria-label="Choose the dealer"
              className="flex flex-col gap-4"
              onSubmit={(event) => {
                event.preventDefault();
                if (dealer.id !== "")
                  router.push(`/quotations/new?partner=${encodeURIComponent(dealer.id)}`);
              }}
            >
              <PartnerSearchField
                id="quote-dealer"
                label="Dealer or distributor"
                description="Only partners in your area are listed."
                value={dealer}
                error={null}
                onChange={setDealer}
                allowNone={false}
                mine={mine}
              />
              {staff ? (
                <Field orientation="horizontal">
                  <Checkbox
                    id="quote-dealer-mine"
                    checked={mine}
                    onCheckedChange={(checked) => {
                      setMine(checked);
                      setDealer(NO_DEALER);
                    }}
                  />
                  <FieldLabel htmlFor="quote-dealer-mine" className="font-normal">
                    Only the dealers I look after
                  </FieldLabel>
                </Field>
              ) : null}
              <Button type="submit" disabled={dealer.id === ""} className="w-full">
                Start the quotation
                <Icon icon={ArrowRight01Icon} />
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
