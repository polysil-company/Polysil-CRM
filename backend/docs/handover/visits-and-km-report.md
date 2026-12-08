# Visits and km report: backend ready (FS-106)

`GET /reports/visits-km`: per field person, for a month or any range, how many days they were on duty, for how long, how many visits they made, and how far they travelled.

## Query

| Param | |
|---|---|
| `from`, `to` | IST dates, inclusive; default the last 30 days; at most a year. For a month, send its first and last day |
| `owner_id`, `team_of`, `roles` | as the other reports. Teams and roles cover current staff only |
| `format` | `json`, `xlsx`, `csv`, `pdf` |

Staff with a tracking scope only. Others get 403 `insufficient_permission`. A field officer sees only themself; a manager their office and below; admin and MD everyone.

## A row

```json
{"user": {"id": "…", "full_name": "Ravi Patel", "is_active": true},
 "role": {"code": "field_officer", "name": "Field Officer"}, "office": {"id": "…", "name": "Vadodara"},
 "days_on_duty": 21, "duty_hours": "168.5", "visits": 63, "visits_lead": 48, "visits_partner": 11,
 "visits_other": 4, "visits_auto_closed": 2, "km": "1243.7", "km_per_duty_day": "59.2",
 "days_without_km": 2, "days_with_mock": 0, "km_today_live": true}
```

| Field | Show |
|---|---|
| `km` | km from the phone's GPS track, the same as the day's route. One decimal |
| `km_per_duty_day` | blank when null (no duty days) |
| `days_without_km` | duty days with no GPS km. Yesterday counts here for a few minutes after midnight, until it is saved |
| `days_with_mock` | days using a fake-location app; mark the row when above 0 |
| `km_today_live` | today's km is provisional; say so |
| `user.is_active` | false for someone deactivated; null when you cannot see their account (moved out of your area, or deleted). They are still listed for the days they worked |
| `role`, `office` | null in the same cases |

`totals` has the same sums; its `km_per_duty_day` is km on duty days over duty days, across all rows. `truncated` and `row_count` as the other reports.

## Screen

Reports, "Visits and km": a month picker (send the first and last day) or a from/to range; an optional team or role filter with no default, so people who left still show; the table; export buttons. Note under the table: "Km comes from the phone's GPS track. Days with no GPS show no km. Today's km is provisional."

## The tracking view log

`GET /tracking/view-log` rows can now have `what: "km_report"`, with `viewed_date` and a new `viewed_to` (the report's range). Show it as "Opened the km report for {from} to {to}".
