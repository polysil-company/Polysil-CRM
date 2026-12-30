import type { Metadata } from "next";
import type * as React from "react";

import { ProductsPage } from "@/features/website/components/products-page";

export const metadata: Metadata = { title: "Products & services" };

/** SITE-004 · The range with sizes and features, and the services. */
export default function ProductsRoute(): React.JSX.Element {
  return <ProductsPage />;
}
