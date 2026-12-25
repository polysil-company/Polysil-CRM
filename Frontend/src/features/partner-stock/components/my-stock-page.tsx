"use client";

import { Add01Icon } from "@hugeicons/core-free-icons";
import { parseAsStringLiteral, useQueryState } from "nuqs";
import { useState } from "react";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Icon } from "@/components/ui/icon";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCan, useIsStaff } from "@/features/session/hooks/use-session";

import { PartnerInvoices } from "./partner-invoices";
import { PartnerMovements } from "./partner-movements";
import { PartnerStockList } from "./partner-stock-list";
import { RecordPartnerMovementForm } from "./record-partner-movement-form";

const TABS = ["stock", "movements"] as const;
type Tab = (typeof TABS)[number];

const TAB_LABELS: Readonly<Record<Tab, string>> = {
  stock: "Stock",
  movements: "Movements",
};

/**
 * CHNL-009, CHNL-010 · A partner's own stock (Q51, decided 3 Dec): what it holds, every
 * movement, and a button to record a sale or a correction. Stock received comes in by itself
 * from our dispatches. The tab is in the URL.
 */
export function MyStockPage(): React.JSX.Element {
  const mayCreate = useCan("partner_stock", "create");
  const staff = useIsStaff();
  // Only the partner's own users write its books; Admin holds every permission but reads.
  const canRecord = mayCreate && !staff;
  const [tab, setTab] = useQueryState("tab", parseAsStringLiteral(TABS).withDefault("stock"));
  const [recording, setRecording] = useState(false);

  return (
    <>
      <Tabs
        value={tab}
        onValueChange={(next: Tab) => {
          void setTab(next === "stock" ? null : next);
        }}
        className="flex flex-col gap-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TabsList aria-label="My stock">
            {TABS.map((value) => (
              <TabsTrigger key={value} value={value}>
                {TAB_LABELS[value]}
              </TabsTrigger>
            ))}
          </TabsList>
          {canRecord ? (
            <Button
              onClick={() => {
                setRecording(true);
              }}
            >
              <Icon icon={Add01Icon} />
              Record a sale or correction
            </Button>
          ) : null}
        </div>
        <TabsContent value="stock">
          <PartnerStockList partnerId={null} />
        </TabsContent>
        <TabsContent value="movements">
          <PartnerMovements partnerId={null} />
        </TabsContent>
      </Tabs>
      <Dialog open={recording} onOpenChange={setRecording}>
        <DialogContent size="lg">
          {recording ? (
            <RecordPartnerMovementForm
              onClose={() => {
                setRecording(false);
              }}
            />
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  );
}

/** CHNL-011 · A partner's own invoices to its buyers. */
export function MyInvoicesPage(): React.JSX.Element {
  const mayCreate = useCan("partner_invoices", "create");
  const staff = useIsStaff();
  return <PartnerInvoices partnerId={null} canWrite={mayCreate ? !staff : false} />;
}
