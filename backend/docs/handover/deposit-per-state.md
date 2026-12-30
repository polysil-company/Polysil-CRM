# Deposit per state: backend ready (FS-102)

Admin settings can now hold a dealer's and a distributor's deposit for each state. All changes are additive.

## The settings

`GET /settings` returns two more rows, of a new kind `state_amounts`:

| Key | Value | Bounds |
|---|---|---|
| `dealer_deposit_by_state` | `{"GJ": 50000, "MH": 25000}`, `{}` at first | `min` 0, `max` 10000000 on the row |
| `distributor_deposit_by_state` | same | same |

`value` is now an object for this kind. **An unknown kind must not be shown as a text field.**

The existing `dealer_deposit_amount` and `distributor_deposit_amount` stay. Relabel them "Any other state".

## The screen

Under each of "Dealer deposit" and "Distributor deposit", a table "By state":

- state: a select of `GET /territories?level=state`, only states that have a `code`;
- amount: whole rupees;
- remove; and an "Add state" button.

Save with `PATCH /settings {"values": {"dealer_deposit_by_state": {"GJ": 50000}}}`. **Send the whole map**: it replaces the stored one. `{}` clears it. Keys can be any case; they are stored upper-case.

## Errors

`422 validation_error`. Show any `fields` entry whose key starts with `values.dealer_deposit_by_state` or is `dealer_deposit_by_state`, under that table.

| Message | When |
|---|---|
| `no state XX` | a code that is not a state's |
| `a state is listed twice` | `gj` and `GJ` both sent |
| `GJ must be whole rupees, 0 to 10000000` | a negative or too large amount |
| several `values.dealer_deposit_by_state.*` fields | a text, decimal or true/false amount |

## Territories

A state listed in a deposit map has `code_locked: true` in `GET /territories/{id}`. Changing its code answers `422` with `fields.code` "cannot change: a deposit setting lists it; remove it there first".

## Applications

Nothing changes in the application screens. `deposit.amount_set` already shows the copied amount. The frontend mock in `src/mocks/handlers/dealer-applications.ts` computes the deposit from the type setting only; it should read the map first.
