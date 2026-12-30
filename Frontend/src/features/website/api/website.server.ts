import { cache } from "react";

import { readPublicOnServer } from "@/lib/api/server-read";
import { createLogger } from "@/lib/logger";

import { publicSiteResponseSchema, type PublicSite } from "./website.schemas";

const log = createLogger({ file: "features/website/api/website.server.ts", dataId: "SITE-001" });

/** The backend's answer is reused for this long before the server reads it again. */
const PUBLIC_SITE_REVALIDATE_SECONDS = 300;

/**
 * SITE-001 · The front page's content, read while the page renders on the server, so search
 * engines get the real words in the HTML. Null when the backend can't be reached; the page then
 * shows its built-in content and the browser reads again. `cache` shares one read between the
 * page and its metadata.
 */
export const readPublicSiteOnServer = cache((): Promise<PublicSite | null> =>
  readPublicOnServer({
    dataId: "SITE-001",
    logger: log,
    fn: "readPublicSiteOnServer",
    path: "/public/site",
    schema: publicSiteResponseSchema,
    revalidateSeconds: PUBLIC_SITE_REVALIDATE_SECONDS,
  }),
);
