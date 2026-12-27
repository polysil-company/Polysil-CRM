---
date: 2026-12-27
type: fix
title: Links styled as outline buttons show their border
dataIds:
  - DS-001
author: Claude
breaking: false
---

## Before

A link styled as an outline button had no border, while a real button beside it had one. About 40 links were affected, for example **Call**, **WhatsApp** and **New quotation** on a lead, **Edit** on a dealer, **Raise a complaint** on an order and **Back to all leads**.

## Now

Every such link shows its border. Sizes and all other button styles are as before.

## Discussion

- The shared button classes set a transparent border, and the outline style added a visible one. `Button` settles that clash with `cn`; a link styled with `buttonVariants(...)` got both classes, and the transparent one won.
- The fix is in the button styles, not in each link: every variant now names its own border colour. New links are right without anything to remember.
- Two links that worked around it with `cn(...)` no longer need to.

## Files changed

- `src/components/ui/button-variants.ts`: the border colour moves from the shared classes to each variant.
- `quotation-builder-pages.tsx`, `application-actions.tsx`: the workaround removed.
- `docs/Backend-Tasks.md`: the subsidy for Maharashtra and Madhya Pradesh is out of scope, as the client has no data for it.

## Tests

- `button-variants.test.ts`: each variant has one border colour, and only the outline's is visible.
- `button.stories.tsx`: a Links story that checks the colours in a real browser.
- In the browser on mocks, on a phone and a desktop, in light and dark: the outline links on a lead, a dealer, an order, the org chart and a not-found page.
