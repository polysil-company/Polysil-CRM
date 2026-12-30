import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { resetAppUpdateForTests } from "@/features/app-update/hooks/use-app-update";
import { buildApiUrl } from "@/lib/api/url";
import { MOCK_RELEASE } from "@/mocks/handlers/app-update";
import { server } from "@/mocks/node";
import { renderWithProviders } from "@/test/render";

import { AppUpdateBellItem } from "./app-update-entry";
import { AppUpdateOnLaunch } from "./app-update-on-launch";

const phone = vi.hoisted(() => ({
  onDuty: false,
  getVersion: vi.fn(),
  canInstall: vi.fn(),
  openInstallSettings: vi.fn(),
  install: vi.fn(),
  listeners: new Map<string, (event: unknown) => void>(),
}));

vi.mock("@/lib/native/tracking-plugin", () => ({
  isNativeApp: () => true,
  PolysilTracking: {
    getStatus: () =>
      Promise.resolve({
        onDuty: phone.onDuty,
        dutyId: phone.onDuty ? "d-1" : null,
        since: null,
        lastUploadAt: null,
        pendingPoints: 0,
        lastError: null,
      }),
  },
}));

vi.mock("@/lib/native/updater-plugin", () => ({
  PolysilUpdater: {
    getVersion: phone.getVersion,
    canInstall: phone.canInstall,
    openInstallSettings: phone.openInstallSettings,
    install: phone.install,
    addListener: (name: string, listener: (event: unknown) => void) => {
      phone.listeners.set(name, listener);
      return Promise.resolve({ remove: () => Promise.resolve() });
    },
  },
}));

function release(overrides: Partial<typeof MOCK_RELEASE> = {}): void {
  server.use(
    http.get(buildApiUrl("/app/android/latest"), () =>
      HttpResponse.json({ data: { ...MOCK_RELEASE, ...overrides } }),
    ),
  );
}

describe("[APP-017] AppUpdateOnLaunch", () => {
  beforeEach(() => {
    resetAppUpdateForTests();
    phone.onDuty = false;
    phone.listeners.clear();
    phone.getVersion.mockResolvedValue({ versionCode: 5, versionName: "0.1.4" });
    phone.canInstall.mockResolvedValue({ allowed: true });
    phone.openInstallSettings.mockResolvedValue(undefined);
    phone.install.mockReset();
  });
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("offers a newer version once on launch, and Later hides it", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AppUpdateOnLaunch />);

    const banner = await screen.findByRole("region", { name: "App update" });
    expect(within(banner).getByText("Version 0.1.5 is ready")).toBeInTheDocument();
    expect(within(banner).getByText(/Download Excel works in the app/)).toBeInTheDocument();
    expect(
      within(banner).getByText("9.0 MB, downloaded when you tap Install."),
    ).toBeInTheDocument();

    await user.click(within(banner).getByRole("button", { name: "Later" }));
    expect(screen.queryByRole("region", { name: "App update" })).not.toBeInTheDocument();
  });

  it("shows nothing when the app is up to date", async () => {
    release({ version_code: 5, version_name: "0.1.4" });
    renderWithProviders(<AppUpdateOnLaunch />);
    await waitFor(() => {
      expect(phone.getVersion).toHaveBeenCalled();
    });
    expect(screen.queryByRole("region", { name: "App update" })).not.toBeInTheDocument();
  });

  it.each([
    ["no release for this site", () => HttpResponse.json({ data: null })],
    [
      "503 releases_unavailable",
      () =>
        HttpResponse.json(
          { error: { code: "releases_unavailable", message: "Try later." } },
          { status: 503, headers: { "Retry-After": "60" } },
        ),
    ],
    [
      "429 rate_limited",
      () =>
        HttpResponse.json(
          { error: { code: "rate_limited", message: "Slow down." } },
          { status: 429 },
        ),
    ],
  ])("carries on with %s, asking once (FS-101)", async (_case, answer) => {
    let asked = 0;
    server.use(
      http.get(buildApiUrl("/app/android/latest"), () => {
        asked += 1;
        return answer();
      }),
    );
    renderWithProviders(<AppUpdateOnLaunch />);
    await waitFor(() => {
      expect(asked).toBe(1);
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(asked).toBe(1);
    expect(screen.queryByRole("region", { name: "App update" })).not.toBeInTheDocument();
    expect(screen.queryByText("Update to continue")).not.toBeInTheDocument();
  });

  it("installs only when tapped, with the release's checksum, then waits on Android", async () => {
    const user = userEvent.setup();
    phone.install.mockImplementation(() => {
      phone.listeners.get("progress")?.({ percent: 40 });
      return Promise.resolve({ status: "committed" });
    });
    renderWithProviders(<AppUpdateOnLaunch />);

    const banner = await screen.findByRole("region", { name: "App update" });
    expect(phone.install).not.toHaveBeenCalled();
    await user.click(within(banner).getByRole("button", { name: "Install" }));

    expect(await within(banner).findByText(/If Android asks, tap/)).toBeInTheDocument();
    expect(phone.install).toHaveBeenCalledWith({
      url: MOCK_RELEASE.apk_url,
      sha256: MOCK_RELEASE.sha256,
      versionCode: 6,
    });
  });

  it("asks for Android's permission first, and opens its setting", async () => {
    const user = userEvent.setup();
    phone.canInstall.mockResolvedValue({ allowed: false });
    renderWithProviders(<AppUpdateOnLaunch />);

    const banner = await screen.findByRole("region", { name: "App update" });
    await user.click(within(banner).getByRole("button", { name: "Install" }));
    expect(await within(banner).findByText(/Android asks once/)).toBeInTheDocument();
    await user.click(within(banner).getByRole("button", { name: "Open settings" }));
    expect(phone.openInstallSettings).toHaveBeenCalledOnce();
    expect(phone.install).not.toHaveBeenCalled();
  });

  it("says when the download was damaged, and offers to try again", async () => {
    const user = userEvent.setup();
    phone.install.mockRejectedValue({ code: "checksum_mismatch" });
    renderWithProviders(<AppUpdateOnLaunch />);

    const banner = await screen.findByRole("region", { name: "App update" });
    await user.click(within(banner).getByRole("button", { name: "Install" }));
    expect(await within(banner).findByRole("alert")).toHaveTextContent(
      "The download was damaged on the way. Try again.",
    );
    expect(within(banner).getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("covers the app when the update is required", async () => {
    release({ min_version_code: 6 });
    renderWithProviders(<AppUpdateOnLaunch />);

    const dialog = await screen.findByRole("dialog", { name: "Update to continue" });
    expect(within(dialog).getByRole("button", { name: "Install" })).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Later" })).not.toBeInTheDocument();
  });

  it("waits for the duty to end, even for a required update", async () => {
    phone.onDuty = true;
    release({ min_version_code: 6 });
    renderWithProviders(<AppUpdateOnLaunch />);

    const banner = await screen.findByRole("region", { name: "App update" });
    expect(within(banner).getByText("Version 0.1.5 is required")).toBeInTheDocument();
    expect(within(banner).getByText(/Install after your duty ends/)).toBeInTheDocument();
    expect(within(banner).queryByRole("button", { name: "Install" })).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("lets an app with no updater download the APK in the browser", async () => {
    phone.getVersion.mockRejectedValue({ code: "UNIMPLEMENTED" });
    renderWithProviders(<AppUpdateOnLaunch />);

    const banner = await screen.findByRole("region", { name: "App update" });
    expect(within(banner).getByRole("button", { name: "Download" })).toBeInTheDocument();
    expect(within(banner).getByText(/Open the file once it downloads/)).toBeInTheDocument();
  });
});

describe("[APP-017] AppUpdateBellItem", () => {
  it("brings the banner back from the notification panel", async () => {
    const user = userEvent.setup();
    resetAppUpdateForTests();
    phone.getVersion.mockResolvedValue({ versionCode: 5, versionName: "0.1.4" });
    const onOpen = vi.fn();
    const { useAppUpdate } = await import("@/features/app-update/hooks/use-app-update");
    function Bell(): React.JSX.Element | null {
      return <AppUpdateBellItem update={useAppUpdate()} onOpen={onOpen} />;
    }
    renderWithProviders(<Bell />);

    await user.click(await screen.findByRole("button", { name: /App update 0.1.5 is ready/ }));
    expect(onOpen).toHaveBeenCalledOnce();
  });
});
