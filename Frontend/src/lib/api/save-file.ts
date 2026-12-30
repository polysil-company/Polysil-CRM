import { toast } from "sonner";
import { z } from "zod";

import { APP_NAME } from "@/lib/brand";
import { createLogger } from "@/lib/logger";
import { PolysilFiles } from "@/lib/native/files-plugin";
import { isNativeApp } from "@/lib/native/tracking-plugin";

import type { DownloadedFile } from "./client";

const log = createLogger({ file: "lib/api/save-file.ts", dataId: "APP-016" });

/** How long the object URL lives after the click: long enough for every browser to start saving. */
const REVOKE_AFTER_MS = 30_000;

const savedSchema = z.object({
  savedTo: z.enum(["downloads", "app"]),
  opened: z.boolean(),
});

/** Capacitor's code when the installed app predates the plugin (0.1.3 and older). */
const errorCodeSchema = z.object({ code: z.string() });

/**
 * Saves a downloaded file the way a browser saves a link with `download`: the backend's name
 * when it gave one, otherwise `fallbackName`. In a browser the file goes to Downloads.
 *
 * Inside the Android app (APP-016) the web view ignores that link, so the file goes to the app,
 * which saves it to Downloads/Polysil and opens it; a toast says what happened, since the
 * caller's own success state only says the download finished.
 */
export function saveFile(file: DownloadedFile, fallbackName: string): void {
  const name = file.filename ?? fallbackName;
  if (isNativeApp()) {
    void saveInApp(file.blob, name);
    return;
  }
  const url = URL.createObjectURL(file.blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => {
    URL.revokeObjectURL(url);
  }, REVOKE_AFTER_MS);
}

/** The bytes as base64, without the `data:…;base64,` prefix. */
async function toBase64(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = "";
  const chunk = 0x8000;
  for (let start = 0; start < bytes.length; start += chunk) {
    binary += String.fromCharCode(...bytes.subarray(start, start + chunk));
  }
  return btoa(binary);
}

async function saveInApp(blob: Blob, name: string): Promise<void> {
  try {
    const answer = await PolysilFiles.save({
      name,
      mimeType: blob.type || "application/octet-stream",
      base64: await toBase64(blob),
    });
    const saved = savedSchema.safeParse(answer);
    log.info("saveInApp", "file saved in the app", {
      context: { savedTo: saved.success ? saved.data.savedTo : "unknown" },
    });
    toast.success(`Saved ${name} to Downloads`);
  } catch (error: unknown) {
    const code = errorCodeSchema.safeParse(error);
    if (code.success && code.data.code === "UNIMPLEMENTED") {
      log.warn("saveInApp", "the installed app can't save files: an update is needed");
      toast.error(`Update the ${APP_NAME} app to download files.`);
      return;
    }
    log.error("saveInApp", "the app couldn't save the file", { error });
    toast.error("The file couldn't be saved. Try again.");
  }
}
