import { z } from "zod";

/**
 * Public (browser-visible) environment variables, validated once at startup.
 *
 * `NEXT_PUBLIC_*` values are inlined into the bundle at BUILD time, so each
 * environment (feature preview, staging, production) needs its own build.
 * Each variable must be referenced statically below — `process.env[name]`
 * lookups are not inlined by Next.js.
 *
 * Invalid configuration throws during `next build`, so a misconfigured
 * staging or production build never ships. See Docs/Environments.md.
 */

export const APP_ENVS = ["development", "feature", "staging", "production"] as const;
export type AppEnv = (typeof APP_ENVS)[number];

/**
 * enabled  — every endpoint is mocked (local work, feature previews, tests).
 * partial  — only what the backend does not serve yet is mocked; everything else, sign-in
 *            included, goes to the real API through API_PROXY_TARGET (e.g. the shared dev API).
 *            The list lives in `unbuiltHandlers`, src/mocks/handlers/index.ts.
 * disabled — nothing is mocked.
 */
export const API_MOCKING_MODES = ["enabled", "partial", "disabled"] as const;
export type ApiMockingMode = (typeof API_MOCKING_MODES)[number];

/**
 * Same origin by default: next.config.ts rewrites /api/v1 to the backend. The
 * backend sends no CORS headers and scopes its refresh cookie to /api/v1/auth,
 * so the browser must reach it through the app's own origin.
 */
const DEFAULT_API_BASE_URL = "/api/v1";

/** Treats an empty string (`FOO=` in a .env file) as "not set". */
function emptyToUndefined(value: unknown): unknown {
  return value === "" ? undefined : value;
}

/** Accepts an absolute URL (`https://api.example.com/v1`) or a same-origin path (`/api/v1`). */
/**
 * APP-007 · The release's menu: nav item ids, comma-separated (`dashboard,leads,quotations`).
 * Set by the deploy script for a client's box, so only the released screens show and open,
 * whatever a role's permissions allow. Unset or empty: every screen the permissions allow.
 */
const navOnlySchema = z
  .string()
  .transform((value) =>
    value
      .split(",")
      .map((id) => id.trim())
      .filter((id) => id !== ""),
  )
  .refine((ids) => ids.every((id) => /^[a-z][a-z0-9-]*$/.test(id)), {
    message: "must be nav item ids separated by commas, like dashboard,leads,quotations",
  });

const apiBaseUrlSchema = z
  .string()
  .refine((value) => value.startsWith("/") || URL.canParse(value), {
    message: "must be an absolute URL or a path starting with /",
  })
  .transform((value) => value.replace(/\/+$/, ""));

/**
 * SITE-001 · Where the website's uploaded pictures are served from (BE-049), e.g.
 * `https://media.polysil.in`. Pictures from there go through Next.js's image optimiser (AVIF and
 * WebP at the right width for each phone); next.config.ts allows the same origin. Unset: pictures
 * are shown as uploaded.
 */
const siteMediaOriginSchema = z
  .url({ protocol: /^https?$/ })
  .transform((value) => new URL(value).origin);

export const clientEnvSchema = z
  .object({
    NEXT_PUBLIC_APP_ENV: z.preprocess(emptyToUndefined, z.enum(APP_ENVS).default("development")),
    NEXT_PUBLIC_API_BASE_URL: z.preprocess(emptyToUndefined, apiBaseUrlSchema.optional()),
    NEXT_PUBLIC_API_MOCKING: z.preprocess(emptyToUndefined, z.enum(API_MOCKING_MODES).optional()),
    NEXT_PUBLIC_RELEASE: z.preprocess(emptyToUndefined, z.string().default("local")),
    NEXT_PUBLIC_NAV_ONLY: z.preprocess(emptyToUndefined, navOnlySchema.optional()),
    NEXT_PUBLIC_SITE_MEDIA_ORIGIN: z.preprocess(emptyToUndefined, siteMediaOriginSchema.optional()),
  })
  .superRefine((env, ctx) => {
    const isDeployed =
      env.NEXT_PUBLIC_APP_ENV === "staging" || env.NEXT_PUBLIC_APP_ENV === "production";

    const mocking = env.NEXT_PUBLIC_API_MOCKING;
    if (isDeployed && mocking !== undefined && mocking !== "disabled") {
      ctx.addIssue({
        code: "custom",
        path: ["NEXT_PUBLIC_API_MOCKING"],
        message: `mocking must be disabled in ${env.NEXT_PUBLIC_APP_ENV}`,
      });
    }

    if (isDeployed && env.NEXT_PUBLIC_API_BASE_URL === undefined) {
      ctx.addIssue({
        code: "custom",
        path: ["NEXT_PUBLIC_API_BASE_URL"],
        message: `required in ${env.NEXT_PUBLIC_APP_ENV}`,
      });
    }
  })
  .transform((env) => {
    // Mocks default ON only for local development and feature previews.
    const apiMocking: ApiMockingMode =
      env.NEXT_PUBLIC_API_MOCKING ??
      (env.NEXT_PUBLIC_APP_ENV === "development" || env.NEXT_PUBLIC_APP_ENV === "feature"
        ? "enabled"
        : "disabled");
    return {
      appEnv: env.NEXT_PUBLIC_APP_ENV,
      apiBaseUrl: env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_API_BASE_URL,
      apiMocking,
      release: env.NEXT_PUBLIC_RELEASE,
      navOnly:
        env.NEXT_PUBLIC_NAV_ONLY === undefined || env.NEXT_PUBLIC_NAV_ONLY.length === 0
          ? null
          : env.NEXT_PUBLIC_NAV_ONLY,
      siteMediaOrigin: env.NEXT_PUBLIC_SITE_MEDIA_ORIGIN ?? null,
    };
  });

export type ClientEnv = z.output<typeof clientEnvSchema>;

/** Parses raw values; exported for tests. */
export function parseClientEnv(raw: Record<string, string | undefined>): ClientEnv {
  const result = clientEnvSchema.safeParse(raw);
  if (!result.success) {
    throw new Error(`Invalid public environment variables:\n${z.prettifyError(result.error)}`);
  }
  return result.data;
}

export const clientEnv: ClientEnv = parseClientEnv({
  NEXT_PUBLIC_APP_ENV: process.env.NEXT_PUBLIC_APP_ENV,
  NEXT_PUBLIC_API_BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL,
  NEXT_PUBLIC_API_MOCKING: process.env.NEXT_PUBLIC_API_MOCKING,
  NEXT_PUBLIC_RELEASE: process.env.NEXT_PUBLIC_RELEASE,
  NEXT_PUBLIC_NAV_ONLY: process.env.NEXT_PUBLIC_NAV_ONLY,
  NEXT_PUBLIC_SITE_MEDIA_ORIGIN: process.env.NEXT_PUBLIC_SITE_MEDIA_ORIGIN,
});
