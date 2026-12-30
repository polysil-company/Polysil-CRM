---
date: 2026-12-22
type: feature
title: Create a quotation from a subsidy application, with its items, design
  and category filled in
dataIds:
  - SUBS-023
  - QUOT-004
  - QUOT-014
author: Claude
breaking: false
---

## Before

The client calculates the subsidy in an application and expects it in the quotation. The two had no link: a quotation for the same lead started empty, and its items, quantities, design and category were typed again.

## Now

- **Create quotation** on a subsidy application, for whoever may make quotations. A cancelled application doesn't have it.
- **The builder** opens for the same lead with the application's items. An item used in the head unit and in several crop blocks is one row with its quantities added up. Items typed by hand in the application have no product, so they are listed by name to pick.
- **The subsidy step** opens after the save, with the design and the farmer's category filled in. The user checks them and saves.
- **The same step opened on its own** offers the lead's application: **Use the application's design**.

## Discussion

- The backend doesn't return an application's design yet. BE-053 asks for one read-only endpoint; the data is already stored. Until it ships the API answers 404, and the builder opens for the same lead with no items and says so.
- Under GGRC the rates are read again from the price list on the quotation's price date (FS-110). The application's own rates would be refused if the list changed since.
- The price request is refused as a whole when one item has no price, so those items are left out and the rest asked for again. They show with no rate, and the calculator says to pick another.
- The design isn't used when it belongs to another lead, or when the lead's scheme or irrigation system has changed. The step says which.
- A sprinkler design has no items, because the backend works them out. The builder says so, and the design still fills the subsidy step.
- A changed quantity on the quotation doesn't change the design. The existing warning, "The calculation's total differs from the quotation's lines", covers that.

## Files changed

- `src/features/subsidy/lib/application-design.ts`: the items and the calculator's draft from a stored design.
- `src/features/subsidy/api/subsidy-applications.*`, `lib/rate-lock.ts`: the endpoint, and pricing its items in one request.
- `src/features/subsidy/components/application-actions.tsx`: the button.
- `src/features/quotations/components/quotation-builder.tsx`, `quotation-builder-pages.tsx`, `lib/builder-lines.ts`, `src/app/(app)/(sales)/quotations/new/page.tsx`: the filled builder.
- `src/features/quotations/components/quotation-subsidy.tsx`, `src/app/(app)/(sales)/quotations/[quotationId]/subsidy/page.tsx`: the filled subsidy step, and the offer.
- `src/mocks/handlers/subsidy-applications.ts`, `src/mocks/db.ts`: the endpoint; two seeded items are now catalogue items.
- `../docs/Backend-Tasks.md`: BE-053, and the backend's answers to BE-052.

## Tests

- `application-design.test.ts`: quantities added up exactly, typed lines, GGRC rates with the design's own quantity, and the reasons a design isn't used.
- `quotation-from-application.test.tsx`: the button, the filled builder through to the saved subsidy, no design to give, a failed read, another lead's application, the offer, and an item with no price.
- Checked in the browser on mocks, on a phone and a desktop, in light and dark.
- Not checked on the real backend: the endpoint doesn't exist yet.
