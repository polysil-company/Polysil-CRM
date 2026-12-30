# Dealer quotations and dealer employees: the contract (FS-109)

Two of your asks: **BE-039** (a quotation where the dealer is the buyer, with no farmer's lead) and **BE-040** (the employees who look after a dealer). Both are additive; nothing you built breaks.

**Status:** built 17 Dec. The full spec is `docs/specs/features/FS-109-dealer-quotations-and-employees.md`; the generated API docs are `docs/api/quotations.md` and `docs/api/masters.md`.

## Part A: a quotation for a dealer (BE-039)

### Create

`POST /api/v1/quotations` without `lead_id`:

```json
{ "partner_id": "…", "sales_type": "commercial",
  "lines": [ { "product_id": "…", "qty": "10" } ] }
```

- `partner_id` is required when `lead_id` is left out. It is the buyer.
- `sales_type`: `commercial` (the default) or `industrial`. Anything else needs a lead.
- `party`, `place_of_supply_territory_id`: optional. They default from the dealer's record and territory.
- `seller_gstin_id`, `price_effective_date`, `chosen_price_list_id`, charges: as today.
- Priced at the dealer's tier, as today with `partner_id`.

**Pick the dealer with `GET /lookups/partners`** (the plain picker). Not `for=order`: its supplier rows (`supplies_your_area: true`) are refused here.

| Error | When | Show |
|---|---|---|
| 422 `lead_or_partner_required` on `lead_id` | no lead and no dealer | ask for the dealer |
| 422 `partner_not_readable` on `partner_id` | the dealer is outside your area, or closed | the message |
| 422 `sales_type_needs_lead` on `sales_type` | subsidised, export or the other types without a lead | the message |
| 422 on `party.mobile` / `party.address` / `party.gstin` | the dealer's record has no mobile, a too-long address or a bad GSTIN, and no `party` was sent | "Fix the dealer record or type the party" (the message says so) |
| 422 `no_office` on `partner_id` | no office covers the dealer's territory | the message |
| 422 `territory_without_state_code` on `partner_id` | the dealer's territory has no coded state | the message |

### Read

- `lead` is `null`.
- New on every quotation and every list row: `buyer`, `"farmer"` or `"partner"`. Show the dealer as the buyer when it is `"partner"`, and hide the lead link and the lead stage.
- New list filter: `GET /quotations?buyer=partner` (or `farmer`). `partner_id=` already filters.
- The quotation Excel export gains a **Buyer** column.
- The PDF names the dealer once, as "Buyer", with no Dealer row.

### Change and move on

Edit, lines, discount approval, send, accept, reject, negotiation, revise, delete, PDF and the public link all work as for a farmer's quotation. Differences:

| Error | When |
|---|---|
| 422 `buyer_fixed` on `partner_id` | changing or clearing the dealer on the draft. Make a new quotation instead |
| 422 `sales_type_needs_lead` | changing the type to anything but commercial or industrial |
| 422 `partner_closed` | send, accept, negotiation, revise or order after the dealer was closed. Deleting the draft still works |

### Place order

`POST /orders` with `quotation_ids`, as today:

- one dealer quotation: the order has no lead; the dealer is the buyer; party and owner from the quotation;
- several for the same dealer: one order; the party is theirs if they all carry the same party, else the dealer's record;
- mixed with a farmer's quotation: 422 `buyer_mixed`;
- a dealer's own login ordering another dealer's quotation: 422 `buyer_not_you`.

## Part B: the employees who look after a dealer (BE-040)

### Read

Every `Partner` (`GET /partners`, `GET /partners/{id}`, and the create, patch, close and reopen answers) gains:

```json
"employees": [ { "id": "…", "full_name": "Ravi Patel", "is_active": true } ]
```

Sorted by name, `[]` when nobody. `is_active: false` means the person has left: show them greyed. A dealer's own login sees it too.

### Set

`POST /partners` and `PATCH /partners/{id}` take `employee_ids`: **the whole list**. Pre-fill the multi-select from `employees` and send the full list back. `[]` removes everyone; leaving the field out changes nothing. A patch with only `employee_ids` is fine.

- At most 10. Duplicates are ignored.
- A new person must be an active staff user, from any office. Someone already on the list who has since left does not block the save.
- Pick staff from `GET /staff-directory`. It leaves out you, so nobody can add themselves yet.

| Error | When |
|---|---|
| 422 `fields.employee_ids` "not an active staff user: …" | a new id that is a dealer's user, a consumer, switched off or unknown |
| 422 `fields.employee_ids` "at most 10" | more than 10 |
| 422 `fields.employee_ids` "set by staff only" | a dealer's own login sends it |
| 403 | no `partners.edit` (patch) or `partners.create` (create) |

The partner's history gets `partner.employees_changed` with `added` and `removed` ids.

### My dealers

- `GET /partners?employee_id=<your id>`: the partners you look after, in the list's shape. Also works on `/partners/export`.
- `GET /lookups/partners?mine=true`: the picker narrowed to them. With `for=order` the supplier rows drop out. A dealer's own login gets 403.

The partner Excel export gains an **Employees** column.

### What the link does not do yet

It grants nothing: no extra sight of the dealer's orders, ledger or credit, and anyone who could quote or order for the dealer still can. A sub-dealer does not follow its dealer's employees. These wait on the client's answers (client list questions 4 to 7).
