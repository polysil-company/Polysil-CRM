import { describe, expect, it } from "vitest";

import type { SiteMedia } from "@/features/website/api/website.schemas";
import { IMAGE_SHAPES } from "@/features/website/lib/site-sections";

import { fileRefusal, shapeMismatch } from "./media-field";

function image(width: number | null, height: number | null): SiteMedia {
  return {
    id: "media-1",
    url: "https://cdn.example/a.jpg",
    kind: "image",
    contentType: "image/jpeg",
    name: "a.jpg",
    sizeBytes: 1000,
    width,
    height,
    alt: null,
  };
}

function fileOf(name: string, type: string, bytes: number): File {
  return new File([new Uint8Array(bytes)], name, { type });
}

describe("[SITE-011] Website picture checks", () => {
  it("warns only when a picture is clearly another shape", () => {
    const portrait = IMAGE_SHAPES.portrait.ratio;
    expect(shapeMismatch(image(1200, 1600), portrait)).toBe(false);
    // 4% off 3:4: close enough.
    expect(shapeMismatch(image(1248, 1600), portrait)).toBe(false);
    expect(shapeMismatch(image(1600, 1200), portrait)).toBe(true);
    expect(shapeMismatch(image(null, 1200), portrait)).toBeNull();
  });

  it("refuses the wrong kind of file and files over the limit, before uploading", () => {
    expect(fileRefusal(fileOf("a.jpg", "image/jpeg", 10), "image")).toBeNull();
    expect(fileRefusal(fileOf("a.pdf", "application/pdf", 10), "image")).toMatch(
      /^a\.pdf isn't a JPEG/,
    );
    expect(fileRefusal(fileOf("a.pdf", "application/pdf", 10), "file")).toBeNull();
    expect(fileRefusal(fileOf("big.jpg", "image/jpeg", 8 * 1024 * 1024 + 1), "image")).toMatch(
      /^big\.jpg is .+; the most is/,
    );
  });
});
