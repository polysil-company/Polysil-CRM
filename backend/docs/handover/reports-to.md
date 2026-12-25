# Reports to: backend ready (FS-099)

An admin can now name each staff member's manager ("Reports to"). That person's approvals and complaint checks go to the named manager, and up their chain. All changes are additive.

## The user form

Add a **Reports to** select below Office, for staff only. Do not show it on your own profile: you cannot pick your own manager.

Fill it from:

`GET /users/reports-to-choices?role=<role code>&org_unit_id=<office id>&user_id=<person id when editing>`

- Send the form's **current** role and office. Ask again when either changes, and clear the pick if it is no longer offered.
- Returns `[{id, full_name, role: {code, name}, level, org_unit: {id, name}}]`, lowest level first.
- An empty list is normal for the System office, and for someone at the top.
- 403 for anyone without `users.create` or `users.edit`.
- Empty choice: show "Worked out from office". That is the old behaviour, and it is fine.

Send it as **`reports_to_user_id`** on `POST /users` and `PATCH /users/{id}`. `null` on PATCH clears it.

## Showing it

`GET /users` and `GET /users/{id}` now return:

| Field | Show |
|---|---|
| `reports_to` `{id, full_name}` or null | "Reports to: <name>" |
| `reports_to_active` | when `false`: "<name> (inactive): requests go to the next manager up" |

## Errors to show

Show the error's `message`. It says exactly what to fix.

| Code | Field | When |
|---|---|---|
| `reports_to_invalid` | `reports_to_user_id` | not higher, a functional manager for a line role, another office line, inactive, or your own row |
| `reports_to_broken` | `role` or `org_unit_id` | the change no longer fits someone who reports to this person; the message names them. Re-point them first |

## Approvals

`approval.steps[]` (orders, quotations, refunds) and the inbox rows (`GET /approvals/pending`) gain **`waiting_on_person`** `{id, full_name}` or null.

- When set: show **"Waiting on <name>"** instead of "Waiting on <role>".
- When null: show what you show today.
- `role` is still the step's role. A step can be a District Manager step that waits on a State Manager, because the DM was deactivated.
- The inbox now holds a step that waits on you even when it is another role's step.
- The orders list's `waiting_on` filter and `approval_waiting_on` stay **role codes**. They are not this field.

## Complaints

The complaint detail gains **`checker`** `{id, full_name}` or null, while the complaint is submitted. Show "Check by <name>". `can.check` already says whether the current user may check.

## Org chart

No change in shape. A person with a named manager shows under that one manager.
