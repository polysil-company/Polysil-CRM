---
date: 2026-12-25
type: feature
title: Attach Word and Excel files to a sales order
dataIds:
  - DOC-002
  - DOC-001
author: Claude
breaking: false
---

## Before

A sales order took photos and PDFs only. A buyer's purchase order often arrives as a Word or an Excel file, and had to be turned into a PDF first.

## Now

- **Attach a file** on a sales order also takes Word (.docx) and Excel (.xlsx), up to 10 MB, and says so.
- They show with their own icon and a **Download** button, on the order and on its lead.
- An old .doc or .xls, or a file such as .xlsm, is refused before sending, with how to save it again. For what only the backend can see, such as macros, a password or a damaged file, its own words show in the dialog.
- Every other record, a dispatch on the order page included, still takes photos and PDFs only.
- On a phone, a long badge in a documents list wraps. It used to run under the Open or Download button.

## Discussion

- The backend's BE-056 (#314) judges the content. The browser's check only saves a wasted upload.
- A .docx or .xlsx is accepted by its extension whatever type the browser names: a PC without Office names none, and another office suite can name its own.
- **Order of release:** the backend first, with its migration (113). An older backend refuses these files.

## Files changed

- `src/features/documents/lib/document-files.ts`: which files each record takes, and the words for the others.
- `src/features/documents/lib/document-refusals.ts`: the backend's words on a sales order.
- `src/features/documents/components/record-documents.tsx`, `api/documents.schemas.ts`: the picker, the line, the icons and the badges.
- `src/mocks/handlers/documents.ts`: the backend's rules.
- `docs/Backend-Tasks.md`, `Docs/Plan.md`, `Docs/Tested-Features.md`, two screenshots.

## Tests

- `document-files.test.ts`: what a sales order and the other records take, by type and by extension.
- `documents.test.ts` and `record-documents.test.tsx`: attach and download, and a file with macros refused with the backend's reason.
- In the browser on mocks, on a phone and a desktop, in light and dark: the order, a dispatch on it and the lead.
