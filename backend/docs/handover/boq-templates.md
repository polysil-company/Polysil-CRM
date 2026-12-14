# BOQ templates: the contract (FS-108, spec only)

Client item 6, "subsidy templates". Head office keeps named product lists per system, like the client's BOQ workbooks. A co-ordinator picks one in the subsidy calculator, and the head-unit and field-unit lines fill in: description, unit, rate from the price list, and a quantity. They change what differs and calculate as today.

**Status:** spec, shared 14 Dec. The endpoints below are the promise; the backend is being built now. The full spec is `docs/specs/features/FS-108-boq-templates.md`.

## Endpoints (`/api/v1`)

| Endpoint | Who | What |
|---|---|---|
| `GET /subsidy/boq-templates?system_type=&state_territory_id=&include_retired=` | `subsidy.view` (`include_retired` needs `masters.edit`) | the list; a state filter also returns "all states" templates |
| `GET /subsidy/boq-templates/{id}` | `subsidy.view` | the template with its rows |
| `POST /subsidy/boq-templates` | `masters.edit` | create |
| `PUT /subsidy/boq-templates/{id}` | `masters.edit` | replace the whole template; send the `version` you read |
| `POST /subsidy/boq-templates/{id}/retire`, `/restore` | `masters.edit` | hide or bring back |
| `POST /subsidy/boq-templates/{id}/fill` | `subsidy.view` | lines for this farmer; stores nothing |

Writes need `Idempotency-Key`. Fill does not.

## A template

```json
{ "name": "Drip 16 mm inline, 1.2 m lateral", "system_type": "drip", "state_territory_id": null,
  "notes": "", "version": 3,
  "rows": [ { "block": "head",  "product_id": "…", "qty_kind": "fixed",  "qty": "1" },
            { "block": "field", "product_id": "…", "qty_kind": "per_ha", "qty": "1.000" },
            { "block": "field", "product_id": "…", "qty_kind": "typed",  "qty": null } ] }
```

- `system_type`: `drip` or `mini_sprinkler`. Sprinkler has no templates; the calculator works out its own lines.
- `qty_kind`: `fixed` (the same number every time), `per_ha` (this many per hectare), `typed` (left blank; `qty` is null).
- Product picker: the head block takes products whose `quotation_category` is `head` or `both`; the field block takes `field` or `both`. Only active, subsidy-eligible products. The backend refuses the rest with `rows[i].product_id`.
- `system_type` can't change after creation.

## Fill

```json
// POST /subsidy/boq-templates/{id}/fill
{ "crops": [ { "area": "1.200" }, { "area": "0.800" } ],
  "place_of_supply_territory_id": "…", "as_of": null, "chosen_price_list_id": null }
```

The response has `head_lines` and `crops[i].lines` in the calculator's shape, plus `row_id`, `qty_kind`, `price_lists` and `warnings`.

- Head rows come once, and a per-Ha head row uses the total area.
- Field rows come in **every** crop block, and a per-Ha field row uses that crop's area.
- Per-Ha quantities are rounded up to the unit's decimals (whole numbers for Nos.).
- `qty: null`: the co-ordinator types it. `rate: null` (warning `no_rate`): the product isn't on the price list in force, so they type the rate.
- `row_skipped`: a product that is no longer sold, or no longer subsidy-eligible, is left out.
- Before calling `/subsidy/calculate` or `PUT /quotations/{id}/subsidy`, send only `description`, `uom`, `rate`, `qty` and `product_id` for each line. The calculator refuses unknown keys.

## Errors

| Code | Show |
|---|---|
| `409 stale_version` | "Someone changed this template. Reload to see their version." |
| `409 name_taken` | on the name field: "A template with this name exists (it may be retired)." |
| `409 template_retired` | "This template was retired. Pick another." |
| `422 validation_failed` | field errors: `rows[i].product_id`, `rows[i].qty`, `system_type`, `crops`, `chosen_price_list_id` |

## Screens

1. **Admin › Subsidy › BOQ templates**, for `masters.edit` holders only.
   - A list with a "Show retired" toggle.
   - An editor with two tables, Head unit then Field unit. Each row has a product, a quantity kind and a quantity. Rows can be reordered.
2. **"Start from template"** in the subsidy calculator and on a subsidised quotation's subsidy step.
   - A picker of the system's templates for the lead's state.
   - Fill it with the areas already entered.
   - If lines already exist, ask before replacing them.
   - Highlight blanks, and show the warnings.
   - Re-fill after an area changes, or the per-Ha quantities stay at the old area.
