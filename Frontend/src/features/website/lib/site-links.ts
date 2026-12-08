/**
 * SITE-001 · Links a phone can act on: call, WhatsApp, mail. Numbers are stored as the admin
 * typed them ("+91 90332 10996"); the links need digits only.
 */

function digitsOf(number: string): string {
  return number.replace(/[^\d+]/g, "");
}

/** `tel:+919033210996`: opens the dialler. */
export function telHref(number: string): string {
  return `tel:${digitsOf(number)}`;
}

/** `https://wa.me/919033210996`: opens a WhatsApp chat (wa.me wants no plus sign). */
export function whatsappHref(number: string): string {
  return `https://wa.me/${digitsOf(number).replace(/^\+/, "")}`;
}

export function mailHref(email: string): string {
  return `mailto:${email}`;
}

/** Only web links are followed from the website: never `javascript:` or `data:`. */
export function isWebUrl(value: string | null): value is string {
  if (value === null) return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:";
  } catch {
    return false;
  }
}
