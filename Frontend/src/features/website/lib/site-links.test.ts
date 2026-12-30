import { describe, expect, it } from "vitest";

import { isWebUrl, mailHref, telHref, whatsappHref } from "./site-links";

describe("[SITE-001] site links", () => {
  it("dials and chats with the digits of a number as typed", () => {
    expect(telHref("+91 90332 10996")).toBe("tel:+919033210996");
    expect(whatsappHref("+91 90332-10996")).toBe("https://wa.me/919033210996");
    expect(mailHref("info@polysilirrigation.com")).toBe("mailto:info@polysilirrigation.com");
  });

  it("follows web links only", () => {
    expect(isWebUrl("https://www.youtube.com/@polysil")).toBe(true);
    expect(isWebUrl("javascript:alert(1)")).toBe(false);
    expect(isWebUrl("data:text/html,hi")).toBe(false);
    expect(isWebUrl("not a url")).toBe(false);
    expect(isWebUrl(null)).toBe(false);
  });
});
