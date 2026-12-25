# Website sign-in and the farmer's forms: backend ready (FS-096)

BE-050 and BE-051. A number new to Polysil signs in on the website, gives a name and place, and becomes a lead. A signed-in farmer raises a complaint, makes a new request and gives feedback.

## Sign-in (BE-050)

1. `POST /auth/otp/request` `{mobile, purpose: "website"}` → always `202`, same body.
2. `POST /auth/otp/verify` `{mobile, code, purpose: "website"}` → the usual tokens.

Send `purpose: "website"` on **both** calls. Without it nothing changes, and a new number gets no account.

Who gets a code with `purpose: "website"`:

| Number | Result |
|---|---|
| New: Indian mobile with no account and no customer | a code; verify makes a farmer account |
| A dealer or farmer with an active account | a code, signs in as themselves (send dealers to the CRM) |
| **Staff** | **no code**. Show "Staff sign in on the CRM" with a link next to the code screen |
| Inactive or deleted accounts, foreign numbers | no code |

New numbers get codes only while the farmer portal setting (`consumer_portal`) is on. At most ten website code requests an hour from one address.

## After sign-in

- `GET /portal/me` has `profile_complete`. While it is `false`, `name` is `""` (and `GET /auth/me`'s `full_name` is `""`). Show **"Tell us about you"**.
- `GET /portal/lookups` → `{states[], mis_systems[], inquiry_types[], crops[]}`. Districts and talukas: `GET /public/territories?parent_id=<state id>`.
- `POST /portal/profile` (`Idempotency-Key`) `{name (1-120), territory_id (district or taluka), village?, crops[]?, note?, inquiry_type?, mis_system?}` → `GET /portal/me`'s shape. It makes the lead (source Website); the farmer sees it in `GET /portal/enquiries` at once. `409 profile_complete` the second time. Blank `inquiry_type` / `mis_system` mean Commercial / Other.

## The forms (BE-051)

All need `Idempotency-Key`. Before the profile, each answers `409 profile_required`.

| Endpoint | Body | Answer |
|---|---|---|
| `POST /portal/complaints` | `{order_no \| null, description (1-2000)}` | `201 {complaint_no, status: "in_progress", raised_at}`. Pick `order_no` from `GET /portal/orders` (not a dealer's order). `422 order_not_yours`, `422 no_territory`, `503 no_checker`, `429 too_many` |
| `POST /portal/enquiries` | `{product_ids[] (0-20), land_hectares?, note?, inquiry_type?, mis_system?}` | `201 {inquiry_no, status, created_at, created: true}`. Past three leads a day (the profile's included): `200` with the latest, `created: false` |
| `POST /portal/feedback` | `{score (1-5), message (1-1000)}` | `201 {id, created_at}`. `429 too_many` past three a day |

- `product_ids` are **catalogue product ids for now**. They become the website's own product items with BE-049.
- The complaint appears in `GET /portal/complaints` straight away, including one with no order. While the team has it back for correction it still shows as `in_progress`.

## In the CRM

- The lead has source `website`.
- The complaint has type "Raised on the website", **no lines and no owner**. Approve is refused until the lines, DC and supply date are filled in, so the checker returns it and names an owner at the same time (`POST /complaints/{id}/check` with `decision: "return"` and `owner_user_id`). Show the owner picker on return when the complaint has no owner.
- Feedback is a rating with `target: "general"` and `customer {name, mobile}`. `GET /ratings?target=general` lists it. It is seen by head office and by managers for farmers in their area. Dealers never see it.
