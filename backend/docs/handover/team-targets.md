# Team targets: backend ready (FS-107)

`GET /targets/achievement` gains three optional query parameters. Nothing existing changes; the response gains fields.

| Param | |
|---|---|
| `team_of` | a person in your reporting line: only them and everyone below them. `404 not_in_your_line` otherwise |
| `roles` | comma-separated role codes, as the reports |
| `group_by` | `person` (default, today's rows) or `team` |

`user_id` must go alone: with `team_of`, `roles` or `group_by=team` it is `422` naming `user_id`. Partners get `422` for `group_by=team`.

Both modes now carry `group_by` and `truncated` at the top level. `truncated` is true when more people matched than were counted (500 by person, 5,000 by team).

## By team

```json
{"month": "2026-12", "group_by": "team", "truncated": false,
 "subject": {"id": "…", "full_name": "Asha Rao"},
 "rows": [
   {"kind": "self", "lead": {"id": "…", "full_name": "Asha Rao", "role": {"code": "state_manager", "name": "State Manager"}},
    "people": 1, "metrics": {"order_value": {"target": "500000.00", "achieved": "120000.00", "pct": "24.0"}, "orders": {}, "leads_won": {}, "visits": {}}},
   {"kind": "team", "lead": {"id": "…", "full_name": "Ravi Patel", "role": {"code": "district_manager", "name": "District Manager"}},
    "people": 6, "metrics": {}},
   {"kind": "others", "lead": null, "people": 2, "metrics": {}}],
 "totals": {"people": 9, "metrics": {}}}
```

| Row | Show |
|---|---|
| `self` | "My own targets" (or the picked person's) |
| `team` | the lead's name and role, the team's size, and per metric target, achieved, percentage. Tap: open by person with `team_of` = the lead's id and the same `roles` |
| `others` | "Others": people you see who are in none of these teams. Not tappable |

- Rows can overlap: someone who reports to two people counts in both. Do not draw a sum line; use `totals`. Note under the table: "Someone who reports to two people counts in both teams, and once in the total. Teams are as they are today."
- `lead.role` can be null.
- A team of one is normal: a person who reports straight to you with nobody below them.
- Admin and MD: with no team picked, they may get a single Others row. Ask them to pick a team (a "Team" picker, people in their line).

## Screen

Targets, achievement: a "Team" picker and a "By person / By team" switch.
