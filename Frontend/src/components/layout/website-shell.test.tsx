import { screen, within } from "@testing-library/react";
import type * as NextNavigation from "next/navigation";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test/render";

import { WebsiteShell } from "./website-shell";

vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  usePathname: () => "/portal/products",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), prefetch: vi.fn() }),
}));

describe("[SITE-004] The website's frame for signed-in visitors", () => {
  it("lists the member pages, marks the open one, and offers sign-out", () => {
    renderWithProviders(
      <WebsiteShell>
        <p>Page</p>
      </WebsiteShell>,
    );
    const nav = within(screen.getByRole("banner")).getByRole("navigation", { name: "Website" });
    expect(within(nav).getByRole("link", { name: "My page" })).toHaveAttribute("href", "/portal");
    expect(within(nav).getByRole("link", { name: "Products & services" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(
      within(screen.getByRole("banner")).getByRole("button", { name: "Sign out" }),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("contentinfo")).getByRole("link", { name: "Gallery & CSR" }),
    ).toBeInTheDocument();
  });
});
