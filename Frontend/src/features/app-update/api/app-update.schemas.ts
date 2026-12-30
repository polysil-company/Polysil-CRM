import { z } from "zod";

/**
 * APP-017 · The Android app's latest release (BE-048, `GET /app/android/latest`). The release
 * workflow publishes each APK with its checksum and whether it is required; the backend answers
 * the newest for its own site and the oldest version still allowed.
 */
const releaseWireSchema = z.object({
  version_code: z.number().int().positive(),
  version_name: z.string().min(1),
  apk_url: z.url({ protocol: /^https$/ }),
  sha256: z.string().regex(/^[0-9a-fA-F]{64}$/),
  size_bytes: z.number().int().positive(),
  notes: z.string().nullable(),
  published_at: z.iso.datetime({ offset: true }),
  /** Below this, the app may not be used until it updates. 0 when no release is required. */
  min_version_code: z.number().int().nonnegative(),
});
export type ReleaseWire = z.input<typeof releaseWireSchema>;

export interface LatestRelease {
  readonly versionCode: number;
  readonly versionName: string;
  readonly apkUrl: string;
  readonly sha256: string;
  readonly sizeBytes: number;
  readonly notes: string | null;
  readonly publishedAt: string;
  readonly minVersionCode: number;
}

/** No release for this site yet answers `{ data: null }`. */
export const latestReleaseResponseSchema = z
  .object({ data: releaseWireSchema.nullable() })
  .transform(({ data }): LatestRelease | null =>
    data === null
      ? null
      : {
          versionCode: data.version_code,
          versionName: data.version_name,
          apkUrl: data.apk_url,
          sha256: data.sha256,
          sizeBytes: data.size_bytes,
          notes: data.notes,
          publishedAt: data.published_at,
          minVersionCode: data.min_version_code,
        },
  );
