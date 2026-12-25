# Dealer stock and invoices: backend ready (BE-046)

The backend for **My stock**, **My invoices** and the partner page's **Stock and invoices** card is built to BE-046's shapes. The generated contract is in `backend/docs/api/partner-stock.md`. This note lists only what you need to change in the screens on #273.

## Endpoints

| Method and path | Who |
|---|---|
| `GET /partner-stock` | `partner_stock` view |
| `GET /partner-stock/movements` | `partner_stock` view |
| `POST /partner-stock/movements` | the partner's own users (`partner_stock` create) |
| `GET /partner-invoices` | `partner_invoices` view |
| `POST /partner-invoices` | the partner's own users |
| `POST /partner-invoices/{id}/void` | the partner's own users |
| `GET .../export` on each of the three lists | as the list; `format=xlsx` or `csv` |
| `POST /documents` with `record_type=partner_invoice` | the invoice's own partner users, while the invoice is active |

Every POST needs an `Idempotency-Key`.

## Differences from BE-046

1. **A switched-off product.** `409 product_inactive` comes only when stock goes **in** (a positive adjustment). A sale, or a negative adjustment, of a switched-off product is allowed, so a dealer can sell off what it holds.
2. **Which dispatches fill a dealer's stock.** Only a commercial or industrial order the dealer bought: the order has `partner_id` and no `lead_id`. These write nothing:
   - a farmer's order that only names the dealer;
   - a complaint replacement;
   - a free sample or an export.

   This waits on the client (question 46.1). Your screens need no change for it.
3. **Signs.**
   - A `sale` is sent **positive**: how many went out.
   - An `adjustment` is sent signed.
   - Every `qty` you read back is the stored, signed figure. A sale of 250 reads `"-250"`, in the POST response and in the movements list.
4. **Codes and fields.** The line is named in `error.fields`, 0-based:

   | `error.code` | Field key | When |
   |---|---|---|
   | `negative_stock` (409) | `lines.N.qty` | below zero |
   | `product_inactive` (409) | `lines.N.product_id` | stock going in on a switched-off product |
   | `qty_precision` (422) | `lines.N.qty` | too many decimals for the unit |
   | `validation_error` (422) | `lines.N.qty` | a quantity of 0, or a sale below 0 |
   | `validation_error` (422) | `lines.N.product_id` | a product given twice |

5. **Retry a 409 with a new key.** A refusal is stored against its `Idempotency-Key`, so the same key replays the same 409. After `negative_stock`, for example once a dispatch has arrived, send a new key.
6. **Invoice files.**
   - Only `doc_type` `invoice` or `other` is accepted on an invoice. Anything else is `422` on `doc_type`.
   - After a void, adding or removing a file is `409 record_closed`.
   - Any user of the same dealer can remove a file, not only the person who uploaded it.
7. **Movements carry `uom`.** This is the unit when the movement was written. The stock list's `uom` is the product's unit today.
8. **Staff must send `partner_id`** on all three lists and their exports. Without it they get `422` on `partner_id`. A partner user may leave it out to get its own.

## Who sees what

| Who | Reads | Writes |
|---|---|---|
| The partner's own users | its own books | yes |
| Its distributor | its dealers' and sub-dealers' books | no; a distributor's POST writes the distributor's own books |
| Staff who can see the partner (field officer, managers, admin, MD, Accounts) | the partner's books | no |
| Anyone else | nothing; a `404` on another partner | no |

## Menu

`dealer-stock` and `dealer-invoices` are added to the released menu. They appear with the next deploy.

## A small ask on the Opening form

When a dealer types its opening balance, show the current on-hand figure beside each product. Stock from dispatches made after the release is already counted, so the dealer should type only the difference.
