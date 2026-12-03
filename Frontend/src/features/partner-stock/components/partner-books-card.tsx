"use client";

import { useState } from "react";
import type * as React from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCan } from "@/features/session/hooks/use-session";

import { PartnerInvoices } from "./partner-invoices";
import { PartnerMovements } from "./partner-movements";
import { PartnerStockList } from "./partner-stock-list";

type Tab = "stock" | "movements" | "invoices";

/**
 * CHNL-009, CHNL-011 · On a partner's page: its own stock, movements and invoices, read only
 * (Q51, decided 3 Dec). Staff covering the partner and its distributor see it; only the
 * partner's own users write, from My stock and My invoices. Hidden without the permissions.
 */
export function PartnerBooksCard({ partnerId }: { partnerId: string }): React.JSX.Element | null {
  const seesStock = useCan("partner_stock", "view");
  const seesInvoices = useCan("partner_invoices", "view");
  const tabs: readonly Tab[] = [
    ...(seesStock ? (["stock", "movements"] as const) : []),
    ...(seesInvoices ? (["invoices"] as const) : []),
  ];
  const [chosen, setTab] = useState<Tab | null>(null);
  const first = tabs[0];
  if (first === undefined) return null;
  const tab = chosen !== null && tabs.includes(chosen) ? chosen : first;

  return (
    <Card>
      <CardHeader className="flex-col gap-1">
        <CardTitle level={2}>Stock and invoices</CardTitle>
        <CardDescription>
          The partner&apos;s own books: stock in from our dispatches, what it sold or corrected, and
          the invoices it raised. Read only.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Tabs
          value={tab}
          onValueChange={(next: Tab) => {
            setTab(next);
          }}
          className="flex flex-col gap-4"
        >
          <TabsList aria-label="Stock and invoices" className="self-start">
            {tabs.includes("stock") ? <TabsTrigger value="stock">Stock</TabsTrigger> : null}
            {tabs.includes("movements") ? (
              <TabsTrigger value="movements">Movements</TabsTrigger>
            ) : null}
            {tabs.includes("invoices") ? (
              <TabsTrigger value="invoices">Invoices</TabsTrigger>
            ) : null}
          </TabsList>
          {tab === "stock" ? (
            <TabsContent value="stock">
              <PartnerStockList partnerId={partnerId} />
            </TabsContent>
          ) : null}
          {tab === "movements" ? (
            <TabsContent value="movements">
              <PartnerMovements partnerId={partnerId} />
            </TabsContent>
          ) : null}
          {tab === "invoices" ? (
            <TabsContent value="invoices">
              <PartnerInvoices partnerId={partnerId} canWrite={false} />
            </TabsContent>
          ) : null}
        </Tabs>
      </CardContent>
    </Card>
  );
}
