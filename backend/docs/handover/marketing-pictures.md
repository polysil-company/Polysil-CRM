# Marketing item pictures: backend ready (FS-100)

Each marketing catalogue item can now have a picture. All changes are additive.

## Upload, replace, remove

Admin-Sales and Marketing (`marketing_material.edit`):

- `PUT /marketing-materials/{id}/image`, multipart, one field `file`. JPEG, PNG or WebP, up to 10 MB. Answers `200 {"data": Material}`. Replaces any earlier picture.
- `DELETE /marketing-materials/{id}/image`. Answers `204`, with or without a picture.
- Both need an `Idempotency-Key`. **Use a new key for each picked file.** The same key with another file answers `409`.

| Error | Show |
|---|---|
| `413 attachment_too_large` | "Up to 10 MB." |
| `422 attachment_type` | the `message`: not a JPEG, PNG or WebP (an iPhone HEIC included), a broken file, or over 40 megapixels |
| `404` | the item is gone, or you may not change it |
| `503 storage_unavailable` | "Pictures cannot be stored right now; try again later." Nothing changed |

## Showing it

Every `Material` (the list, create, patch, upload) now carries:

| Field | Use |
|---|---|
| `image_thumb_url` | the list and the order dialog: at most 400 px, WebP |
| `image_url` | tap to open the full picture |
| `image_expires_at` | when both links stop working (1 hour) |
| `image_updated_at` | when the picture last changed; a cache key |

All four are null when the item has no picture. Show a placeholder.

- The links work in an `<img>` without sign-in. Dealers and field staff get them too.
- **When an `<img>` fails to load, fetch the list again.** Treat `image_expires_at` as a hint: phone clocks drift.
- On a dev box the links are relative paths (`/api/v1/public/files/...`). Load them through your `/api` proxy.
- If the store cannot sign a link, that item's fields are null and the list still loads.

## Question for you

Does the web app set a Content-Security-Policy `img-src`? If so, it must allow the R2 host. This is the first feature that puts R2 links in `<img>` tags.

## Not yet

- The picture on an order's lines (GAP-636). The order dialog reads the catalogue, which has it.
- Converting iPhone HEIC pictures (question 54.1).
