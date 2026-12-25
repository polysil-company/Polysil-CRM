import { describe, expect, it } from "vitest";

import type { SiteMedia } from "@/features/website/api/website.schemas";
import { sectionOf } from "@/features/website/lib/site-sections";

import { draftOf, requestOf, validateDraft } from "./site-item-editor";

const pdf: SiteMedia = {
  id: "media-1",
  url: "https://cdn.example/brochure.pdf",
  kind: "file",
  contentType: "application/pdf",
  name: "brochure.pdf",
  sizeBytes: 120_000,
  width: null,
  height: null,
  alt: null,
};

describe("[SITE-009] The website item editor's rules", () => {
  it("asks for a product's name and nothing else", () => {
    const product = sectionOf("product");
    expect(validateDraft(product, draftOf(null))).toEqual({ title: "Enter the product name." });
    expect(validateDraft(product, { ...draftOf(null), title: "HDPE pipes" })).toEqual({});
  });

  it("refuses text over a field's limit", () => {
    const product = sectionOf("product");
    const errors = validateDraft(product, { ...draftOf(null), title: "x".repeat(121) });
    expect(errors.title).toBe("Keep it under 120 characters.");
  });

  it("needs a download's category and file", () => {
    const download = sectionOf("download");
    const errors = validateDraft(download, { ...draftOf(null), title: "Brochure" });
    expect(errors.subtitle).toMatch(/^Choose the /);
    expect(errors.media).toBe("Add the file.");
    expect(
      validateDraft(download, {
        ...draftOf(null),
        title: "Brochure",
        subtitle: "brochure",
        media: [pdf],
      }),
    ).toEqual({});
  });

  it("needs a team member's group, and a social link that is a web address", () => {
    expect(
      validateDraft(sectionOf("team_member"), { ...draftOf(null), title: "Asha" }).groupId,
    ).toBe("Choose the team group.");
    const social = validateDraft(sectionOf("social"), {
      ...draftOf(null),
      title: "YouTube",
      subtitle: "youtube",
      url: "javascript:alert(1)",
    });
    expect(social.url).toBe("Enter a full link starting with https://");
  });

  it("sends a product's lists one entry per line, trimmed, without blank lines", () => {
    const body = requestOf(sectionOf("product"), {
      ...draftOf(null),
      title: "  Inline drip lateral ",
      subtitle: "",
      lists: { sizes: "12 mm\n\n 16 mm ", features: "", benefits: "Saves water", advantages: "" },
      onFrontPage: true,
    });
    expect(body).toMatchObject({
      kind: "product",
      title: "Inline drip lateral",
      subtitle: null,
      lists: { sizes: ["12 mm", "16 mm"], features: [], benefits: ["Saves water"], advantages: [] },
      on_front_page: true,
    });
  });

  it("drops what a section doesn't have, even if the draft holds it", () => {
    const body = requestOf(sectionOf("core_value"), {
      ...draftOf(null),
      title: "Honesty",
      url: "https://example.com",
      groupId: "group-1",
      lists: { sizes: "12 mm", features: "", benefits: "", advantages: "" },
      onFrontPage: true,
    });
    expect(body.url).toBeNull();
    expect(body.group_id).toBeNull();
    expect(body.lists.sizes).toEqual([]);
    expect(body.on_front_page).toBe(false);
  });
});
