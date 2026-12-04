# Stock import from Excel: backend ready

Client list item 10: "Import from Excel in stock". It loads **Polysil's own warehouse stock** (the Stock screens), not a dealer's. The generated contract is in `backend/docs/api/imports.md`.

It is the same import as partners, prices and products, with `kind=stock`: upload, match, check, save. Reuse that screen. The differences are below.

## Who

`stock.create`: Dispatch, admin, MD. Staff only. Show an "Import from Excel" button on the Stock list for them.

## Step 1: upload

`POST /imports` with `kind=stock`, no `target_id`. The template is `GET /imports/template?kind=stock`; save it as `stock-import-template.xlsx`.

The fields are: `item_code`, `description` (one of the two), `qty` (required) and `uom` (optional).

## Step 2: match and options

Beside the column match, the stock import needs four options in the check body:

```jsonc
{ "mapping": { "item_code": 0, "qty": 2 },
  "options": { "warehouse_id": "uuid", "stock_mode": "count",
               "reference": "Stock statement 30 Nov", "as_of": "2026-11-30" } }
```

| Option | Screen |
|---|---|
| `warehouse_id` | required. A picker of active warehouses (`GET /warehouses`), the default first |
| `stock_mode` | required, no default. Two choices: **"Add to stock: the sheet lists what came in"** (`add`) and **"Set to the count: the sheet lists what the warehouse holds"** (`count`) |
| `reference` | optional text, up to 200. Blank means "Import <file name>" |
| `as_of` | count only, optional: **"Count date"**, today or earlier. Hide it in add mode |

**Changing any option clears the check result.** Commit uses the options of the last check, so a toggle flipped after the check must not look saved.

Refusals on check:
- `422` on `options.warehouse_id`: missing or unknown;
- `422` on `options.stock_mode`: missing;
- `422` on `options.as_of`: a future date, or a date with add;
- `409 warehouse_inactive`.

## Check result

`result.stock`:

```jsonc
{ "warehouse": {"id", "code", "name"}, "mode": "count", "reference": "...", "as_of": "2026-11-30",
  "changes": 412, "unchanged": 37, "decreases": 51, "below_zero": 0,
  "earlier": null, "fingerprint": "..." }
```

Show:
- **"412 changes, 37 unchanged, 51 go down"**;
- the warnings from `column_warnings` beside their column, as for other kinds. The stock-specific ones are:
  - `qty`: the column looks like a balance in add mode, or like a delivery in count mode. Also: products below zero in add mode ("use Set to the count");
  - `reference`: receipts with this reference already exist ("Saving again adds them again");
  - `description`: in count mode, "Products not in this file keep their stock";
- the preview: the first 20 rows that write a movement, decreases first. Each row has `product`, `item_code`, `uom`, `qty` (the sheet's figure), `on_hand` (now), `change`, `after`. Show the change in red when it is negative.

Row errors come in `error_rows`, on `item_code`, `description`, `qty` or `uom`.

## Confirm and save

Confirm text names the mode, warehouse and date: **"Set 449 products in MAIN to the count of 30 Nov?"** or **"Add 12 receipts to MAIN?"**

`POST /imports/{id}/commit` returns `{"created": 412, "unchanged": 37, "skipped": 3, ...}`. `created` is the movements written.

Done screen: **"412 movements written to MAIN."** When `skipped` is above 0: "3 rows skipped; those products keep their stock." Link to the stock ledger filtered by the warehouse.

| Error at commit | Say |
|---|---|
| `409 import_wrong_state` | "The stock or the catalogue changed since the check. Check again." Re-run the check |
| `422 import_has_errors` with `fields."rows[7].qty"` | the row and the reason; re-check. Rare: only when a product changes during the save itself. A change before the save gives the 409 above |
| `409 warehouse_inactive` | the warehouse was switched off |

## Ledger

Each movement carries the reference, and the note "Imported from <file name>". The stock ledger (`GET /stock/movements`) already shows both.
