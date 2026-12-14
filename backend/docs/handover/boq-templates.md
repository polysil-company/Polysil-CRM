# BOQ templates: the contract (FS-108)

Client item 6, "subsidy templates". Head office keeps named product lists per system, like the client's BOQ workbooks. A co-ordinator picks one in the subsidy calculator, and the head-unit and field-unit lines fill in: description, unit, rate from the price list, and a quantity. They change what differs and calculate as today.

**Status:** spec rev 3, 14 Dec. The endpoints below are the promise; the backend is being built now. The full spec is `docs/specs/features/FS-108-boq-templates.md`.

## Endpoints (`/api/v1`)

| Endpoint | Who | What |
|---|---|---|
| `GET /subsidy/boq-templates?system_type=&state_territory_id=&include_retired=` | `subsidy.view` or `masters.edit` (`include_retired` needs `masters.edit`) | the list. `state_territory_id` can be a state or a district; you get that state's templates and the "all states" ones |
| `GET /subsidy/boq-templates/{id}` | `subsidy.view` or `masters.edit` (a retired one: `masters.edit`, else 404) | the template with its rows |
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

- `system_type`: `drip` or `mini_sprinkler`. Sprinkler has no templates; the calculator works out its own lines. It can't change after creation.
- `qty_kind`:
  - `fixed`: the same number every time. It must be whole for Nos.
  - `per_ha`: this many per hectare.
  - `typed`: left blank; `qty` is null.
- **Fittings and transport per hectare**: these products need the unit **Ha** (new, three decimals). Make them in Products first. A 1.61 Ha farmer then gets 1.610, as in the client's workbook.
- Product picker:
  - the head block takes products whose `quotation_category` is `head` or `both`;
  - the field block takes `field` or `both`;
  - only active, subsidy-eligible products;
  - the same product may appear twice.
- `state_territory_id` must be a state, or null for all states.
- `updated_by.full_name` may be null (field officers can't read staff names).
- On GET, each row has a `problem`: null, `inactive`, `ineligible` or `wrong_block`. Show it on the row ("No longer sold", "Not subsidy-eligible", "Now a head-unit item"). Fill leaves such rows out.

## Fill

```json
// from the calculator
{ "crops": [ { "area": "1.610" }, { "area": "1.220" } ], "group_total_area": null,
  "place_of_supply_territory_id": "…", "scheme": "GGRC", "as_of": null, "chosen_price_list_id": null }

// from a subsidised quotation: its place of supply, price date, tier and price list are used
{ "crops": [ { "area": "1.610" } ], "group_total_area": null, "quotation_id": "…" }
```

Send either `quotation_id` or the place-of-supply fields (`place_of_supply_territory_id`, `scheme`, `as_of`, `chosen_price_list_id`), not both.
- `scheme`: send the calculator's scheme, so the scheme warnings are about the scheme you will calculate with. Left out, the state's scheme is used.
- With `quotation_id`, the quotation must be subsidised (else 422 `quotation_id`), and the template's system must be the lead's system (else 422 `system_type`). Saving the subsidy block refuses both, so fill refuses them first.

The response has `head_lines` and `crops[i].lines` in the calculator's shape. Each line also carries `row_id`, `qty_kind` and `price_list_id`. The response also has `scheme`, `price_lists` and `warnings`.

How the quantities come out:
- Head rows come once. A per-Ha head row uses `group_total_area` when you send it, else the total of the crops.
- Field rows come in **every** crop block, and a per-Ha field row uses that crop's area.
- Per-Ha quantities round up to the unit: whole numbers for Nos., three decimals for Ha and Mtr.
- `qty: null` or `rate: null` means the co-ordinator must type it. Block Calculate until they do, and **never turn a null into 0**: the line would cost nothing and no error would show.
- Too many crops for a big template (more than 200 lines in all) is a 422 on `crops`, and the message gives the most crops that template allows.

Before calling `/subsidy/calculate` or `PUT /quotations/{id}/subsidy`, send only `description`, `uom`, `rate`, `qty` and `product_id` for each line. The calculator refuses unknown keys.

### Warnings (lines still come back)

| Code | Show |
|---|---|
| `no_rate` | on the line: "No rate on the price list. Type it." |
| `no_price_list` | once: "No price list in force for this state. Type the rates." |
| `provisional_rate` | on the line: "Provisional rate" |
| `rate_from_general_list` | on the line: "Rate from the general list, not the subsidy list" |
| `mixed_price_lists` | once: "Rates come from more than one price list" |
| `row_skipped` | once per row, by product name, with its `reason`: no longer sold, not subsidy-eligible, or now in the other block |
| `qty_rounded` | on the line: "Quantity rounded up to a whole unit" |
| `template_other_state` | "This template is for another state" |
| `rates_exclude_gst` | "This state's scheme uses rates including GST. Check the rates." (CG) |
| `portal_rates_expected` | "This state's scheme uses the portal's rates. Check the rates." (AP) |
| `head_unit_not_taken` | "This scheme's system has no head unit. Remove the head-unit lines." |
| `no_scheme` | "No subsidy scheme covers this state." |

## Errors

| Code | Show |
|---|---|
| `409 stale_version` | "Someone changed this template. Reload to see their version." |
| `409 name_taken` | on the name field: "A template with this name exists (it may be retired)." |
| `409 template_retired` | fill: "This template was retired. Pick another." Edit: "Restore it first." |
| `422 validation_failed` | field errors: `name`, `version`, `system_type`, `state_territory_id`, `rows`, `rows[i].product_id`, `rows[i].qty`, `crops`, `crops[i].area`, `group_total_area`, `as_of`, `place_of_supply_territory_id`, `quotation_id`, `chosen_price_list_id` |

## Screens

1. **Admin › Subsidy › BOQ templates**, for `masters.edit` holders only.
   - A list with a "Show retired" toggle.
   - An editor with two tables, Head unit then Field unit. Each row has a product, a quantity kind and a quantity. Rows can be reordered.
2. **"Start from template"** in the subsidy calculator and on a subsidised quotation's subsidy step.
   - A picker of the system's templates for the lead's state.
   - Fill it with the areas and group area already entered. On a quotation, send `quotation_id`.
   - If lines already exist, ask before replacing them.
   - Highlight blanks and show the warnings.
   - Re-fill after an area changes, or the per-Ha quantities stay at the old area.
