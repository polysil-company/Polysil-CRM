import type { z } from "zod";

import type { DataId } from "@/lib/data-ids";
import { clientEnv } from "@/lib/env/client";
import type { Logger } from "@/lib/logger";

import { createRequestId } from "./request-id";
import type { ApiPath } from "./url";

/** Where the backend listens in local development, as in next.config.ts. */
const DEFAULT_API_ORIGIN = "http://127.0.0.1:8000";

/** A server render waits this long for the backend before it falls back. */
const SERVER_READ_TIMEOUT_MS = 4_000;

export interface ServerReadRequest<TSchema extends z.ZodType> {
  readonly dataId: DataId;
  readonly logger: Logger;
  readonly fn: string;
  /** A `/public` path: the server holds no one's session, so nothing else can be read. */
  readonly path: `/public/${string}`;
  readonly schema: TSchema;
  /** How long Next.js may serve the cached answer before it reads again (ISR). */
  readonly revalidateSeconds: number;
}

/**
 * SITE-001 · Reads a **public** backend endpoint while a page renders on the server, so search
 * engines and a first visit get real content in the HTML instead of a skeleton.
 *
 * The one other place besides `apiRequest` that calls the backend. It stays deliberately small:
 *  - only `/public` paths, with no token, cookie or user data of any kind;
 *  - the answer is validated against `schema`, like every `apiRequest` response;
 *  - it never throws: offline, a timeout, an error status or a contract break all give `null`,
 *    and the page falls back to its built-in content while the browser reads again;
 *  - with the mock backend (`NEXT_PUBLIC_API_MOCKING=enabled`) there is no backend to read, so it
 *    returns `null` at once and the browser's mocks answer.
 *
 * Reaches the backend directly at `API_PROXY_TARGET` (the server can't use the browser's
 * same-origin `/api/v1` rewrite), with Next.js's data cache for `revalidateSeconds`.
 */
export async function readPublicOnServer<TSchema extends z.ZodType>(
  request: ServerReadRequest<TSchema>,
): Promise<z.output<TSchema> | null> {
  if (typeof window !== "undefined" || clientEnv.apiMocking === "enabled") {
    return null;
  }
  const origin = (process.env.API_PROXY_TARGET?.trim() ?? "") || DEFAULT_API_ORIGIN;
  const path: ApiPath = request.path;
  const url = `${origin.replace(/\/+$/, "")}/api/v1${path}`;
  const requestId = createRequestId();
  const startedAt = Date.now();

  try {
    const response = await fetch(url, {
      headers: {
        accept: "application/json",
        "x-request-id": requestId,
        "x-data-id": request.dataId,
      },
      signal: AbortSignal.timeout(SERVER_READ_TIMEOUT_MS),
      next: { revalidate: request.revalidateSeconds },
    });
    if (!response.ok) {
      request.logger.warn(request.fn, "Server read failed; the page falls back", {
        requestId,
        request: { path },
        response: { status: response.status },
        durationMs: Date.now() - startedAt,
      });
      return null;
    }
    const parsed = request.schema.safeParse(await response.json());
    if (!parsed.success) {
      request.logger.error(request.fn, "Server read broke the contract; the page falls back", {
        requestId,
        request: { path },
        context: { issues: parsed.error.issues.length },
      });
      return null;
    }
    request.logger.info(request.fn, "Server read", {
      requestId,
      request: { path },
      durationMs: Date.now() - startedAt,
    });
    return parsed.data;
  } catch (error) {
    request.logger.warn(request.fn, "Backend unreachable from the server; the page falls back", {
      requestId,
      request: { path },
      error,
      durationMs: Date.now() - startedAt,
    });
    return null;
  }
}
