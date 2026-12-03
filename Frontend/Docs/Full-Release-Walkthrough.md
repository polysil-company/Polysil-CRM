# Polysil Sarthi: full walkthrough of the app

*Your Digital Business Partner.* Covers everything in the full release that went to production on 23 Nov 2026.

This guide explains what each part of the app is for, where to find it, the tabs it has, and what you can do there. It follows the app's own menu, top to bottom. Use it to prepare for the client demo, or read it alongside the app.

How to read it:
- **Where:** where to click in the menu.
- **Tabs:** the tabs across the top of that screen.
- **What you can do:** the main actions, with the button names as they appear on screen.
- **Who:** the roles that see it. Everyone else doesn't have it in their menu, and typing its address shows "You don't have access to this page".

---

## Contents

1. [Before the demo: checklist](#1-before-the-demo-checklist)
2. [A suggested demo order (45–60 minutes)](#2-a-suggested-demo-order-4560-minutes)
3. [Getting around: sign-in, menu, search, bell, phone app](#3-getting-around)
4. [Who sees what: roles](#4-who-sees-what-roles)
5. [Overview: Dashboard, Messages, Org chart, Help](#5-overview)
6. [Sales: Leads, Customers, Quotations, Sales orders, Approvals, Subsidy, Targets, field tracking](#6-sales)
7. [Service: Complaints, Ratings, Tasks](#7-service)
8. [Channel: Partners, Marketing material, Campaigns, Schemes, Rewards](#8-channel)
9. [Operations: Accounts, Receipts, Dealer commissions, Dispatch, Stock](#9-operations)
10. [Admin: Reports, limits, masters, products, settings, users](#10-admin)
11. [Pages without sign-in: enquiry form, quotation link, dealer application, farmers' portal](#11-pages-outside-the-app)
12. [What a dealer or distributor sees](#12-what-a-dealer-or-distributor-sees)
13. [End-to-end flows to show](#13-end-to-end-flows)
14. [Known gaps and things to say if asked](#14-known-gaps)

---

## 1. Before the demo: checklist

- **Logins.** Have one staff login per role you want to show, at least:
  - Admin-Sales Co-ordinator (sees almost everything);
  - a Field Officer;
  - a State or District Manager (for approvals);
  - an Account Manager.

  For a dealer, have a dealer's mobile that can receive the WhatsApp sign-in code.
- **Two browser windows,** for example a normal window and a private window. Sign in as the Field Officer in one and the Manager in the other, so an approval can be shown live.
- **WhatsApp safety.**
  - Use a team member's mobile number on demo leads, never a real farmer's.
  - When sending a quotation, you can choose to send it **without a message** and copy the link instead.
- **Gujarat subsidy calculator.** On production it needs the GGRC subsidy tables loaded first (see [Known gaps](#14-known-gaps)). Check **Subsidy → Calculator** before the demo. If it says "No subsidy tables in force", either skip the subsidy part or show it on the test site.
- **Optional features that are switched off by default.** Turn them on before the demo if you want to show them:
  - Dealer tasks: **Company settings → Dealers → tasks for dealers**;
  - Farmers' portal: **Company settings → Customers**;
  - Complaint escalation: **Company settings → Complaints**.
- **Phone.** Install APK 0.1.2 or later from the GitHub releases page if you want to show the Android app, Duty and the back button.

---

## 2. A suggested demo order (45–60 minutes)

| # | Time | Show | Sign in as |
|---|---|---|---|
| 1 | 3 min | Sign-in page, the menu, **Ctrl + K** search, light/dark mode, the bell | Admin |
| 2 | 4 min | **Dashboard**: figures, pipeline, lead sources, area by system, orders against target, setup check | Admin |
| 3 | 8 min | **Leads**: new lead, filters, a lead's page (timeline, stage, assign, tasks, documents), duplicates, QR codes | Field Officer |
| 4 | 8 min | **Quotation**: build with live pricing, a discount above the limit, ask for approval, then approve in the other window, send, record "Accepted" | Field Officer + Manager |
| 5 | 6 min | **Sales order** from the quotation, submit, approval chain, Accounts queue, record payment, Dispatch queue, record a dispatch, warranty | Officer → Manager → Accounts → Dispatch |
| 6 | 5 min | **Complaint**: raise, manager check, QC verdict, refund through Approvals | Officer → Manager → QC |
| 7 | 5 min | **Subsidy**: calculator, start an application from a lead, the stages, documents, reports | Field Officer / Admin |
| 8 | 5 min | **Channel**: partners, dealer application link, schemes, rewards, marketing material, campaigns | Admin |
| 9 | 4 min | **Field team**: team map, a day's route, visits; Duty in the Android app | Manager / phone |
| 10 | 4 min | **Reports**: the ten reports, forecast, insights, Excel/PDF download; **Targets** | State Manager |
| 11 | 3 min | **Admin**: masters, products & prices, approval limits, company settings, users | Admin |
| 12 | 2 min | **Dealer's view**: their menu, ledger, schemes, rewards | Dealer |

---

## 3. Getting around

**Sign in**
- **Staff** sign in with their work email and password. A temporary password set by an administrator must be changed on first sign-in.
- **Dealers, distributors and sub-dealers** sign in with their mobile number and a one-time code on WhatsApp.
- **Farmers** (only when the farmers' portal is on) sign in the same way, with their mobile number and a WhatsApp code.

**The menu (left side)**
- It is grouped into **Overview, Sales, Service, Channel, Operations, Admin**. Each person sees only what their role allows.
- **Ctrl + B** (⌘ + B on a Mac) folds the menu into icons.
- On a phone, the menu is behind the ☰ button.
- Live counts next to the items: **Leads**, unread **Messages**, **Approvals** waiting on you, and orders waiting in the **Accounts queue**.

**Search from anywhere: Ctrl + K** (⌘ + K on a Mac, or the search button on a phone)
- Before typing, it shows the actions you may take ("New lead", "New quotation" …).
- From 3 characters, it also finds **records**:
  - leads and customers, by number, mobile or name;
  - quotations, orders and complaints, by number.

**The top bar**
- The page title and a one-line description of the page.
- **🔔 Bell:** notifications such as approvals, assignments, complaint escalations and subsidy updates. Each opens its record.
- **Sun/moon:** light and dark mode.
- **Account menu:**
  - Change password;
  - Email preferences, which appear only once email is set up on the backend;
  - Sign out.

**Everywhere**
- **Download Excel** is on almost every list, with **Other formats → CSV** beside it. Reports also download as **PDF**. Downloads follow the filters on screen.
- **Documents:** leads, quotations, orders and dispatches each have a **Documents** card for attaching a PO, payment slip, invoice, transport receipt or photo (JPEG, PNG, WebP, HEIC or PDF, up to 10 MB).
- Filters and pages are kept in the page address, so a copied link opens the same filtered view.

**The Android app (Polysil Sarthi)**
- It is the same app as the website, plus **Duty**, which records the route in the background.
- The phone's back button goes to the previous screen, and leaves the app only from the first screen.

---

## 4. Who sees what: roles

Staff roles, from field level up:
- **Field Officer:** their own leads, quotations, orders, tasks, visits, complaints and subsidy files, and their own targets.
- **District Manager / State Manager / Regional Manager:** everything in their area and their team's work. They approve discounts, orders and refunds up to their limit, and set their team's targets.
- **Admin-Sales Co-ordinator** and **MD / CEO:** the whole company, all masters, settings and users. The MD / CEO is the top approver for industrial orders.
- **Account Manager:**
  - the Accounts queue, Receipts and Dealer commissions;
  - the payment step on orders and refunds;
  - partners' ledgers and credit.
- **Dispatch Manager:** the Dispatch queue, recording dispatches and Stock.
- **QC / QA Manager:** the QC verdict on complaints, and choosing the remedy.
- **State Co-ordinator, Marketing, Support:** their own functional areas. For example, Marketing has Campaigns and Marketing material; Support handles complaints.
- **Board of Directors:** read-only views.

Partner roles (sign in by mobile):
- **Distributor, Dealer, Sub-dealer:** a smaller menu with their own business only. See [section 12](#12-what-a-dealer-or-distributor-sees).

> Roles' access is set in the backend, not on screen. If someone sees too much or too little, it is a role-permission change, not an app change.

---

## 5. Overview

### Dashboard
**Where:** Overview → Dashboard. Everyone lands here after signing in.

**What it shows**
- **Four figures:** open pipeline (₹), new leads, conversion rate and overdue follow-ups, each with its change against the previous period.
- **Pipeline by stage:** count and value at each lead stage.
- **Lead sources:** where leads come from (WhatsApp, website, QR codes, field, dealers …).
- **Follow-ups due:** the next follow-ups, with overdue ones marked.
- **Area by irrigation system:** land (hectares) on open and won leads, per system (Drip, Sprinkler, Mini Sprinkler …).
- **Orders against target:** this month and the five before, sold against target (for example "₹9.84 L of ₹12 L · 82%").
- **Setup check** (Admin-Sales and MD only): people or partners with something to fix, each with a link to them:
  - field staff in an office with no area;
  - area roles with no area;
  - staff with no manager above them;
  - staff on the System office;
  - partners with no area.

**Demo point:** a Field Officer sees only their own numbers, a District Manager their district, a State Manager their state.

### Messages
**Where:** Overview → Messages. Staff only.
- **Direct messages:** one-to-one chats with a colleague, grouped by day, with unread counts.
- **Group chats:** the people icon → **New group**, with a name and members (up to 50).
  - **Group info** shows the members, **Add people** and **Leave the group**.
  - The group's manager can rename it and remove people.
- **Share a lead** with a colleague from the lead's page. The message carries a link to the lead.

### Org chart
**Where:** Overview → Org chart. Staff only.
- Your own reporting line above you, and your team below you as a tree, with counts by role.
- Click a name to see their part of the chart.
- Admins see the **whole company**, including staff who can't be placed in it.

### Help
**Where:** Overview → Help.
- Everything you may do in the app, grouped by module. Each item links to where that action starts.
- A filter box ("quotation", "payment" …).
- It follows your permissions, so a dealer sees only theirs.

---

## 6. Sales

### Leads
**Where:** Sales → Leads.
**Tabs** across the top of the sales screens: **Leads · Customers · Quotations · Sales orders**.

**The list**
- Search by name, part of the mobile number, or the inquiry number.
- **Filters:**
  - **Stage** (each stage explained in one line), **Source**, **Type**, **Campaign**;
  - **Area:** pick districts, or open a district to pick talukas.
- Sort by customer or value. **Download Excel**.
- **Possible duplicates** button: the queue of leads that look like the same person. Staff only.
- **Deleted leads:** only for roles that may delete. Each deleted lead can be **restored**.

**New lead**
- Name, mobile, territory (district → taluka → village), type, irrigation system, source, campaign, estimated value, crops (up to 10) and land (hectares, with acres shown beside).
- A possible duplicate is flagged when the lead is saved.
- Lead type **Dealership** is for someone who wants to become a dealer. See Channel partners → Dealer applications.

**A lead's page**
- **Details:**
  - stage and priority (hot, warm or cold);
  - contact, territory, owner and office, channel partner;
  - lead score, crops and land, dates;
  - possible duplicates.
- **Update stage:** Contacted → Qualified → (quotation stages) → Won or Lost.
  - Lost needs a reason.
  - A lost lead can be reopened.
  - A lead with no activity for a while turns **Dormant**, and can be reopened.
- **Assign:** the owner (a person) and the channel partner (dealer or distributor).
- **Edit** and **Delete** (only roles that may delete).
- **Activity / timeline:** every event as a sentence ("Ravi Joshi moved the lead from Qualified to Lost …"). **Add a note** here.
- **Cards on the lead:**
  - its quotations and its tasks and meetings;
  - **Meeting minutes:** who was there and what was discussed. Each action item becomes a task.
  - its documents and its complaints;
  - **Subsidy application** (for subsidised leads);
  - **At a glance:** quotations, orders, money received, complaints, visits and the subsidy stage, plus other leads on the same mobile.
- **Open the customer:** the customer record the lead belongs to.

### QR codes
**Where:** Sales → QR codes. Staff only.
- **New QR code:** a name, plus an optional campaign, dealer and area.
- **Download to print** (PNG) and **Copy link**.
- Scanning the code opens the public **enquiry form** (see [section 11](#11-pages-outside-the-app)). The new lead carries the code's dealer, campaign and area.
- The list shows how many leads each code brought.
- **Switch off** turns a code off without changing it: printed copies keep working as plain website enquiries.

### Customers
**Where:** Sales → Customers.
- When a lead becomes Qualified, a customer record is created for that mobile number.
- Search by name or mobile (from 3 characters), and filter by area.
- **A customer's page** shows:
  - all their leads (with source and campaign), quotations and orders;
  - one timeline across all their leads.
- **Edit** corrects the details.
- **Record consent / Withdraw consent:** whether the customer agreed to be contacted.

### Quotations
**Where:** Sales → Quotations, or **New quotation** on a lead's page. A quotation always starts from a lead.

**The list**
- Number, version, lead, party, status, type, owner, dates and total.
- Filter by status and type. **Show older versions**. **Download Excel**.

**The builder**
- Pick products by typing; the full product name is shown. Then quantity and up to three discount tiers.
- **Live pricing:** rate, taxable value, GST (CGST + SGST, or IGST) and total, calculated by the backend as you type.
- **GST per item:** each item starts on its HSN's GST slab and can be changed (shows "Changed from 18%").
- **Other charges:** Transportation (freight), Installation charges (18% by default) and Fittings material charges, each with its own GST.
- **Import from Excel:** adds many items at once. Upload the file, match the columns, check the rows, then add them.
- **Sale types:**
  - Commercial and Industrial;
  - **Subsidised:** the subsidy is calculated on the quotation;
  - **Export:** buyer's country, no GST under the LUT;
  - **Sample:** free or charged, per company settings.
- Prices come from the price list for the lead's state, dealer tier and sale type.

**After saving**
- **Ask for approval** when the discount is above your limit, with a reason. The request goes to the manager's **Approvals** inbox.
- **Send:**
  - on WhatsApp to the customer's mobile with the PDF; or
  - **without a message**, then copy and share the link yourself.

  Sending gives the quotation its number and 45 days' validity.
- **Open PDF**.
- **Record the customer's answer:**
  - Accepted: the lead becomes Won;
  - In negotiation;
  - Rejected.
- **Revise:** makes the next version (v2 …) at today's prices. **Versions** lists them all.
- **History:** drafted, sent, opened by the customer, answered, each approval step.
- **Documents**, and a **Delete** button for drafts only.

### Sales orders
**Where:** Sales → Sales orders.

**Ways to make an order**
1. **Place order** on an accepted quotation.
   - A dealer's several accepted quotations can become **one consolidated order**.
2. **New order** typed in directly, from a lead or from the orders list.
   - **For a dealer or distributor:** staff can type an order in for a partner; it is priced at the partner's rates.
   - **Through a dealer or distributor:** on a farmer's order, the dealer it goes through.
3. **Subsidised order**, for one farmer's lead or several. It has a Subsidy card: material, scheme's share and farmer's share.
4. **Export** and **Sample** orders.

**The list**
- Status ("Waiting on Accounts" …) and how much has shipped (a bar).
- Filters: status, type, **Only my orders**, **Area**, **Office**. **Download Excel**.

**An order's page**
- **Lines** with ordered, sent, open and short quantities; totals with GST.
- **Approval chain**, step by step: managers by value, then **Accounts**, then **Dispatch**. Each step shows who decided, when, and their remark.
- **Stock:** the warehouse it ships from, and each line's availability ("Short by …" in amber; this never blocks the order).
- **Schemes:** discounts, credits and points the order gets. **Reward points:** a dealer can use points, up to 10% of the order.
- **Payments:** To pay, Received and Balance. **Record payment**, and **Plan instalments** (up to five).
- **Dispatches:** each dispatch with its challan, invoice, transporter and vehicle, plus its documents.
- **Warranty** (once shipped): each line's warranty status and end date.
- **Ratings** (once shipped): **Rate installation** and **Rate** each product.
- **Complaints** raised on the order.
- **Open PDF**, once approved. There is a **customer copy**, and a staff-only **internal copy** with the full approval trail.
- **Actions:**
  - Submit for approval, or **Submit again** after a return;
  - Cancel, with a reason;
  - **Amend order…**: brings an approved, unshipped order back to draft under the same number, and it needs approval again.

### Approvals
**Where:** Sales → Approvals. Only people who approve: managers, Accounts and Dispatch.
- One inbox, oldest first, for:
  - **quotation discounts**: with the salesperson's reason and "GST changed on 1 line" where it applies;
  - **sales orders**: one step at a time;
  - **complaint refunds**.
- **Approve**, or **Reject** with a reason (required). At the Accounts step every decision needs a remark, and a refund needs the payment reference (UTR or cheque number).
- **Include steps below me:** covers for a manager on leave.
- A step that nobody's role covers shows "No District Manager to decide. With the next manager up."

### Subsidy
**Where:** Sales → Subsidy. Staff only; dealers don't see it.
**Tabs:** **Applications · Reports · Calculator**.

**Calculator**
- Three systems as tabs: **Drip, Mini Sprinkler, Sprinkler**.
- Enter crop and inter-crop, area, lateral and crop spacing, field-unit items, head unit, installation and so on.
- The result:
  - all **eight farmer categories**, with the subsidy and what the farmer pays;
  - warnings;
  - each block's spacing and the unit cost the scheme allows;
  - the full summary.
- The scheme follows the state. Gujarat is GGRC; Andhra Pradesh, Chhattisgarh, Rajasthan and Uttar Pradesh have their own inputs. A scheme picker appears once two or more schemes are active.
- Nothing is saved; the calculator is for checking figures.

**Applications (the subsidy file)**
- **Start subsidy application** on a subsidised lead's page:
  1. the calculation;
  2. the farmer's category;
  3. the survey number.

  Starting it makes the lead **Won** and opens the file at stage 4.
- **The worklist:**
  - number, status, Reg. No., subsidy, farmer, stage and **days in the stage**;
  - filters for status and stage, and a search;
  - **Download Excel**.
- **A file's page:**
  - current stage and days in it, Reg. No., days since inward;
  - the figures: subsidy, farmer's share, total cost and area;
  - every stage entry, with who entered it and the remark;
  - **Dispatched on**, taken from the order.
- **Record stage:** a form built for each stage, with dates, amounts and text.
- **Documents:** a 20-item checklist, with files uploaded against each item.
- **PIMS sheet** download (Gujarat GGRC files only).
- **Cancel** (with a reason). **Reopen** a closed file (Admin-Sales and MD only).
- **Dealer commission (stage 18):** recorded on a fully paid file, then approved and paid by Accounts.

**Reports**
- **Stages:** applications, cost, subsidy and farmer share per stage, and the oldest waiting.
- **Supply:** supplied and not supplied, by district.
- **Ageing:** six durations per file, for example inward to submission, or WO to TPA received.

### Targets
**Where:** Sales → Targets. Staff only.
- **Your month:** order value, orders, leads won and visits, each against its target, with a bar.
- **Your team:** a card per person below you, plus everyone together.
- Move a month back or forward.
- **Set targets** (managers and admins), per person per month. A past month can be changed by an administrator only.

### Field team: Team map, Duty, Visits
**Team map** (Sales → Team map, for managers):
- Each person on the map:
  - on duty, not heard from in 15 minutes, or off duty;
  - last seen, battery level, and an open visit;
  - a faked location, marked in red.
- It refreshes every minute.
- Click a person to see **a day's route**:
  - distance, time on duty, stops and visits;
  - the path on the map;
  - each visit with its lead, outcome, notes and photos.

  Use the arrows to move a day back or forward.

**Duty** (Sales → Duty, **only inside the Android app**):
- **Go on duty** starts recording the route in the background. **Go off duty** stops it.
- The first time, the app asks for location consent and the phone settings it needs: location "Allow all the time", battery optimisation off, notifications.

**Visits** (Sales → Visits):
- **Check in** at a lead, a dealer or a named place. The location is taken automatically.
- Add up to 3 photos.
- **Check out** with the outcome (Met, Not available, Follow up, Other) and a note.
- **My visits** lists the day's visits.

---

## 7. Service

### Complaints
**Where:** Service → Complaints, or **Raise a complaint** on a lead's or an order's page. Dealers can raise them too.

**The list**
- Number, status, severity, a red **Late** (or "Response/Resolution target missed"), contact, type, dealer, owner and age.
- Counts at the top: waiting for a check, with QC, late.
- **Waiting on me:** for managers and QC.
- Filters for status, severity and type, plus **Late only** and **No owner**. **Download Excel**.

**The flow**
1. **Raise:**
   - type, severity, what went wrong, contact and mobile, location, dealer;
   - **challan and supply date**, registration and PIMS numbers;
   - the products, with how many were supplied and how many are defective.

   Each line shows whether it is in or out of warranty. Then **Submit**, which gives it a number (Poly/Comp./2026-27/GJ/NN) and starts the response and resolution clocks.
2. **Manager's check:** approve it to QC (optionally changing the severity or the owner), or return it to the raiser to fix.
3. **QC verdict:**
   - **Approved** means a defect was found and a remedy follows;
   - **Rejected** means no defect, and the complaint closes.

   QC also records the sample's received, tested and field-visit dates.
4. **Remedy** (QC chooses):
   - **Refund:** goes to the managers by amount, then Accounts, who enter the payment reference. Paying it closes the complaint.
   - **Replacement order**.
   - **No action**.
5. **Reopen** a closed or rejected complaint, with a reason. By default this is allowed within 30 days, at most twice.

**Also on the complaint**
- **Files:** photos, documents and challans.
- **Targets card:** the response and resolution times, met or missed.
- **History**, and **Rate service** once it is closed.

### Ratings
**Where:** Service → Ratings. Staff only.
**Tabs:** **Ratings · Summary**.
- **Ratings** come from three places:
  - **Rate installation** and product ratings on a shipped order;
  - **Rate service** on a closed complaint;
  - farmers, from the farmers' portal.
- Each rating is 1–5 stars with a comment. A filter shows the **1 or 2 star** ones, the unhappy customers.
- **Summary:** by dealer, product or kind, with the average and count, lowest first.
- **Dealer rating** (on a partner's page and in the dealer's ledger): a score out of 5 built from:
  - days to full payment;
  - order value;
  - customer feedback.

### Tasks
**Where:** Service → Tasks. Staff only.
- **My day:** overdue tasks first, then today's by time. Move day by day.
- **Team** (managers): due, done and overdue per person. Click a person to see their day.
- **All tasks:** with filters for status, kind, person and overdue only, plus **Download Excel**.
- **New task:**
  - what to do and its kind (call, visit, meeting, follow-up, other);
  - the day and time;
  - who it's for (you or your team), and the lead it's about.
- **Done** asks what happened (and, for a meeting, whether the gift was shown). You can also cancel, reopen, edit or reassign a task.
- **Meeting minutes** have their own page. Their action items become tasks.
- **Tasks for dealers** (when switched on in Company settings): managers can give dealer users tasks, and dealers see them under their own **Tasks**.

---

## 8. Channel

### Channel partners
**Where:** Channel → Channel partners.
**Tabs** (staff): **Partners · Dealer applications**.

**Partners**
- Distributors, their dealers, and the dealers' sub-dealers.
- Search, filter by type and Open/Closed, and **Download Excel**.
- **A partner's page** has four cards: where it sits, business, contact, and credit terms. Also:
  - **ledger and credit**: limit, exposure and available credit, plus every order, benefit and receipt with a running balance;
  - the dealer rating;
  - **See the dealers under it**.
- **Add** a distributor, dealer or sub-dealer:
  - territory, code, GSTIN (checked against the GST record, which fills in the name and address), PAN, contact and credit terms.
- **Edit**, **Close / Reopen** (closing signs out the partner's users), and **Import from Excel**.

**Dealer applications** (recruiting a new dealer or distributor)
1. **Start an application:** the firm, contact, mobile and area. Then share the link (**Copy** or **Share on WhatsApp**).
   - Winning a **Dealership** lead also starts one.
2. The applicant fills in the **data sheet** on their phone (see [section 11](#11-pages-outside-the-app)):
   - business details, bank, working capital, premises, people, past installations;
   - documents: GST certificate, PAN, cancelled cheque, shop photo.
3. Staff can **Edit details**, **Submit for them**, send a **New link**, or **Withdraw**.
4. **Deposit:** record what was paid. Settings name who may lower or waive it. Approval waits until it is paid.
5. **Decide:** State Manager or above. Approve (with a dealer code), return with what to fix, or reject. Approving creates the partner.
6. **Printed forms:** **Blank form**, **Download PDF** (filled in) and "print and sign" for the applicant.

### Marketing material
**Where:** Channel → Marketing material. For staff and dealers.
**Tabs:** **Order material · Orders · Catalogue**.
- **Order material:** add caps, banners, kits and so on. The basket shows the value and the company's and dealer's shares.
  - Staff can order for a dealer or for their office.
  - A dealer orders for itself.
- **Orders:** Mine, To approve, To send, All.
  - **Approve** or **Refuse** (District Manager); nobody approves their own order.
  - **Record dispatch** (Marketing team), and **Cancel**.
  - **Download Excel**.
- **Catalogue** (Marketing / Admin): items with today's price and the company's share. Add, change or switch off items.

### Campaigns
**Where:** Channel → Campaigns. Staff only.
- Fairs, farmer meetings and drives, with their cost.
- Each campaign shows its **leads, won, lost, open, sales, cost per lead and cost per win**, with **See its leads**.
- Leads and QR codes can be linked to a campaign, and the leads list filters by campaign.
- Add, edit, switch off or delete campaigns.

### Schemes
**Where:** Channel → Schemes.
**Tabs:** **Schemes · Credits**.
- **Schemes:** dealer schemes, such as "5% off, up to ₹50,000 on orders of ₹2,00,000 or more", points, or credits for the next order.
  - Each has dates, a status (running, scheduled, ended or switched off), and who it's for: territories, partner types, partners, products or categories.
  - **New scheme**, **Edit** and **Switch off** (Admin).
- **Standing:** in a monthly or quarterly scheme, what has been delivered so far against the target, and what's left.
- **Credits:** credits earned by each dealer, when to use them by, and the order they were used on.
- **On orders:** applied automatically. The order's Schemes card shows the discount, credits and points.
- **Dealers** see only the schemes that apply to them.

### Rewards
**Where:** Channel → Rewards.
**Tabs:** **Points · Gifts · Gift desk · Earning rules · Point value** (the last three for Admin and approvers).
- **Points:** the balance, what it is worth on an order today, and every change to it.
- **Gifts:** the gift catalogue, cheapest first. A dealer redeems points for a gift.
- **Gift desk:** gift requests. **Mark sent**, or **Refuse** (the points go back).
- **Earning rules:** how points are earned, with dates and expiry.
- **Point value:** how much a point is worth, and the most that can be used on one order.
- A dealer can use points on their order, up to 10% of the order.

---

## 9. Operations

### Accounts queue
**Where:** Operations → Accounts queue. Accounts and Admin; the menu shows a count.
- Submitted orders waiting on Accounts' payment check.
- **Decide in Approvals** opens the decision. **Download Excel**.

### Receipts
**Where:** Operations → Receipts.
- **Record a payment:**
  - the dealer, mode (NEFT, UPI, cheque, cash …), reference, date and amount;
  - how much goes on each of the dealer's open orders. What's left stays **on account**.
- Each receipt shows the orders it went on and what is on account.
- **Put the rest on orders**, and **Void** (with a reason).
- Managers read only.

### Dealer commissions
**Where:** Operations → Dealer commissions. Accounts.
**Views:** To approve, To pay, Returned, Paid, All.
- Stage 18 of the subsidy file: the dealer's commission and TOD.
- **Approve** (not one you recorded yourself), **Return** or **Cancel** with a remark.
- **Record payment** with the date and reference. **Download Excel**.

### Dispatch queue
**Where:** Operations → Dispatch queue. Dispatch Manager.
- **To ship:** approved orders waiting to leave, with partly sent ones showing "46% sent".
- **Record a dispatch:**
  - the quantity per item, or **Everything open**;
  - the date, challan, invoice, transporter and vehicle;
  - **Left from**, the warehouse it leaves from.
- **Dispatched:** a log of what left, between two dates.
- On the order: **Void a dispatch** (it is kept on record, struck through) and **Close the rest short**.

### Stock
**Where:** Operations → Stock. Staff only.
**Tabs:** **Stock · Ledger · Warehouses** (Warehouses for Admin).
- **Stock:** on hand, committed and available, by warehouse and product. Shortages show "Short by …" in red.
- **Ledger:** every receipt, correction and dispatch.
- **Record stock** (Dispatch / Admin): received, or a correction.
- **Warehouses:** add, rename, make default, switch off.

---

## 10. Admin

### Reports
**Where:** Admin → Reports.
- **The reports:**
  - **Lead conversion**, by source, person or territory;
  - **Salesperson performance**: per person, leads created and won, quotations, orders, visits and tasks;
  - **Lost leads**, by reason or person;
  - **Follow-ups**: open tasks per person, due today and overdue;
  - **Dealer performance**;
  - **Campaign performance**;
  - **Territory performance**, by district or taluka;
  - **Complaints**, by type, status or severity;
  - **Sales forecast**: each open lead's value weighted by its stage's win rate, by month;
  - **Insights**: plain sentences comparing this period with the one before.
- **Filters:**
  - date range (the last 30 days by default), area, person;
  - **Team**: a person and everyone below them;
  - **Roles**.
- **Download Excel / CSV / PDF**.

### Approval limits
**Where:** Admin → Approval limits. Admin edits; approvers read.
- **Order value ladder:** District → State → Regional, including GST.
- **Industrial order value:** State Manager up to ₹5 L, Regional Manager up to ₹25 L, then the MD / CEO.
- **Discount ladder:** from the Field Officer's own limit up to Admin-Sales.
- **Complaint refund ladder**.
- A territory can have its own limits.

### Complaint targets
**Where:** Admin → Complaint targets.
- For each severity:
  - the **first response** and **resolution** targets;
  - counted in working hours (Mon–Sat, 09:30–18:30) or round the clock.
- A new target starts from a date. Complaints already submitted keep their targets. Holidays (in Masters) are skipped.

### Subsidy masters
**Where:** Admin → Subsidy masters.
- Pick the **scheme** (GGRC Gujarat, AP, CG, RJ, UP …) and the **date** ("in force on").
- **Tabs:** **Overview · Categories · Parameters · Component rates · Crop spacings · Unit costs · Quantities · Documents · Commission rates**.
- **Overview:** each system says "Can calculate", or lists what is missing, with a link to the tab that fills it.
- **Revise from a date:** a new rate starts from a date, and the old one stays on record.
- **Matrices** (unit costs, quantities) are pasted from Excel.
- **New scheme**, for a new state.
- **Commission rates** for dealer commission.

### Products & prices
**Where:** Admin → Products & prices. Admin-Sales and MD edit; other staff read.
**Tabs:** **Products · Price lists · Tax rates · Seller GSTINs**.
- **Products:** the catalogue, with description, item code, category, unit, HSN and GST slab, and MRP.
  - Add, correct or switch off products.
  - Set a product's HSN from a date.
- **Price lists:**
  - each list has a state, dealer tier and **sale type** (Commercial, Industrial, Subsidy), with dates;
  - **New price list**, type rates in, or **Import from Excel**;
  - **Publish**, and **Close from a date**;
  - **New list from this one**, to revise prices.
- **Tax rates:** GST per HSN code, from a date.
- **Seller GSTINs:** Polysil's GST registrations and their **LUTs** (needed for exports), by financial year.

### Masters
**Where:** Admin → Masters.
**Tabs:**
- **Lead sources · Irrigation systems · Lost reasons · Crops · Meeting types · Complaint types**: the lists every form picks from. Add an item, or switch one off.
- **Lead scoring:** weights, caps, and the hot and warm bands.
- **Offices:** offices, where each sits, the area it covers and how many people work there.
- **Territories:** states → districts → talukas → villages.
- **Warranty periods:** months of warranty, by default and per category, from a date.
- **Holidays:** a year's holidays (complaint targets skip them).

### Company settings
**Where:** Admin → Company settings.
- **Orders:**
  - re-approving an amended order;
  - when an order counts as a sale;
  - the dealer credit limit;
  - who approves a replacement order;
  - export tax;
  - sample-order pricing and its limit.
- **Complaints:** reopen days, roles and count; the clock; **escalation** when a target is missed.
- **Dealers:** **tasks for dealers**; the dealer rating's window and bands.
- **Customers:** the **farmers' portal** on or off, and its limit on sign-in codes.
- **Dealer and distributor applications:** the deposit per type, who may lower it, who decides, and what is required.
- **Save changes** sends all the changes together. **Undo changes** is there until you save.

### Tracking settings
**Where:** Admin → Tracking settings.
**Tabs:** **Policy · Who looked**.
- **Policy:** tracking hours, intervals, how long routes are kept, and the consent text. A new version takes effect the next day.
- **Who looked:** who viewed whose route, visits or the team map (Admin and MD only).

### Users & roles
**Where:** Admin → Users & roles.
- People with their sign-in method, role, office or partner, last sign-in and open leads. Search and filters. **Download Excel**.
- **New person:**
  - **Staff:** name, work email, role, office, territories, and a temporary password (shown once).
  - **Partner user:** name, mobile, partner.
- **On a person's page:**
  - Edit, Deactivate / Reactivate;
  - **Temporary password**, **Unlock**, **Sign out everywhere**;
  - **Hand over** a leaver's leads and tasks to someone else.

---

## 11. Pages outside the app

These pages need no staff sign-in:
- **Enquiry form** (from a QR code or the website link):
  - name, mobile, area, village, system and how they'll buy;
  - the mobile is verified with a **WhatsApp code**;
  - the enquirer gets an inquiry number;
  - a lead is created, carrying the QR code's dealer and campaign.
- **Quotation link** (sent to the customer):
  - the quotation's total, item count and validity, with **View quotation** for the PDF;
  - the customer opening it is recorded in the quotation's history.
- **Dealer application link:** the applicant verifies their mobile, fills in the data sheet, uploads documents and submits. **Check GSTIN** fills in details from the GST record.
- **Farmers' portal** (only when switched on in Company settings): the farmer signs in with their mobile and sees:
  - their orders and dispatches, quotations, complaints and enquiries;
  - consent ("Yes, contact me" / "Stop updates");
  - **Rate** for a delivered order or a closed complaint.

---

## 12. What a dealer or distributor sees

Partner users sign in by mobile and WhatsApp code. Their menu:
- **Dashboard, Help**;
- **Leads**: their own;
- **Customers**;
- **Sales orders**: they place orders at their rates, use scheme credits and reward points, and see payments;
- **My ledger**: what they owe on approved orders, less benefits and payments, plus their dealer rating;
- **Complaints**: they raise them, see their status and fix returned ones;
- **Marketing material**: they order material and see their orders;
- **Schemes**: the ones aimed at them, their standing and their credits;
- **Rewards**: points, gifts and redeeming;
- **Channel partners**: a distributor sees and adds its dealers; a dealer sees and adds its sub-dealers;
- **Tasks**: only when "tasks for dealers" is on.

They don't see other dealers' data, Approvals, Subsidy, Reports, Masters, or anything internal.

---

## 13. End-to-end flows

**A. Enquiry to cash (the main story)**
1. A farmer scans a QR code → enquiry form → **lead**. Or a Field Officer types the lead in.
2. Officer: **Contacted → Qualified**, a site **visit** (check in and out with photos), a **task** for the follow-up.
3. **Quotation:** items, discount, freight and installation. The discount is above the limit → **Ask for approval** → the Manager approves in **Approvals** → **Send** (WhatsApp or link).
4. The customer opens the link (shown in the history) → **Accepted** → the lead is **Won**.
5. **Place order** → **Submit** → the Manager's approval → **Accounts** (payment check) → **Dispatch** step.
6. Accounts: **Receipts → Record a payment** against the order.
7. Dispatch: **Dispatch queue → Record a dispatch** (stock goes down, and the warranty starts).
8. **Rate installation** on the order. Later, a **complaint** if needed.
9. It all shows on the **Dashboard**, in **Reports** and in **Targets**.

**B. Subsidy (Gujarat GGRC)**
1. A subsidised drip lead → **Calculator** to check the figures.
2. On the lead: **Start subsidy application** (calculation → category → survey no.).
3. A subsidised quotation and order → dispatch.
4. Record each **stage** (Reg. No., WO, TPA, inspection, payments …), and upload the **documents** checklist.
5. Full payment → **Dealer commission** (stage 18) → Accounts approves and pays.
6. Follow it in **Subsidy → Reports** (Stages, Supply, Ageing).

**C. Complaint to refund**
1. Raise → Submit → **Manager's check** → **QC verdict** (defect found) → **Refund**.
2. The refund goes through **Approvals** (manager → Accounts with the UTR) → the complaint is closed → **Rate service**.

**D. Recruiting a dealer**
1. A **Dealership** lead is won, or staff use **Start an application** → send the link.
2. The applicant fills in the data sheet and documents → the **deposit** is recorded → a State Manager **decides** → the dealer is created.
3. Then add the dealer's user (Users & roles) → they sign in by WhatsApp code.

---

## 14. Known gaps

- **Gujarat subsidy calculator on production:** production was seeded without the GGRC (Gujarat) subsidy tables, so Calculator, Start application and subsidised quotations for Gujarat show "No subsidy tables in force". The backend fixed the seeding on 24 Nov (PR #270, ISS-244: `seed_prod` now runs `scripts/load_subsidy_masters.py`), but production gets the tables only once that step is run there. Check the calculator before the demo. The other states' tables are loaded by a separate step.
- **Dealers' own stock and invoices (Q51, decided 3 Dec):** **My stock** and **My invoices** for dealers, and a **Stock and invoices** card on a partner's page, are built on the test data only. They appear on production once the backend ships BE-046 and the two menu items are released.
- **Email:** email notifications and the morning summary stay off until a mail account is set up on the backend. The menu item is hidden until then.
- **WhatsApp messages:** these go out only where WhatsApp sending is switched on for the deployment.
- **Complaint PDF:** the button appears once the backend sends it. It is built, but not yet switched on.
- **Optional features, off by default:** dealer tasks, the farmers' portal and complaint escalation. Turn them on in Company settings.
- **Android app:** installed from the APK, not yet on the Play Store. Field tracking needs **Duty** on, with location "Allow all the time".
- **In-app updates:** not built. A new version means installing the new APK, or the Play Store later.
- **Who sees what** is set per role in the backend. If the client wants a role to see more or less, it is a permission change.
