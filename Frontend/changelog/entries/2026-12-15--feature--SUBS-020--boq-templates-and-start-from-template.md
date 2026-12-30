---
date: 2026-12-15
type: feature
title: BOQ templates in Subsidy masters, and Start from template in the calculator
dataIds:
  - SUBS-020
  - SUBS-021
  - APP-017
  - SITE-001
author: Claude
breaking: false
---

## Before

A co-ordinator typed every head-unit and field-unit line of a subsidy calculation by hand: item, unit, rate and quantity, for each crop block. The client keeps these as BOQ workbooks (client item 6, "subsidy templates"). The backend shipped BOQ templates (FS-108, #288, handover `boq-templates.md` rev 3), and nothing on the frontend used them.

A line's rate took two decimals, though the backend takes four (FS-056: paise per metre), and a line carried no product.

The app's update check (APP-017) and the website (SITE-001…012) stayed mocked in `partial` mode, waiting for the dev API to serve #280.

## Now

**Subsidy masters → BOQ templates** (SUBS-020), for whoever may edit masters:

- The list shows each template's system, its state or "All states", its head-unit and field-unit row counts, and when and by whom it was saved. **Show retired** adds the retired ones, marked.
- **New template**, or a template opened, gives the editor:
  - name, system (drip or mini sprinkler, fixed once made), a state or every state, and notes;
  - **Head unit** and **Field unit** rows. Each row is a product, a quantity kind (Fixed, Per hectare, Typed each time) and a quantity. Rows move up and down, or are removed.
  - The product search offers only active, subsidy-eligible products that suit the block (head or both for the head unit; field or both for the field unit). The same product may be added twice.
- A row fill would leave out shows why: "No longer sold", "Not subsidy-eligible", "Now a head-unit item". It must be removed or replaced before saving.
- The checks the backend makes are shown on the field before sending: a name of 2 to 120 characters, at least one row, a quantity above 0 with at most three decimals, and whole numbers for a fixed NOS quantity.
- Refusals from the backend land where they belong:
  - `rows[i].qty` and `rows[i].product_id` on their row;
  - `name_taken` on the name: "A template with this name exists (it may be retired).";
  - `stale_version`: "Someone changed this template. Reload to see their version.", with **Reload their version**;
  - `template_retired`: "Restore it first."
- **Retire** and **Restore** work in place. A retired template is read-only until restored.
- Anyone without `masters.edit` sees no tab. A link to it explains that only administrators of masters manage templates.

**Start from a BOQ template** (SUBS-021), above the lines on the subsidy calculator, **Start a subsidy application** and a subsidised quotation's subsidy step (drip and mini sprinkler; Sprinkler works out its own lines):

- It lists the system's templates for the farmer's state:
  - the chosen scheme's state on the calculator;
  - the lead's area when starting an application;
  - the quotation's place of supply on a quotation, which sends `quotation_id` so its price date, tier and chosen list are used.
- **Fill lines** waits until every crop block has an area: per-hectare quantities follow it. When lines are already typed, it asks "Replace the lines?" first.
- Head-unit lines come once; field-unit lines come in every crop block.
- A rate or quantity the backend leaves null stays blank, **never 0**. It is marked in yellow ("Type it"), counted ("4 rates or quantities to type"), and the subsidy waits until it is typed.
- Line warnings (Provisional rate, Rate from the general list, Quantity rounded up) show under their line, and go when that field is typed. Warnings for the whole fill (a skipped row by its product, no price list, mixed lists, another state's template, the scheme's GST or portal rates, no head unit, no scheme) show once above.
- The **Lines filled** confirmation names the template and the price lists the rates came from (the response's `price_lists`), a provisional one marked so. A fill without a quotation sends the place of supply. The backend then prices from the subsidised list in force for that state, at the farmer tier, on today's date. It falls back to a general list (`rate_from_general_list`), or leaves the rate blank (`no_rate`), and that line stays typeable.
- After an area or the group area changes, it says so and offers **Fill again**.
- A refused fill says why: a retired template ("Pick another.", and the list reloads), too many crop blocks for a large template, or the quotation's refusal.

Lines filled from a template send `product_id` to `/subsidy/calculate` and `PUT /quotations/{id}/subsidy`. Renaming the item drops it. A line's rate now takes four decimals, and filled rates show "4850.00" rather than "4850.0000".

`unbuiltHandlers` is empty: the dev API serves #280 (seen in `/openapi.json` on 15 Dec), so `partial` mode now sends the app's update check and the website to the real API.

**No blank overscroll below the app.** Labels hidden for screen readers (`sr-only`, absolutely placed) inside the scrolling content were placed against `<body>`, not the scroller. They escaped its clipping and made the page itself scroll into empty space below the shell: about 430 px on a BOQ template, more on a phone, and on the calculator's line editor before. The scroller (`<main>`) is now `relative`, so they stay inside it. The page is exactly the window's height on the dashboard, leads, calculator, Subsidy masters, quotations and products, on desktop and phone.

Everything works on a phone and in dark mode; screenshots are in `Docs/screenshots/subsidy/` (`boq-templates-*`, `boq-template-editor-*`, `start-from-template-*`).

## Discussion

- **Where the admin screen lives.** The handover says "Admin › Subsidy › BOQ templates". It is a tab in Subsidy masters, beside the tables it belongs with, hidden from anyone without `masters.edit`. A template is not a scheme's: the scheme picker above the tabs doesn't filter it.
- **The editor's URL.** `?table=templates&template=<id>` (or `new`) opens the editor, and `&retired=true` the retired ones, so a template can be shared as a link.
- **Which state, on the standalone calculator.** It has no lead, so the chosen scheme's state is the place of supply. A scheme not linked to a state shows no templates, rather than guessing.
- **Blank lines are never 0.** The handover's rule. The calculation's own check refuses a blank rate or quantity on a filled line ("No rate on the price list. Type it.", "Type the quantity."). The `no_rate` warning isn't repeated under the line.
- **The fill keeps no Idempotency-Key.** It stores nothing; the API client still adds one, which the backend ignores.
- The mock follows the backend's rules (`domain/boq_templates.py`): round up to the unit's decimals, per-hectare head rows on the group area or else the crops' total, at most 200 lines in all and 10 crops, the warnings in the same words, and the permissions.
- `SearchCombobox` in `record-pickers.tsx` is now exported, so the template's product picker reuses it.
- Not yet checked signed in against the dev API (no 🔌). Next: walk Subsidy masters → BOQ templates and a fill on the test box, once a template exists there.

## Files changed

- `src/features/subsidy/api/boq-templates.schemas.ts`, `.api.ts`, `.queries.ts`, `.mutations.ts` — the contract: list, get, create, `PUT`, retire, restore, fill.
- `src/features/subsidy/lib/boq-template-draft.ts` — the editor's working copy, its checks, the request, and the backend's `rows[i]` fields mapped back to rows.
- `src/features/subsidy/lib/template-fill.ts` — the fill's areas, applying it to the calculator, the warnings by line and once, whether the areas changed, and the confirmation's source (`fillSourceText`).
- `src/features/subsidy/components/boq-templates-panel.tsx`, `boq-template-editor.tsx`, `boq-product-picker.tsx` — the admin tab.
- `src/features/subsidy/components/start-from-template.tsx` — Start from a BOQ template.
- `src/features/subsidy/components/subsidy-calculator.tsx` — `SystemCalculator` takes a `template` source; the calculator passes the scheme's state.
- `src/features/subsidy/components/start-application.tsx`, `src/features/quotations/components/quotation-subsidy.tsx` — pass the lead's area, or the quotation.
- `src/features/subsidy/components/calculator-inputs.tsx` — filled lines: blanks marked "Type it", notes under the line, renaming drops the product.
- `src/features/subsidy/lib/calculator-draft.ts`, `src/features/subsidy/api/subsidy.schemas.ts` — `productId` and notes on a line, `filledFrom` on the draft, `product_id` sent, four-decimal rates.
- `src/features/subsidy/components/subsidy-masters.tsx` — the BOQ templates tab.
- `src/features/schemes/components/record-pickers.tsx` — `SearchCombobox` exported.
- `src/components/layout/app-shell.tsx` — the scroller is `relative`: no blank overscroll below the app.
- `src/mocks/handlers/boq-templates.ts`, `src/mocks/data/boq-templates.ts`, `src/mocks/db.ts`, `src/mocks/data/reference.ts` — the mock and its seed.
- `src/mocks/handlers/subsidy.ts` — the calculation mock takes `product_id` and four-decimal rates, and refuses unknown keys like the backend.
- `src/mocks/handlers/index.ts`, `index.test.ts` — the template handlers; `unbuiltHandlers` emptied.
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md` — SUBS-020, SUBS-021.
- `Docs/Plan.md` §9, `Docs/Tested-Features.md`, `Docs/screenshots/subsidy/` — records.

## Tests

- `src/features/subsidy/api/boq-templates.test.ts`:
  - `[SUBS-020] BOQ templates`: list by state with the all-states ones; retired ones only on request; row problems; 403 and 404 for a co-ordinator; create; name taken; wrong block; a typed row with a quantity; replace with the version; stale version; retired; restore.
  - `[SUBS-021] Fill a BOQ template`: head lines once and field lines per crop, rounded up; a skipped row; four-decimal rates; `no_rate` paths; too many crops; a retired template; another state; a group area below the crops.
- `src/features/subsidy/lib/template-fill.test.ts`:
  - `[SUBS-021]`: areas only when every crop has one; nulls stay blank and block the calculation; `product_id` sent; rates tidied; banners; areas changed; the confirmation names the price lists.
  - `[SUBS-020] BOQ template editor draft`: the checks, the request order, `rows[i]` mapped back, moving rows, starting from a template.
- `src/features/subsidy/components/boq-templates-ui.test.tsx` — `[SUBS-020] BOQ templates in Subsidy masters`: list and Show retired; a row problem blocks saving until removed, then saves; a taken name on its field; stale version with Reload; retire and restore; no tab for an employee.
- `src/features/subsidy/components/subsidy-calculator.test.tsx` — `[SUBS-021] Start from template`: waits for the areas; fills; blanks marked and counted; the skipped row; an area change offers Fill again; confirm before replacing. The status checks now skip the async button's empty status region.
- `src/features/subsidy/lib/calculator-draft.test.ts` — a line's rate takes four decimals.
- `src/mocks/handlers/index.test.ts` — `partial` mode mocks nothing.
- The overscroll, by hand in Chromium: `document.documentElement.scrollHeight` equals `innerHeight` on six screens at 1440 and 360 wide (it was 1,433 against 1,000 on a BOQ template).
- By hand: `npm run dev`, then sign in as Admin:
  1. Open Subsidy masters → BOQ templates. Open "Drip 16 mm inline, 1.2 m lateral", remove the old ball valve, and save.
  2. Open Subsidy → Calculator → Drip. Enter an area and a spacing, then **Fill lines**.
