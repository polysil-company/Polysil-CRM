# Reward points on a sales order: backend ready (FS-104)

`GET /orders/{id}`, and every answer that returns a full order, now carries `points`. Additive.

```json
"points": {
  "kind": "expected",
  "holders": [
    {"holder": "partner", "name": "Shah Irrigation", "points": 120},
    {"holder": "staff", "name": "Ravi Patel", "points": 40}
  ],
  "as_of": "2026-12-07"
}
```

| Field | Notes |
|---|---|
| `kind` | `expected` before the order is fully dispatched or closed short; `earned` after |
| `holders` | only the holders this reader may see points for; may be empty |
| `holder` | `partner` (the order's dealer or distributor) or `staff` (the order's owner) |
| `points` | whole points, above 0 |
| `as_of` | expected: today. earned: the date of the last dispatch; null when nothing was sent |

`points` is null for a draft, a cancelled order, any type other than commercial or industrial, and a reader without rewards access.

## The screen

On the order page, commercial and industrial only:

- before dispatch: a "Points" box, "Expected points", each holder with their points, and the line "Final points are set when the order is fully dispatched or closed, on what was sent."
- after: "Points earned".
- hide the box when `points` is null or `holders` is empty.

Expected can differ from earned: the rules on the dispatch day decide, a closed-short order earns on what was sent, and a holder near the points cap earns less. Freight, installation and fittings never earn.

## Who sees what

- A dealer or distributor sees its own points; a distributor also sees a sub-dealer's on that sub-dealer's order.
- A salesperson sees their own points, not the dealer's.
- Managers see the dealer's points and the points of staff whose records they can read.
