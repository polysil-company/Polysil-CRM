# Dealer rating in the Dealer Performance report: backend ready (FS-103)

`GET /reports/dealer-performance` now carries each dealer's rating, the same figures as the dealer's card (`GET /partners/{id}/dealer-rating`). All changes are additive.

## The new fields on each row

| Field | Type | Show |
|---|---|---|
| `rating` | string or null, `"4.5"` | "Rating (today)" |
| `feedback_average` | string or null, `"4.33"` | "Feedback avg" |
| `feedback_count` | int or null | "Feedback count". `0` is a real 0 |

Blank when null. Null means:

- the reader cannot see ratings (no `payments.view`), or could not open that dealer's card;
- for `rating` alone: no order counted yet in the rating's window. A dealer with orders can still have no rating (an order counts once paid in full, or once old enough while still owing).

Add a note under the table: "Rating as of today: commercial and industrial orders in the last 365 days, in all territories." The rating does not follow the report's dates or territory filter.

## Exports

CSV, Excel and PDF gain the same three columns after Complaints, with the same headers. Excel shows `3.0` as `3`.

## Who sees it

Staff with `payments.view`; a dealer sees its own row; a distributor its own and its sub-dealers'. Sub-dealers cannot open this report (403, as today).
