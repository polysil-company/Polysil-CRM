---
date: 2026-12-25
type: docs
title: Word and Excel files are checked on the test box
dataIds:
  - DOC-002
  - DOC-001
  - SITE-001
author: Claude
breaking: false
---

## Before

The records said that Word and Excel files on a sales order (BE-056) were checked on mocks only, and nothing about uploaded website pictures on production.

## Now

- BE-056 is recorded as checked on the test box on 25 December, by the backend.
- BE-049 records that uploaded pictures load on production at full size, and what is left for the smaller ones: `NEXT_PUBLIC_SITE_MEDIA_ORIGIN` in the build files.

## Discussion

- Records only. No screen changes.

## Files changed

- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`.

## Tests

- None needed: no code changed. The results are the backend's, from the test box and production.
