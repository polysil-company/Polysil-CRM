import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type * as NextNavigation from "next/navigation";
import { describe, expect, it, vi } from "vitest";

import { WebsiteSignInDialog } from "@/features/website/components/website-sign-in-dialog";
import { renderWithProviders } from "@/test/render";

import { WebsiteShell } from "./website-shell";

vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), prefetch: vi.fn() }),
}));

// The header and footer read the sign-in's open state from the URL behind Suspense boundaries,
// so a build with mocks off can render `/` on the server (a staging build stopped on it).
describe("[SITE-001] The website shell's sign-in buttons", () => {
  it.each([
    ["the header", "Sign in"],
    ["the footer", "Sign in with mobile"],
  ])("opens the sign-in from %s", async (_where, name) => {
    const user = userEvent.setup();
    const urls: string[] = [];
    renderWithProviders(
      <WebsiteShell variant="public">
        <WebsiteSignInDialog />
      </WebsiteShell>,
      { onUrlChange: (query) => urls.push(query) },
    );
    const area = name === "Sign in" ? screen.getByRole("banner") : screen.getByRole("contentinfo");
    await user.click(within(area).getByRole("button", { name }));
    await waitFor(() => {
      expect(urls.at(-1)).toContain("sign-in=1");
    });
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});
