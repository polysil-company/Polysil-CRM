# The client's answers of 19 Dec: the contract (FS-110)

The client answered the 22 questions. Five backend changes follow. Parts C and E only add things. **Parts A, B and D change behaviour your screens may already rely on.** Each section says what breaks.

**Status:** built 20 Dec, not deployed. The full spec is `docs/specs/features/FS-110-client-answers-19-dec.md`. The generated API docs are `docs/api/subsidy-applications.md`, `quotations.md`, `partners.md`, `users.md`, `dealer-commission.md`, `leads.md` and `reports.md`.

## Part A: GGRC lines come from the price list

On a **GGRC** subsidy, every material line must be a price-list item, at the list's rate and unit on the price date. The designer picks the item; nothing is typed.

This is checked when the calculation is **saved**:
- `PUT /quotations/{id}/subsidy`;
- `POST /subsidy-applications`.

`POST /subsidy/calculate` (the preview) still accepts typed lines.

**What breaks:** a GGRC save with a line that has no `product_id`, a typed rate, or another unit is now a 422.

**What to build:**
- Every head line and crop line on a GGRC calculation needs `product_id`.
- Fill `rate` and `uom` from the item's price. The BOQ template fill already does this.
- Make rate and unit read only on GGRC.

| Error | Field | When |
|---|---|---|
| 422 `product_required` | `calculation.head_lines[i].product_id`, `calculation.crops[c].lines[i].product_id` | a line has no item |
| 422 `product_not_priced` | `...product_id` | no list prices the item on that date |
| 422 `uom_mismatch` | `...uom` | the unit is not the item's unit |
| 422 `rate_locked` | `...rate` | the rate is not the list's; the message gives the list rate |

On a quotation:
- The calculation's date is the quotation's `price_effective_date`. A different `calculation.as_of` is a 422.
- A GGRC quotation revised on a new price date loses its subsidy block. The revise answer warns `subsidy_not_carried: the price date changed`. Calculate the subsidy again.

## Part B: the staff named on a dealer work its business

The employees from BE-040 now carry access:

- A named employee sees the dealer, its leads, its quotations and its orders, in their area and outside it.
- Once a dealer has named employees, **only they** may raise a quotation or an order for that dealer. This covers the dealer as buyer and farmer leads assigned to the dealer.
- Other staff still see the dealer's documents through their area.
- **Only an admin** (partners edit, company-wide) changes the employee list.
- A named employee may edit the dealer's contact fields (`contact_name`, `mobile`, `email`, `address`) and nothing else.

**What breaks:**
- A District Manager can no longer set `employee_ids`: `403 employees_admin_only`.
- Staff who are not named get `403 not_dealer_employee` when they quote or order for a dealer with named employees. This happens on create, send, accept and order amend.

**What to build:**
- `Partner.you_look_after` (new, true or false): show the "Edit contact" form when it is true and the caller lacks partners edit.
- Hide the employee picker unless the user is an admin.
- Show the `not_dealer_employee` message as it comes.
- `PATCH /partners/{id}` now needs only `partners.view`. Without `partners.edit` it takes the contact fields alone. Anything else is a 403.

## Part C: handover can keep dealer leads with the dealer

`POST /users/{id}/handover` takes a new field, `dealer_leads`:
- `"to_user"` (the default) behaves as today;
- `"keep_with_dealer"` leaves leads that have a working dealer with that dealer, with no staff owner. The rest go to `to_user_id`.

`to_user_id` may be left out only with `keep_with_dealer`, and only if no lead or open task needs a person. Otherwise it is a 422 on `to_user_id`.

New in the answer:
- `kept_with_dealer`: the number of leads kept;
- `kept_with_dealer_unworked`: kept leads whose dealer has nobody named. Warn the manager about these.

Nothing moves on its own when a user is deactivated.

## Part D: commission per lead

- **The % is on the lead.** `Lead.commission_pct` is a string like `"5.00"`, or null. Set it with `PATCH /leads/{id} {"commission_pct": "5"}` (0 to 25). Show it on the lead once a dealer is assigned.
- A won lead takes this field alone; other edits on a won lead are still refused.
- Dealer logins cannot set it (`403 commission_pct_staff_only`).

| Error on `PATCH /leads/{id}` | When |
|---|---|
| 422 on `commission_pct` | no dealer on the lead, or above 25 |
| 422 `commission_dealer_mismatch` | the lead's dealer is not its subsidy application's dealer |
| 409 `commission_settled` | the commission is approved or paid |

**Recording** (`POST /subsidy-applications/{id}/commission`) takes two new optional fields:
- `transportation`: deducted from the commission base;
- `commission_pct`: a % typed here instead of the lead's.

`GET .../commission/preview` now has `transportation` and `payable_from`. `commission_pct` there is the lead's %.

| Error | When |
|---|---|
| 422 `commission_pct_missing` | no % on the lead and none typed |
| 409 `commission_pct_changed` (on approve) | the lead's % changed after recording; record again |
| 422 `not_yet_payable` (on pay) | before `payable_from` (full FP + 1 calendar month) |

New on each commission:
- `transportation`;
- `commission_pct_source`: `lead`, `recorded` or `table`;
- `payable_from`.

The staff list takes `?due=true`, meaning payable now.

**The dealer's own view:** `GET /dealer-commissions/mine`, for dealer logins only, has no remarks. The staff list, export and detail now refuse dealer logins (`403 staff_only`).

**What breaks:**
- The preview's `commission_pct` no longer comes from the rate table.
- Recording with no % anywhere is refused.
- Pay is refused before `payable_from`.

## Part E: dispatch report

`GET /reports/dispatches`, for staff only. It takes `from`, `to`, `territory_id`, `group_by`, `product_id`, `category_id`, `partner_id`, `org_unit_id`, `order_type` and `format=xlsx`.

- Without `group_by` it returns one row per dispatch line, up to the first 1,000.
- `group_by` is one of `product`, `category`, `dealer`, `district`, `office`, `state`, `month` or `order_type`.
- Grouped rows carry `qty_by_uom`, because a row can mix units, plus `value` and `dispatches`. `qty` and `uom` appear only when grouped by product with one unit.
- A null key is a bucket of its own: "No dealer", "No district".
- `value` is the taxable amount (after discount, before GST) for the share dispatched.

The user needs reports, dispatch and orders view.
