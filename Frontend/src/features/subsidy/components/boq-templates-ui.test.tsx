import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { SubsidyMasters } from "./subsidy-masters";

/** A test that waits out the save button's failure flash more than once. */
const SLOW_TEST = { timeout: 15_000 };

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(searchParams = "?table=templates"): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <SubsidyMasters />
      <Toaster />
    </>,
    { searchParams },
  );
  return user;
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
}

async function openTemplate(
  user: ReturnType<typeof userEvent.setup>,
  name: RegExp,
): Promise<HTMLElement> {
  await user.click(await screen.findByRole("button", { name }));
  return screen.findByRole("form", { name: /^Edit / });
}

describe("[SUBS-020] BOQ templates in Subsidy masters", () => {
  beforeEach(reset);
  afterEach(reset);

  it("lists the templates in use, and the retired ones on request", async () => {
    signInAs("admin");
    const user = show();
    const list = await screen.findByRole("list", { name: "BOQ templates" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(within(list).getByText("All states")).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: "Show retired" }));
    expect(await screen.findByText("Drip 12 mm online (old)")).toBeInTheDocument();
    expect(screen.getByText("Retired")).toBeInTheDocument();
  });

  it("marks a row fill would leave out, and saves once it is removed", async () => {
    signInAs("admin");
    const user = show();
    const form = await openTemplate(user, /Drip 16 mm inline/);
    expect(within(form).getByText("No longer sold")).toBeInTheDocument();

    await user.click(within(form).getByRole("button", { name: "Save template" }));
    expect(
      await within(form).findByText(/No longer sold\. Remove the row or pick another product\./),
    ).toBeInTheDocument();

    await user.click(within(form).getByRole("button", { name: "Remove Head unit row 4" }));
    await user.type(within(form).getByRole("textbox", { name: /Notes/ }), " Checked.");
    await user.click(within(form).getByRole("button", { name: "Save template" }));

    expect(await screen.findByText("Template saved")).toBeInTheDocument();
    await waitFor(() => {
      expect(mockDb.boqTemplates[0]?.version).toBe(4);
    });
    expect(mockDb.boqTemplates[0]?.rows).toHaveLength(6);
  });

  // Two refusals in a row, with the button's failure flash between them: more than the default
  // 5 s on a busy CI runner (the nightly of 17 Dec timed out here). Names are pasted, not typed,
  // so each is one change instead of twenty re-renders of the form.
  it(
    "asks to reload when someone else saved first, and puts a taken name on its field",
    SLOW_TEST,
    async () => {
      signInAs("admin");
      const user = show();
      const form = await openTemplate(user, /Mini sprinkler 6 × 6 m/);
      const name = within(form).getByRole("textbox", { name: "Name" });
      await user.clear(name);
      await user.paste("drip 12 mm online (old)");
      await user.click(within(form).getByRole("button", { name: "Save template" }));
      expect(
        await within(form).findByText("A template with this name exists (it may be retired)."),
      ).toBeInTheDocument();

      server.use(
        http.put(buildApiUrl("/subsidy/boq-templates/:id"), () =>
          HttpResponse.json(
            { error: { code: "stale_version", message: "Changed." } },
            { status: 409 },
          ),
        ),
      );
      await user.clear(name);
      await user.paste("Mini sprinkler 6 × 6 m, checked");
      // The button shows the failure for a moment, then is itself again.
      await user.click(
        await within(form).findByRole("button", { name: "Save template" }, { timeout: 4000 }),
      );
      expect(
        await within(form).findByText(
          "Someone changed this template. Reload to see their version.",
        ),
      ).toBeInTheDocument();
      expect(
        within(form).getByRole("button", { name: "Reload their version" }),
      ).toBeInTheDocument();
    },
  );

  it("retires a template and brings it back", async () => {
    signInAs("admin");
    const user = show();
    const form = await openTemplate(user, /Mini sprinkler 6 × 6 m/);
    await user.click(within(form).getByRole("button", { name: "Retire" }));
    expect(await screen.findByText("Template retired")).toBeInTheDocument();
    const retired = await screen.findByRole("form", { name: /^Edit / });
    expect(within(retired).getByText(/Retired: co-ordinators don/)).toBeInTheDocument();
    expect(
      within(retired).queryByRole("button", { name: "Save template" }),
    ).not.toBeInTheDocument();

    await user.click(within(retired).getByRole("button", { name: "Restore" }));
    expect(await screen.findByText("Template restored")).toBeInTheDocument();
    await waitFor(() => {
      expect(mockDb.boqTemplates[1]?.is_active).toBe(true);
    });
  });

  it("is head office's alone: others get no tab, and a note if they follow a link", async () => {
    signInAs("employee");
    show();
    expect(
      await screen.findByText(/Only administrators of masters manage BOQ templates/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "BOQ templates" })).not.toBeInTheDocument();
  });
});
