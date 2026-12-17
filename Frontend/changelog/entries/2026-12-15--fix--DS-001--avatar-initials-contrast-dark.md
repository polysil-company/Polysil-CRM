---
date: 2026-12-15
type: fix
title: Avatar initials meet 4.5:1 on hovered rows in dark mode
dataIds:
  - DS-001
author: Claude
breaking: false
---

## Before

In dark mode, a colleague's initials in **New message** and **New group** fell to 4.13:1 when their row was hovered, below WCAG AA's 4.5:1 (axe: `#97989b` on `#363739`). It was found with group chats (#133) and listed in `plan-13oct-2026.md`.

The avatar's fill (`bg-muted`) is translucent. On a dialog it stacks over the popover and the row's hover fill (`bg-accent`), so it gets lighter, while the initials kept the muted text grey.

## Now

- An avatar's initials use a new token, `text-avatar-foreground`.
  - **Light mode:** the same grey as muted text, so nothing changes.
  - **Dark mode:** a lighter grey (80% L), which passes 4.5:1 on hovered and pressed rows.
- Every avatar in the app gets it, through the `Avatar` component.

## Discussion

- **Rejected: lightening `--muted-foreground` in dark mode.** It would change every piece of secondary text, and it still fails on a pressed row (`bg-accent-strong`), where three translucent fills stack.
- **Rejected: an opaque avatar fill.** It would stand out as a solid disc on cards and rows. The translucent fill is what lets the avatar sit quietly on any surface.

## Files changed

- `src/styles/tokens.css` — `--avatar-foreground` in light and dark, and `--color-avatar-foreground`.
- `src/components/ui/avatar.tsx` — initials use `text-avatar-foreground`.
- `Docs/Design-System.md` — the token in the colour table.
- `Docs/plan-13oct-2026.md` — the polish item ticked.
- `Docs/screenshots/messages-notifications/new-message-hover-desktop-dark.jpg`, `new-group-hover-desktop-dark.jpg` — the hovered rows in dark mode.

## Tests

- **By hand:** axe-core's `color-contrast` rule run in a browser on both dialogs with the first row hovered, in dark and light. There were 2 violations before (4.13:1) and 0 after.
- `src/components/ui/avatar.stories.tsx` passes the Storybook accessibility run.
- jsdom can't compute contrast, so no unit test covers it. A colour change to the token is the regression to watch, and the story's axe check runs on every change.
