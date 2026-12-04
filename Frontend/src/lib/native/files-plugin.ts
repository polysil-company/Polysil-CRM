import { registerPlugin } from "@capacitor/core";

/**
 * APP-016 · The Android app's file saver (`mobile/android/…/files/FilesPlugin.kt`). Android's web
 * view ignores a `blob:` link with `download`, so inside the app `saveFile` hands the bytes here.
 * The answer is `unknown` until `saveFile` checks it. Not called in a browser.
 */
export interface PolysilFilesPlugin {
  save(options: {
    readonly name: string;
    readonly mimeType: string;
    /** The file's bytes, base64 without the `data:` prefix. */
    readonly base64: string;
  }): Promise<unknown>;
}

export const PolysilFiles = registerPlugin<PolysilFilesPlugin>("PolysilFiles");
