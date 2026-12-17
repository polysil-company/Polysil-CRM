# A price list chosen on a quotation or an order: backend ready (FS-098)

Staff can pick one price list for a quotation or an order. Every line then prices from that list. "Automatic" (no choice) works exactly as today. All changes are additive.

## The picker

`GET /pricing/price-list-choices` (permission `pricing.view`)

| Query | |
|---|---|
| `place_of_supply_territory_id` | required |
| `partner_id` | the document's partner; omit for a direct sale |
| `as_of` | the document's price date; today by default |
| `sales_type` | the quotation's sale type or the order's type |
| `seller_gstin_id` | export only: the seller's state prices an export |

Returns `[{id, name, sales_type, state_territory, channel_tier, effective_from, effective_to, item_count, is_provisional, matches_sale_type}]`, the document's own sale type first.

- Put **"Automatic"** first in the select, then these.
- **An empty list means the user may not choose.** Dealers, distributors and farmers always get `[]`. Hide the select for them.
- Reload it when the place of supply, partner, price date or type changes.
- A subsidised document is offered subsidy and general lists only.

## Sending the choice

The field is **`chosen_price_list_id`**. It is not `price_list.id` from a response: that field means "the one list the lines happened to draw from". Do not write it back.

| Where | `chosen_price_list_id` |
|---|---|
| `POST /pricing/quote-lines` | send it on every preview, so the preview prices as the save will |
| `POST /quotations`, `POST /orders` (typed lines) | optional |
| `PATCH /quotations/{id}`, `PATCH /orders/{id}` | omit to keep; `null` for Automatic; an id to choose |
| `POST /quotations/{id}/revise` | omit to keep the current choice; `null` for Automatic; an id to choose |
| `POST /orders` from quotations | the order takes the quotations' choice. Omit it, or send the same id |
| `PUT .../lines`, send, submit | not taken: the stored choice prices them |

Responses: `Quotation` and `Order` gain `chosen_price_list: {id, name} | null`. Show "Price list: <name>" on the detail page when it is set. The approvals inbox row (`document.chosen_price_list`) has it too: **show it to the approver.** A cheaper list carries no discount, so no discount approval is asked for it.

## Errors

| Code | Field | Show |
|---|---|---|
| `422 product_not_priced` | `lines[i].product_id` | on the line; the message names the list. The user removes the line or picks another list |
| `422 price_list_not_applicable` | `chosen_price_list_id`, plus the field the user just changed (`place_of_supply_territory_id`, `price_effective_date`, `partner_id`, `sales_type` / `order_type`, `seller_gstin_id`) | on the select. When a newer list covers the date, the message names it |
| `403 price_list_staff_only` | `chosen_price_list_id` | a dealer tried to change it. Should not happen if the select is hidden |
| `422 quotations_disagree` | `chosen_price_list_id` | an order from quotations priced from different lists; the message names each quotation |

**On send, submit and `PUT lines`** the request has no `chosen_price_list_id`, yet a stored choice that stopped applying is refused on that field. **Show the error's `message` whenever `fields` names nothing on the form.** The same applies to the complaint remedy dialog's `replacement_unpriced` (ISS-245).

Warning `price_list_other_sale_type: ...` (on the preview, the save and every read): the chosen list is of another sale type than the document. Show it as a note.

## Other changes

- **Replacements and samples now price from the commercial lists**, then the general ones. A complaint's free replacement can be made on the live system again. A sample draft saved before this change answers `409 rate_changed` once at submit; saving it again clears it.
- **Refunds ask a manager again on the live system**: District Manager up to ₹25,000, State Manager up to ₹1,00,000, Regional Manager above. Nothing changes in the API.
