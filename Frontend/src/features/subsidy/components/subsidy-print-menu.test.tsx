import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type * as NextNavigation from "next/navigation";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { getQuotation } from "@/features/quotations/api/quotations.api";
import { QuotationActions } from "@/features/quotations/components/quotation-actions";
import { useSession } from "@/features/session/hooks/use-session";
import { listApplications } from "@/features/subsidy/api/subsidy-applications.api";
import { downloadSubsidyPrint } from "@/features/subsidy/api/subsidy-print.api";
import type * as SaveFile from "@/lib/api/save-file";
import { buildApiUrl } from "@/lib/api/url";
import type { Role } from "@/lib/auth/roles";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockMeFor } from "@/mocks/data/sessions";
import { mockDb, resetMockDb } from "@/mocks/db";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { ApplicationDetail } from "./application-detail";

const saveFile = vi.fn<typeof SaveFile.saveFile>();
vi.mock("@/lib/api/save-file", async (importOriginal) => ({
  ...(await importOriginal<typeof SaveFile>()),
  saveFile: (...args: Parameters<typeof SaveFile.saveFile>) => {
    saveFile(...args);
  },
}));
vi.mock("next/navigation", async (importOriginal) => ({
  ...(await importOriginal<typeof NextNavigation>()),
  useRouter: () => ({ push: vi.fn() }),
}));

function signInAs(role: Role): void {
  writeMockRole(role);
  server.use(http.get(buildApiUrl("/auth/me"), () => HttpResponse.json(mockMeFor(role))));
}

function show(ui: React.JSX.Element): ReturnType<typeof userEvent.setup> {
  const user = userEvent.setup();
  renderWithProviders(
    <>
      {ui}
      <Toaster />
    </>,
  );
  return user;
}

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
  saveFile.mockReset();
}

async function applicationId(): Promise<string> {
  const page = await listApplications({
    status: "open",
    stage: null,
    q: "",
    leadId: null,
    cursor: null,
  });
  const first = page.items[0];
  if (first === undefined) throw new Error("No open application in the seed");
  return first.id;
}

/** Says who is signed in, so a test can wait for that before it looks for what isn't there. */
function SignedInAs(): React.JSX.Element {
  return <p>Signed in as {useSession().data?.userType ?? "nobody yet"}</p>;
}

/** A seeded quotation given a subsidy, as the detail page reads it. */
async function quotationWith(
  scheme: string | null,
  status: "draft" | "sent" = "draft",
): Promise<Awaited<ReturnType<typeof getQuotation>>> {
  const row = mockDb.quotations.find((item) => item.status === status);
  if (row === undefined) throw new Error(`No ${status} quotation in the seed`);
  const quotation = await getQuotation(row.id);
  return {
    ...quotation,
    subsidy:
      scheme === null
        ? null
        : {
            scheme,
            systemType: "drip",
            category: { code: "small_farmer", name: "Small farmer", pct: "70" },
            subsidy: "61378.10",
            farmerShare: "26304.90",
            totalCost: "87683.00",
            flatCharge: "0.00",
            gstPaidByState: "0.00",
            asOf: "2026-12-22",
            unitCostAsOf: null,
            formulaVersion: "1",
          },
  };
}

describe("[SUBS-024] Print a state's sheets", () => {
  beforeEach(reset);
  afterEach(reset);

  it("saves each choice from an application under the backend's name", async () => {
    signInAs("employee");
    const id = await applicationId();
    const user = show(<ApplicationDetail applicationId={id} />);
    for (const [item, name] of [
      [/^Everything/, /^GGRC-Quotation-.+\.pdf$/],
      [/^Quotation Summary/, /^Quotation-Summary-.+\.pdf$/],
      [/^Quotation A/, /^Quotation-A-.+\.pdf$/],
    ] as const) {
      saveFile.mockReset();
      await user.click(await screen.findByRole("button", { name: /^(Print|Downloaded)$/ }));
      const menu = await screen.findByRole("menu");
      expect(within(menu).getAllByRole("menuitem")).toHaveLength(3);
      await user.click(within(menu).getByRole("menuitem", { name: item }));
      await waitFor(() => {
        expect(saveFile).toHaveBeenCalledTimes(1);
      });
      expect(saveFile.mock.calls[0]?.[0].filename).toMatch(name);
    }
  });

  it.each(["UP", "RJ"])(
    "prints an application under %s too, named for its scheme",
    async (scheme) => {
      signInAs("employee");
      const id = await applicationId();
      const application = mockDb.subsidyApplications?.find((row) => row.id === id);
      if (application === undefined) throw new Error("No application");
      application.scheme = scheme;
      const user = show(<ApplicationDetail applicationId={id} />);
      await user.click(await screen.findByRole("button", { name: "Print" }));
      await user.click(await screen.findByRole("menuitem", { name: /^Everything/ }));
      await waitFor(() => {
        expect(saveFile).toHaveBeenCalledTimes(1);
      });
      expect(saveFile.mock.calls[0]?.[0].filename).toMatch(new RegExp(`^${scheme}-Quotation-`));
      // The PIMS sheet stays Gujarat's.
      expect(screen.queryByRole("button", { name: "PIMS sheet" })).not.toBeInTheDocument();
    },
  );

  it("isn't offered under a scheme without printed sheets", async () => {
    signInAs("employee");
    const id = await applicationId();
    const application = mockDb.subsidyApplications?.find((row) => row.id === id);
    if (application === undefined) throw new Error("No application");
    application.scheme = "CG";
    show(<ApplicationDetail applicationId={id} />);
    expect(await screen.findByRole("button", { name: "Record stage" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Print" })).not.toBeInTheDocument();
  });

  it.each(["GGRC", "UP", "RJ"])("is on a draft quotation with a %s subsidy", async (scheme) => {
    signInAs("admin");
    const asked: string[] = [];
    server.use(
      http.get(buildApiUrl("/quotations/:id/subsidy-quotation.pdf"), ({ request, params }) => {
        asked.push(`${String(params.id)}${new URL(request.url).search}`);
        return new HttpResponse("%PDF-1.4", { headers: { "content-type": "application/pdf" } });
      }),
    );
    const quotation = await quotationWith(scheme);
    const user = show(<QuotationActions quotation={quotation} />);
    await user.click(await screen.findByRole("button", { name: "Print" }));
    await user.click(await screen.findByRole("menuitem", { name: /^Quotation Summary/ }));
    await waitFor(() => {
      expect(saveFile).toHaveBeenCalledWith(
        expect.objectContaining({ filename: null }),
        "Quotation-Summary.pdf",
      );
    });
    expect(asked).toEqual([`${quotation.id}?part=summary`]);
  });

  it.each([
    ["without a subsidy", "admin", null],
    ["of a scheme without printed sheets", "admin", "CG"],
    ["opened by a dealer", "dealer", "GGRC"],
  ] as const)("isn't on a quotation %s", async (_what, role, scheme) => {
    const quotation = await quotationWith(scheme, "sent");
    signInAs(role);
    show(
      <>
        <SignedInAs />
        <QuotationActions quotation={quotation} />
      </>,
    );
    expect(await screen.findByText(/^Signed in as (staff|partner)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /PDF/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Print" })).not.toBeInTheDocument();
  });

  it.each([
    [
      422,
      "calculation_incomplete",
      "The stored calculation cannot be printed. Calculate it again.",
    ],
    [503, "busy", "Busy making other PDFs. Try again in a moment."],
  ])("gives the backend's reason on %s %s, and saves nothing", async (status, code, message) => {
    signInAs("employee");
    const id = await applicationId();
    server.use(
      http.get(buildApiUrl("/subsidy-applications/:id/subsidy-quotation.pdf"), () =>
        HttpResponse.json({ error: { code, message } }, { status }),
      ),
    );
    const user = show(<ApplicationDetail applicationId={id} />);
    await user.click(await screen.findByRole("button", { name: "Print" }));
    await user.click(await screen.findByRole("menuitem", { name: /^Everything/ }));
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(saveFile).not.toHaveBeenCalled();
  });

  it("waits while the PDF is being made", async () => {
    signInAs("employee");
    const id = await applicationId();
    let answer: () => void = () => undefined;
    server.use(
      http.get(buildApiUrl("/subsidy-applications/:id/subsidy-quotation.pdf"), async () => {
        await new Promise<void>((resolve) => {
          answer = resolve;
        });
        return new HttpResponse("%PDF-1.4", { headers: { "content-type": "application/pdf" } });
      }),
    );
    const user = show(<ApplicationDetail applicationId={id} />);
    await user.click(await screen.findByRole("button", { name: "Print" }));
    await user.click(await screen.findByRole("menuitem", { name: /^Everything/ }));
    const button = await screen.findByRole("button", { name: "Preparing…" });
    expect(button).toHaveAttribute("aria-disabled", "true");
    await user.click(button);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    answer();
    await waitFor(() => {
      expect(saveFile).toHaveBeenCalledTimes(1);
    });
  });

  it("is refused to a dealer, and on a quotation without a subsidy", async () => {
    const row = mockDb.quotations[0];
    if (row === undefined) throw new Error("No quotation");
    const source = { kind: "quotation", id: row.id } as const;
    await expect(downloadSubsidyPrint(source, "all")).rejects.toMatchObject({
      status: 422,
      code: "subsidy_missing",
    });
    writeMockRole("dealer");
    await expect(downloadSubsidyPrint(source, "all")).rejects.toMatchObject({ status: 403 });
  });
});
