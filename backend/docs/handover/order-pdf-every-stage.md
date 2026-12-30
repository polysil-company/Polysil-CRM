# Order PDF at every stage: backend ready (FS-095)

Client list item 12. An order has a PDF at every stage, not only once approved.

| Order status | `GET /orders/{id}/pdf` |
|---|---|
| `draft` | made now, every page marked **"Draft. Not an approved order."** |
| `submitted` | made now, every page marked **"Pending approval. Not an approved order."** |
| `approved` and later | the stored copy, as today (driven by `pdf_state`) |
| `cancelled` | `409 order_cancelled`, as today |

Same endpoint, same query (`copy=customer|internal`), same response (`url`, `expires_at`, `filename`). Open the `url` in a new tab, as today.

## What to change in the screens

1. **Show "Download PDF" at `draft` and `submitted`.** Key on `status`, not `pdf_state`: `pdf_state` stays `none` until approval.
   - Labels: "Download draft PDF" (draft), "Download PDF (pending approval)" (submitted).
2. **Staff: "Download internal copy" at every stage too** (`?copy=internal`). It carries the order remarks and every approval round so far: who decided, when, and the remark. Steps not yet decided show "Waiting".
3. **Dealers:** the customer copy of their own orders at every stage. `?copy=internal` is `403`, as today.
4. **New errors, draft and pending only:**
   - `503 busy`: "Busy making other PDFs. Try again in a moment." Let them retry.
   - `503 pdf_unavailable`: the server cannot make PDFs right now.
   - `409 storage_unavailable`: as today.
5. **Before:** a draft or pending order answered `404`. A screen that hid the button on `404` now gets a link.

## Filenames

- `SO-GJ-2026-27-00007-pending.pdf`, `SO-GJ-2026-27-00007-draft.pdf` (a returned or amended draft keeps its number).
- `order-draft-1a2b3c4d.pdf` for a draft never submitted (no number yet).
- `-internal` before `.pdf` for the internal copy.

## What the draft page shows

- The heading is "Draft order" (with the number if it has one) or "Sales order <no>, pending approval". There is no "Approved" date.
- The seller is the one the order screen shows: for a draft, today's seller GSTIN for the order. A submitted order uses its own record.
- The figures are the order's saved figures. Printing never re-prices.
