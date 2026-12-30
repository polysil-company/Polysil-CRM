# A partner's lead is won only when the partner confirms: backend ready (FS-105)

When staff mark a dealer's or distributor's lead won, the lead no longer wins at once. It keeps its stage and waits for the partner to confirm. This happens on all three paths: the Won button, an accepted quotation, and starting a subsidy application. A lead with no partner, and a dealership inquiry, win as before. A partner marking its own lead won wins it at once.

## On the lead

Every lead answer has two new fields:

```json
"win_request": {
  "requested_at": "2026-12-07T04:45:00.123000+00:00",
  "requested_by": {"id": "…", "full_name": "Ravi Patel"},
  "via": "quotation"
},
"win_pending": true
```

| Field | Notes |
|---|---|
| `win_request` | null when nothing is waiting |
| `requested_at` | send it back exactly as received, as a string. Do not parse and re-format it |
| `requested_by` | null for a dealer or distributor reader |
| `via` | `stage_change`, `quotation` or `subsidy_application` |
| `win_pending` | true while `win_request` is set; use it for the list marker |

After accepting a quotation or starting a subsidy application on a partner's lead, re-read the lead: `win_request` tells you whether it was won or is waiting.

## The partner's answer

`POST /leads/{id}/win-confirmation`, with `Idempotency-Key`. For dealer and distributor users.

```json
{"decision": "confirm", "requested_at": "<as received>"}
{"decision": "decline", "requested_at": "<as received>", "remark": "The farmer bought elsewhere"}
```

| Answer | When |
|---|---|
| 200, the lead | done. Confirm: `stage` is `won` |
| 403 `win_confirm_partner_only` | a staff user |
| 409 `no_win_request` | nothing is waiting |
| 409 `win_request_changed` | the request was withdrawn or replaced since you read it: reload |
| 422 `remark_required` | a decline with no reason |

## Staff withdraw

`DELETE /leads/{id}/win-request`, with `Idempotency-Key`. 204. 409 `no_win_request`. 403 for a partner (they decline instead).

## While a lead waits

| Action | Answer |
|---|---|
| mark lost | 409 `win_request_open` |
| delete | 409 `win_request_open` |
| change the inquiry type to dealership | 409 `win_request_open` |
| merge (either lead) | 422 `merge_win_pending` |
| change or remove the partner | allowed; the request is cleared |

## List

`GET /leads?win_pending=true`: only leads waiting for the partner. Label it "Awaiting the partner".

## Notifications

| `kind` | Who | Title |
|---|---|---|
| `lead_win_requested` | the partner's users and its distributor's | "Lead {no} is waiting for your confirmation" |
| `lead_win_declined` | the staff member who asked, and the owner | "{partner} said lead {no} is not won", the reason in the body |

Both open the lead (`resource_type` `lead`). The partner's notification is marked read when the request is confirmed, declined, withdrawn or cleared.

## Screens

- **Lead page, staff:** when `win_request` is set, a banner "Waiting for {partner} to confirm the win" with "Withdraw". Hide Lost and Merge while it waits.
- **Lead page, partner:** the same banner with "Confirm win" and "Not won" (asks for a reason).
- **Leads list:** an "Awaiting the partner" filter and a marker from `win_pending`.

## Timeline kinds

`lead.win_requested` {via}; `lead.win_declined` {remark}; `lead.win_withdrawn` {reason: `withdrawn`, `partner_changed`, `won_by_partner`, `basis_cancelled`}; the confirm is `lead.stage_changed` with `via: win_confirmation`. A partner never sees who asked.
