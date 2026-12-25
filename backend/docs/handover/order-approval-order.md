# Order approval order: backend ready (FS-094)

Client list item 1. A sales order's approval now runs:

**Accounts → District Manager → State Manager → Regional Manager → MD/CEO → Dispatch**

- The managers join by amount, as before: each one whose limit does not cover the total passes it up.
- The **MD/CEO** joins only when the total is above the Regional Manager's limit.
- **Industrial orders are unchanged:** State Manager → Regional Manager → MD/CEO → Accounts → Dispatch.
- Complaint refunds, replacements and quotation discounts are unchanged.
- **Orders already in approval keep their old steps.** Only orders submitted (or resubmitted) after the deploy get the new order.

## What to check in the screens

No endpoint or field changed. Check these:

1. **The approval timeline** on an order: read `approval.steps` in order. The first step of a new sales order is `account_manager`. Don't assume the District Manager is first.
2. **"Waiting for" text:** take the role of the first undecided step (`approval_waiting_on` on the list).
3. **Managers' approval queue:** a new order appears only after Accounts approves it. "Include below" does not show Accounts' steps.
4. **Approval limits screen:** sales orders gain an **MD/CEO** row (`role: "md_ceo"`, `doc_type: "sales_order"`).
   - Only the MD may be unlimited. A blank Regional Manager limit is refused with `422` on `max_amount`, in any territory.
   - Add the line: "The MD/CEO approves only orders above the Regional Manager's limit."

## Stand-ins

Where the Regional Manager had no sales-order limit, it is now ₹25,00,000, so orders above that reach the MD. Prod's limits are kept as they are.
