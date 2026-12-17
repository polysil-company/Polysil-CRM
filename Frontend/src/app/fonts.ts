import { Archivo, Geist, Geist_Mono } from "next/font/google";

/**
 * Typeface: Geist (UI) + Geist Mono (IDs, references, codes).
 * Self-hosted by next/font at build time — no runtime requests to Google.
 * `latin-ext` carries the ₹ (U+20B9) glyph range.
 * Changing the typeface: edit this file and --font-sans/--font-mono in tokens.css.
 */
const sans = Geist({
  subsets: ["latin", "latin-ext"],
  variable: "--font-geist-sans",
  display: "swap",
});

const mono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-geist-mono",
  display: "swap",
});

export const fontVariables = `${sans.variable} ${mono.variable}`;

/**
 * SITE-001 · Archivo, the website's display face: a firm grotesk with a width axis, set
 * semi-expanded for headings (`font-display font-stretch-semi-expanded`), like the lettering on an
 * engineering drawing. Headings only; body text stays Geist, so the site and the CRM read as one
 * brand. Loaded by the website's layouts only, so the CRM never downloads it.
 */
const display = Archivo({
  subsets: ["latin", "latin-ext"],
  axes: ["wdth"],
  variable: "--font-archivo",
  display: "swap",
});

export const displayFontVariable = display.variable;
