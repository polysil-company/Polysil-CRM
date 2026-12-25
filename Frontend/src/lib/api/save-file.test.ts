import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const native = vi.hoisted(() => ({ isNative: false, save: vi.fn() }));
const toasts = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));

vi.mock("@/lib/native/tracking-plugin", () => ({ isNativeApp: () => native.isNative }));
vi.mock("@/lib/native/files-plugin", () => ({ PolysilFiles: { save: native.save } }));
vi.mock("sonner", () => ({ toast: toasts }));

const { saveFile } = await import("./save-file");

const file = { blob: new Blob(["hello"], { type: "text/csv" }), filename: "leads.csv" };

describe("[APP-016] saveFile", () => {
  beforeEach(() => {
    native.save.mockReset();
    toasts.success.mockReset();
    toasts.error.mockReset();
  });
  afterEach(() => {
    native.isNative = false;
  });

  it("clicks a download link in a browser and never calls the app", () => {
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    saveFile({ blob: file.blob, filename: null }, "fallback.csv");
    expect(click).toHaveBeenCalledOnce();
    expect(native.save).not.toHaveBeenCalled();
    click.mockRestore();
  });

  it("hands the bytes to the Android app and says where the file went", async () => {
    native.isNative = true;
    native.save.mockResolvedValue({ savedTo: "downloads", opened: true });
    saveFile(file, "fallback.csv");
    await vi.waitFor(() => {
      expect(toasts.success).toHaveBeenCalledWith("Saved leads.csv to Downloads");
    });
    expect(native.save).toHaveBeenCalledWith({
      name: "leads.csv",
      mimeType: "text/csv",
      base64: btoa("hello"),
    });
  });

  it("asks for an app update when the installed app has no file saver", async () => {
    native.isNative = true;
    native.save.mockRejectedValue({ code: "UNIMPLEMENTED" });
    saveFile(file, "fallback.csv");
    await vi.waitFor(() => {
      expect(toasts.error).toHaveBeenCalledWith("Update the Polysil Sarthi app to download files.");
    });
  });

  it("says the save failed when the app couldn't write the file", async () => {
    native.isNative = true;
    native.save.mockRejectedValue({ code: "save_failed" });
    saveFile(file, "fallback.csv");
    await vi.waitFor(() => {
      expect(toasts.error).toHaveBeenCalledWith("The file couldn't be saved. Try again.");
    });
  });
});
