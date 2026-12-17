# The website's content: backend ready (FS-097)

BE-049. The Website tab, the public front page and the signed-in website now have real endpoints, as `website.schemas.ts` expects. Remove `websiteHandlers` from `unbuiltHandlers`.

## Pictures and files

`POST /website/media` (multipart `file`, `purpose` `image` | `file`, `Idempotency-Key`):

| Purpose | Accepted, by content | Largest |
|---|---|---|
| `image` | JPEG, PNG, WebP, up to 40 megapixels | 8 MB |
| `file` | PDF, JPEG, PNG, WebP | 20 MB |

- `201` the media. The same bytes again: `200` with the earlier media.
- `413 file_too_large`, `415 unsupported_type`, `503 storage_unavailable`.
- `width` and `height` are as the picture is shown (a phone photo's rotation applied).
- **`url` is `https://<site>/api/v1/public/media/{id}`.** It never changes. It redirects to the file (a link valid an hour) and is cached 50 minutes. It works without sign-in, for every upload, so the tab can preview a picture before it is saved and show pictures on hidden items.

What to set on your side:
- `SITE_MEDIA_ORIGIN` / `NEXT_PUBLIC_SITE_MEDIA_ORIGIN`: the site's own origin.
- **Check that Next's image optimiser follows the redirect.** If it checks `remotePatterns` on the redirect target, add the R2 host. The frontend container must reach the site's public address.
- **`images.minimumCacheTTL` at 3000 or less.** Next's default keeps a resized copy for 4 hours, so a hidden picture would stay on the website that long.
- **`og:image` through the optimiser** (`/_next/image?url=…&w=1200&q=75`). WhatsApp drops a preview picture over about 300 KB.

## Items and settings

As the mock:
- `POST /website/items`, `PATCH /website/items/{id}`, `DELETE /website/items/{id}` (`204`), `PUT /website/items/order` (every live item of the kind, hidden included, each once).
- `PATCH /website/settings`: send `contact` and `seo` whole; `hero_image_id` and `seo.share_image_id` must be pictures; `null` removes.

Errors:
- `422 validation_error` with `fields`: `title`, `subtitle`, `body`, `url`, `group_id`, `media_ids`, `lists`, or a settings field (`hero_image_id`, `seo.share_image_id`). **`group_required` and `media_count` in `website.api.ts`'s comments are not codes:** they arrive as the `group_id` and `media_ids` fields.
- `404 not_found` for a deleted item.
- `409 group_has_members` (hidden members count), `409 order_out_of_date`.
- Fields a kind does not use are cleared, not refused, as the mock does.
- In `contact` and `seo`, a blank optional field is stored as `null`, as the mock does.

## Reads

| Endpoint | Who | Notes |
|---|---|---|
| `GET /website/content` | `website` view (Admin) | settings and every item, hidden included |
| `GET /public/site` | no token | `Cache-Control: public, max-age=60` |
| `GET /portal/site` | anyone signed in | staff and dealers too; a farmer only while the portal is on (`403 portal_off`). A member of a hidden team group is left out |

## New requests from the website (changes FS-096's contract)

`POST /portal/enquiries` `product_ids` are now **website `product` item ids** from `GET /portal/site`, not catalogue ids. A hidden or deleted product is left out; the request still goes through.

## Permission

New module `website` (view, create, edit, delete), given to Admin. Other roles get it from the role editor.
