#!/usr/bin/env python3
"""Generate docs/flows/*.excalidraw from declarative flow definitions.

Open them at excalidraw.com or in the VS Code Excalidraw extension. They are
editable - move things about, add notes; regenerating overwrites, so keep
hand edits in a copy if you want them to survive.

    python scripts/generate_flows.py

Detail belongs ON the canvas, not in a separate document. Anything worth
knowing about a step is a note beside that step.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "flows"

INK = "#1e1e1e"
BLUE, GREEN, RED, YELLOW, VIOLET, GREY = (
    "#1971c2", "#2f9e44", "#e03131", "#f08c00", "#6741d9", "#868e96")
FILL = {BLUE: "#a5d8ff", GREEN: "#b2f2bb", RED: "#ffc9c9",
        YELLOW: "#ffec99", VIOLET: "#d0bfff", GREY: "#e9ecef", INK: "transparent"}

_seed = random.Random(20260907)


def _nonce() -> int:
    return _seed.randint(10**8, 10**9)


def _base(eid: str, x: float, y: float, w: float, h: float, colour: str) -> dict:
    return {
        "id": eid, "x": x, "y": y, "width": w, "height": h, "angle": 0,
        "strokeColor": colour, "backgroundColor": FILL.get(colour, "transparent"),
        "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid",
        "roughness": 1, "opacity": 100, "groupIds": [], "frameId": None,
        "seed": _nonce(), "version": 1, "versionNonce": _nonce(),
        "isDeleted": False, "boundElements": [], "updated": 1,
        "link": None, "locked": False,
    }


def node(eid, x, y, label, w=210, h=70, colour=BLUE, shape="rectangle", size=16):
    box = _base(eid, x, y, w, h, colour)
    box["type"] = shape
    box["roundness"] = {"type": 3} if shape == "rectangle" else None
    tid = f"{eid}__t"
    box["boundElements"] = [{"id": tid, "type": "text"}]
    lines = label.split("\n")
    th = len(lines) * size * 1.25
    txt = _base(tid, x + 8, y + (h - th) / 2, w - 16, th, INK)
    txt.update({
        "type": "text", "text": label, "fontSize": size, "fontFamily": 2,
        "textAlign": "center", "verticalAlign": "middle", "containerId": eid,
        "originalText": label, "lineHeight": 1.25, "autoResize": True,
        "backgroundColor": "transparent",
    })
    return [box, txt]


def note(eid, x, y, text, w=300, colour=GREY, size=13):
    """Free text on the canvas - the 'more to read', placed where it applies."""
    lines = text.split("\n")
    h = len(lines) * size * 1.35
    t = _base(eid, x, y, w, h, colour)
    t.update({
        "type": "text", "text": text, "fontSize": size, "fontFamily": 2,
        "textAlign": "left", "verticalAlign": "top", "containerId": None,
        "originalText": text, "lineHeight": 1.35, "autoResize": True,
        "backgroundColor": "transparent", "strokeColor": colour,
    })
    return [t]


def edge(eid, a: dict, b: dict, label: str = "", colour=INK, dashed=False):
    """Straight arrow from element a to element b, bound at both ends."""
    ax, ay = a["x"] + a["width"] / 2, a["y"] + a["height"] / 2
    bx, by = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    dx, dy = bx - ax, by - ay
    ar = _base(eid, ax, ay, abs(dx), abs(dy), colour)
    ar.update({
        "type": "arrow", "points": [[0, 0], [dx, dy]],
        "startBinding": {"elementId": a["id"], "focus": 0, "gap": 6},
        "endBinding": {"elementId": b["id"], "focus": 0, "gap": 6},
        "lastCommittedPoint": None, "startArrowhead": None, "endArrowhead": "arrow",
        "roundness": {"type": 2}, "elbowed": False,
        "backgroundColor": "transparent",
        "strokeStyle": "dashed" if dashed else "solid",
    })
    a.setdefault("boundElements", []).append({"id": eid, "type": "arrow"})
    b.setdefault("boundElements", []).append({"id": eid, "type": "arrow"})
    out = [ar]
    if label:
        lid = f"{eid}__l"
        lt = _base(lid, ax + dx / 2 - 40, ay + dy / 2 - 20, 80, 18, colour)
        lt.update({
            "type": "text", "text": label, "fontSize": 12, "fontFamily": 2,
            "textAlign": "center", "verticalAlign": "middle", "containerId": None,
            "originalText": label, "lineHeight": 1.25, "autoResize": True,
            "backgroundColor": "transparent",
        })
        out.append(lt)
    return out


STAMP = "internal build"


def title(text, x=0, y=-90, sub="", status="", status_colour=GREY):
    """status is what is BUILT, not what is designed. A canvas with no status
    line is a canvas nobody has checked since it was drawn."""
    els = note("title", x, y, text, colour=INK, size=28)
    if sub:
        els += note("subtitle", x, y + 42, sub, colour=GREY, size=14)
    if status:
        els += note("status", x, y + 68, f"{STAMP}   {status}",
                    colour=status_colour, size=13)
    return els


def write(name: str, elements: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    doc = {
        "type": "excalidraw", "version": 2,
        "source": "polysil-crm/scripts/generate_flows.py",
        "elements": elements,
        "appState": {"gridSize": None, "viewBackgroundColor": "#ffffff"},
        "files": {},
    }
    (OUT / f"{name}.excalidraw").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"  {name}.excalidraw  ({len(elements)} elements)")


# ══════════════════════════════════════════════════════════════════════
def f_system() -> None:
    e, n = [], {}
    e += title("Polysil CRM - the whole system",
               sub="Lead to cash, with the subsidy branch. Every box is a module.",
               status="DESIGN. Built: auth, both trees. No business table exists yet.",
               status_colour=RED)

    row = [("lead", 0, "LEAD", GREEN), ("quote", 260, "QUOTATION", BLUE),
           ("order", 520, "SALES ORDER", BLUE), ("disp", 780, "DISPATCH", BLUE),
           ("comp", 1040, "COMPLAINT", RED)]
    for eid, x, lbl, c in row:
        els = node(eid, x, 60, lbl, colour=c)
        n[eid] = els[0]; e += els

    for eid, x, lbl in [("wa", -300, "WhatsApp"), ("web", -300, "Website form"),
                        ("qr", -300, "QR code"), ("emp", -300, "Employee / Dealer")]:
        pass
    for i, (eid, lbl) in enumerate([("wa", "WhatsApp"), ("web", "Website form"),
                                    ("qr", "QR code"), ("emp", "Employee / Dealer")]):
        els = node(eid, -300, -40 + i * 62, lbl, w=190, h=48, colour=GREY, size=14)
        n[eid] = els[0]; e += els
        e += edge(f"e_{eid}", n[eid], n["lead"], colour=GREY)

    for a, b in [("lead", "quote"), ("quote", "order"), ("order", "disp"), ("disp", "comp")]:
        e += edge(f"e_{a}_{b}", n[a], n[b])

    els = node("repl", 1040, 220, "REPLACEMENT\norder", colour=RED); n["repl"] = els[0]; e += els
    e += edge("e_c_r", n["comp"], n["repl"], "QC approved")

    els = node("sub", 260, 260, "SUBSIDY APPLICATION\n17 stages, manual entry",
               w=300, h=80, colour=VIOLET); n["sub"] = els[0]; e += els
    e += edge("e_q_s", n["quote"], n["sub"], "if subsidised", VIOLET, dashed=True)

    els = node("fp", 660, 260, "DEPARTMENT\nfinal payment", w=220, h=80, colour=VIOLET)
    n["fp"] = els[0]; e += els
    e += edge("e_s_fp", n["sub"], n["fp"], colour=VIOLET)

    els = node("pay", 780, 400, "RECEIPTS\nallocations, adjustments",
               w=280, h=80, colour=YELLOW); n["pay"] = els[0]; e += els
    e += edge("e_d_p", n["disp"], n["pay"], colour=YELLOW, dashed=True)

    e += note("n1", -300, 220,
              "PUBLIC CAPTURE never touches `lead` directly.\n"
              "One SECURITY DEFINER function writes to\n"
              "lead_intake; a worker does dedupe, numbering,\n"
              "assignment and scoring.\n\n"
              "The public role holds EXECUTE on that function\n"
              "and NO table grants at all.", w=330)
    e += note("n2", 1040, 340,
              "Complaint -> manager -> QC -> replacement.\n"
              "Replacement orders carry zero value and\n"
              "require an approved complaint.", w=300, colour=RED)
    e += note("n3", 260, 380,
              "THREE calculation models, one per system.\n"
              "Drip and Mini Sprinkler: 7 cost blocks, 2-D Jantri.\n"
              "Sprinkler: field+inspection only, 1-D exact lookup,\n"
              "quantities derived from area, no head unit.", w=380, colour=VIOLET)
    e += note("n4", 780, 500,
              "DEFERRED to Phase 2. Orders and dispatch ship;\n"
              "recording receipts against them does not.", w=300, colour=YELLOW)
    write("01-system-overview", e)


def f_request() -> None:
    e, n = [], {}
    e += title("Request lifecycle",
               sub="One transaction per request. The claim is set inside it, never outside.",
               status="BUILT: every step. Both enforcers land in FS-002 (migration 005).",
               status_colour=GREEN)
    steps = [
        ("c", "Client\nBearer + Idempotency-Key", GREY),
        ("r", "Router\nparse, call service", BLUE),
        ("d", "deps.py\nBEGIN + set_config(..., true)", RED),
        ("rq", "require()\napp_has_permission() in the DB\n403 or continue", BLUE),
        ("s", "Service  -  ENFORCER 1\nscope predicate + every parent id\nfrom the module's ScopeSpec", VIOLET),
        ("dom", "domain/\npure functions, no I/O", GREEN),
        ("pg", "Postgres  -  ENFORCER 2\nRLS re-checks the same rule\n61 policies from the same ScopeSpec", VIOLET),
        ("cm", "COMMIT\nbefore the response is sent", GREEN),
    ]
    for i, (eid, lbl, c) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=300, h=80, colour=c)
        n[eid] = els[0]; e += els
        if i:
            e += edge(f"e{i}", n[steps[i-1][0]], n[eid])

    els = node("w3", 430, 860, "row + activity_event\n+ outbox  (ONE txn)", w=260, h=80, colour=GREEN)
    n["w3"] = els[0]; e += els
    e += edge("e_pg_w3", n["cm"], n["w3"], colour=GREEN)

    e += note("nA", 380, 235,
              "THE MOST IMPORTANT LINE IN THE CODEBASE\n\n"
              "set_config('app.current_user_id', ..., true)\n\n"
              "The trailing true makes it transaction-scoped.\n"
              "A plain SET leaves the claim on the connection.\n"
              "The next request to borrow that connection then\n"
              "runs as the WRONG USER.\n\n"
              "Invisible under light load. A test drives the real\n"
              "dependency over a pooled connection and fails if\n"
              "the true becomes false.", w=430, colour=RED)
    e += note("nB", 380, 455,
              "TWO ENFORCERS  (ADR-039)\n\n"
              "The service checks scope itself and refuses on its\n"
              "own authority. RLS checks the same rule again.\n"
              "Neither layer trusts the other.\n\n"
              "Step 5 also validates every parent id in the body.\n"
              "RLS cannot do that: a foreign key reference is not\n"
              "policy-filtered, so it points at rows the caller\n"
              "cannot read.", w=430, colour=VIOLET)
    e += note("nC", 380, 625,
              "domain/ never imports SQLAlchemy.\n"
              "GST, discounts, subsidy and scoring are pure.\n"
              "Thousands of cases run in under a second, which\n"
              "is the only reason they get run every time.", w=400, colour=GREEN)
    e += note("nD", 380, 715,
              "Every transaction switches into app_role after the\n"
              "claim: set_config('role', ..., true). The owner is\n"
              "exempt from every policy, so this line is what makes\n"
              "the 61 policies apply. The parity suite runs as\n"
              "app_role and has a check that fails as the owner.",
              w=430, colour=GREEN)
    e += note("nE", 380, 845,
              "scope=\"function\" on the dependency.\n"
              "Without it the COMMIT runs AFTER the response,\n"
              "so a failed commit cannot change the answer.\n"
              "A logout would return 204 having revoked nothing.",
              w=410, colour=GREEN)
    e += note("nF", 430, 980,
              "All three rows in one transaction, or none.\n"
              "That is what stops a cancelled order\n"
              "sending a confirmation.", w=320, colour=GREEN)
    write("02-request-lifecycle", e)


def f_permissions() -> None:
    e, n = [], {}
    e += title("Who can see what",
               sub="Two independent trees. Five scopes. Exactly one branch matches.",
               status="BUILT. Both trees, 61 policies (005), 1,600-cell matrix, per-branch parity.",
               status_colour=GREEN)

    staff = ["Field Officer", "District Manager", "State Manager",
             "Regional Manager", "Admin-Sales / MD / CEO"]
    for i, lbl in enumerate(staff):
        eid = f"s{i}"
        els = node(eid, 0, i * 95, lbl, w=250, h=62, colour=BLUE, size=14)
        n[eid] = els[0]; e += els
        if i:
            e += edge(f"es{i}", n[f"s{i-1}"], n[eid], colour=BLUE)

    for i, lbl in enumerate(["Distributor", "Dealer", "Sub-dealer"]):
        eid = f"p{i}"
        els = node(eid, 400, i * 95, lbl, w=220, h=62, colour=GREEN, size=14)
        n[eid] = els[0]; e += els
        if i:
            e += edge(f"ep{i}", n[f"p{i-1}"], n[eid], colour=GREEN)

    for i, lbl in enumerate(["Account Mgr", "Dispatch Mgr", "QC Mgr", "State Co-ordinator"]):
        eid = f"h{i}"
        els = node(eid, 760, i * 78, lbl, w=210, h=56, colour=YELLOW, size=14)
        n[eid] = els[0]; e += els

    e += note("l1", 0, -40, "STAFF  -  org_closure", colour=BLUE, size=16)
    e += note("l2", 400, -40, "CHANNEL  -  partner_closure", colour=GREEN, size=16)
    e += note("l3", 760, -40, "OUTSIDE BOTH  -  HQ nodes", colour=YELLOW, size=16)

    e += note("sc", 0, 520,
              "THE FIVE SCOPES\n\n"
              "own              rows the user owns            Field Officer\n"
              "org_subtree      their subtree in org_closure  District/State/Regional\n"
              "territory        via user_territory            State Co-ordinator\n"
              "partner_subtree  their partner subtree         Distributor/Dealer/Sub\n"
              "global           everything, if permitted      Admin, MD, functional mgrs",
              w=620, colour=INK, size=13)
    e += note("sc2", 700, 520,
              "EVERY permissive branch tests the scope it serves.\n"
              "Scope is one value per (role, module), so exactly\n"
              "one branch can be true. Mutually exclusive by\n"
              "construction, not by hope.\n\n"
              "Permissive policies GRANT (OR'd together).\n"
              "Restrictive policies NARROW (AND'd).\n"
              "Adding a narrower permissive policy narrows nothing.\n\n"
              "Visibility and the approval queue are SEPARATE.\n"
              "A District Manager sees every record in the\n"
              "district. The queue is the subset waiting on them.",
              w=440, colour=RED)
    e += note("sc4", 0, 700,
              "THE STANCE CHANGED  (ADR-039)\n\n"
              "Before: the API check was only there to return a clean\n"
              "403 instead of an empty list. RLS was the boundary.\n\n"
              "Now: two enforcers. The service owns security and\n"
              "refuses on its own authority. RLS checks the same rule\n"
              "underneath. Neither assumes the other is correct.\n\n"
              "Why one layer is not enough:\n"
              "  - a foreign key reference is NOT policy-filtered, so\n"
              "    it is an existence oracle and lets a user attach a\n"
              "    row to a parent they cannot read. No policy fixes it.\n"
              "  - a forgotten ENABLE opens one table and nothing fails,\n"
              "    because the symptom is MORE rows, not fewer.\n"
              "  - RLS cannot tell 'you may not' from 'there is nothing'.\n"
              "    The UI needs both answers.\n\n"
              "Cost: one rule, two implementations. Paid for by one\n"
              "ScopeSpec per module that emits both, plus a parity\n"
              "suite asserting the two layers agree on all 1,600 cells.",
              w=560, colour=VIOLET)
    e += note("sc5", 620, 830,
              "STILL TRUE, unchanged by ADR-039:\n"
              "  - hiding a button is not authorization\n"
              "  - the API never reads a role off the token\n"
              "    (ADR-038: no role claim is issued at all)\n\n"
              "16 roles x 20 modules x 5 actions = 1,600.\n"
              "Not 1,440 - that count drops campaigns and\n"
              "stock, which appear in only one matrix each.",
              w=460, colour=YELLOW)
    e += note("sc3", 760, 340,
              "HQ nodes have no sales descendants,\n"
              "so their reach comes from scope,\n"
              "never from closure descent.", w=300, colour=YELLOW)
    e += note("sc6", 0, 1140,
              "DEALERS BY AREA  (FS-020, ADR-043, 2 Oct)\n\n"
              "A partner has no office column, so staff reach it\n"
              "through their offices' territories:\n"
              "  READ   at, under or ABOVE those territories\n"
              "         (a taluka officer sees the district dealer\n"
              "          and the state distributor)\n"
              "  WRITE  at or under only\n"
              "         (a district office cannot edit a state distributor)\n\n"
              "Safety net: a dealer on a lead, quotation or order you\n"
              "can see prices and writes onto a quotation or order,\n"
              "via partner_on_visible_document(). Tier and name only.\n"
              "FS-084: so does a distributor above a dealer UNDER your\n"
              "area (partner_orderable(), the order picker's for=order).\n"
              "FS-086: your AREA is your offices plus the districts on\n"
              "your user form (never a state).\n"
              "Credit terms only with partners.edit.",
              w=560, colour=GREEN)
    e += note("sc7", 620, 1140,
              "TRAP: two functions PASTE the partners guard:\n"
              "  minutes_visible()  channel_partner_user_counts()\n"
              "Change the partners ScopeSpec and both must be\n"
              "re-pasted in the same migration (028 did).\n"
              "test_migration_028 fails on a stale copy.\n\n"
              "Before 2 Oct the rule was an exact territory match:\n"
              "a field officer saw no dealer at all, and could not\n"
              "quote a dealer lead (ISS-109, found in the demo).",
              w=460, colour=RED)
    write("03-permissions", e)


def f_lead() -> None:
    e, n = [], {}
    e += title("Lead capture", sub="Every source ends in create_lead(). The public one proves the "
                                   "mobile first.",
               status="BUILT. FS-003: manual entry. FS-003a: the public enquiry form and QR codes. "
                      "Inbound WhatsApp later.",
               status_colour=GREEN)

    steps = [
        ("p1", "Farmer opens /enquiry, or scans a QR code (/enquiry?qr=CODE)\n"
               "GET /public/lead-form: states, systems, types, the QR label", GREY),
        ("p2", "POST /public/leads/verify {mobile}\n"
               "lead_intake_issue() as app_anon: rate limits, the hourly ceiling,\n"
               "code hashed, outbox lead.verify -> WhatsApp code. Always 202", YELLOW),
        ("p3", "POST /public/leads {mobile, code, name, territory, ...}\n"
               "body validated BEFORE the code is touched", BLUE),
        ("p4", "intake_session(): as app_anon, lead_intake_consume()\n"
               "wrong code -> count the attempt, burn at five, 422 invalid_code", RED),
        ("p5", "code matched -> claim = the intake account, enter app_role\n"
               "same mobile already enquired today -> 200 created:false, same number", BLUE),
        ("p6", "create_lead(intake=True): the territory's unit and auto-owner\n"
               "(covering officer, else the least-loaded one inside a district-only\n"
               "lead's district, 056); a QR code's dealer becomes the assigned partner", GREEN),
        ("p7", "LEAD + lead.created event + acknowledgement on the outbox\n"
               "returns {inquiry_no, created} and nothing else", GREEN),
    ]
    y = 60
    for eid, label, colour in steps:
        els = node(eid, 300, y, label, w=560, h=92, colour=colour)
        n[eid] = els[0]
        e += els
        y += 150
    order = [s[0] for s in steps]
    for a, b in zip(order, order[1:], strict=False):
        e += edge(f"e_{a}_{b}", n[a], n[b])

    els = node("man", 0, 810, "Manual entry\n(CRM / dealer portal)", w=220, h=70, colour=GREY,
               size=14)
    n["man"] = els[0]
    e += els
    e += edge("e_man", n["man"], n["p6"], colour=GREY, dashed=True)

    e += note("nRed1", 920, 60,
              "A WRONG CODE MUST COMMIT ITS COUNT\n\n"
              "lead_intake_consume() returns a result, never\n"
              "raises. submit() raises the refusal AFTER the\n"
              "intake session has closed. Raise inside it and\n"
              "the attempt count rolls back: unlimited guesses.",
              w=460, colour=RED)
    e += note("nRed2", 920, 300,
              "THE INTAKE ACCOUNT SEES EVERY LEAD\n\n"
              "\"Website and QR\": leads view/create/edit and\n"
              "partners view, global. Its claim exists only\n"
              "inside POST /public/leads, after the code matched,\n"
              "and the route returns only the inquiry number.\n"
              "No password, no mobile: a trigger refuses both.",
              w=460, colour=RED)
    e += note("nGreen1", 920, 560,
              "DUPLICATES ARE FLAGGED, NEVER BLOCKED\n\n"
              "The same farmer twice on different days is two\n"
              "leads, flagged for a human. A retry the same day\n"
              "is the first lead's number back.",
              w=460, colour=GREEN)
    e += note("nYellow1", 920, 760,
              "OUR RULES, WITH GAPS\n\n"
              "300 codes an hour across the site (GAP-136).\n"
              "One public lead per mobile per day (GAP-137).\n"
              "The code rides the approved polysil_auth_otp.\n"
              "An unknown or closed QR code: a plain website lead.",
              w=460, colour=YELLOW)
    e += note("nGrey1", 300, y + 20,
              "Not here: inbound WhatsApp as a source (GAP-337, question 3a.1),\n"
              "dealership enquiries (GAP-135). Editing a QR code: canvas 46.",
              w=560, colour=GREY)
    e += note("nRedRestore", 920, 980,
              "DELETE AND RESTORE (FS-073)\n\n"
              "Delete closes the lead's pairs as dismissed in its own\n"
              "transaction. POST /leads/{id}/restore reopens every pair\n"
              "a delete closed (lead_reopen_links, 080), matched by the\n"
              "lead.deleted event's time. A deleted lead is read only:\n"
              "409 lead_deleted. The owner is kept (GAP-524).",
              w=460, colour=RED)
    write("04-lead-capture", e)


def f_approval() -> None:
    e, n = [], {}
    e += title("Approval routing", sub="One engine, thresholds as data. Orders are its first "
                                       "document type.",
               status="BUILT for orders (FS-011) and quotation discounts (FS-013, migration "
                      "017). Complaints (W5) are the next document type.",
               status_colour=GREEN)

    els = node("r", 0, 120, "Raiser\nemployee or dealer", w=220, h=70, colour=GREY, size=14)
    n["r"] = els[0]; e += els

    els = node("d1", 300, 120, "<= X ?", w=140, h=90, colour=YELLOW, shape="diamond")
    n["d1"] = els[0]; e += els
    e += edge("e_r_d1", n["r"], n["d1"])

    els = node("dm", 520, 20, "District Mgr\napproves", w=200, h=64, colour=GREEN, size=14)
    n["dm"] = els[0]; e += els
    e += edge("e_d1_dm", n["d1"], n["dm"], "yes", GREEN)

    els = node("d2", 520, 200, "<= Y ?", w=140, h=90, colour=YELLOW, shape="diamond")
    n["d2"] = els[0]; e += els
    e += edge("e_d1_d2", n["d1"], n["d2"], "no", RED)

    els = node("sm", 760, 120, "State Mgr\napproves", w=200, h=64, colour=GREEN, size=14)
    n["sm"] = els[0]; e += els
    e += edge("e_d2_sm", n["d2"], n["sm"], "yes", GREEN)

    els = node("rm", 760, 300, "Regional Mgr\napproves", w=200, h=64, colour=GREEN, size=14)
    n["rm"] = els[0]; e += els
    e += edge("e_d2_rm", n["d2"], n["rm"], "no", RED)

    els = node("t", 1040, 160, "document\ntype?", w=150, h=95, colour=YELLOW, shape="diamond", size=14)
    n["t"] = els[0]; e += els
    for a in ("dm", "sm", "rm"):
        e += edge(f"e_{a}_t", n[a], n["t"], colour=GREEN)

    els = node("ac", 1280, 40, "Account Mgr", w=190, h=60, colour=BLUE, size=14)
    n["ac"] = els[0]; e += els
    els = node("dp", 1520, 40, "Dispatch Mgr", w=190, h=60, colour=BLUE, size=14)
    n["dp"] = els[0]; e += els
    e += edge("e_t_ac", n["t"], n["ac"], "order", BLUE)
    e += edge("e_ac_dp", n["ac"], n["dp"], colour=BLUE)

    els = node("qc", 1280, 200, "QC Manager\n(W5, not built)", w=190, h=60, colour=GREY, size=14)
    n["qc"] = els[0]; e += els
    e += edge("e_t_qc", n["t"], n["qc"], "complaint", GREY, dashed=True)

    els = node("done", 1280, 340, "Approved\n(GAP-105, not built)", w=190, h=60, colour=GREY,
               size=14)
    n["done"] = els[0]; e += els
    e += edge("e_t_done", n["t"], n["done"], "quotation", GREY, dashed=True)

    els = node("rej", 300, 420, "Back to raiser\n+ reason", w=220, h=70, colour=RED, size=14)
    n["rej"] = els[0]; e += els
    for a in ("dm", "sm", "rm"):
        e += edge(f"e_{a}_rej", n[a], n["rej"], "", RED, dashed=True)

    e += note("n1", 0, 260,
              "THRESHOLDS ARE DATA\n\n"
              "approval_threshold(doc_type, role,\n"
              "                   territory_id, max_amount)\n\n"
              "Global fallback row where territory is NULL;\n"
              "the nearest territory row wins.\n"
              "Stand-ins: DM 1,00,000, SM 5,00,000, RM 25,00,000,\n"
              "MD uncapped (question 15.1, GAP-613). Compared\n"
              "with the total INCLUDING GST. Fixed at submit.", w=350, colour=YELLOW)
    e += note("n4", 1520, 160,
              "FS-094: A SALES ORDER STARTS WITH ACCOUNTS\n\n"
              "Accounts -> DM -> SM -> RM -> MD/CEO (only\n"
              "above the RM's limit) -> Dispatch. The boxes\n"
              "left show the ladder; Accounts now goes first.\n"
              "Industrial: SM -> RM -> MD -> Accounts ->\n"
              "Dispatch. Complaint refunds: ladder, Accounts.\n"
              "Orders already in approval keep their steps.", w=380, colour=RED)
    e += note("n3", 0, 480,
              "WHO DECIDES A STEP\n\n"
              "Levels at or below the OWNER's line level are\n"
              "dropped: an FO's order starts at DM, a DM's\n"
              "own order goes straight to Accounts.\n"
              "A higher line manager may decide a lower line\n"
              "step (absence, question 15.9). Accounts and\n"
              "Dispatch never decide a line step.\n"
              "Nobody decides an order they own, created or\n"
              "submitted. Steps decide in sequence.\n"
              "A reject returns the order to DRAFT; resubmit\n"
              "runs the whole chain again.", w=350, colour=GREEN)
    e += note("n5", 0, 800,
              "REPORTS TO PICKS THE PERSON (FS-099, 100)\n\n"
              "The limits pick the roles; the owner's named chain\n"
              "picks who answers each, worked out when read:\n"
              "skip inactive, deleted and self (the floor rises),\n"
              "skip who cannot decide it (role, level, approve,\n"
              "office). The other DM in the district is refused.\n"
              "DM away -> their SM at once; DM away and naming\n"
              "nobody -> any manager above them (GAP-635).\n"
              "Nobody named: the role decides, as before.", w=380, colour=RED)
    e += note("n2", 1040, 440,
              "APPROVERS NEVER UPDATE THE BUSINESS ROW.\n\n"
              "They write their own approval_step (needs the\n"
              "`approve` permission). A SECURITY DEFINER\n"
              "function then moves the document's status\n"
              "and NOTHING else.\n\n"
              "That is why `approve` is a distinct permission\n"
              "from `edit`: collapsing them would hand every\n"
              "approver a price-editing capability.\n\n"
              "Tested: Accounts CAN decide an order and\n"
              "CANNOT create or edit one (RLS-8). app_role\n"
              "has no column grant on status at all.", w=430, colour=RED)
    write("05-approval-routing", e)


def f_subsidy() -> None:
    e, n = [], {}
    e += title("Subsidy - three calculations, one pipeline",
               sub="The rounding policy is what makes one pipeline reproduce three workbooks. "
                   "It is data, not code.",
               status="BUILT (FS-008). All three workbooks reproduce to the paisa. "
                      "Applications and stages are FS-009.",
               status_colour=GREEN)

    cols = [("drip", 0, "DRIP",
             "quantities TYPED\nhead unit YES\nblocks A-G (7)\nJantri 2-D bilinear\n"
             "2 crops\nrounds EVERY block"),
            ("mini", 380, "MINI SPRINKLER",
             "quantities TYPED\nhead unit YES\nblocks A-G (7)\nJantri 2-D, own rows\n"
             "1 crop\nrounds ONE block"),
            ("spr", 760, "SPRINKLER",
             "quantities BY AREA\nhead unit NONE\nblocks A + B only\nJantri 1-D EXACT\n"
             "1 crop\nrounds all but B")]
    for eid, x, hdr, body in cols:
        els = node(eid + "_h", x, 40, hdr, w=320, h=54, colour=VIOLET, size=17)
        n[eid + "_h"] = els[0]; e += els
        els = node(eid, x, 110, body, w=320, h=180, colour=GREY, size=14)
        n[eid] = els[0]; e += els
        e += edge(f"e_{eid}", n[eid + "_h"], n[eid], colour=VIOLET)

    els = node("mast", 380, 330, "MASTERS IN FORCE on as_of\neffective_from <= d < effective_to",
               w=380, h=70, colour=YELLOW)
    n["mast"] = els[0]; e += els

    els = node("pipe", 130, 450, "COST PIPELINE\nblocks, at the cells\nthis system rounds",
               w=300, h=86, colour=BLUE)
    n["pipe"] = els[0]; e += els
    els = node("jan", 620, 450, "JANTRI unit cost\ninterpolated, or\nlooked up exactly",
               w=300, h=86, colour=BLUE)
    n["jan"] = els[0]; e += els
    e += edge("e_m_p", n["mast"], n["pipe"], colour=YELLOW)
    e += edge("e_m_j", n["mast"], n["jan"], colour=YELLOW)

    els = node("sub", 370, 600, "subsidy = MIN(cost, jantri+sump) x pct", w=400, h=64, colour=GREEN)
    n["sub"] = els[0]; e += els
    e += edge("e_p_s", n["pipe"], n["sub"], colour=GREEN)
    e += edge("e_j_s", n["jan"], n["sub"], colour=GREEN)

    els = node("cat", 370, 710, "8 categories x 2 variants\n70 / 80 / 85 / 90, and 55 / 45",
               w=400, h=70, colour=GREEN)
    n["cat"] = els[0]; e += els
    e += edge("e_s_c", n["sub"], n["cat"], colour=GREEN)

    els = node("fs", 370, 830, "FARMER SHARE\nrounded terms, then derived", w=400, h=70,
               colour=GREEN)
    n["fs"] = els[0]; e += els
    e += edge("e_c_f", n["cat"], n["fs"], colour=GREEN)

    els = node("st", 370, 950, "Applications, stages 1-17\nFS-009, not built", w=400, h=70,
               colour=VIOLET)
    n["st"] = els[0]; e += els
    e += edge("e_f_st", n["fs"], n["st"], colour=VIOLET)

    e += note("n1", 1120, 40,
              "THE WORKBOOKS ARE THE SPEC, AND THEY HAVE DEFECTS.\n\n"
              "Two inspection floors are a malformed nested IF\n"
              "that returns FALSE at exact equality. The Mini\n"
              "sump term points at an empty cell. The 2-D\n"
              "interpolation goes NEGATIVE past its largest row.\n\n"
              "Each is reproduced or diverged from deliberately.\n"
              "Every divergence carries a warning code and a gap.\n"
              "Do not 'fix' one without reading its rule first.", w=430, colour=RED)
    e += note("n2", 1120, 290,
              "ROUNDING IS PER SYSTEM AND PER CELL.\n\n"
              "Drip rounds every block. Mini rounds exactly one\n"
              "(insurance) plus two kinds of line. Sprinkler\n"
              "rounds every block but the inspection.\n\n"
              "Five booleans could not express the middle one.\n"
              "subsidy_system carries two arrays of named cells\n"
              "instead, checked against what the engine knows.", w=430, colour=RED)
    e += note("n3", 1120, 540,
              "SPACING: the larger of the STANDARD and the\n"
              "DESIGNED. The standard is the INTER-CROP's when\n"
              "the block has one, not the main crop's.\n"
              "On the client's own sample that is Rs 78,780.\n\n"
              "Outside the tabulated rows the engine CLAMPS and\n"
              "warns; the workbook extrapolates, to a negative\n"
              "unit cost at 20 m. A parameter restores the\n"
              "workbook. GAP-078, GAP-081.", w=430, colour=RED)
    e += note("n4", 1120, 800,
              "STILL THE CLIENT'S TO ANSWER (GAP-076 to 085):\n\n"
              "  an off-step Sprinkler area (refused today)\n"
              "  what the Mini sump should do\n"
              "  which category each capped row means\n"
              "  the head-unit divisor with no group\n\n"
              "Each is a named row in subsidy_parameter or a\n"
              "null column, so answering one is a data change\n"
              "and a fixture re-run, never archaeology.", w=430, colour=YELLOW)
    e += note("n5", 1120, 1020,
              "Nothing is stored. /subsidy/calculate is a preview,\n"
              "safe on every keystroke, and takes no idempotency\n"
              "key. FS-009 stores the calculation on the\n"
              "application with everything needed to reproduce it.", w=430, colour=GREY)
    write("06-subsidy", e)


def f_outbox() -> None:
    e, n = [], {}
    e += title("Message delivery", sub="Never send inside a request handler.",
               status="BUILT and LIVE on the client's 11za account since 23 Sep (FS-007, FS-012). "
                      "Delivery status and inbound are FS-007a.",
               status_colour=GREEN)

    els = node("svc", 0, 60, "Service", w=220, h=64, colour=BLUE); n["svc"] = els[0]; e += els
    els = node("tx", 300, 40, "business row\n+ activity_event\n+ outbox row\nONE TRANSACTION",
               w=260, h=110, colour=GREEN); n["tx"] = els[0]; e += els
    e += edge("e1", n["svc"], n["tx"])

    els = node("wk", 660, 60, "worker\none row per transaction\nLIMIT 1 FOR UPDATE\nSKIP LOCKED",
               w=220, h=100, colour=VIOLET)
    n["wk"] = els[0]; e += els
    e += edge("e2", n["tx"], n["wk"], colour=VIOLET)

    els = node("port", 960, 60, "MessageProvider\n(the port)", w=230, h=70, colour=YELLOW)
    n["port"] = els[0]; e += els
    e += edge("e3", n["wk"], n["port"], colour=YELLOW)

    for i, (eid, lbl, c) in enumerate([("mock", "Mock\n(default, local)", GREY),
                                       ("za", "11za\nWhatsApp\nsendTemplate", GREEN),
                                       ("sms", "SMS\nnot built (ADR-040)", GREY),
                                       ("mail", "Email (FS-078)\nown drain, off until\nan account (GAP-536)", YELLOW)]):
        els = node(eid, 1280, i * 92, lbl, w=180, h=70, colour=c, size=14)
        n[eid] = els[0]; e += els
        e += edge(f"e_p_{eid}", n["port"], n[eid], colour=c, dashed=(eid != "za"))

    els = node("cb", 960, 300, "status webhook (FS-007a)\nsent -> delivered -> read",
               w=280, h=76, colour=BLUE)
    n["cb"] = els[0]; e += els
    e += edge("e_cb", n["cb"], n["tx"], colour=BLUE, dashed=True)

    e += note("n1", 300, 190,
              "The outbox row is written in the SAME\n"
              "transaction as the business change.\n\n"
              "So the message exists if the change\n"
              "committed, and does NOT if it rolled back.\n"
              "That is what prevents 'the order was\n"
              "cancelled but the customer got a\n"
              "confirmation'.", w=340, colour=GREEN)
    e += note("n2", 660, 210,
              "ONE ROW PER TRANSACTION (rule 7).\n"
              "Fifty FOR UPDATE locks do not survive\n"
              "the first commit, so a batch and a\n"
              "per-row commit cannot coexist. A crash\n"
              "resends at most one message.\n\n"
              "A transient failure (timeout, 429, 5xx,\n"
              "a token error) charges NOTHING: the row\n"
              "waits a minute, and the third inside a\n"
              "window opens a shared breaker in Redis.\n"
              "Only the provider's refusal of a message\n"
              "spends one of its five attempts.\n\n"
              "Dead on claim, uncharged: too old for its\n"
              "template (OTP: ttl - 60 s, ack: 24 h), a\n"
              "newer code for the number, a withdrawn\n"
              "lead, a second ack inside a day, a channel\n"
              "with no adapter. The payload is cleared\n"
              "when a row leaves pending.", w=330, colour=VIOLET)
    e += note("n4", 300, 420,
              "THE OTP IS A WHATSAPP AUTHENTICATION\n"
              "TEMPLATE (ADR-040). The sign-in request\n"
              "is the opt-in; the screen says so.\n\n"
              "A resend supersedes the earlier code's\n"
              "row inside the definer (SKIP LOCKED, so\n"
              "it never waits behind a send: that wait\n"
              "would name registered numbers). The\n"
              "worker retires a stale row on every\n"
              "claim. Verification re-reads the\n"
              "challenge under the number's lock, or\n"
              "an older code could sign in and burn\n"
              "the newer one (reproduced in review).", w=340, colour=RED)
    e += note("n3", 1280, 400,
              "PROVIDER PORT (ADR-020)\n\n"
              "Nothing outside api/integrations/whatsapp/\n"
              "knows which provider is in use; the worker\n"
              "maps outcomes (accepted, transient, refused,\n"
              "permanent) onto rows. One HTTP client per\n"
              "worker process, a total deadline per send.\n\n"
              "11za: authToken is in the request BODY.\n"
              "The body is built inside send() and exists\n"
              "nowhere else; every error is scrubbed of\n"
              "the token and of every value sent; a\n"
              "transport exception leaves as its class\n"
              "name. sendTemplate returns NO message id\n"
              "(only IsSuccess); classify on the body.\n"
              "tags carries our row id for FS-007a.\n\n"
              "dev.py whatsapp-check: the configured\n"
              "templates exist, are approved, take our values.", w=420, colour=YELLOW)
    e += note("n5", 1280, 820,
              "WHICH TEMPLATE SENDS WHAT\n\n"
              "polysil_auth_otp     sign-in code, and the public\n"
              "                     form's code (lead.verify)\n"
              "polysil_lead_ack     the enquiry acknowledgement\n"
              "polysil_quotation    the quotation link (off on\n"
              "                     staging until R2)\n"
              "polysil_order_confirmed / _approval_waiting /\n"
              "_order_decided       the order messages (FS-012):\n"
              "                     NOT YET CREATED in 11za\n\n"
              "The order keys take their name from\n"
              "message_template, copied into the payload as\n"
              "_template. An off row writes nothing, so a\n"
              "template waiting on Meta never dead-letters.\n"
              "sync_message_templates.py turns a row on only\n"
              "when 11za lists it approved; the deploy runs it.",
              w=420, colour=YELLOW)
    write("07-message-delivery", e)


def f_money() -> None:
    e, n = [], {}
    e += title("Where money is decided",
               sub="Three pure functions. Two places where a bug is a legal problem.",
               status="GST ENGINE AND SUBSIDY BUILT (FS-008, FS-010). Discounts and "
                      "balances are not: no orders, no receipts.",
               status_colour=YELLOW)

    els = node("gst", 0, 60, "GST ENGINE", w=300, h=56, colour=GREEN); n["gst"] = els[0]; e += els
    e += note("gstn", 0, 130,
              "BUILT: api/domain/pricing/tax.py\n\n"
              "ROUND IN PRINT ORDER:\n"
              "  gross    = round2(rate x qty)\n"
              "  discount = round2(gross x pct/100)\n"
              "  taxable  = gross - discount\n"
              "One-shot rounding differs on 21 of 105\n"
              "inputs and prints three figures that do\n"
              "not add up.\n\n"
              "Intra-state -> CGST + SGST, EACH at half\n"
              "the slab and rounded on its own, so the\n"
              "two are always equal.\n"
              "Inter-state -> IGST at the full slab.\n\n"
              "Document total = SUM of rounded lines,\n"
              "never a recomputation. Those differ by\n"
              "paise, and paise are what an auditor\n"
              "checks.\n\n"
              "Rate comes from the item's HSN, so one\n"
              "quotation carries several rates:\n"
              "  material          5%\n"
              "  installation      5%\n"
              "  insurance        18%\n"
              "  inspection       18%\n"
              "  farmer education  0%", w=340, colour=GREEN)

    els = node("disc", 420, 60, "DISCOUNT CASCADE", w=340, h=56, colour=YELLOW)
    n["disc"] = els[0]; e += els
    e += note("discn", 420, 130,
              "THREE tiers, each on the RUNNING balance,\n"
              "then schemes as a fourth.\n\n"
              "  70.00  rate x qty\n"
              "  63.00  after 10%\n"
              "  59.85  after 5%\n"
              "  58.05  after 3%\n\n"
              "All NINE intermediate values are stored.\n"
              "A percentage edited later must never\n"
              "restate a historical order.", w=350, colour=YELLOW)

    els = node("sub", 880, 60, "SUBSIDY", w=300, h=56, colour=GREEN); n["sub"] = els[0]; e += els
    e += note("subn", 880, 130,
              "BUILT: api/domain/subsidy/\n\n"
              "Per system. Capped by Jantri.\n"
              "Eight categories.\n\n"
              "Matrix values imported at FULL precision\n"
              "and never rounded at load.\n\n"
              "THE TWO ENGINES ARE ALLOWED TO DIFFER,\n"
              "and a subsidy quotation NEVER calls\n"
              "tax.py. A pump is 18% commercially and\n"
              "5% inside a subsidy block. Both have a\n"
              "test so nobody harmonises them later.\n\n"
              "INTERPOLATE ONCE. Two chained divisions\n"
              "put 0.462 Ha at 1.45 m on 62971.2499..\n"
              "where the exact value is 62971.25, and\n"
              "the 70% share then rounded DOWN.\n\n"
              "See flow 06.", w=330, colour=GREEN)

    els = node("bal", 420, 520, "OUTSTANDING BALANCE", w=340, h=56, colour=GREEN)
    n["bal"] = els[0]; e += els
    e += note("baln", 420, 590,
              "Aggregate EACH collection separately\n"
              "BEFORE joining.\n\n"
              "Joining allocations and adjustments then\n"
              "summing multiplies both:\n\n"
              "  10,000 order\n"
              "  allocations 2,000 + 3,000\n"
              "  adjustments   100 +   200\n"
              "  naive join  -> -600     WRONG\n"
              "  CTEs        ->  4,700   right\n\n"
              "Reproduced against Postgres 16.14.\n\n"
              "Reversed receipts must be excluded, or a\n"
              "bounced cheque leaves the dealer\n"
              "looking paid.", w=400, colour=GREEN)

    e += note("rule", 0, 520,
              "MONEY RULES\n\n"
              "numeric(14,2) in the database.\n"
              "Decimal in Python, never float.\n"
              "A decimal STRING in JSON: \"1234.56\".\n\n"
              "Tests compare Decimal exactly -\n"
              "never pytest.approx. Off by a paisa\n"
              "is a failure.\n\n"
              "Every document stores its resolved\n"
              "values at creation: rate,\n"
              "price_list_item_id, discount amounts,\n"
              "subsidy result, matrix version.", w=380, colour=INK)
    write("08-money", e)


def f_pricing() -> None:
    e, n = [], {}
    e += title("Pricing a line: which rate, which tax, and what may change",
               sub="Per product, not per document. One snapshot per document. "
                   "A published rate is never corrected, only superseded.",
               status="BUILT. FS-010: /products, /tax-rates, /price-lists, "
                      "/pricing/quote-lines, migrations 010 and 011.",
               status_colour=GREEN)

    steps = [
        ("p1", "POST /pricing/quote-lines\nproduct ids, quantities, discounts,\n"
               "and WHERE THE GOODS ARE DELIVERED", BLUE),
        ("p2", "the caller's scope\npartner -> their own tier, from their own row\n"
               "no partner -> the farmer tier\na partner_id in the body is REFUSED for a partner",
         RED),
        ("p3", "the seller's registration in force\n-> its state\n"
               "ship-to territory -> up the closure -> its state", BLUE),
        ("p4", "ONE statement reads every applicable rate\n"
               "for every line, published and in force", GREEN),
        ("p5", "per product: the most specific list wins\n"
               "state+tier > STATE > tier > neither", VIOLET),
        ("p6", "tax.py: gross, discount, taxable, then the split\n"
               "same state -> CGST + SGST at half the slab each\n"
               "different state -> IGST at the full slab", GREEN),
        ("p7", "200 OK. Every printed figure, in print order.\n"
               "Nothing stored. Nothing locked.", GREEN),
    ]
    y = 60
    for eid, label, colour in steps:
        els = node(eid, 300, y, label, w=520, h=86, colour=colour)
        n[eid] = els[0]
        e += els
        y += 150
    order = [s[0] for s in steps]
    for a, b in zip(order, order[1:], strict=False):
        e += edge(f"e_{a}_{b}", n[a], n[b])

    e += note("nRed1", 880, 210,
              "THE TIER COMES FROM THE ROW, NEVER THE REQUEST\n\n"
              "A restrictive policy on price_list enforces it, not\n"
              "a permissive one. Written permissively, a staff caller\n"
              "has no partner, the comparison is NULL for every tier\n"
              "row, and STAFF RESOLVE NOTHING BUT THE BASE LIST -\n"
              "which breaks this endpoint the day a tier list exists.\n\n"
              "Permissive policies also OR together, so a later one\n"
              "would defeat the rule entirely.", w=460, colour=RED)

    e += note("nRed2", 880, 510,
              "THE PLACE OF SUPPLY IS THE SHIP-TO\n\n"
              "For goods it is where delivery ends, resolved UP to\n"
              "its state through territory_closure. Defaulting to the\n"
              "dealer's own state under-collects the inter-state tax,\n"
              "which is a credit note rather than a rounding argument.",
              w=460, colour=RED)

    e += note("nGreen1", 880, 660,
              "ONE STATEMENT, ONE SNAPSHOT\n\n"
              "A query per line takes a fresh snapshot each time, so\n"
              "a document could carry old rates on its first hundred\n"
              "lines and new ones on its last hundred while a list\n"
              "was being published underneath it.", w=460, colour=GREEN)

    e += note("nViolet1", 880, 810,
              "PER PRODUCT, NOT PER DOCUMENT\n\n"
              "So a state list holding three corrections sits OVER a\n"
              "complete base list and overrides only those three.\n"
              "Per document would refuse a forty-line quotation\n"
              "because one product is missing a rate.\n\n"
              "When a document draws from more than one list it SAYS\n"
              "SO: mixed_price_lists. Right if a state list is a\n"
              "discount layer, a mispricing if it replaces the base,\n"
              "and nobody has told us which (GAP-087).", w=460, colour=VIOLET)

    e += note("nGreen2", 0, 810,
              "WHAT THE RESPONSE CARRIES, AND WHY\n\n"
              "gross, cgst_rate and sgst_rate are RETURNED so\n"
              "nothing on the screen re-derives them and lands on\n"
              "a different paisa.\n\n"
              "intra_state is returned so the document does not\n"
              "re-derive which tax applies.\n\n"
              "price_list_item_id and gst_rate_id are returned so\n"
              "FS-005 can RE-RESOLVE AND COMPARE at save. That\n"
              "closes the preview-to-save window with no lock,\n"
              "because a published list never changes its rates\n"
              "and a published item is never deleted.", w=460, colour=GREEN)

    e += note("nYellow1", 0, 1180,
              "PUBLISHING: CLOSE FIRST, PUBLISH SECOND\n\n"
              "In one transaction. The other order RAISES the\n"
              "exclusion constraint, because for that instant two\n"
              "published lists cover the same scope and the same day.\n\n"
              "It refuses a list that does not price every active\n"
              "product, unless the caller overrides. A successor\n"
              "built over March and half filled would, on 1 April,\n"
              "leave every other product falling through or\n"
              "refusing to price.", w=460, colour=YELLOW)

    e += note("nRed3", 480, 1180,
              "WHAT THE DATABASE REFUSES, NOT THE SERVICE\n\n"
              "A published list cannot return to draft: that route\n"
              "made its rates editable again through the draft-only\n"
              "item policies.\n\n"
              "A dated master's VALUE cannot be edited in place -\n"
              "a category percentage, a parameter, a rate, a slab,\n"
              "a classification. effective_to and is_active still\n"
              "move, because closing a row IS an update.\n\n"
              "Both are triggers in migration 011. Found by a\n"
              "cross-vendor review, not by us.", w=460, colour=RED)

    e += note("nYellow2", 960, 1180,
              "STILL A STAND-IN\n\n"
              "Every price and every tax code on this box is ours,\n"
              "not the client's, and every line that uses one comes\n"
              "back with provisional_fields and a warning. SHOW IT.\n"
              "Fine for testing, not for a quotation anyone sends.\n\n"
              "The seller's registration is the default one rather\n"
              "than the supplying warehouse's, because warehouses\n"
              "do not exist yet (GAP-088).", w=460, colour=YELLOW)

    e += note("nGreen3", 0, 1550,
              "FS-069: A PICKED SLAB AND FREIGHT\n\n"
              "Commercial and industrial only. A line may carry\n"
              "gst_slab from the admin's list (0, 5, 18, 40); one\n"
              "equal to the HSN's is not a choice. Freight is a\n"
              "line of quantity one, slab picked or the highest\n"
              "line's. Every re-price carries both.", w=460, colour=GREEN)

    e += note("nRed4", 480, 1550,
              "FREIGHT IS NEVER IN GROSS OR DISCOUNT\n\n"
              "It joins taxable, tax and total only, so\n"
              "taxable = gross - discount + freight, a CHECK on\n"
              "both headers. In gross it would turn a 20 %\n"
              "discount into 14 % and slip it past approval,\n"
              "which reads discount / gross (017).", w=460, colour=RED)

    e += note("nYellow3", 960, 1550,
              "ASSUMED, NOT CONFIRMED\n\n"
              "No approval for a picked slab; the approver sees\n"
              "gst_changed_lines (GAP-508). Freight counts in\n"
              "sales and targets (GAP-509). The default is the\n"
              "highest slab, not the principal supply's (GAP-510).",
              w=460, colour=YELLOW)

    write("11-pricing", e)


def f_quotation() -> None:
    e, n = [], {}
    e += title("A quotation: saved, frozen, numbered, sent, answered",
               sub="The save re-resolves every line. The send is a database transaction and "
                   "nothing else. The worker renders. A sent document never changes.",
               status="BUILT (FS-005 rev 4): migration 012, /quotations, /public/q, the worker "
                      "render lease and the nightly expiry. FS-064: the client's print format "
                      "and the company profile. The PDF renders in CI and the container; not "
                      "on the Windows box.",
               status_colour=GREEN)

    steps = [
        ("q1", "POST /quotations  on a QUALIFIED lead\nlines: product, qty, three discounts,\n"
               "and the ids the preview showed", BLUE),
        ("q2", "re-resolve every line at price_effective_date\n"
               "(FS-010: state > tier, dated tax masters)\n"
               "ids differ from the preview -> 409 rate_changed", GREEN),
        ("q3", "INSERT quotation + lines. NO NUMBER YET.\nscope columns copied from the lead\n"
               "activity_event quotation.created (carries lead_id)", BLUE),
        ("q4", "draft: PATCH header, PUT lines, re-priced on every save\n"
               "expected_status on every mutation", BLUE),
        ("q5", "POST /send: lock draft (and predecessor, lower version first)\n"
               "re-resolve and compare again -> 409 rate_changed\n"
               "predecessor accepted -> 409\n"
               "discount above the owner's limit, not approved\n"
               "-> 409 discount_approval_required (quotation_send_gate)", YELLOW),
        ("q6", "allocate QT/GJ/2026-27/00001  (definer, row lock,\n"
               "LAST read before the write)\nvalid_until = send date IST + 45 d\n"
               "share token derived by HMAC, only its hash stored", GREEN),
        ("q7", "lead_stage_from_quotation(lead, 'quoted')\n"
               "ONE definer function moves the lead, or refuses:\n"
               "lost / merged / dormant / deleted -> 422 lead_not_open", RED),
        ("q8", "COMMIT. status sent, pdf_state pending.\n"
               "No network call happened.", GREEN),
        ("q9", "WORKER, every 5 s, as the system principal:\n"
               "claim one pending (definer, SKIP LOCKED) + print block\n"
               "the client's sheet -> PDF, + company profile (7 pages),\n"
               "put to R2, mark ready, THEN queue the WhatsApp link", VIOLET),
        ("q10", "GET /public/q/{token}: number, total, validity.\n"
                "NO name, NO mobile, NO lines.\n"
                "GET /public/q/{token}/pdf: the view is recorded HERE,\n"
                "then 302 to a ten-minute presigned URL", BLUE),
        ("q11", "POST /transition: accepted / rejected / negotiation\n"
                "accepted -> lead WON (through the same definer)\n"
                "past valid_until (IST) -> 422 quotation_expired", GREEN),
        ("q12", "POST /revise -> version n+1, same number, new draft\n"
                "sending it sets superseded_by_id on version n\n"
                "version n keeps its status, PDF and link", BLUE),
    ]
    y = 60
    for eid, label, colour in steps:
        els = node(eid, 300, y, label, w=560, h=92, colour=colour)
        n[eid] = els[0]
        e += els
        y += 150
    order = [s[0] for s in steps]
    for a, b in zip(order, order[1:], strict=False):
        e += edge(f"e_{a}_{b}", n[a], n[b])

    e += note("nRed1", 920, 60,
              "THE LEAD IS NEVER UPDATED DIRECTLY\n\n"
              "An UPDATE on a lead the caller no longer owns\n"
              "is filtered by RLS to zero rows and raises\n"
              "nothing. The event written beside it would\n"
              "record a move that did not happen.\n\n"
              "lead_stage_from_quotation() requires\n"
              "lead_visible() and leads.edit, locks the lead,\n"
              "applies the coupling table, and returns the\n"
              "previous stage or raises. Every role that can\n"
              "create or edit a quotation holds leads.edit at\n"
              "the same scope, so it never locks out a\n"
              "legitimate caller (edge case 2, plan review B-8).",
              w=460, colour=RED)

    e += note("nRed2", 920, 420,
              "NO NETWORK CALL INSIDE THE TRANSACTION\n\n"
              "Rev 1 rendered the PDF and PUT it to R2 inside\n"
              "the send, holding two row locks and a pooled\n"
              "connection for the provider's timeout. Rev 2\n"
              "moves the render, the upload and the outbox row\n"
              "to the worker. Two things fall out for free: the\n"
              "outbox INSERT policy (narrowed to lead_ack and\n"
              "the system principal in 006) needs no new arm,\n"
              "and WeasyPrint never runs in the API process.\n\n"
              "The system principal holds no module\n"
              "permissions, so the worker touches quotations\n"
              "only through definer functions guarded on\n"
              "app_is_system().",
              w=460, colour=RED)

    e += note("nRed3", 920, 780,
              "TODAY IS today_ist(), NEVER current_date\n\n"
              "The box runs UTC. At 00:05 IST current_date is\n"
              "still yesterday, so a job written with it expires\n"
              "every quotation a day late and disagrees with\n"
              "the service for five and a half hours a night.\n"
              "The job takes the date as a parameter; the\n"
              "service and the public JSON use the same clock.",
              w=460, colour=RED)

    e += note("nGreen1", 920, 1000,
              "SCOPE MIRRORS THE LEAD\n\n"
              "owner_user_id, owner_org_unit_id and territory_id\n"
              "are the lead's, propagated by a definer trigger\n"
              "when the lead is reassigned, corrected or merged.\n"
              "The creator is created_by. The immutability\n"
              "trigger admits those three columns only at\n"
              "trigger depth 2, never from a statement.\n\n"
              "Quotation events are visible to whoever can see\n"
              "the quotation; lead_timeline() filters them.",
              w=460, colour=GREEN)

    e += note("nYellow1", 920, 1260,
              "ASSUMPTIONS WITH GAPS (103 to 119)\n\n"
              "Number at send, own series, the lead's state.\n"
              "Versioning not editing (question 2.4).\n"
              "Each discount tier rounded before the next:\n"
              "one paisa apart from the client's sheet on its\n"
              "own seven lines (GAP-118).\n"
              "Acceptance wins the lead; several accepted\n"
              "quotations per lead allowed.\n"
              "Stand-in prices sendable with a banner.\n"
              "No approval gate until the engine (W4).\n"
              "External quotation and attachments: FS-005a.",
              w=460, colour=YELLOW)

    e += note("nGrey1", 300, y + 20,
              "Not here: the sales order (W4), the approval chain, the price-list\n"
              "selector on a revision (GAP-116), export / marketing / sample /\n"
              "subsidised types, streaming the PDF through the API.",
              w=560, colour=GREY)

    e += note("nPrint", -420, 330,
              "THE PRINTED SHEET (FS-064, migration 076)\n\n"
              "The claim carries a print block: dealer, village,\n"
              "taluka, district, state, system, maker. Read LIVE\n"
              "at claim time, not at send (GAP-495).\n\n"
              "No print block -> the attempt FAILS. A new worker\n"
              "claims from the old function while the migration\n"
              "runs on every deploy; an empty header published\n"
              "then could never be recalled.\n\n"
              "A block that raises returns {error} from a\n"
              "sub-block: one attempt lost, the queue moves on.\n\n"
              "An unreadable company profile fails the render.\n"
              "QUOTATION_PROFILE_ENABLED=false is the way out,\n"
              "and it must be in the compose environment list.\n\n"
              "NO approver's name on the page (FS-012 rules 2, 9).",
              w=380, colour=RED)

    e += note("nPrintCfg", -420, 60,
              "The layout is the client's own sheet:\n"
              "data/quotation-formats/commercial/.\n"
              "Portrait, seven columns, three discount tiers in\n"
              "one column. Twelve defaults where the sheet is\n"
              "silent: GAP-484 to 497, questions 30.1 to 30.12.\n"
              "Old PDFs are never re-rendered (GAP-491).\n"
              "Orders keep their own layout.",
              w=380, colour=YELLOW)

    e += note("nDisc", -420, 700,
              "DISCOUNT APPROVAL (FS-013)\n\n"
              "Above the owner's limit: POST /request-approval.\n"
              "One step: the lowest of DM, SM, RM, Admin-Sales\n"
              "above the owner whose limit covers it.\n"
              "The request holds a HASH of the priced figures.\n"
              "An edit cancels a pending request; an edit after\n"
              "approval voids it; the decision refuses\n"
              "figures_changed. The status never moves.\n"
              "Stand-in limits 5 / 10 / 15 / 20 % (GAP-105).",
              w=380, colour=YELLOW)
    write("12-quotation", e)


def f_order() -> None:
    e, n = [], {}
    e += title("A sales order: priced, numbered, approved, dispatched",
               sub="Every mutation locks the order row first. The database moves the status; "
                   "the API never writes it.",
               status="BUILT (FS-011 rev 3.2, FS-012): migrations 013 and 016. Commercial and "
                      "industrial only. Messages wait on their 11za templates.",
               status_colour=GREEN)

    steps = [
        ("o1", "POST /orders  from ACCEPTED quotations, or lines typed in\n"
               "one lead: the lead and its farmer\n"
               "several leads of ONE dealer: no lead, the dealer is the party", BLUE),
        ("o2", "price_document(): rates at the price date,\n"
               "HSN, slab and seller registration at TODAY (IST)\n"
               "stale preview id -> 409 rate_changed", GREEN),
        ("o3", "INSERT draft + lines. NO NUMBER YET.\n"
               "order_quotations_claim(): quotations locked in id order,\n"
               "one live order each -> 409 quotation_on_order", BLUE),
        ("o4", "draft: PATCH header, PUT lines, re-priced on every save\n"
               "expected_status on every mutation", BLUE),
        ("o5", "POST /submit -> order_submit():\n"
               "zero total -> 422; nobody for a functional step -> 422 no_approver\n"
               "number SO/<state>/<FY>/<nnnnn>, chain built from the owner", YELLOW),
        ("o6", "POST /approvals/steps/{id}/decision -> record_decision()\n"
               "each open step: approval.waiting to who may decide it\n"
               "reject -> DRAFT with the reason; order.decided to the owner", GREEN),
        ("o7", "last step approves -> status approved\n"
               "order.confirmed to the buyer, order.decided to the owner,\n"
               "pdf_state = pending; the worker renders the PDF once:\n"
               "customer copy + staff-only internal copy (FS-091)", GREEN),
        ("o8", "POST /orders/{id}/dispatches -> dispatch_record()\n"
               "order, then its lines; never above the open quantity,\n"
               "in the line's unit precision; status derived from the lines", BLUE),
        ("o9", "void a dispatch, or close the balance short\n"
               "qty_short written only by a depth-2 trigger", BLUE),
    ]
    y = 60
    for eid, label, colour in steps:
        els = node(eid, 300, y, label, w=560, h=92, colour=colour)
        n[eid] = els[0]
        e += els
        y += 150
    order = [s[0] for s in steps]
    for a, b in zip(order, order[1:], strict=False):
        e += edge(f"e_{a}_{b}", n[a], n[b])

    e += note("nRed5", -420, 600,
              "TWO PDFs, ONE pdf_state (FS-091)\n\n"
              "The dealer's copy has no names, no remarks.\n"
              "The internal copy adds every approval round,\n"
              "who decided and the remark: ?copy=internal,\n"
              "staff only, 403 for a dealer.\n\n"
              "An internal copy that fails never holds back\n"
              "the dealer's. Claim branch 2 renders it later,\n"
              "only when nothing is pending, with pdf_state\n"
              "left at ready: an old order's customer copy\n"
              "is never rendered again.",
              w=400, colour=RED)

    e += note("nRed1", 920, 60,
              "app_role CANNOT WRITE THE STATUS\n\n"
              "sales_order grants INSERT and UPDATE on the\n"
              "draft-editable columns only. A direct UPDATE of\n"
              "status, or an INSERT naming it, is 42501 before\n"
              "any trigger runs. The trigger is the second belt:\n"
              "a new order is a fresh draft whoever inserts it.\n\n"
              "has_table_privilege() does not see column\n"
              "grants; the grant test parses them itself.",
              w=460, colour=RED)

    e += note("nRed2", 920, 380,
              "THE LOCK ORDER\n\n"
              "order -> request -> steps -> lines ->\n"
              "quotations (id order) -> counters.\n"
              "No order path locks a lead. A quotation's scope\n"
              "trigger takes the lead then quotation rows, so\n"
              "the two meet only on quotation rows.\n\n"
              "Proved for PATCH, PUT, submit, decision, cancel\n"
              "and dispatch: hold the order, wait for pg_locks\n"
              "to show the call blocked, then lock the rest.",
              w=460, colour=RED)

    e += note("nRed3", 920, 720,
              "REMARKS NEVER REACH A DEALER\n\n"
              "The remark lives on approval_step only, never in\n"
              "an event payload. A portal caller gets seq, role,\n"
              "decision and time; last_rejection.remark is the\n"
              "stock text (question 15.14).",
              w=460, colour=RED)

    e += note("nGreen1", 920, 940,
              "ONE OUTCOME PER RACE\n\n"
              "Two claims of one quotation: one order.\n"
              "Two dispatches of one line: never over-shipped.\n"
              "A decision losing to a cancel: 409 request_closed,\n"
              "never an approved cancelled order.",
              w=460, colour=GREEN)

    e += note("nYellow1", 920, 1160,
              "ASSUMPTIONS WITH GAPS (121 to 133)\n\n"
              "Thresholds are stand-ins. Tax at the submit date.\n"
              "No change after approval; cancel before dispatch.\n"
              "Short supply stays open until closed short.\n"
              "Invoice numbers recorded, not issued.\n"
              "A direct order does not move its lead.\n"
              "No stock check. Our number format.",
              w=460, colour=YELLOW)
    e += note("nYellow3", 920, 1400,
              "CREDIT LIMIT AT SUBMIT (FS-027, 047)\n\n"
              "Setting dealer_credit_check: off | warn | block.\n"
              "order_submit -> order_credit_check after the status\n"
              "UPDATE, so benefits are counted. Exposure = owed on\n"
              "payable orders less live receipts. Lock: order,\n"
              "counter, then dealer FOR NO KEY UPDATE.\n"
              "Block: 409, no figures. Warn: over_credit_limit for\n"
              "approvers only (GAP-240 to 244).",
              w=460, colour=YELLOW)

    e += note("nYellow2", -420, 900,
              "ORDER MESSAGES (FS-012)\n\n"
              "Written by the approval definers, in the\n"
              "decision's transaction. message_template is the\n"
              "one switch: an off key writes nothing, so nothing\n"
              "dead-letters while 11za approves a template.\n"
              "One alert per person per step per hour (GAP-138).\n"
              "A stalled step messages nobody (GAP-139).",
              w=380, colour=YELLOW)
    e += note("nRed4", -420, 1180,
              "THE PDF IS THE APPROVED ORDER\n\n"
              "Claim, render, upload, close: each outside the\n"
              "others' transactions, the quotation's lease.\n"
              "A cancelled order is not rendered; its link\n"
              "answers 409 order_cancelled. No approver names\n"
              "and no remarks on the page.",
              w=380, colour=RED)
    e += note("nGreen2", -420, 1460,
              "A PDF AT EVERY STAGE (FS-095, 096)\n\n"
              "Draft or submitted: made when asked for, marked\n"
              "Draft / Pending approval on every page, stored\n"
              "under order-preview/, never on the order.\n"
              "One builder, order_print_doc(), for the claim and\n"
              "the preview, so they cannot drift. A draft prints\n"
              "the master seller, as the order screen does.\n"
              "Two renders at once per process: 503 busy.",
              w=380, colour=GREEN)
    e += note("nGrey1", 300, y + 20,
              "Not here: payments, stock, schemes, export / sample / marketing /\n"
              "subsidised / replacement orders (GAP-121).",
              w=560, colour=GREY)

    write("13-order", e)


def f_auth() -> None:
    e, n = [], {}
    e += title("Signing in, and staying signed in",
               sub="Two doors. Four endpoints that cannot carry a token. "
                   "One rotation with a stolen-token alarm.",
               status="BUILT and tested end to end. No code is delivered yet (GAP-027).",
               status_colour=GREEN)

    for i, (eid, lbl, colour) in enumerate([
        ("staff", "STAFF\nemail + password", BLUE),
        ("portal", "DEALER / FARMER\nmobile + OTP", VIOLET),
    ]):
        els = node(eid, i * 460, 0, lbl, w=340, h=70, colour=colour)
        n[eid] = els[0]
        e += els

    steps_staff = [
        ("s1", "POST /auth/login", BLUE),
        ("s2", "auth_lookup_staff()\nlocked? hash? active?", VIOLET),
        ("s3", "argon2 verify\nALWAYS, even for an\nunknown address", GREEN),
        ("s4", "auth_create_session()\n+ activity_event", GREEN),
    ]
    steps_portal = [
        ("p1", "POST /auth/otp/request\nalways 202", VIOLET),
        ("p2", "auth_issue_otp_challenge()\ncap + row + outbox, ONE call", VIOLET),
        ("p3", "POST /auth/otp/verify\n5 attempts, then burned", VIOLET),
        ("p4", "auth_create_session()\n+ activity_event", GREEN),
    ]
    for col, steps in enumerate([steps_staff, steps_portal]):
        prev = ["staff", "portal"][col]
        for i, (eid, lbl, colour) in enumerate(steps):
            els = node(eid, col * 460, 120 + i * 110, lbl, w=340, h=80, colour=colour)
            n[eid] = els[0]
            e += els
            e += edge(f"e_{eid}", n[prev], n[eid])
            prev = eid

    els = node("bundle", 230, 580, "access JWT 15 min  +  refresh cookie 30 days",
               w=570, h=70, colour=GREEN)
    n["bundle"] = els[0]
    e += els
    e += edge("e_s4_b", n["s4"], n["bundle"], colour=GREEN)
    e += edge("e_p4_b", n["p4"], n["bundle"], colour=GREEN)

    for i, (eid, lbl, colour) in enumerate([
        ("r1", "POST /auth/refresh\nno Authorization header", YELLOW),
        ("r2", "1. replay cache?\nhit inside 90s -> the same bundle", GREEN),
        ("r3", "2. claim it\nUPDATE ... WHERE used_at IS NULL", RED),
        ("r4", "3. re-check the user\nactive? deleted? token_version?", RED),
        ("r5", "rotate: new pair, same family", GREEN),
    ]):
        els = node(eid, 230, 700 + i * 110, lbl, w=570, h=80, colour=colour)
        n[eid] = els[0]
        e += els
        if i:
            e += edge(f"e_r{i}", n[f"r{i}"], n[eid])
    e += edge("e_b_r1", n["bundle"], n["r1"])

    els = node("reuse", 900, 920, "USED ALREADY\n-> revoke the WHOLE family",
               w=320, h=80, colour=RED)
    n["reuse"] = els[0]
    e += els
    e += edge("e_r3_reuse", n["r3"], n["reuse"], "0 rows", colour=RED, dashed=True)

    e += note("nRed1", 900, 40,
              "THE FOUR THAT CARRY NO TOKEN\n\n"
              "login, otp/verify, refresh, cookie-only logout.\n"
              "They run on get_db_anon, which sets NO claim and\n"
              "holds NO table grants - they reach the database\n"
              "only through eight SECURITY DEFINER functions.\n\n"
              "app_user holds every password hash. A connection\n"
              "with no claim must not be able to read it.", w=440, colour=RED)

    e += note("nRed2", 900, 300,
              "REJECTIONS RETURN, THEY DO NOT RAISE\n\n"
              "The dependency owns the transaction. An exception\n"
              "unwinds through it and ROLLS BACK whatever the\n"
              "rejection just wrote.\n\n"
              "It shipped that way once: every failed login was\n"
              "rolled back, so the 5-failure lockout did not\n"
              "exist. Six wrong passwords, zero rows.\n\n"
              "The same shape would discard the family\n"
              "revocation - the alarm fires and revokes nothing.", w=440, colour=RED)

    e += note("nRed3", 900, 1060,
              "THE CACHE WRITE GOES BEFORE COMMIT\n\n"
              "while the claim's row lock is still held.\n"
              "That ordering IS the mechanism: an overlapping\n"
              "loser blocks on the lock and therefore always\n"
              "wakes to a written cache.\n\n"
              "Move it after COMMIT and the two-tab race\n"
              "reopens as a family revocation.", w=440, colour=RED)

    e += note("nGreen1", 0, 470,
              "One message for wrong, unknown and disabled -\n"
              "and the argon2 verify runs even when there is no\n"
              "user, against a dummy hash. Otherwise 'one\n"
              "message for both' is still an oracle, measured\n"
              "with a stopwatch.", w=400, colour=GREEN)

    e += note("nGreen2", 460, 470,
              "Always 202, identical body, known or not.\n"
              "A different answer makes this an\n"
              "'is this dealer registered' oracle, and a 429\n"
              "makes the rate limiter the same oracle.\n\n"
              "So the UI cannot tell whether a code was sent.", w=400, colour=GREEN)

    e += note("nYellow", 230, 1270,
              "WHAT IS NOT BUILT YET\n\n"
              "No provider adapter: the code reaches\n"
              "notification_outbox and stops (GAP-027). Half\n"
              "the user base signs in this way.\n\n"
              "Staff creation, the forced password change, unlock and\n"
              "sign-out-everywhere are FS-006 (canvas 10).\n\n"
              "app_anon does not exist on the dev box, so the\n"
              "containment above is documentation until the\n"
              "VPS arrives (GAP-021).", w=570, colour=YELLOW)

    e += note("nRedWeb", 920, 470,
              "WEBSITE CODES (FS-096, 097)\n\n"
              "purpose=website: a NEW number (Indian, no account\n"
              "of any kind, no customer) gets a code while the\n"
              "portal is on, under website_otp_hourly_cap\n"
              "and 10 an hour per address.\n"
              "Staff, inactive and foreign numbers: no code.\n"
              "Only a code marked 'website' in Redis makes an\n"
              "account on verify, after the locked re-read.\n"
              "Still 202 and one body; timing differs (GAP-075).",
              w=420, colour=RED)

    write("09-authentication", e)


def f_admin() -> None:
    e, n = [], {}
    e += title("Administration: people, offices, territories, partners",
               sub="One administrator creates everyone else. Two enforcers on every write. "
                   "The database refuses the states the rules forbid.",
               status="BUILT. FS-006: /users, /auth/password, /lookups/roles, /org-units, "
                      "/territories, /partners, migration 007, the showcase seed.",
               status_colour=GREEN)

    steps = [
        ("u1", "POST /users\nstaff: email + role + open office + temp password\n"
               "partner user: mobile + active partner (role = its type)", BLUE),
        ("u2", "first sign-in with the temporary password", BLUE),
        ("u3", "get_db: must_change_password?\n-> 403 password_change_required\n"
               "except GET /auth/me and POST /auth/password", RED),
        ("u4", "POST /auth/password\nverify, then auth_set_own_password():\n"
               "compare-and-set on the verified hash, revoke after", GREEN),
        ("u5", "works leads; PATCH corrects; set-password / revoke / unlock\n"
               "each a definer guarded on users.edit + scope", BLUE),
        ("u6", "POST /users/{id}/handover\nlock both people FOR UPDATE in id order,\n"
               "then the leads, 500 a call, lead.assigned each", VIOLET),
        ("u7", "deactivate: revoke first, then the flag\nDELETE: soft, no open leads", YELLOW),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid

    trees = [
        ("t1", "OFFICES  /org-units\ncreate, rename, move (closure rebuilt),\n"
               "close, reopen", BLUE),
        ("t2", "org_unit_close_guard(): active people anchored -> 23514\n"
               "the cascade's office arm deactivates nobody now", RED),
        ("t3", "TERRITORIES  /territories\nstate > district > taluka > village,\n"
               "unique names per parent, codes per level", BLUE),
        ("t4", "territory_code_guard(): a numbered state's code\n"
               "is immutable (keyed on inquiry_counter)", RED),
        ("t5", "PARTNERS  /partners\nscoped by the partners ScopeSpec;\n"
               "a dealer edits contact details only", BLUE),
        ("t6", "channel_partner_guarded_columns(): credit, terms,\n"
               "tier, type, active, deleted refused for a partner caller;\n"
               "retype refused while users are anchored", RED),
        ("t7", "close a partner: the cascade signs its users out\n"
               "reopen restores the row only (users_inactive)", YELLOW),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(trees):
        els = node(eid, 620, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid], dashed=True)
        prev = eid

    e += note("nRed1", 1240, 0,
              "THE ADMINISTRATOR FLOOR\n\n"
              "A deferred CONSTRAINT TRIGGER counts active users\n"
              "whose role holds users.edit, under one advisory\n"
              "lock, whenever an administrator's row changes.\n\n"
              "At COMMIT a raise is a 500. So every service path\n"
              "runs SET CONSTRAINTS ... IMMEDIATE before returning\n"
              "and answers 422. It then stays immediate for the\n"
              "rest of the transaction (executed).", w=420, colour=RED)
    e += note("nRed2", 1240, 300,
              "THE PRINCIPAL IS NOT A PERSON\n\n"
              "Never listed, never administered, never signed in.\n"
              "The trigger refuses a hash, a flag or a role on its\n"
              "row; auth_lookup_staff excludes it by id even with a\n"
              "hash forced in as the owner.", w=420, colour=RED)
    e += note("nRed3", 1240, 520,
              "LOCK ORDER, ALWAYS\n\n"
              "family locks (id order) > session rows > app_user\n"
              "app_user before lead; both people before any lead.\n"
              "A create into a closing anchor shares the anchor row.\n"
              "Every locking read inside a trigger is a DEFINER:\n"
              "as INVOKER it silently reads nothing.", w=420, colour=RED)
    e += note("nGreen1", 1240, 760,
              "A credential is bound to what was verified:\n"
              "auth_create_session(..., p_token_version) mints\n"
              "nothing if the version moved (ISS-077), and the\n"
              "own-password change is a compare-and-set on the\n"
              "hash it verified (409 password_changed_meanwhile).", w=420, colour=GREEN)
    e += note("nYellow1", 0, 880,
              "NOT DONE, ON PURPOSE\n\n"
              "No invitation email: the admin passes a temporary\n"
              "password out of band (GAP-064).\n"
              "A dealer does not create its own users (GAP-062).\n"
              "Reopening a partner restores no people (GAP-069).\n"
              "Regional manager / state co-ordinator cannot own a\n"
              "lead until the matrix says so (GAP-071).", w=520, colour=YELLOW)
    e += note("nViolet1", 620, 880,
              "THE SHOWCASE SEED  scripts/seed_showcase.py\n\n"
              "0 owner: sweep test leftovers older than an hour\n"
              "1 API: Gujarat's districts, talukas, villages, the offices\n"
              "2 API: one of every role, ten partners with a user;\n"
              "   every staff member completes the forced change\n"
              "3 API: ~70 leads as field officers and two dealers (OTP\n"
              "   read from the outbox: nothing sends it, GAP-027)\n"
              "4 owner: backdate over 45 days, clamped to the FY,\n"
              "   audit triggers off for one transaction", w=520, colour=VIOLET)
    e += note("nGreen2", 1240, 1000,
              "WHO REPORTS TO WHOM  GET /users/org-chart (FS-080, 099)\n\n"
              "Named first: reports_to_user_id, set by an admin, wins;\n"
              "an inactive named manager hands over to the next one\n"
              "up their chain. Otherwise worked out: walk up from the\n"
              "office; the first office with an active line role above\n"
              "their level wins. reporting_lines() (definer) shows a\n"
              "caller their own line; users.view global sees everyone.", w=420, colour=GREEN)
    e += note("nYellow2", 0, 1120,
              "REPORTS TO (FS-099, migration 100)\n\n"
              "A higher level, line for line staff, in the person's\n"
              "office or above it, no loop, never your own. A move or\n"
              "role change that breaks someone's line: 422 naming them.\n"
              "Guard: lock 14, never on a deactivation (B-1). Leave,\n"
              "cross-district, one chain per person: 53.1 to 53.4.", w=520, colour=YELLOW)
    e += note("nRed082", 0, 1260,
              "FIELD STAFF NEED AN OFFICE WITH AN AREA (FS-082)\n\n"
              "Field Officer or District Manager into an office with no\n"
              "territory: 422 office_has_no_area, on create and on a\n"
              "role or office change. Prod had all 30 in HQ (ISS-233):\n"
              "no dealers visible, a DM there read the whole company.\n"
              "Which roles is assumed (37.4, GAP-556). FS-085: a DM may\n"
              "also sit in an AREA office (level 2, no territory, over\n"
              "district offices). Never an FO: 056 and 084 read only\n"
              "the office's own territory (GAP-580).", w=520, colour=RED)
    e += note("nGreen3", 620, 1260,
              "SETUP CHECK  GET /users/setup-check\n\n"
              "users.edit global (Admin-Sales, MD). Read-only. Field\n"
              "staff with no area; area roles with no territory; staff\n"
              "with no manager one level up (GAP-559); staff on the\n"
              "System office; partners with no area. Count + first 100.", w=420, colour=GREEN)
    write("10-administration", e)


def f_tasks() -> None:
    e, n = [], {}
    e += title("Tasks, the planner, meetings and minutes",
               sub="Staff only. A task is for one person, given by one person, about at most one "
                   "lead, dealer or order. Minutes' action items are tasks.",
               status="BUILT. FS-014: /tasks, /planner, /planner/team, /minutes, "
                      "/lookups/meeting-types, migration 018.",
               status_colour=GREEN)

    steps = [
        ("k1", "POST /tasks\ncall, visit, meeting, follow-up, other\n"
               "a date alone = 18:00 IST; naive times refused", BLUE),
        ("k2", "assignee: yourself, or authz_user_assignable('tasks')\n"
               "an officer: only themselves -> 422 not_assignable", VIOLET),
        ("k3", "task_link_visible_as(assignee, link)\nthe claim swapped for one check, "
               "then restored\n-> 422 link_not_visible_to_assignee", RED),
        ("k4", "open: in the planner by IST day\noverdue = open and due before the day, "
               "90 days back", BLUE),
        ("k5", "complete (outcome) / cancel (reason)\nrow FOR UPDATE; the loser gets "
               "409 task_not_open", GREEN),
        ("k6", "reopen: assignee or assigner, 7 days,\nassignee still active", YELLOW),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid

    side = [
        ("m1", "POST /minutes on a lead or a dealer\nheld_at, attendees, notes, action items", BLUE),
        ("m2", "each action item: the same checks as a create\n"
               "one bad item -> 422 with fields.action_items[i],\nnothing saved", RED),
        ("m3", "task_id given: must be on the same lead or dealer;\n"
               "open -> completed as 'Minutes recorded'", GREEN),
        ("m4", "people leave: handover moves all open tasks\n(user_tasks_handover, task.reassigned "
               "each);\ndeactivate and delete refuse with open tasks", VIOLET),
        ("m5", "office move: trigger on app_user.org_unit_id\nopen tasks follow the person", GREEN),
        ("m6", "lead merge: tasks and minutes move to the survivor", GREEN),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(side):
        els = node(eid, 620, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid], dashed=True)
        prev = eid

    e += note("nRed1", 1240, 0,
              "DEALERS SEE NONE OF THIS\n\n"
              "Portal roles hold no tasks permission. Minutes read\n"
              "through minutes_visible(), staff only. The lead\n"
              "timeline filters task and minutes events by the\n"
              "row's own visibility, so a dealer reading its own\n"
              "lead sees no task.* or minutes.* event.", w=420, colour=RED)
    e += note("nRed2", 1240, 260,
              "A BARE DATE IS NOT A DATETIME\n\n"
              "Pydantic reads \"2026-10-02\" as a naive midnight\n"
              "datetime. DueAt parses a 10-character string as a\n"
              "date first, so the 18:00 IST default applies.", w=420, colour=RED)
    e += note("nGreen1", 1240, 480,
              "owner_org_unit_id follows the assignee on every\n"
              "reassign, handover and office move. The manager\n"
              "above sees it; the old office stops seeing it.", w=420, colour=GREEN)
    e += note("nYellow1", 0, 760,
              "STAND-INS AND GAPS\n\n"
              "18:00, 7 days, 90 days are stand-ins (GAP-143).\n"
              "No dealer tasks (GAP-141). A drifted link shows\n"
              "hidden (GAP-142). No message on assignment\n"
              "(GAP-144). Open tasks stay open when the lead\n"
              "closes (GAP-145).", w=520, colour=YELLOW)
    write("14-tasks-and-planner", e)


def f_bell_and_messages() -> None:
    e, n = [], {}
    e += title("The bell and staff messages",
               sub="In-app notifications from the event log (FS-018) and one-to-one staff "
                   "conversations with a lead link (FS-019).",
               status="BUILT. /notifications, /conversations, /staff-directory; "
                      "migrations 023 and 024.",
               status_colour=GREEN)
    steps = [
        ("b1", "any write: API, worker or a definer\nactivity_event row, same transaction", BLUE),
        ("b2", "trigger notify_from_event (023), filtered by kind\n"
               "assigned, a note, waiting for you, decided for you", VIOLET),
        ("b3", "who may decide: approval_refusal() / complaint_refusal()\n"
               "asked as each candidate, the claim swapped and restored", VIOLET),
        ("b4", "notification rows: recipient only, read_at the only write\n"
               "GET /notifications; POST /notifications/read", GREEN),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid
    side = [
        ("m1", "GET /staff-directory -> POST /conversations\nfind or open the pair (user_a < user_b)", BLUE),
        ("m2", "POST /conversations/{id}/messages\nbody 1-2000, a lead the sender can see", BLUE),
        ("m3", "message_stamp(): under the conversation's row lock\n"
               "created_at strictly increasing; the sender's own mark", VIOLET),
        ("m4", "POST /read {up_to}: up to what the screen showed\n"
               "unread = their messages after my mark", GREEN),
        ("m5", "GROUPS (FS-048): POST /conversations/groups\n"
               "up to 50; any member adds; the manager renames, removes", BLUE),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(side):
        els = node(eid, 620, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid
    e += note("nRed1", 1240, 0,
              "A NOTIFICATION FAULT NEVER BLOCKS THE WRITE\n\n"
              "The trigger's body sits in one exception block. A fault\n"
              "is logged in notification_failure with a warning.\n"
              "An outage, a cancel, a deadlock or class XX still\n"
              "fails the write.", w=420, colour=RED)
    e += note("nRed2", 1240, 260,
              "A DEALER IS NEVER TOLD WHO DECIDED\n\n"
              "Titles never name the decider; the actor is dropped at\n"
              "write time for a partner recipient. A reject does not\n"
              "notify the next step's role.\n\n"
              "A decided or ended request clears everyone's 'waits for\n"
              "your approval' on the document first (029, ISS-108).", w=420, colour=RED)
    e += note("nRed3", 1240, 520,
              "MARK READ UP TO A MESSAGE, NEVER 'NOW'\n\n"
              "A message committing while the reader marks read would\n"
              "otherwise be counted read unseen. No UPDATE grant on\n"
              "conversation: one side cannot reset the other's mark.", w=420, colour=RED)
    e += note("nRed4", 1240, 780,
              "GROUP POLICIES MUST NOT READ EACH OTHER\n\n"
              "conversation_sel reads conversation_member; the member\n"
              "policy reads own rows only, or Postgres raises infinite\n"
              "recursion. A leave racing a send: the stamp re-checks\n"
              "membership after the conversation's lock.", w=420, colour=RED)
    e += note("nYellow1", 1240, 1040,
              "Not yet: push, attachments, a bell for a new message,\n"
              "retention (GAP-160 to GAP-168). Group rules are ours\n"
              "(GAP-287 to GAP-289).", w=420, colour=YELLOW)
    write("16-bell-and-messages", e)


def f_complaints() -> None:
    e, n = [], {}
    e += title("Complaints: entry, the manager check, the quality check",
               sub="A dealer, an officer or support raises it; a manager checks it; QC gives a "
                   "verdict and chooses the remedy (FS-015b).",
               status="BUILT. FS-015 and FS-015b: /complaints, /remedy, /complaint-sla-policies, "
                      "/lookups/complaint-types, migrations 019 and 026.",
               status_colour=GREEN)

    steps = [
        ("c1", "POST /complaints (draft)\nproducts: supplied and defective\n"
               "challan and supply date optional until submit", BLUE),
        ("c2", "POST /attachments: sniffed by content, 10 MB, 10 files\n"
               "stored before the row, outside any lock (ADR-041)", VIOLET),
        ("c3", "POST /submit -> complaint_submit()\nfirst time: Poly/Comp./FY/GJ/01 and the targets\n"
               "422 missing_for_submit / nothing_defective / no_checker", BLUE),
        ("c4", "POST /check -> complaint_check()\napprove: under_qc (severity, owner)\n"
               "return: draft, the remark to the raiser", GREEN),
        ("c5", "POST /qc -> complaint_qc()\napproved or rejected, with sample and test dates\n"
               "resolved_at set", GREEN),
        ("c6", "POST /remedy (QC): refund, replacement or none\n"
               "refund: managers by amount, then Accounts pays\n"
               "replacement: a free order, Dispatch approves, ships", GREEN),
        ("c7", "closed: refund paid, replacement shipped, or none.\n"
               "A refused or withdrawn remedy returns it\nto qc_approved", GREEN),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid

    side = [
        ("r1", "complaint_refusal(id, action): the one rule\nfor the definers, `can` and ?awaiting=me", VIOLET),
        ("r2", "manager check: a line role above the owner's\nline level (approval_owner_level), not raiser or owner;\n"
               "at the top, another top-level manager", BLUE),
        ("r3", "QC: a functional role with complaints.approve\n(the QC Manager), not raiser or owner", BLUE),
        ("r4", "targets: working hours Mon-Sat 09:30-18:30 IST,\nthe policy of the first submit's date;\n"
               "breached = met late, or past and unmet", YELLOW),
        ("r5", "messages: complaint.registered / .updated\nseeded off until 11za approves the templates", YELLOW),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(side):
        els = node(eid, 620, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid], dashed=True)
        prev = eid

    e += note("nRed1", 1240, 0,
              "A DEALER NEVER SEES WHO DECIDED\n\n"
              "Each decision's remark reaches the dealer (they must\n"
              "know why it came back). The decider is null on the\n"
              "complaint and the timeline, people_names never names\n"
              "them to a partner, and the internal note lives in its\n"
              "own table whose policy refuses a partner claim.", w=420, colour=RED)
    e += note("nRed2", 1240, 260,
              "THE SIZE CAP SITS INSIDE request_context\n\n"
              "FastAPI reads the whole form before any handler, so\n"
              "the cap is ASGI middleware. Outside the app's\n"
              "BaseHTTPMiddleware its exception came back as a 400\n"
              "(executed). It is registered first, so it is innermost.", w=420, colour=RED)
    e += note("nRed3", 1240, 520,
              "THE FILE LINK IS JSON, NOT A REDIRECT\n\n"
              "The app sends a bearer token; an <img> cannot.\n"
              "GET .../attachments/{id} answers {url, expires_at}.\n"
              "No storage (staging today): 503, nothing kept.", w=420, colour=RED)
    e += note("nRed4", 1240, 1040,
              "THE ORDER FIRST, THEN THE COMPLAINT\n\n"
              "Every path touching a replacement order and its\n"
              "complaint locks the order first: dispatch, cancel,\n"
              "close short, the decision, and QC's withdraw. The other\n"
              "order would deadlock QC against Dispatch (delta B-8).", w=420, colour=RED)
    e += note("nYellow2", 1240, 1300,
              "Stand-ins: refund limits 25,000 / 1,00,000 / any;\n"
              "a replacement: State, Regional, MD, then Dispatch\n(a setting, FS-049); QC chooses;\n"
              "closing is automatic (GAP-179 to GAP-187).", w=420, colour=YELLOW)
    e += note("nRed5", 1240, 1500,
              "A RUN OF HOLIDAYS MUST END THE SCAN (FS-028, 048)\n\n"
              "Working hours skip holidays like Sundays, read once for\n"
              "400 days; past that, 22023, never a loop to the\n"
              "statement timeout. The Python twin has the same bound.", w=420, colour=RED)
    e += note("nYellow3", 1240, 1720,
              "ESCALATION (FS-028): worker every 5 min as System.\n"
              "One bell per missed due time: owner, the check's\n"
              "manager, and the checkers or QC at that stage.\n"
              "Setting complaint_escalation off | bell (GAP-245 to 249).", w=420, colour=YELLOW)
    e += note("nGreen1", 1240, 780,
              "Both enforcers agree: status, the number and the\n"
              "targets have no UPDATE grant; only the definers\n"
              "write them. A submitted complaint's lines are frozen\n"
              "by a trigger as well as by the service.", w=420, colour=GREEN)
    e += note("nYellow4", 1240, 1900,
              "PDF (FS-074): GET /complaints/{id}/pdf, made when asked,\n"
              "from what the caller sees; no internal notes; a dealer\n"
              "never sees an escalation. Two renders per process,\n"
              "shared with the data sheet. complaint-pdf/ never\n"
              "cleaned yet (GAP-527).", w=420, colour=YELLOW)
    write("15-complaints", e)


def f_subsidy_applications() -> None:
    e, n = [], {}
    e += title("Subsidy applications: from a won lead to the last payment",
               sub="A subsidised lead is forwarded; GGRC stages 4 to 17 are recorded as they "
                   "happen; the application closes itself on the last payment.",
               status="BUILT. FS-009: /subsidy-applications, /subsidy-stages, "
                      "/subsidy-document-types, migration 025.",
               status_colour=GREEN)
    steps = [
        ("s1", "a subsidised lead: qualified, quoted, negotiation or won\n"
               "drip, mini sprinkler or sprinkler", BLUE),
        ("s2", "POST /subsidy-applications {lead, category, calculation}\n"
               "the engine runs again; the calculation is stored, never recomputed", VIOLET),
        ("s3", "subsidy_application_create(): locks the lead\n"
               "SA/GJ/2026-27/00001, stage 4 today, the lead moves to won", GREEN),
        ("s4", "POST /{id}/stages {stage, date, values}\n"
               "any stage; back or same needs a remark; no future date", BLUE),
        ("s5", "stage 16: the amounts cleared\nstage 17: the date each one arrived", BLUE),
        ("s6", "full_fp_received: every amount above 0\nhas its date (rule 7)", GREEN),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid
    side = [
        ("d1", "GET /subsidy-stages: the stages and their fields\n"
               "are data (subsidy_stage_def / _field), not code", YELLOW),
        ("d2", "POST /{id}/documents: 20-item checklist, none required\n"
               "sniffed, 10 MB, 40 files, stored before the row", VIOLET),
        ("d3", "GET /{id}/pims.xlsx: one row per line\n"
               "education CR 01, installation BQ 01, head, field", BLUE),
        ("d4", "POST /{id}/cancel {reason}\nthe lead can be forwarded again", GREY),
        ("d5", "GET /{id}/subsidy-quotation.pdf: GGRC, UP, RJ, staff only\n"
               "each state's own sheet, from the STORED figures", BLUE),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(side):
        els = node(eid, 620, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid], dashed=True)
        prev = eid
    e += note("nRed1", 1240, 0,
              "THE STATE CO-ORDINATOR HAS NO leads.edit\n\n"
              "It forwards leads in its state. The definer locks the\n"
              "lead itself and reads the state code itself:\n"
              "lead_state_code() gates on leads.create and refused\n"
              "the co-ordinator (found by the tests).", w=420, colour=RED)
    e += note("nRed2", 1240, 260,
              "CLOSURE READS THE LATEST VALUE PER FIELD\n\n"
              "Across every entry, newest first. Null clears a field:\n"
              "a stage-16 amount cleared back out is owed no date.\n"
              "total_fp_amt has no pair and never blocks closure.", w=420, colour=RED)
    e += note("nRed3", 1240, 520,
              "A VIEWER'S UPLOAD NEVER REACHES STORAGE\n\n"
              "The route gate is subsidy.view. The service checks\n"
              "create-or-edit before the put, then the lock re-checks.", w=420, colour=RED)
    e += note("nYellow1", 1240, 780,
              "Not yet: the printed GGRC documents (FS-009a, needs R2),\n"
              "admin edits to stages and the checklist, required\n"
              "documents, dealer applications (GAP-170 to GAP-178).", w=420, colour=YELLOW)
    write("17-subsidy-applications", e)


def f_field_tracking() -> None:
    e, n = [], {}
    e += title("Field tracking: duty, background points, visits, the map",
               sub="The Android app records while on duty and uploads in batches; managers "
                   "read their team's map and routes (FS-021, ADR-044).",
               status="BUILT (backend). /me/tracking-config, /tracking/*, /locations/batch, "
                      "/visits; migration 030. The app is the frontend track's.",
               status_colour=GREEN)
    steps = [
        ("t1", "GET /me/tracking-config\nfilters, hours, consent version, open duty", BLUE),
        ("t2", "POST /tracking/consent (current version)\nwithdraw: ends the open duty", BLUE),
        ("t3", "POST /tracking/duty/start {id from the phone}\n200 + the open one if already on duty", BLUE),
        ("t3b", "POST /tracking/device-token {device_id} (FS-072)\nat duty start and every app open; pdt_ token\nto the native service: batch, duty end, config", VIOLET),
        ("t4", "POST /locations/batch {sent_at, points}\nown ids = duplicates; skew corrected; reasons named", VIOLET),
        ("t5", "location_point + tracking_latest (forward only)\nduty.last_point_at; answer carries the duty state", GREEN),
        ("t6", "POST /tracking/duty/end, or the worker:\nidle 30 min after hours, or 14 h; end = last point", BLUE),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, 0, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid
    side = [
        ("v1", "POST /visits: a lead, a dealer or a place\nno duty needed; one open visit per person", BLUE),
        ("v2", "POST /visits/{id}/photos (up to 3, 24 h)\nPOST /visits/{id}/check-out {outcome}", BLUE),
        ("v3", "GET /tracking/team/latest\nGET /tracking/users/{id}/route?date=", VIOLET),
        ("v4", "tracking_view_log: every look at someone else\nread by admin and MD only", GREEN),
    ]
    prev = None
    for i, (eid, lbl, colour) in enumerate(side):
        els = node(eid, 620, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid
    e += note("nRed1", 1240, 0,
              "NEVER ON CONFLICT DO NOTHING ON A CLIENT ID\n\n"
              "Under RLS it hides another user's row and reports a\n"
              "duplicate; the phone deletes the point. The batch looks\n"
              "up the caller's own ids; a 23505 is id_in_use.", w=420, colour=RED)
    e += note("nRed2", 1240, 220,
              "THE IDEMPOTENCY STORE REPLAYS A 4XX\n\n"
              "A new key per distinct payload (sha256 of the sorted\n"
              "point ids). A split batch under the old key replays\n"
              "batch_too_large for ever.", w=420, colour=RED)
    e += note("nRed3", 1240, 440,
              "A PERSON WRITES ONLY THEIR OWN ROWS\n\n"
              "Every insert and update checks user_id = me, at any\n"
              "scope. No ScopeSpec: its write branches check the office.\n"
              "Points carry the duty's office, so a transfer splits nothing.", w=420, colour=RED)
    e += note("nGreen1", 1240, 660,
              "No position in any event payload; visit events are for\n"
              "staff on the lead timeline. The board holds no tracking.", w=420, colour=GREEN)
    e += note("nYellow1", 1240, 820,
              "Stand-ins: hours Mon-Sat 9-7, photo optional, 90-day\n"
              "retention, our consent text (GAP-191 to GAP-201).", w=420, colour=YELLOW)
    e += note("nRed4", 1240, 960,
              "THE DEVICE TOKEN NEVER REFRESHES (FS-072)\n\n"
              "It dies with its session family: sign-out, sign out\n"
              "everywhere, reuse, deactivation, a version bump. On 401\n"
              "or ANY 403 the native service stops and keeps its points.\n"
              "One issue call in flight: each replaces the last token.", w=420, colour=RED)
    e += note("nYellow2", 1240, 1180,
              "One person per phone, 3 phones per person, 30 days\n"
              "(GAP-522, question 9.5).", w=420, colour=YELLOW)
    e += note("nRed5", 1240, 1300,
              "THE UPDATE CHECK READS GITHUB, NOT A SETTING (FS-101)\n\n"
              "GET /app/android/latest, no sign-in. The worker reads\n"
              "the releases every 5 minutes; a failed read writes\n"
              "nothing, so a required release is never lost. No worker\n"
              "on the dev box: 503 until it has run once.", w=420, colour=RED)
    write("29-field-tracking", e)


def _column(e: list, n: dict, steps: list, x: int) -> None:
    prev = None
    for i, (eid, lbl, colour) in enumerate(steps):
        els = node(eid, x, i * 120, lbl, w=520, h=90, colour=colour, size=14)
        n[eid] = els[0]
        e += els
        if prev:
            e += edge(f"e_{eid}", n[prev], n[eid])
        prev = eid


def f_payments() -> None:
    e, n = [], {}
    e += title("Payments: receipts, allocation, instalments, the ledger",
               sub="Accounts records money received and spreads it over orders; the order, the "
                   "inbox and the dealer ledger read a derived position (FS-022, ADR-045).",
               status="BUILT (backend). /payments, /orders/{id}/payment-schedule, "
                      "/partners/{id}/ledger; migration 031.",
               status_colour=GREEN)
    _column(e, n, [
        ("p1", "POST /payments {dealer, mode, ref, amount, allocations}\nAccounts, admin, MD only", BLUE),
        ("p2", "payment_record(): lock orders by id, check status,\ndealer, sums; receipt + allocations", VIOLET),
        ("p3", "events: payment.received (dealer),\npayment.allocated (each order); no amounts", VIOLET),
        ("p4", "order_payment_position(): payable, received, due\n-> status, overdue in the domain", GREEN),
    ], 0)
    _column(e, n, [
        ("q1", "PUT /orders/{id}/payment-schedule\n0 to 5 instalments, within payable", BLUE),
        ("q2", "GET /orders/{id} -> payments block\nGET /approvals/pending -> payment_status", GREEN),
        ("q3", "GET /partners/{id}/ledger\norders on approval, receipts in full", GREEN),
        ("q4", "POST /payments/{id}/void {reason}\nnever edited; allocations stop counting", BLUE),
    ], 620)
    e += note("nRed1", 1240, 0,
              "WRITES ARE DEFINERS\n\n"
              "Accounts holds no sales_orders.edit. Under RLS a FOR UPDATE\n"
              "it may not perform matches zero rows, so a direct write\n"
              "could not lock the orders it pays.", w=420, colour=RED)
    e += note("nRed2", 1240, 220,
              "NO AMOUNT IN ANY EVENT\n\n"
              "Order and lead timelines reach field officers and dealers,\n"
              "who hold no payments.view.", w=420, colour=RED)
    e += note("nRed3", 1240, 420,
              "POLICIES MUST NOT REFERENCE EACH OTHER\n\n"
              "payment_allocation carries the dealer, so the arrows run\n"
              "payment -> allocation -> order or dealer.", w=420, colour=RED)
    e += note("nYellow1", 1240, 620,
              "Stand-ins: payable = total, even closed short; ledger on\n"
              "approval; no debit to a dealer (GAP-205 to GAP-214).", w=420, colour=YELLOW)
    write("30-payments", e)


def f_stock() -> None:
    e, n = [], {}
    e += title("Stock: warehouses, the ledger, availability, dispatch",
               sub="A signed movement ledger; on hand and committed derived; a dispatch moves its "
                   "own warehouse (FS-023, ADR-046).",
               status="BUILT (backend). /warehouses, /stock, /stock/movements, "
                      "/stock/availability; migration 032.",
               status_colour=GREEN)
    _column(e, n, [
        ("s1", "POST /stock/movements: receipt or adjustment\nstock_record(): xact advisory lock, sorted", BLUE),
        ("s2", "stock_movement: signed, never edited\non hand = sum; committed = open order qty", GREEN),
        ("s3", "GET /stock/availability on the order form\nshort warns, never blocks", GREEN),
    ], 0)
    _column(e, n, [
        ("d1", "POST /orders/{id}/dispatches {warehouse_id?}\nelse the order's, else the default", BLUE),
        ("d2", "trigger on dispatch_line: -qty at the\ndispatch's warehouse (may go negative)", VIOLET),
        ("d3", "void: trigger negates the stored movement\nnever recomputed from the order", VIOLET),
    ], 620)
    e += note("nRed1", 1240, 0,
              "A SESSION ADVISORY LOCK OUTLIVES THE CLIENT\n\n"
              "Under PgBouncer it stays on the server connection.\n"
              "Use pg_advisory_xact_lock only.", w=420, colour=RED)
    e += note("nRed2", 1240, 200,
              "THE WAREHOUSE IS ON THE DISPATCH\n\n"
              "An approved order's warehouse cannot change: the\n"
              "submitted-order trigger refuses it.", w=420, colour=RED)
    e += note("nGreen1", 1240, 400,
              "Dealers and the board hold no stock permission.\n"
              "MAIN is seeded as the default.", w=420, colour=GREEN)
    e += note("nYellow1", 1240, 540,
              "Stand-ins: warn only; one default warehouse; no dealer\n"
              "stock (GAP-215 to GAP-218).", w=420, colour=YELLOW)
    write("31-stock", e)


def f_partner_stock() -> None:
    e, n = [], {}
    e += title("A dealer's own stock and invoices (DMS)",
               sub="The partner's books, kept for recording only: a signed ledger filled by our "
                   "dispatches, sales typed by the partner, invoices with a file (FS-092, BE-046).",
               status="BUILT (backend). /partner-stock, /partner-stock/movements, "
                      "/partner-invoices; migration 093.",
               status_colour=GREEN)
    _column(e, n, [
        ("r1", "dispatch on a commercial or industrial order\nthe partner bought: partner_id, no lead_id", BLUE),
        ("r2", "trigger on dispatch_line: receipt +qty\nin the partner's stock, the line's unit", VIOLET),
        ("r3", "void: receipt_void negates the stored rows\nmay take on hand below 0; the partner corrects", VIOLET),
    ], 0)
    _column(e, n, [
        ("t1", "POST /partner-stock/movements: sale (sent +)\nor adjustment (signed); Opening = adjustment", BLUE),
        ("t2", "partner_stock_record(): own partner only,\nxact advisory lock per partner+product, sorted", VIOLET),
        ("t3", "below 0 refused (409 negative_stock);\nin on a switched-off product refused", GREEN),
        ("t4", "POST /partner-invoices, then POST /documents\nrecord_type=partner_invoice; void with a reason", BLUE),
    ], 620)
    e += note("nRed1", 1240, 0,
              "REACH IS THE PARTNERS REACH\n\n"
              "Policies read partner_id IN (SELECT id FROM channel_partner),\n"
              "under that table's own RLS. The partner_stock scope cell\n"
              "changes nothing; removing the row does.", w=420, colour=RED)
    e += note("nRed2", 1240, 220,
              "DEFINERS SKIP RLS\n\n"
              "The documents path asks partner_invoice_visible(), which\n"
              "calls partner_visible_to_caller() (088's live text).\n"
              "Never paste a partners guard.", w=420, colour=RED)
    e += note("nRed3", 1240, 440,
              "A REFUSAL IS STORED AGAINST ITS KEY\n\n"
              "Retry a 409 negative_stock with a new Idempotency-Key.", w=420, colour=RED)
    e += note("nGreen1", 1240, 600,
              "Distributor and staff read; only the partner's own users\n"
              "write. No amounts or buyers in any event.", w=420, colour=GREEN)
    e += note("nYellow1", 1240, 740,
              "Assumed: which dispatches count (GAP-603, question 46.1);\n"
              "no backfill, Opening typed (GAP-604); GAP-605, GAP-606.", w=420, colour=YELLOW)
    write("31b-partner-stock", e)


def f_stock_import() -> None:
    e, n = [], {}
    e += title("Stock import from Excel",
               sub="A warehouse's stock from a sheet: the FS-062 import with kind=stock, a "
                   "warehouse and a mode chosen at check (FS-093).",
               status="BUILT (backend). POST /imports kind=stock; migration 094 (stock_count).",
               status_colour=GREEN)
    _column(e, n, [
        ("a1", "upload, match: item code or description,\nquantity, unit (optional)", BLUE),
        ("a2", "check: warehouse_id, stock_mode add|count,\nreference, as_of (count only)", BLUE),
        ("a3", "each row: product, quantity in its unit's\ndecimals, the sheet's unit = the product's", VIOLET),
        ("a4", "stock now, change, after; a match is unchanged;\nfingerprint of product, unit, quantity", GREEN),
    ], 0)
    _column(e, n, [
        ("c1", "commit: re-check; fingerprint differs\n= 409 import_wrong_state", VIOLET),
        ("c2", "add: stock_record(receipt), one call,\nevery row a receipt", BLUE),
        ("c3", "count: stock_count(), stock_record's lock key;\nchange = count - stock (before as_of)", BLUE),
        ("c4", "movements: reference + note 'Imported from\nfile'; the batch is purged after 7 days", GREEN),
    ], 620)
    e += note("nRed1", 1240, 0,
              "A PAST-DATED COUNT UNDOES LATER DISPATCHES\n\n"
              "Without as_of the count is as of now. A statement\n"
              "'as at 30 Nov' loaded on 3 Dec needs as_of = 30 Nov.", w=420, colour=RED)
    e += note("nRed2", 1240, 200,
              "AN OPENING BALANCE IS A COUNT\n\n"
              "Dispatches ran with no stock loaded; products sit below 0.\n"
              "add warns with below_zero; count sets the figure.", w=420, colour=RED)
    e += note("nRed3", 1240, 380,
              "TWO DEFINERS, ONE SET OF CHECKS\n\n"
              "stock_count repeats stock_record's refusals and lock key.\n"
              "Change one, change both.", w=420, colour=RED)
    e += note("nYellow1", 1240, 540,
              "Assumed: one warehouse (GAP-607); missing products keep\n"
              "their stock (608); repeats and blanks refused (609);\n"
              "610 switched-off count up; 611 cap; 612 count date.", w=420, colour=YELLOW)
    write("31c-stock-import", e)


def f_reports() -> None:
    e, n = [], {}
    e += title("Reports and the lead 360",
               sub="Live aggregates scoped like the lists; a figure without its module is null "
                   "(FS-024, ADR-047).",
               status="BUILT (backend). /reports/*, /leads/{id}/360; migration 034 (won_at, "
                      "lost_at). Excel through the exports writer (GAP-220 closed).",
               status_colour=GREEN)
    _column(e, n, [
        ("r1", "GET /reports/<name>?from&to&territory_id&owner_id\nreports.view + the base module, else 403", BLUE),
        ("r2", "aggregate: scope_predicate per table\n+ deleted_at IS NULL, RLS beneath", VIOLET),
        ("r2b", "orders: setting sale_counted_at picks the date (FS-026)\nsubmitted_at | approved_at | fully_dispatched_at |\norder_paid_at(); never draft, cancelled, short-and-unshipped", YELLOW),
        ("r3", "rows (1,000 max) + totals over everything\nnull for a figure without its module", GREEN),
    ], 0)
    _column(e, n, [
        ("l1", "lead stage change -> trigger sets\nwon_at / lost_at (every path)", VIOLET),
        ("l2", "GET /leads/{id}/360: tiles + same-mobile leads\nthe timeline is /leads/{id}/timeline", GREEN),
    ], 620)
    e += note("nRed1", 1240, 0,
              "RLS ALONE GIVES FALSE ZEROS\n\n"
              "Accounts holds no tasks or tracking; a State Co-ordinator\n"
              "no orders. A figure the caller cannot see is null.", w=420, colour=RED)
    e += note("nYellow1", 1240, 200,
              "Stand-ins: conversion = won / created; sales = commercial,\n"
              "industrial, export, subsidised (GAP-220 to GAP-226).", w=420, colour=YELLOW)
    e += note("nRed2", 1240, 340,
              "A NEW ORDER COLUMN MUST JOIN THE EDIT GUARD\n\n"
              "refuse_submitted_order_edit compares the whole row\n"
              "to an allow-list. 046 added fully_dispatched_at first;\n"
              "without it the status trigger's write raises.", w=420, colour=RED)
    e += note("nYellow2", 1240, 540,
              "SALE DATE (FS-026, 046)\n\n"
              "Default approval, admin-changeable; restates every period.\n"
              "Paid day = earliest receipt day whose running total of live\n"
              "allocations covers payable; a day, not an amount.\n"
              "Ordered value counts, not shipped (GAP-234 to GAP-239).", w=420, colour=YELLOW)
    e += note("nGreen1", 0, 760,
              "TEAM FILTERS (FS-082)  ?team_of=<person>&roles=a,b\n\n"
              "team_of: that person and everyone below them on the org\n"
              "chart. You, someone below you, or anyone for users.view\n"
              "global; else 404 not_in_your_line. Not with owner_id.\n"
              "roles: people holding those roles now. Both become one\n"
              "owner set; an empty set is an empty report, never all.\n"
              "Not on complaints: its owner is the handler (GAP-558).", w=520, colour=GREEN)
    e += note("nGreen2", 620, 760,
              "THE ROSTER  salesperson-performance\n\n"
              "Everyone in your team gets a row, zeros included, with\n"
              "role and office: yourself (own scope), the people below\n"
              "you (org_subtree), everyone (leads and users global).\n"
              "Territory-scoped callers get activity rows only: their\n"
              "leads are found by area, so a zero could be false.", w=520, colour=GREEN)
    e += note("nRed3", 1240, 760,
              "A ZERO CAN STILL BE WRONG AFTER A MOVE\n\n"
              "084 moves a person's open leads (and their quotations)\n"
              "with them to a new office. Won and lost leads stay where\n"
              "they closed, and orders stay too (GAP-557). So a moved\n"
              "person's past wins can read 0 to their new manager.", w=420, colour=RED)
    write("32-reports", e)


def f_targets() -> None:
    e, n = [], {}
    e += title("Targets and achievement",
               sub="Monthly per-person targets; achievement through the reports' counting (FS-025).",
               status="BUILT (backend). /targets, /targets/achievement; migration 035.",
               status_colour=GREEN)
    _column(e, n, [
        ("t1", "PUT /targets {user, month, targets}\nbelow me: my subtree, not me, lower rank", BLUE),
        ("t2", "sales_target: append-only, latest wins\n+ target.set on the person", VIOLET),
        ("t3", "GET /targets/achievement?month\nme + everyone below, with or without targets\norders on the sale_counted_at date (FS-026)", GREEN),
        ("t4", "FS-107: team_of, roles narrow the people\nbefore the 500 cap; truncated says if cut", BLUE),
        ("t5", "group_by=team: own row, a row per direct\nreport's chain (group_teams), others;\ntotals count each person once", GREEN),
    ], 0)
    e += note("nRed1", 620, 0,
              "THE SUBTREE HOLDS ME AND MY PEERS\n\n"
              "org_closure has self rows: a subtree test alone lets a\n"
              "manager set their own or a peer's target. Rank decides.", w=420, colour=RED)
    e += note("nYellow1", 620, 200,
              "A transfer moves this and later months (trigger).\n"
              "Stand-ins: four measures, monthly (GAP-230 to GAP-233).", w=420, colour=YELLOW)
    e += note("nRed2", 620, 360,
              "TEAM ROWS OVERLAP\n\n"
              "Someone under two managers counts in both rows.\n"
              "Never add the rows up: use totals (FS-107 rule 4).", w=420, colour=RED)
    e += note("nYellow2", 620, 540,
              "Teams are as of today for any month (GAP-665).\n"
              "Admin and MD pick a team (GAP-664).", w=420, colour=YELLOW)
    write("33-targets", e)


# ── session B, 3 Oct: canvases 40 to 49 ──────────────────────────────────────

def _columns(name: str, head: str, sub: str, status: str, steps: list, side: list,
             notes: list) -> None:
    """Main steps down the left, side steps down the middle, notes on the right."""
    e, n = [], {}
    e += title(head, sub=sub, status=status, status_colour=GREEN)
    for col, items, dashed in ((0, steps, False), (620, side, True)):
        prev = None
        for i, (eid, lbl, colour) in enumerate(items):
            els = node(eid, col, i * 120, lbl, w=520, h=90, colour=colour, size=14)
            n[eid] = els[0]
            e += els
            if prev:
                e += edge(f"e_{eid}", n[prev], n[eid], dashed=dashed)
            prev = eid
    y = 0
    for eid, text_, colour in notes:
        e += note(eid, 1240, y, text_, w=420, colour=colour)
        y += 260
    write(name, e)


def f_exports() -> None:
    _columns(
        "40-list-exports", "List exports: any list to Excel or CSV, through the list's own code",
        "34 lists, one /export each, the same filters, the same scope, the same gate.",
        "BUILT. FS-030, FS-077 (CSV), FS-081 (24 more lists): GET /<list>/export, no migration.",
        [("s1", "GET /leads/export?stage=new&territory_id=...\nfilters_of(list_leads): the list's own parameters", BLUE),
         ("s2", "the list endpoint itself, page by page\nthe caller's db and caller: service predicate + RLS", GREEN),
         ("s3", "more than 5,000 rows: 422 export_too_large\nnever a cut file", YELLOW),
         ("s4", "workbook(): typed cells, IST, frozen header\nbuilt in a thread", VIOLET),
         ("s5", "200 attachment leads-YYYY-MM-DD.xlsx\none structlog line: names of filters, never values", GREEN)],
        [("d1", "complaints awaiting=me: refused\nthe queue has no cursor", YELLOW),
         ("d2", "credit terms stay blank without partners.edit\nthe same masking code as the screen", GREEN)],
        [("n1", "A TEXT CELL STARTING = IS A FORMULA\n\nopenpyxl stores it as one through cell() and\nappend() alike. The writer forces data_type 's'.\nThe PIMS sheet had the same hole (ISS-200).", RED),
         ("n2", "/export IS DECLARED BEFORE /{id}\n\nStarlette matches {id} first; declared after,\nthe export answers 422 forever.", RED),
         ("n3", "FS-081 REGISTERS EXPORTS FROM THEIR LISTS\n\nlist_exports.add_export copies the list route's gate,\nfilters and handler, and places /export right after it.\nLists without a real cursor are read in ONE call with\nlimit 5,001: a page loop drifts, a cap would cut.", GREEN),
         ("n4", "Not yet: imports beyond partners, prices, lines and\nproducts; targets and the org chart as files (GAP-555);\nthe client's layouts (GAP-302).", YELLOW)])


def f_schemes() -> None:
    _columns(
        "41-schemes", "Schemes: one order-status trigger writes every benefit",
        "Type 1 at submit; types 2 and 3 at delivery; type 4 nightly. A benefit lowers the payable, never the invoice.",
        "BUILT. FS-031: /schemes, /scheme-entitlements, GET /orders/{id}/schemes, migration 033.",
        [("s1", "admin: POST /schemes\ntype, condition, benefit, targets, dates", BLUE),
         ("s2", "draft order: GET /orders/{id}/schemes\nthe trigger's own functions, read-only", VIOLET),
         ("s3", "draft -> submitted: type 1 discounts, then credits\n(FOR UPDATE, earliest expiry, skip if larger)", GREEN),
         ("s4", "-> dispatched / closed_short: points and next-order credits\non dispatched quantities, latest dispatch day IST", GREEN),
         ("s5", "-> draft / cancelled: benefits reversed, credits released\nvoid out of dispatched: unused credits and points reversed", YELLOW)],
        [("d1", "nightly 00:20 IST: expire credits\nthen credit ended months and quarters", VIOLET),
         ("d2", "GET /orders/{id}: benefits + payable\npayments count against payable", GREEN),
         ("d3", "a dealer sees only schemes aimed at it\nnever their partner targets", GREY)],
        [("n1", "THE TRIGGER IS NAMED zz ON PURPOSE\n\nSame-event triggers fire alphabetically; the\nclose-short trigger writes qty_short first.", RED),
         ("n2", "UNIQUE ONLY AMONG ROWS NOT REVERSED\n\nA void reverses; the re-dispatch earns again.\nA plain unique index would refuse it for good.", RED),
         ("n3", "Every rule is a stand-in: product lines only, credit not\ninvoice, auto-use, dispatch date (GAP-304 to GAP-313).", YELLOW)])


def f_rewards() -> None:
    _columns(
        "42-rewards", "Reward points: earned by triggers, spent under one lock",
        "Dealers and staff earn; dealers spend on an order or a gift.",
        "BUILT. FS-032: /reward-rules, /reward-settings, /gifts, /rewards/*, migration 036.",
        [("s1", "order delivered: rule points for the partner\nand for a staff owner (before the no-partner return)", GREEN),
         ("s2", "lead won (any of three writers): lead_won points\nfor the staff owner, once per rule", GREEN),
         ("s3", "reward_spend(): advisory lock per holder\nbalance check, redemption + redeemed row", VIOLET),
         ("s4", "order redemption applied at submit\nafter scheme benefits; the rest released", BLUE),
         ("s5", "nightly: expire what is left of each due lot\noldest first", YELLOW)],
        [("d1", "gift: requested -> fulfilled / rejected / withdrawn\nreject and withdraw give the points back", BLUE),
         ("d2", "void: rule and scheme points reversed\nmay take a balance below zero", YELLOW)],
        [("n1", "A FIELD OFFICER READS NO DEALER'S POINTS\n\nrewards V:own: the ledger policy needs a partner\ncaller or a scope other than own (review B3).", RED),
         ("n2", "rewards.create IS HELD BY EVERY DEALER\n\nIt is how they redeem (GAP-043). Rules and gifts\nneed rewards.edit.", RED),
         ("n3", "Stand-ins: no rule until the admin adds one, Rs 1 a\npoint, 10% (GAP-316 to GAP-320, GAP-336).", YELLOW),
         ("n4", "FS-104: GET /orders/{id} shows points expected per\nholder (order_line taxable / per_amount x points,\nfloored, per rule) and earned (the ledger, not reversed).\nOnly with rewards.view; null otherwise (GAP-649, 650).", GREEN)])


def f_commission() -> None:
    _columns(
        "43-dealer-commission", "Dealer commission and TOD: subsidy stage 18",
        "After full FP: the co-ordinator records, Accounts approves and pays.",
        "BUILT. FS-033: /subsidy-applications/{id}/commission, /dealer-commissions, /commission-rates, migration 037; FS-110 migration 108.",
        [("s1", "full FP received, a dealer on the application\nGET .../commission/preview", BLUE),
         ("s2", "POST .../commission {gi, pvc, installation?}\nbase = cost excl GST - GI - PVC - installation", GREEN),
         ("s3", "Accounts: approve (not a recorder)\nor return with a remark", VIOLET),
         ("s4", "pay {date, reference}\ncompany-wide payments scope only", GREEN)],
        [("d1", "TOD rate: one partner 4 + type 2 + system 1\nlatest start on or before the full-FP date", YELLOW),
         ("d2", "record again while calculated or returned\nclears the old decision", GREY),
         ("d3", "the lead's % changed after recording: approve 409;\nreopening the application cancels an open one", GREEN)],
        [("n1", "A STATE MANAGER HOLDS payments.edit\n\nat org scope. Paying needs the global scope.", RED),
         ("n2", "FS-110: the % is the lead's, the table gives TOD;\ntransport leaves the base; pay from full FP + 1 month;\na dealer reads its own (/mine). GAP-687 to 689.", YELLOW)])


def f_marketing() -> None:
    _columns(
        "44-marketing-material", "Marketing material: order, approve over the office, dispatch",
        "17 items, company and dealer shares copied onto the order.",
        "BUILT. FS-034: /marketing-materials, /marketing-orders, migration 038. FS-100: /marketing-materials/{id}/image, migration 101.",
        [("s1", "catalogue: price and share, effective-dated\nnever edited; is_provisional stand-ins", BLUE),
         ("s2", "POST /marketing-orders: routed to the office\n(the lead rule); MM/<state>/<FY>/<n>", GREEN),
         ("s3", "District Manager over the office approves\nor rejects with a remark; never their own", VIOLET),
         ("s4", "marketing team: dispatched {date, reference}", GREEN)],
        [("d1", "marketing_order_refusal(): one rule for\nthe definer, can and awaiting=me", YELLOW),
         ("d2", "office use: no partner, 100% company", GREY),
         ("d3", "picture (FS-100): PUT /{id}/image, JPEG PNG WebP\n10 MB; a 400 px WebP thumbnail; 1-hour links", GREEN)],
        [("n1", "create IS FOR ORDERING ONLY\n\nEvery ordering role holds it, dealers included.\nThe catalogue needs edit (review blocker).", RED),
         ("n2", "Not yet: budgets, billing the dealer's share, the approver's\nbell (GAP-325 to GAP-335), the picture on order lines\n(GAP-636), HEIC (GAP-637), removing old pictures (GAP-638).", YELLOW),
         ("n3", "A LINK THAT CANNOT BE SIGNED IS NULL, NOT A 500\n\nA copy restored without R2 still lists the catalogue.\nA replay answers the item as it is now: links expire.", RED)])


def f_subsidy_follow_ups() -> None:
    _columns(
        "45-subsidy-follow-ups", "Subsidy ageing, reports and masters revisions",
        "The client's six ageing figures, the stage and supply reports, and GGRC revisions from a date.",
        "BUILT. FS-009a: /subsidy-reports/*, /subsidy-masters/*, migration 039.",
        [("s1", "GET /subsidy-reports/ageing\nsix figures from the latest stage values", BLUE),
         ("s2", "GET /subsidy-reports/stages and /supply\neach with /export", BLUE),
         ("s3", "POST /subsidy-masters/{kind}/revisions\nfrom today or later; rows close and start", GREEN),
         ("s4", "POST /subsidy-masters/{matrix kind}/matrices\na new matrix; old cells never change", GREEN)],
        [("d1", "open interval: counted to today, running", YELLOW),
         ("d2", "engine cache cleared after a revision", GREY)],
        [("n1", "ROUTES UNDER /subsidy-reports\n\n/subsidy-applications/{app_id} would match /ageing first.", RED),
         ("n2", "Not yet: printed GGRC quotations and consent letters\n(GAP-331, GAP-333).", YELLOW)])


def f_lead_small_gaps() -> None:
    _columns(
        "46-lead-small-gaps", "Lead small gaps: QR edit, dormant leads, the office on assign",
        "Three pieces FS-003 and FS-003a left open.",
        "BUILT. FS-035: PATCH /lead-qr-codes/{id}, the nightly sweep, migration 040.",
        [("s1", "nightly 00:30 IST: lead_dormant_sweep(now, 2000)\nthe System principal only", VIOLET),
         ("s2", "open stage, no person's event for 60 days,\nno open task, no waiting quotation", BLUE),
         ("s3", "FOR UPDATE SKIP LOCKED, stage re-checked\nplain UPDATE: stage = dormant, from-stage kept", GREEN),
         ("s4", "POST /leads/{id}/reopen: back to the from-stage\nor transition to lost: lost_from = the from-stage", GREEN)],
        [("d1", "assign: the office follows the owner\nlead_owner_unit(), else routed by territory", BLUE),
         ("d2", "outside the assigner's scope: office kept", YELLOW),
         ("d3", "PATCH /lead-qr-codes/{id}: label, campaign,\ndealer, territory, switch off; the code never changes", GREY)],
        [("n1", "THE CLEAR TRIGGER GUARDS THE CHECK\n\nA merge moves a dormant loser to merged. Without\ntrg_lead_dormant_clear the CHECK fails with a 500.", RED),
         ("n2", "DO NOT RUN THE SWEEP ON THE DEV DB\n\nIt parks every idle demo lead. The tests run it\n61 days ahead inside a rolled-back transaction.", RED),
         ("n3", "Ours: 60 days, what keeps a lead open, only Reopen\nwakes it, nobody told (GAP-339 to GAP-342).", YELLOW)])


def f_campaigns() -> None:
    _columns(
        "50-campaigns", "Campaigns: which campaign brought the lead, and what it cost",
        "Marketing keeps the list; a lead or QR code names one; a report sets cost against leads and sales.",
        "BUILT. FS-040: /campaigns, /reports/campaign-performance, migration 049.",
        [("s1", "Marketing: POST /campaigns\nname, type, dates, area, planned and actual cost", BLUE),
         ("s2", "staff put an active campaign on a lead\n(POST or PATCH /leads campaign_id)", GREEN),
         ("s3", "a QR code with a campaign: its leads take it\ntrg_lead_campaign_from_qr, at insert", GREEN),
         ("s4", "GET /reports/campaign-performance\nleads created in the window, their sales whenever sold", VIOLET)],
        [("d1", "switched off: no new lead or code takes it\nlinked codes keep crediting it (GAP-254)", YELLOW),
         ("d2", "delete only while nothing names it\ncampaign_in_use counts hidden leads too", YELLOW),
         ("d3", "merge: an unlinked survivor takes the loser's", GREY)],
        [("n1", "COST IS FOR campaigns.view\n\nEvery staff user reads the list (the lead form's\npicker). Cost is cut in the service, and a cost\nchange never puts the figure in the event.", RED),
         ("n2", "COST PER LEAD NEEDS A WHOLE WINDOW\n\nThe whole cost against the leads in the window.\nA window over half the campaign doubles it\n(GAP-252).", RED),
         ("n3", "Not yet: an editable type list, history before 049,\nattribution that expires (GAP-250 to GAP-257).", YELLOW)])


def f_customer_record() -> None:
    _columns(
        "51-customer-record", "Customer record: one farmer across leads, quotations and orders",
        "A lead reaching qualified finds or makes its customer by mobile.",
        "BUILT. FS-041: /customers, migration 050.",
        [("s1", "a lead moves to qualified, quoted, negotiation\nor won, by any path", BLUE),
         ("s2", "trg_lead_link_customer (definer)\nINSERT ... ON CONFLICT (mobile) DO NOTHING, read again", GREEN),
         ("s3", "GET /customers/{id}\nits leads, quotations, orders that you can see", VIOLET),
         ("s4", "GET /customers/{id}/timeline\neach visible lead's own timeline, merged", VIOLET)],
        [("d1", "PATCH: staff with leads.edit; consent stamp\nre-sent unchanged keeps the first date", YELLOW),
         ("d2", "merge: an unlinked survivor takes the loser's", GREY),
         ("d3", "050 backfill: the oldest lead that got past\ncontacted names the customer", GREY)],
        [("n1", "SEE A LEAD, SEE ITS CUSTOMER\n\ncustomer_sel is EXISTS over lead, under the\nlead's own policies. The customer's details show\nto everyone who sees any of its leads (GAP-263).", RED),
         ("n2", "CUSTOMER EVENTS CARRY NO lead_id\n\nThey would land on every lead timeline and\nbreak its counts.", RED),
         ("n3", "Not yet: shared phones, a customer merge, orders\nwithout a lead (GAP-258 to GAP-264).", YELLOW)])
def f_settings_amend_reopen() -> None:
    _columns(
        "47-settings-amend-reopen", "Company settings, amending an approved order, reopening a complaint",
        "Client blockers built as admin settings with our defaults.",
        "BUILT. FS-036: /settings, POST /orders/{id}/amend, POST /complaints/{id}/reopen, migration 041.",
        [("s1", "PATCH /settings (masters.edit)\napp_setting_set(): checked, one setting.changed event", YELLOW),
         ("s2", "POST /orders/{id}/amend {remark}: staff only\napproved, nothing dispatched, no payment allocated", BLUE),
         ("s3", "order_amend(): approved -> draft, amend_count + 1\nschedule cleared, PDF withdrawn, scheme benefits reversed", GREEN),
         ("s4", "resubmit: order_amend_reapproval\nalways = the full chain; value_rises = Accounts + Dispatch\nunless the total went above amended_from_total", YELLOW)],
        [("r1", "POST /complaints/{id}/reopen {reason}\nclosed or qc_rejected, inside the window, under the cap", BLUE),
         ("r2", "who: the raiser for a closed one;\ncomplaint_reopen_roles for a rejection", YELLOW),
         ("r3", "a new round: submitted, submit_count + 1\nrestart: targets from now; continue: original targets", GREEN),
         ("r4", "complaint.submitted (reopened: true)\nthe checker's queue and the bell need nothing new", GREEN)],
        [("n1", "A DEALER MUST NOT AMEND\n\nPortal roles hold sales_orders.edit at partner_subtree.\norder_amend() refuses any partner caller (review F-1).", RED),
         ("n2", "THE SEED INSERT SKIPS THE ROLE CHECK\n\nRoles are seeded after migrating, and 005/015 already\ninsert roles, so 'table empty' never fired. INSERT skips;\nevery change is checked.", RED),
         ("n3", "A reopen nobody can check is refused (no_checker),\nas a submit is. An amended draft needs delete to cancel.", GREEN),
         ("n4", "Ours: every default in /settings\n(GAP-343 to GAP-348).", YELLOW)])


def f_dealer_tasks() -> None:
    _columns(
        "48-dealer-tasks", "Tasks for dealers",
        "A manager assigns a task to a dealer's user; the dealer completes it.",
        "BUILT, OFF BY DEFAULT. FS-037: setting tasks_for_dealers, migration 042.",
        [("s1", "admin: tasks_for_dealers = on", YELLOW),
         ("s2", "GET /tasks/assignees?include_partners=true\ntask_partner_assignees(): dealers the caller can see", BLUE),
         ("s3", "POST /tasks: authz_user_assignable('tasks')\npartner arm: caller assigns downwards, setting on", BLUE),
         ("s4", "the task lives in the assigner's office;\nthe link must be visible to the dealer", GREEN),
         ("s5", "dealer: GET /tasks?assigned_to=me,\nPOST /tasks/{id}/complete", GREEN)],
        [("d1", "dealer: patch, cancel, reopen, create -> 403", RED),
         ("d2", "task_partner_guard(): completion columns only (42501)", GREEN),
         ("d3", "setting off: require('tasks') refuses a dealer,\nget_caller drops tasks; dashboard shows null", YELLOW)],
        [("n1", "OFF MEANS NO TASKS, IN THE API ONLY\n\nRLS still shows a dealer its own old task rows and\ntimeline events after a switch-off (GAP-353).", RED),
         ("n2", "The arm is tasks-only: leads call the same\nauthz_user_assignable and must not reach dealers.", RED),
         ("n3", "Ours: off by default; a dealer only completes;\nclosing a dealer leaves tasks open (GAP-349 to GAP-351).", YELLOW)])


def f_whatsapp_webhook() -> None:
    _columns(
        "49-whatsapp-webhook-capture", "WhatsApp webhook capture",
        "Step one: keep what 11za sends, exactly as it arrived. Step two reads it.",
        "BUILT. FS-038: two public routes, migration 043, scripts/whatsapp_webhook.py.",
        [("s1", "11za calls GET/HEAD/POST\n/api/v1/public/webhooks/whatsapp/{secret}/inbound|status", GREY),
         ("s2", "UploadLimit: over 64 KB -> 413,\nbefore the body is read", BLUE),
         ("s3", "secret as bytes, constant time;\nwrong or unset -> 404, no session opened", BLUE),
         ("s4", "whatsapp_webhook_record() as app_anon:\nmethod, address, header pairs, raw bytes", GREEN),
         ("s5", "200 {ok: true}. Nothing else happens yet", GREEN)],
        [("d1", "nightly purge_expired_sessions:\nwhatsapp_webhook_purge(now - 30 days)", VIOLET),
         ("d2", "script: get / register --base-url / delete --type\nevery command ends with a get", YELLOW),
         ("d3", "FS-038b: inbound -> lead (source whatsapp),\nstatus -> outbox delivered/read", GREY)],
        [("n1", "THE SECRET IS IN THE URL\n\nEvery path that reaches a log goes through redact_path():\nstructlog path, the 500 handler, uvicorn.access.\nNew code that logs a path must use it too.", RED),
         ("n2", "11ZA SIGNS NOTHING\n\nThe path secret is the only lock until we know\n11za's addresses (GAP-355).", RED),
         ("n3", "Ours: 30 days kept, no rate limit, a call during\na DB outage is lost (GAP-356, GAP-357).", YELLOW)])


def f_consumer_portal() -> None:
    _columns(
        "52-consumer-portal", "Consumer portal: a farmer reads their own record",
        "Off by default. A consumer account per customer; the switch flips them all.",
        "BUILT. FS-044: /portal, migration 052.",
        [("s1", "customer made at qualification (FS-041)\ntrigger: consumer app_user on its Indian mobile", BLUE),
         ("s2", "admin: PATCH /settings consumer_portal = on\nevery live consumer account active", YELLOW),
         ("s3", "farmer: OTP request and verify\nget_db lets a consumer reach /auth and /portal only", GREEN),
         ("s4", "GET /portal/*: definers keyed on portal_customer()\nleads still on the customer's own number", VIOLET)],
        [("d1", "off: accounts inactive, token_version bumped\nnext request 401", YELLOW),
         ("d2", "a staff or dealer user on a farmer's number\nreleases the consumer account", GREY),
         ("d3", "PATCH /portal/me: consent, channel portal", GREY)],
        [("n1", "THE CONSUMER FLOOR\n\nOne restrictive policy on every RLS table.\n\"Not a partner\" is not staff: before it, a\nconsumer read about 50 tables. A new RLS table\nadds consumer_floor.policy_sql(t).", RED),
         ("n2", "SWITCHING ON COSTS MONEY\n\nEvery customer number can be sent a paid\nWhatsApp code. At most portal_otp_hourly_cap\n(100) an hour to customers (FS-047, GAP-285);\nnobody is told when it is reached (GAP-286).", RED),
         ("n3", "Not yet: complaints, ratings, products from the\nportal (GAP-265, question 10.3).", YELLOW)])


def f_assistant() -> None:
    _columns(
        "53-in-app-assistant", "In-app assistant: one search box for actions and records",
        "A navigation aid, no model.",
        "BUILT. FS-045: /assistant, no migration.",
        [("s1", "GET /assistant?q=...\nthe catalogue in api/domain/assistant.py", BLUE),
         ("s2", "actions: any-of permission sets the caller holds\nstaff-only and the dealer-tasks gate", GREEN),
         ("s3", "records from 3 characters: number, mobile, name\nscope_predicate and RLS, never deleted or merged", VIOLET)],
        [("d1", "customers come from the matched leads", GREY),
         ("d2", "one row per quotation number:\nthe current version", GREY)],
        [("n1", "RLS ALONE IS NOT ENOUGH\n\nEvery read carries the service predicate too\n(ADR-039, plan review B-1).", RED),
         ("n2", "Not yet: Hindi and Gujarati action words,\npattern indexes, numberless drafts (GAP-268,\nGAP-273, GAP-274).", YELLOW)])

def f_new_state_scheme() -> None:
    _columns(
        "54-new-state-subsidy-scheme", "A new state's subsidy scheme",
        "The admin adds another state's scheme; applications take the scheme of the lead's state.",
        "BUILT. FS-039: /subsidy-schemes, migration 044.",
        [("s1", "POST /subsidy-schemes\ncode, name, state, template GGRC", GREY),
         ("s2", "subsidy_scheme_create(): mode lock, state row FOR UPDATE;\ncopies engine settings + every stage and field", BLUE),
         ("s3", "readiness: what a calculation would refuse on,\nthrough the engine's own reads, in its order", GREEN),
         ("s4", "admin fills figures through the FS-009a\nrevisions and matrices until ready", BLUE),
         ("s5", "POST /subsidy-applications: the lead's state's scheme;\nthe definer checks again under the state lock", GREEN)],
        [("d1", "GET /subsidy-schemes/for-lead/{id}\nthe scheme the preview must send", VIOLET),
         ("d2", "PATCH: rename, switch off, link GGRC to its state once;\nrename a stage", YELLOW),
         ("d3", "PIMS export: GGRC only (GAP-363)", YELLOW)],
        [("n1", "NO FIGURE IS COPIED\n\nA copied GGRC Jantri would quote a UP farmer a Gujarat\nsubsidy with no warning. An empty scheme refuses to\ncalculate and the panel says what is missing.", RED),
         ("n2", "LEGACY MODE\n\nWhile no active scheme has a state, every lead takes GGRC.\nOnce one has, an unmapped state is refused. The API\nnever lets the two mix (409 unlinked_scheme_exists).", RED),
         ("n3", "citext = text compares as text: codes are stored\nupper case and every lookup uses upper(:c).", RED),
         ("n4", "Ours: one active scheme per state, stages copied from\nGGRC, GGRC's formulas only (GAP-359 to GAP-361).", YELLOW)])



def f_export_sample_orders() -> None:
    _columns(
        "55-export-and-sample-orders", "Export and sample orders",
        "Two order types that waited on client questions, built on settings standing in for the answers.",
        "BUILT. FS-042: migration 045, /seller-gstins.",
        [("s1", "staff: quotation or order, type export\ncountry required, no party GSTIN", GREY),
         ("s2", "setting export_tax_treatment, read ONCE at create:\nlut -> every line IGST 0 %   |   igst -> IGST at the slab", BLUE),
         ("s3", "under lut: a LUT of the seller GSTIN must cover the tax day\n(quotation: price date; order: submit day). ARN stored", GREEN),
         ("s4", "staff: direct order, type sample\nsetting sample_pricing, read ONCE at create", GREY),
         ("s5", "free: every line 100 % off, total 0, no GST\nchain worked out on the GROSS, not the total", GREEN),
         ("s6", "gross over sample_max_value: refused\nat create, edit and submit", GREEN)],
        [("d1", "order_submit re-checks all of it (second enforcer):\nstaff only, free lines, limit, LUT, no taxed LUT line", VIOLET),
         ("d2", "GET /seller-gstins, POST / DELETE their LUTs\none per financial year; a LUT a document carries stays", YELLOW),
         ("d3", "amend under value_rises: a sample compares its gross\nwith amended_from_gross", YELLOW)],
        [("n1", "THE SETTING IS READ ONCE\n\nEvery re-price, revision, submit and amend uses the\ntreatment stored on the document. Read the setting again\nand a draft's tax changes under it, then fails rate_changed.", RED),
         ("n2", "AN EXPORT IS NEVER INTRA-STATE\n\nIts stored place of supply is the seller's own state, for\npricing only, so seller == pos is TRUE. price_document\nforces intra_state false for both export treatments.", RED),
         ("n3", "A FREE SAMPLE IS NOT A ZERO-RUPEE ORDER\n\nzero_total is skipped for it alone; its approval runs on\nthe gross, and the party gets no 0.00 confirmation.", RED),
         ("n4", "Ours: LUT by default, free samples up to 50,000 list,\nstaff only, rupees only, priced from the seller state's list\n(GAP-364 to GAP-371).", YELLOW)])


def f_ratings() -> None:
    _columns(
        "56-ratings", "Ratings",
        "Feedback entered on installations, service and products; a dealer rating derived from payments.",
        "BUILT. FS-043: migration 051, /ratings, /partners/{id}/dealer-rating. FS-060: 057, /portal/ratings.",
        [("s1", "POST /ratings: staff record the farmer's\n(customer); a dealer's user its own (dealer);\nPOST /portal/ratings: the farmer himself (057)", GREY),
         ("s2", "rating_record(): user_type decides the rater;\nshipped / dispatched product / complaint closed", BLUE),
         ("s3", "one per target per kind of rater, never edited;\nrating.recorded on the order or complaint", GREEN),
         ("s4", "GET /partners/{id}/dealer-rating:\n047's gate, then one set-based query", BLUE),
         ("s5", "payment days (IST, value-weighted) and order value,\neach scored by bands; rating = their mean", GREEN)],
        [("d1", "GET /ratings ?max_score=2: the unhappy ones\nGET /ratings/summary by dealer, product, kind", VIOLET),
         ("d2", "settings: window days, payment-day bands,\norder-value bands (a new 'bands' kind)", YELLOW)],
        [("n1", "SAME FIGURES FOR EVERY READER\n\norder_paid_at() answers per caller: through it, a\nfield officer would see a worse rating than Accounts.\ndealer_rating() reads payments itself.", RED),
         ("n2", "A DEALER SEES A SCORE, NOT A COMMENT\n\nA farmer's comment and the staff name never reach the\ndealer: null in the row, no actor on any timeline.", RED),
         ("n3", "Left out of payment days: orders owing nothing,\nclosed-short orders, unpaid orders younger than the\nfirst band. Never below 0 days.", RED),
         ("n4", "Ours: 1-5 stars, never edited, the formula and bands,\nscore-only for dealers (GAP-372 to GAP-377).", YELLOW),
         ("n5", "A FARMER RATES ONLY WHAT HIS PORTAL LISTS\n\nrating_record()'s consumer arm checks portal_rating_docs()\nbefore any staff check: another farmer's number is 404.\nentered_via is stored: staff cannot read his account.", RED),
         ("n6", "Ours: installation and service only, one customer\nrating per document, it counts for the dealer\n(GAP-381 to GAP-384).", YELLOW),
         ("n7", "FS-103: the Dealer Performance report carries the\nrating per dealer, behind 051's gate, in a savepoint;\na failure gives null and logs reports.dealer_rating_failed.", GREEN)])

def f_subsidised_orders() -> None:
    _columns(
        "64-subsidised-orders", "Subsidised orders: typed in, the subsidy entered by hand",
        "A subsidy sale entered without a quotation, for one farmer's lead or several.",
        "BUILT. FS-054: migration 067, POST /orders (subsidy), PUT /orders/{id}/subsidy.",
        [("s1", "staff: POST /orders, type subsidised\nlines from the price list + subsidy block", GREY),
         ("s2", "subsidy.lead_ids: 1 to 50, repeats dropped\nthe FIRST lead is the order's lead and routes it", BLUE),
         ("s3", "amounts typed in: material (null = the total),\nsubsidy, farmer payable (null = material - subsidy)", BLUE),
         ("s4", "the service checks leads and caps, names the field;\nthen order_subsidy_set() re-checks under the row lock", GREEN),
         ("s5", "documents: POST /documents on the order\nquotation copy, payment slip (FS-050)", GREY),
         ("s6", "submit: block exists, caps against the total NOW,\nevery named lead still open; chain on the total", GREEN)],
        [("d1", "PUT /orders/{id}/subsidy while draft\n(also after an amend); first lead fixed", YELLOW),
         ("d2", "type fixed both ways: PATCH to or from\nsubsidised is 422 order_type_fixed", GREEN),
         ("d3", "order_submit's dealer gate names subsidised\n(second enforcer, 045 swapped live)", VIOLET)],
        [("n1", "NULL MEANS THE TOTAL\n\nmaterial_amount left out is stored null and read as the\norder total at the time. A lines edit moves it. The read\nreturns the resolved number plus material_is_total.", RED),
         ("n2", "LEADS AFTER THE FIRST SEE LITTLE\n\nThey get order.subsidy_set, shown only to a reader who\nsees the order. Submit, approval and dispatch events go\nto the first lead (GAP-452).", RED),
         ("n3", "PAID BY THE FARMER'S SHARE (FS-055)\n\nPayments, the ledger, the confirmation and the portal use\nthe farmer's share; the approver sees the full total.", GREEN),
         ("n4", "Ours: chain on the total, caps at the material, any\ninquiry type may be named (GAP-299).", YELLOW)])


def f_warranty() -> None:
    _columns(
        "57-warranty", "Warranty: a period per category, a warranty per dispatch",
        "Shown on the order and on each complaint line; never enforced.",
        "BUILT. FS-046: /warranty-terms, /orders/{id}/warranty, migration 053.",
        [("s1", "admin: POST /warranty-terms\ncategory or default, months 0-120, from tomorrow", YELLOW),
         ("s2", "a dispatch: start = DC date, else the IST dispatch day\nmonths = the term in force that day", BLUE),
         ("s3", "end = start + months - 1 day\n(a clamped month end is the end)", GREEN),
         ("s4", "GET /orders/{id}/warranty: each line's dispatches,\nits status, the complaints on the product", VIOLET),
         ("s5", "GET /complaints/{id}: lines[].warranty on the day raised\ncomplaint_warranty() definer", VIOLET)],
        [("d1", "voided dispatch: no warranty", GREY),
         ("d2", "0 months: none; no term on the day: unknown", GREY),
         ("d3", "replacement order: a new period,\nnames the complaint it replaces (GAP-279)", YELLOW)],
        [("n1", "THE SQL END DATE IS AUTHORITATIVE\n\n(start - 1) + n loses 29 Feb in leap years.\nA test holds Python equal over 2020 to 2040.", RED),
         ("n2", "THE QC MANAGER CANNOT READ THE ORDER\n\nThe complaint side is a definer gated on\ncomplaint_visible(), so everyone sees one answer.", RED),
         ("n3", "Ours: 12 months everywhere, per dispatch,\nshown not enforced (GAP-275 to GAP-283).", YELLOW)])


def f_subsidy_completion() -> None:
    _columns(
        "65-subsidy-completion", "Subsidy completion: the farmer's share, supply date, bells, reopen",
        "Six small pieces that close subsidy gaps on public rules.",
        "BUILT. FS-055: migration 069, POST /subsidy-applications/{id}/reopen.",
        [("s1", "order_owed(order) = farmer total - scheme benefits\nin six definers, swapped on their live text", GREEN),
         ("s2", "farmer total: farmer payable, else material - subsidy,\nelse total - subsidy; held within 0 and the total", BLUE),
         ("s3", "order.confirmed WhatsApp and the portal show it;\nthe approver's WhatsApp keeps the full total", BLUE),
         ("s4", "subsidy_dispatched_on(lead): first live dispatch of a\nlive subsidised order naming the lead (IST)", BLUE),
         ("s5", "stage 7 without `supply` takes that date;\nreports read it when no supply date is held", GREEN),
         ("s6", "stage event names its filled fields -> bell to the\nfile's owner and the lead's owner (staff, not the actor)", VIOLET)],
        [("d1", "returned > query > trial run failed:\none bell per entry", GREY),
         ("d2", "reopen: subsidy.approve, reason, closed only;\nrefused on an approved or paid commission", YELLOW),
         ("d3", "sprinkler between steps: next step's quantities,\nunit cost pro rata to the paisa (flag 0 from 069)", YELLOW)],
        [("n1", "OMIT THE KEY, DO NOT SEND NULL\n\nStage 7's supply default applies only when the key is\nabsent. null clears the date on purpose.", RED),
         ("n2", "A FILE RE-CLOSES ONLY ON A PAYMENT ENTRY\n\nAfter a reopen, entries elsewhere leave it open. An entry\nthat writes a stage-16 amount or its date closes it again.", RED),
         ("n3", "ONE FARMER TOTAL, THREE PLACES\n\nSQL (order_farmer_total), the ledger's inline SQL and the\nPython detail. A test holds them equal.", RED),
         ("n4", "Ours: the pro rata area rule is PMKSY's (GAP-076);\nbell recipients and the DC date are assumptions.", YELLOW)])


def f_state_formulas() -> None:
    _columns(
        "66-state-subsidy-formulas", "Subsidy formulas for CG, RJ and UP",
        "Each state calculates as the client's own sheet does, to the paisa.",
        "BUILT. FS-056: migration 071, scripts/load_state_masters.py, POST /subsidy/calculate.",
        [("s1", "GET /subsidy/config: the scheme's systems,\neach with `inputs` and `spacing_labels`", BLUE),
         ("s2", "subsidy_system picks the model:\npipeline + table shape + cap_mode", GREY),
         ("s3", "UP drip/mini: GGRC blocks, no guards,\ncap MIN(unit cost, total incl GST)", GREEN),
         ("s4", "UP/RJ sprinkler: set size from the input,\nsize x area table, blank cell = no subsidy", GREEN),
         ("s5", "CG: rates incl GST, 4 % fittings (drip),\nflat inspection outside the cap, on the share", GREEN),
         ("s6", "RJ drip/mini: % x unit cost (+ filters,\n- existing head unit, - the farmer's\nown PVC, metres x rate), floor 0", GREEN)],
        [("d1", "label tables: anchors 0.2/0.4 to 5 Ha,\nstraight line; CG to the rupee", YELLOW),
         ("d2", "one crop, no group, free crop name\noutside Gujarat", GREY),
         ("d3", "loader reads states.json + states_samples.json;\nfinds the state's scheme, else creates it", VIOLET)],
        [("n1", "THE SAMPLES FILE IS PRICING\n\nstates_samples.json holds the company's price lists.\nThe snapshot withholds it; its tests skip without it.", RED),
         ("n2", "RJ SUBSIDY CAN EXCEED THE COST\n\nThe sheet has no cap at the cost. Kept, with a warning,\nuntil the client answers (GAP-458).", RED),
         ("n3", "OVERLOADED COLUMNS\n\nA size table keeps the size in lateral_spacing; a filter's\nm3 sits in pipe_size_mm (stated limit).", RED),
         ("n4", "Open: RJ sprinkler's template tables, the fixed\nhead unit deduction (GAP-459, 461, 703). AP: flow 69a.", YELLOW)])


def f_subsidised_quotations() -> None:
    _columns(
        "67-subsidised-quotations", "Subsidised quotations: the calculator's answer on the quotation",
        "One category's subsidy and farmer's share, printed, carried into the order.",
        "BUILT. FS-057: migration 072, PUT /quotations/{id}/subsidy. FS-112: filled from the application on create. FS-118: installation.",
        [("s1", "POST /quotations sales_type=subsidised\nlines from the price list, as today", GREY),
         ("s2", "PUT /quotations/{id}/subsidy: category + calculator\nrequest; the lead's scheme and system", BLUE),
         ("s3", "figures summed per crop (figures_for);\ncategory must apply on every crop", GREEN),
         ("s4", "send / request approval need the block\non the lead's current scheme", GREEN),
         ("s5", "PDF (render claim) and the farmer's link\nshow subsidy and farmer's share", VIOLET),
         ("s6", "POST /orders subsidised from ONE accepted quotation:\norder_subsidy from the block", GREEN)],
        [("d1", "revise: the block is copied by a definer,\nnot if the lead's scheme changed", YELLOW),
         ("d2", "drift over 1 % between lines and\ncalculation: a warning (GAP-462)", YELLOW),
         ("d3", "a type change is refused while\na block exists", GREY),
         ("d4", "subsidy_application_id on create: the\napplication's design, at today's list rates.\nCannot be calculated: the draft is saved\nwith the reason", BLUE),
         ("d5", "installation + 5 % GST: a row taken from the\nstored calculation on every save (FS-118);\nthe order copies it", GREEN)],
        [("n1", "LEAVE calculation.scheme OUT\n\nThe request model defaults to GGRC. Absent means the\nlead's scheme; an explicit other one is refused.", RED),
         ("n2", "THE ORDER'S MATERIAL IS THE CALCULATION\n\nmaterial = total_cost + flat charge, so subsidy and share\nfit whatever the order's lines come to.", RED),
         ("n3", "WRITES ARE DEFINERS ONLY\n\napp_role reads quotation_subsidy; set and copy go\nthrough quotation_subsidy_set / _copy.", RED),
         ("n4", "Open: dealer pricing, a stale revision, the\napplication's own figures (GAP-463 to 465).", YELLOW),
         ("n5", "RE-RATE A STORED DESIGN, NEVER RE-MEASURE IT\n\nThe quantity is in the unit it was saved in. A unit\nchanged since is refused, not rewritten.", RED),
         ("n6", "NOBODY TYPES THE INSTALLATION\n\nA typed amount is 422 charge_not_allowed. A subsidy save\nthat moves the total ends a discount approval.", RED)])


def f_ap_subsidy() -> None:
    _columns(
        "69a-ap-subsidy", "Andhra Pradesh subsidy (APMIP)",
        "Sprinkler calculated from Polysil's sheet; drip taken from the government portal.",
        "BUILT. FS-063: migration 075, scripts/load_state_masters.py --state AP.",
        [("s1", "scheme AP: sprinkler and drip,\nboth on cap mode excl_gst", GREY),
         ("s2", "sprinkler: set size from the input, area table,\nflat 900 transport, no inspection", GREEN),
         ("s3", "subsidy = MIN(pct x unit cost, pct x cost before GST),\nthen at most 19,000", GREEN),
         ("s4", "drip (portal_manual): the portal's lines, fittings\namount and guided cost, as typed", BLUE),
         ("s5", "drip subsidy = 90 % x MIN(guided cost, cost),\nrounded to the rupee", GREEN),
         ("s6", "farmer pays cost - subsidy + half the GST;\nthe state pays the other half (gst_paid_by_state)", VIOLET)],
        [("d1", "subsidy + share + state GST = printed total:\nthe state GST is the remainder", GREEN),
         ("d2", "an order from the quotation: subsidy amount\n= subsidy + state GST; farmer owes his share", YELLOW),
         ("d3", "no unit cost table for drip:\nmatrix ids null, readiness skips the table", GREY)],
        [("n1", "THE PORTAL IS THE SOURCE FOR DRIP\n\nThe CRM cannot design an AP drip system or derive the\nguided cost. A typing slip moves the subsidy (GAP-481).", RED),
         ("n2", "THE LINK AND THE PDF DO NOT ADD UP YET\n\nThey print total, subsidy and share; AP's state GST is\nmissing from them (GAP-482).", RED),
         ("n3", "LINK THE SCHEME TO THE STATE\n\nThe loader warns when no AP state exists: AP leads then\nfind no scheme.", RED),
         ("n4", "Open: sprinkler above 2 Ha, the fittings rule, other\npercents, MIN on drip (GAP-477 to 480).", YELLOW)])


def f_price_lists_by_sale_type() -> None:
    _columns(
        "68-price-lists-by-sale-type", "Price lists by sale type",
        "A commercial, industrial or subsidy list prices its own sale type first.",
        "BUILT. FS-061: migration 073, price_list.sales_type.",
        [("p1", "POST /price-lists sales_type=commercial | industrial\n| subsidised | null (general)", BLUE),
         ("p2", "fill the draft: PUT items, or an Excel import (FS-062)", GREY),
         ("p3", "publish: supersedes only a list with the same\nstate, tier AND sale type", GREEN),
         ("p4", "quotation / order: price_document(sales_type=...)\nrequired, no default", GREEN),
         ("p5", "load_rates: lists for this sale type OR general;\nanother type's list never applies", GREEN),
         ("p6", "pick: sale type first, then state + tier, then\nlater start, then id", BLUE)],
        [("d1", "sample, replacement: commercial then general\n(FS-098); export: general only (GAP-469)", YELLOW),
         ("d2", "order from quotations: commercial <-> industrial\nrefused, type_mismatch (GAP-474)", YELLOW),
         ("d3", "PATCH a draft's sale type: repriced from\nthe new type's lists", GREY)],
        [("n1", "PUBLISH MATCHED STATE AND TIER ONLY\n\nBefore 073 a commercial list closed the general one,\nand every other sale type lost its prices (EC-1).", RED),
         ("n2", "NO ENUM CAST IN AN EXCLUSION\n\nchannel_tier::text is not immutable. Two exclusions,\nsplit on the tier; coalesce for state and sale type.", RED),
         ("n3", "PUBLISHING A TYPED LIST: OPEN DRAFTS OF THAT\nTYPE ASK TO BE SAVED AGAIN (rate_changed, EC-4)", YELLOW),
         ("n4", "A typed list beats a state list for its type\n(GAP-475). Existing lists stay general (GAP-470).", YELLOW)])


def f_excel_import() -> None:
    _columns(
        "69-excel-import", "Excel import with column matching",
        "Partners, a draft list's rates, order lines, or products. Nothing is saved before the check.",
        "BUILT. FS-062: migration 074, /imports. FS-067: matching fixes. FS-068: template. FS-083: products (085).",
        [("i1", "POST /imports (multipart): kind, file, target_id?\n.xlsx or .csv, 10 MB, 5,000 rows", BLUE),
         ("i2", "read: caps checked BEFORE openpyxl; header = the row\nwith the most known names (2+); rows stored as text", GREEN),
         ("i3", "answer: headers (labels from above: Price (GJ), UP),\nsuggested_mapping: last SAVED, never the rate, no empty\ncolumn, never another field's own name", GREY),
         ("i4", "POST /imports/{id}/check {mapping}\nevery row, every error, sheet row numbers", BLUE),
         ("i5", "POST /imports/{id}/commit: re-check in the\ntransaction; all or nothing, or skip_invalid", GREEN),
         ("i6", "partners: one INSERT per type tier, parents first;\nrates: delete + insert into the DRAFT list", BLUE)],
        [("d1", "lines: the check returns them; the order or\nquotation form saves them. No commit.", GREY),
         ("d2", "area: a placeholder insert per territory in a\nsavepoint asks the real policy (42501 = outside)", YELLOW),
         ("d3", "codes: partner_codes_taken() sees hidden partners", YELLOW),
         ("d4", "purge after 7 days: import_batch_purge(),\nsystem principal only", GREY),
         ("d5", "products: names cleaned as the loader did (_x000D_,\nspaces); unknown code + known name: by name if uncoded", GREEN),
         ("d6", "discard: rows gone; the check kept with cell values\ntaken out (partners: counts only)", GREY),
         ("d7", "GET /imports/template?kind=: our names in row 1, no\nrows, codes as text; uploaded blank it is refused", GREEN),
         ("d8", "FS-083 kind=products: code, then uncoded name; nothing\nfound = new. Blank = no change. Counts: new, update,\nrenamed, switched off; renames shown first", BLUE),
         ("d9", "products commit: advisory lock (5); a changed\nfingerprint = 409 check again; HSN starts on the re-check's day", GREEN)],
        [("n1", "NO LOGIN IS CREATED\n\nEvery dealer can be a record. Portal access is a\nseparate POST /users per dealer.", RED),
         ("n2", "FLOATS ARE NOT MONEY\n\nrepr -> Decimal, 9 places, no exponent. A % cell is read\nas shown. More than 2 decimals on a rate is refused.", RED),
         ("n3", "A CHILD OF A BAD ROW IS A BAD ROW\n\nSkipping a distributor strands its dealers; the check\nsays so before commit (EC-12).", RED),
         ("n4", "Not yet: updating partners, fuzzy match, codes from\na sheet, a template under the wrong kind (GAP-471, 473,\n476, 503 to 507).", YELLOW),
         ("n5", "LOOK AT THE FILE FIRST\n\n16 Oct: names under Item Code, no rates. Every row\nnow says: match this column to Description.", RED),
         ("n6", "THE CLIENT'S SHEET HAS NO ITEM CODES\n\nA spelling fix arrives as a NEW product. The check\nflags names 0.8 similar (near). Only a code renames.", RED),
         ("n7", "SEED-PROD STILL TOUCHES IMPORTED PRODUCTS\n\nclassifications() and prices() ignore created_by\n(ISS-234). Push fix/product-renamed-on-prod first.", RED)])


def f_live_checks() -> None:
    _columns(
        "70-live-checks", "Live checks on a deployed box",
        "deploy_staging.py verify: pass or fail after a deploy. Read-only on production.",
        "BUILT. FS-065: not yet run on a deployed box.",
        [("v1", "deploy, health answers, then verify\n(a production deploy runs it itself)", BLUE),
         ("v2", "box checks: compose run --rm --no-deps worker\npython -m worker.live_check, one JSON line each", GREEN),
         ("v3", "base URL: https://APP_DOMAIN on production,\nan SSH tunnel to the API port on staging", GREY),
         ("v4", "guard: /health through that same URL names\nthe target; containment on; app_role", GREEN),
         ("v5", "read-only: one sign-in, every parameterless GET\nwith a token and without, one sign-out", BLUE),
         ("v6", "report: PASS, FAIL or SKIP per check;\nexit 1 on any FAIL. Nothing rolled back", GREY)],
        [("j1", "staging only: the journey. Lead, two stages,\nquotation, send (channel none), PDF", YELLOW),
         ("j2", "accept, order (never submitted), document,\neach record's timeline", YELLOW),
         ("j3", "negatives: another office reads no lead;\na role without view gets 403", GREEN),
         ("j4", "live/inventory.json: 122 paths, each checked\nor skipped with a reason; 47 forbidden on prod", GREY)],
        [("n1", "TWO GETS WRITE\n\n/tracking/team/latest and /visits insert view-log\nrows. Never called on production. The normal suite\ncalls every checked GET in a READ ONLY transaction.", RED),
         ("n2", "STAGING SENDS REAL WHATSAPP\n\nEvery record carries LIVE_TEST_MOBILE: one message\nper run, the lead acknowledgement.", RED),
         ("n3", "THE GUARD READS THE SAME URL THE WRITES USE\n\nA wrong address fails the guard instead of passing it.", GREEN),
         ("n4", "Not yet: a production account (GAP-498), a storage\nwrite (499), the dealer steps (500), a browser (501).", YELLOW)])


def f_partner_recruitment() -> None:
    _columns(
        "71-partner-recruitment", "Recruiting a dealer or a distributor",
        "Staff start it, the applicant fills the data sheet, the deposit is paid or relaxed, a decider approves.",
        "BUILT. FS-051 (dealers), FS-071 (distributors, data sheet, deposit, PDF), FS-102 (deposit per state): migrations 062, 078, 102.",
        [("s1", "POST /dealer-applications {partner_type}\ndeposit: <type>_deposit_by_state[state], else\n<type>_deposit_amount; copied, kept (FS-102)", BLUE),
         ("s2", "applicant: link + WhatsApp code; fills the\ndata sheet; uploads documents and the slip", GREY),
         ("s3", "submit: FS-051's fields + <type>_application_required", BLUE),
         ("s4", "POST /deposit {amount, paid_on, slip_id}\nor POST /deposit/relaxation {amount_due, reason}", YELLOW),
         ("s5", "decision: a role in <type>_application_deciders;\nrefused while the deposit is pending", GREEN),
         ("s6", "approve: dealer DLR-<st>-0001 under a distributor or Polysil;\ndistributor DIST-<st>-0001 under Polysil; a login", GREEN)],
        [("d1", "GET /dealer-applications/{id}/pdf: the sheet, filled\nGET /dealer-applications/form.pdf: blank", VIOLET),
         ("d2", "relax: deposit_relaxation_roles, never the creator,\nnever after a payment; each one kept", YELLOW),
         ("d3", "every payment kept; the latest counts;\nits slip cannot be removed", GREEN),
         ("d4", "closed application: its documents frozen,\neven for the uploader", GREEN)],
        [("n1", "THE AMOUNT IS COPIED AT CREATION\n\nChanging a deposit setting changes new applications\nonly. Applications open on 22 Oct 2026 carry 0.", RED),
         ("n2", "A SETTING CAN GIVE A JUNIOR ROLE A MANAGER'S POWER\n\nA decider creates partners and logins. The settings\naccept any staff role (GAP-517).", RED),
         ("n3", "PDF IN THE API: two at a time per process,\na third gets 503 busy. Account always masked.", YELLOW),
         ("n4", "Not yet: the applicant after submit (GAP-519),\nrefunds (GAP-520), a distributor's territory\nlevel (GAP-521).", YELLOW)])


def f_report_exports() -> None:
    _columns(
        "72-report-exports", "CSV and PDF exports",
        "Every list: Excel or CSV. Every report: Excel, CSV or PDF. Same rows as the screen.",
        "BUILT. FS-077 (REQ-1211): ?format=xlsx|csv|pdf on the 10 list exports, 3 subsidy exports and every report.",
        [("s1", "GET /<list>/export?format=csv\nGET /reports/<name>?format=csv|pdf", BLUE),
         ("s2", "the list or report code itself, the caller's session:\nscope, RLS and masking as on screen", GREEN),
         ("s3", "CSV: UTF-8 with BOM, formula cells neutralised,\nmoney as 1050.00; then Total, then notes", BLUE),
         ("s4", "PDF: report.html, A4 landscape, IST times,\nIndian grouping; at most 1,000 rows", VIOLET),
         ("s5", "Cache-Control: no-store, nosniff;\none export log line after the file is made", GREY)],
        [("d1", "format=pdf on a list: 422 format_not_available", YELLOW),
         ("d2", "render slot taken in the thread; the fetcher\nbuilt only once the slot is held", GREEN),
         ("d3", "insights: no Total line (sentences, not figures)", GREY)],
        [("n1", "A CSV IS READ BY EXCEL TOO\n\nA cell starting = + - @ (full-width forms too) gets\na leading apostrophe. Plain numbers, negatives\nincluded, are left as numbers.", RED),
         ("n2", "PDF RENDERS: two at a time per process, shared with\ncomplaints and dealer sheets. A third: 503 busy.\nslot_free() can race one render (ISS-225).", YELLOW),
         ("n3", "Not yet: PDF for lists (GAP-535), names in the\nfilter line (GAP-534).", YELLOW)])


def f_email_notices() -> None:
    _columns(
        "73-email-notices", "Email notices and the morning summary",
        "An unread notice by email after 10 minutes; a morning task summary at 08:00 IST.",
        "BUILT, SWITCHED OFF. FS-078 (REQ-007, REQ-303): migration 082. EMAIL_PROVIDER=none until the client gives an account (GAP-536).",
        [("s1", "a notice lands in the bell (FS-018)", BLUE),
         ("s2", "email_collect, every 5 min: email_notice_collect(50)\nunread, 10 min to 24 h old, not yet queued", VIOLET),
         ("s3", "per person: advisory lock (10), queue every notice,\none outbox row {ids: newest 20, total}", GREEN),
         ("s4", "email_drain, every 30 s: claims channel = 'email',\nnotices before summaries", VIOLET),
         ("s5", "email_notice_resolve at send: the address now,\nthe notices still unread", GREEN),
         ("s6", "SMTP: titles, times, links; never a body", BLUE)],
        [("d1", "email_morning, 08:00 to 11:00 IST, Mon to Sat:\none row per person with tasks due or overdue", VIOLET),
         ("d2", "email_morning_sent (user, IST day): once a day,\nhowever many runs overlap", GREEN),
         ("d3", "PUT /me/email-preferences: the person's own\ntwo switches; /auth/me says email_available", BLUE),
         ("d4", "none: nothing collected; pending email rows\nend 'email off'", GREY)],
        [("n1", "RESOLVED AT SEND, NEVER FROZEN\n\nThe row holds a user id and notice ids. Read since,\nswitched off, deactivated, partner closed: the row\nends dead ('already read', 'not eligible') and that\nis not counted as a failure.", GREEN),
         ("n2", "SMTP BY PHASE\n\nconnect, TLS, AUTH, MAIL FROM: transient, breaker.\n5xx RCPT or DATA: permanent. A deadline after\nDATA started: dead, 'may have arrived', never resent.\nKeys email:breaker:*, apart from WhatsApp's.", RED),
         ("n3", "STAGING NEVER MAILS PEOPLE\n\nOutside production, smtp needs EMAIL_REDIRECT_TO:\nevery email goes to that one address.", RED),
         ("n4", "Not yet: an account (GAP-536), bounces (GAP-539),\nlinks beyond five record types (GAP-551),\nwhat may leave by email (GAP-549, Q 36.3).", YELLOW)])


def f_district_offices() -> None:
    _columns(
        "85-district-offices", "District offices: placing field staff out of Polysil HQ",
        "A workbook the client marks, then one transaction: districts, offices, moves.",
        "BUILT. FS-085: scripts/load_district_offices.py sheet | apply; no migration.",
        [("s1", "deploy_staging.py --target prod staff-facts --out facts.csv\nread only, as the superuser, COPY ... TO STDOUT", BLUE),
         ("s2", "load_district_offices.py sheet: People + Groups tabs\nheld areas first, work as a cross-check; unsure rows on top", VIOLET),
         ("s3", "the client marks Decision: OK, another office, or blank\nGroups: Yes for each area or region", YELLOW),
         ("s4", "district-offices --sheet marked.xlsx --dry-run\neverything done, every guard run, rolled back", GREEN),
         ("s5", "district-offices --sheet marked.xlsx\none transaction, as ADMIN_EMAIL, through the services", GREEN)],
        [("d1", "check first: matching, duplicates, groups, every row\nany problem: nothing written", GREEN),
         ("d2", "districts > state offices > regions > areas\n> district offices only where needed", BLUE),
         ("d3", "patch_user per person, one savepoint each\n084 moves their open leads", BLUE),
         ("d4", "unowned open leads at HQ > covering office\nlead.rehomed each (rule 24)", BLUE)],
        [("n1", "AN EMPTY DISTRICT OFFICE TAKES NEW LEADS\n\n_covering_org_unit files a lead under the nearest\noffice on its district. So district offices are made\nonly where someone sits or an approved area needs one,\nand in the same run as the moves.", RED),
         ("n2", "AN FO NEVER SITS IN AN AREA OFFICE\n\nlead_auto_owner (056) and the 084 move read the office's\nown territory. A multi-district FO sits in the district\nwith most dealers; the rest are not visible (GAP-585).", RED),
         ("n3", "RERUNS ARE SAFE, AND RESPECT THE ADMIN\n\nAn office moves into an area or region only from its\ndefault place. A renamed or rearranged group is left\nalone. People already placed get no suggestion.", GREEN),
         ("n4", "PROD IS ON 082: apply --sheet REFUSES\n\nNo trg_app_user_lead_office means leads would stay\nbehind. Deploy 084 and FS-085's code first. Leads of a\nDM moved into an area stay put (GAP-582).", YELLOW)])


def f_forecast_insights() -> None:
    _columns(
        "74-forecast-insights", "Sales forecast and insights",
        "Open pipeline weighted by stage win rates, by month; plain sentences about the period.",
        "BUILT. FS-079: GET /reports/sales-forecast, GET /reports/insights; migration 081 (indexes). Staff only.",
        [("s1", "win rates per stage: leads won or lost in the\nlast history_days (90 to 365, default 180)", BLUE),
         ("s2", "each open lead's value: newest live quotation\n(GST incl., merged leads' too) else the estimate", GREEN),
         ("s3", "weighted = value x the rate of its stage,\nrounded per lead", BLUE),
         ("s4", "month = created + median days to win;\nthis month, the next two, later", BLUE),
         ("s5", "rows by owner, territory (district or taluka)\nor source; CSV and PDF as every report", VIOLET)],
        [("d1", "fewer than 30 closed: weighted figures null,\nreason not_enough_history; never 0", YELLOW),
         ("d2", "a stage with too few: borrows the earlier\nstage's rate, low_confidence", YELLOW),
         ("d3", "insights: lost reason rising, drop-off stage,\nsources, quotation answers, first contact", GREY)],
        [("n1", "RATES FROM THE WHOLE SCOPE\n\nOwner and territory filters choose the rows, not\nthe rates. A field officer's rates are their own\nleads only (GAP-545, Q 36.4).", RED),
         ("n2", "SCOPE TWICE: scope_predicate on lead and on\nquotation, RLS beneath. A quotation the caller\ncannot see never values their lead.", GREEN),
         ("n3", "Rough by design: the month rule (GAP-542), several\nquotations count once (GAP-547), GST included and\nsubsidy ignored (GAP-548).", YELLOW)])


def f_website() -> None:
    e, n = [], {}
    e += title("The website's content",
               sub="An admin edits every section, the front page and the SEO from the CRM; "
                   "the website reads it (FS-097, BE-049).",
               status="BUILT (backend). /website, /public/site, /public/media/{id}, /portal/site; "
                      "migration 098.",
               status_colour=GREEN)
    _column(e, n, [
        ("a1", "POST /website/media: the purpose's size first\n(8 MB picture, 20 MB file), then the content", BLUE),
        ("a2", "Pillow reads the size from the header; a phone\nphoto's rotation applied; over 40 MP refused", VIOLET),
        ("a3", "same bytes = the earlier media (sha256);\nstored in the private bucket", BLUE),
        ("a4", "items: one table, 14 kinds; positions dense\nper kind under lock 13; soft delete", BLUE),
        ("a5", "settings: one row, contact and SEO\nreplaced whole in one UPDATE", BLUE),
    ], 0)
    _column(e, n, [
        ("c1", "GET /public/site, no token: front page,\nfront products, socials; cached a minute", GREEN),
        ("c2", "GET /portal/site: anyone signed in;\na farmer only while the portal is on", GREEN),
        ("c3", "GET or HEAD /public/media/{id}: 302 to a link\nvalid an hour, cached 50 minutes", VIOLET),
        ("c4", "the API adds each media url from public_web_url;\nthe database stores none", GREY),
    ], 620)
    e += note("nRed1", 1240, 0,
              "PROD CADDY CAPS /api/v1 AT 12 MB\n\n"
              "request_body rules stack and the smaller wins.\n"
              "Prod's general rule leaves /website/media out;\n"
              "the media path has its own 22 MB. A prod step.", w=420, colour=RED)
    e += note("nRed2", 1240, 220,
              "SEED-PROD DELETES GRANTS IT DOES NOT KNOW\n\n"
              "website is in RBAC.md 6.1 and RELEASED.\n"
              "A new website permission goes in both.", w=420, colour=RED)
    e += note("nYellow1", 1240, 400,
              "Every upload loads at its address without sign-in\n"
              "(owner, 5 Dec; GAP-623). A hidden picture stays on\n"
              "the website up to Next's image cache (the frontend\n"
              "sets minimumCacheTTL). Orphans stay (GAP-622).", w=420, colour=YELLOW)
    e += note("nGreen1", 1240, 600,
              "The front page reads only the settings' public\n"
              "parts, front-page products and social links.\n"
              "Everything else needs sign-in.", w=420, colour=GREEN)
    write("34-website", e)


def f_price_list_choice() -> None:
    _columns(
        "35-price-list-choice", "A price list chosen on a quotation or an order",
        "Staff pick one list; every line prices from it. Automatic stays FS-010's per-product pick.",
        "BUILT. FS-098: migration 099, chosen_price_list_id; ISS-245 fixed.",
        [("p1", "GET /pricing/price-list-choices: published, switched on,\nin force, state and tier; staff only (else [])", BLUE),
         ("p2", "chosen_list_problems on the header first:\nstate, tier, date, subsidised -> subsidy or general", VIOLET),
         ("p3", "load_rates(only=list): that list's rates alone,\nany sale type; a missing product refuses the line", GREEN),
         ("p4", "_write_*figures store ctx.chosen; every re-price\npasses the stored choice (required argument)", GREEN),
         ("p5", "order from quotations: they must agree;\nthe body may only echo (quotations_disagree)", BLUE)],
        [("d1", "PATCH out of scope: 422 names the field moved\nand chosen_price_list_id", GREY),
         ("d2", "revise keeps the choice, checked at its date;\nthe 422 names a list that covers it (GAP-626)", YELLOW),
         ("d3", "replacement and sample: commercial then general\n(ISS-245); 099 restores the refund limits", GREEN)],
        [("n1", "SALES_ORDER IS GRANTED COLUMN BY COLUMN\n\nA new column with no grant makes every order save a\n403. 099 grants chosen_price_list_id (plan review B-1).", RED),
         ("n2", "A CHEAPER LIST ASKS NO APPROVAL\n\nNo discount, so FS-013's gate passes. The inbox shows\nthe list (owner, 6 Dec; GAP-627).", RED),
         ("n3", "Dealers never choose; an echo of the stored choice\npasses, a change is 403 price_list_staff_only.", YELLOW),
         ("n4", "The preview does not refuse a switched-off list;\nthe save does (rule 2c).", YELLOW)])


def f_partner_confirmed_win() -> None:
    _columns(
        "75-partner-confirmed-win", "A partner confirms the win",
        "A staff win on a dealer's lead waits for the dealer; the dealer confirms or declines.",
        "BUILT. FS-105 (client item 14): migration 103, POST /leads/{id}/win-confirmation, DELETE /leads/{id}/win-request.",
        [("s1", "staff move a partner's lead to won, or a quotation\nis accepted, or a subsidy file is made", BLUE),
         ("s2", "lead_win_request(): the stage stays; win_requested_at,\n_by, _via set; lead.win_requested; the dealer's bell", VIOLET),
         ("s3", "the partner: POST /win-confirmation\n{requested_at, decision, remark?}", BLUE),
         ("s4", "confirm: the stage moves to won as the requester\nasked; decline: the request clears, remark required", GREEN),
         ("s5", "the requester withdraws: DELETE /win-request", GREY)],
        [("d1", "a partner's own win: immediate, clears any request", GREEN),
         ("d2", "the partner changes or the inquiry becomes a\ndealership: the request clears (guard trigger)", YELLOW),
         ("d3", "while waiting: no edit, delete or merge of the lead\n(409 win_needs_partner, 422 merge_win_pending)", YELLOW),
         ("d4", "subsidy cancel: the lead locked first; the request\nclears with basis_cancelled", GREEN)],
        [("n1", "THE TRIGGER CANNOT UPDATE ITS OWN ROW\n\nThe guard raises LWPND or nulls NEW. Every writer\ngoes through lead_win_request() first (plan review B-1).", RED),
         ("n2", "requested_at IS THE CONCURRENCY TOKEN\n\nTruncated to milliseconds. A confirm with an old\nvalue is 409 win_request_changed.", RED),
         ("n3", "Ours: nobody to confirm, a late win's year, asking\nagain, a distributor confirming (GAP-651 to 657,\nquestions 55.4 to 55.10).", YELLOW)])


def f_visits_km() -> None:
    _columns(
        "76-visits-km", "Km per day and the visits and km report",
        "Each person's km per day saved from the GPS track; a report per person over a month or range.",
        "BUILT. FS-106 (client item 3): migration 104, worker tracking_day_km, GET /reports/visits-km.",
        [("s1", "location points land, any day, late or not", BLUE),
         ("s2", "trg_location_point_mark_day (statement, definer):\n(user, IST day) in tracking_day_dirty with the xid", VIOLET),
         ("s3", "tracking_day_km, hourly at :40 UTC, 240 s:\nthe oldest dirty day before today, read once", VIOLET),
         ("s4", "per person, one short transaction: route_fixes,\ndistance, km(); tracking_day_save()", GREEN),
         ("s5", "GET /reports/visits-km: saved days + today live;\nduty clipped per IST day; visits by check-in", BLUE)],
        [("d1", "people: trackers in scope who ever had duty or\nconsent, plus anyone with a visible row in the range", GREY),
         ("d2", "every other person on the page: a km_report\nrow in the tracking view log, with viewed_to", GREEN),
         ("d3", "the migration marked every stored day: the backfill", YELLOW)],
        [("n1", "A MARK IS CLEARED ONLY IF ITS XID IS UNCHANGED\n\nA batch that lands during a save rewrites the mark;\nthe save's DELETE waits on it, then misses (B-1).", RED),
         ("n2", "A SAVED DAY NEVER SHRINKS\n\nAfter the 90-day purge, fewer points would mean\nless km. The save refuses fewer points than saved.", RED),
         ("n3", "Ours: mock km counted, flagged; daily km kept\nindefinitely; no row per day (GAP-659 to 663,\nquestions 56.1 to 56.3).", YELLOW)])


def f_boq_templates() -> None:
    _columns(
        "77-boq-templates", "BOQ templates for the subsidy calculator",
        "Head office keeps product lists per system; a co-ordinator fills one into calculator lines.",
        "BUILT. FS-108 (client item 6): migration 105, /subsidy/boq-templates, fill stores nothing.",
        [("s1", "head office (masters.edit): a template per system,\nfor a state or all; rows fixed, per Ha or typed", BLUE),
         ("s2", "PUT replaces it whole with the version read;\nretire and restore bump the version", BLUE),
         ("s3", "co-ordinator: GET the templates for the system\nand the lead's state (a district resolves up)", BLUE),
         ("s4", "POST fill: crop areas, group area, place of supply\nor a subsidised quotation's own context", VIOLET),
         ("s5", "lines in the calculator's shape: head once, field\nper crop; blanks typed, then /subsidy/calculate", GREEN)],
        [("d1", "per Ha: x the crop's area (head: the group's area,\nelse the crops' sum); rounded up to the unit", GREY),
         ("d2", "rates: resolve_scope, chosen_list, load_rates, pick;\nnever price_document, so nothing refuses the fill", GREEN),
         ("d3", "unit HA (3 decimals) for fittings and transport:\n1.61 Ha gives 1.610, as the workbook", YELLOW)],
        [("n1", "NEVER DEFAULT A NULL TO 0\n\nA null rate or qty must be typed. 0 prices the line\nat nothing and the calculator says nothing.", RED),
         ("n2", "ROWS ARE SKIPPED, NEVER MOVED\n\nA product no longer sold, ineligible or now in the\nother block is left out with row_skipped.", RED),
         ("n3", "Ours: whole-unit rounding, fixed field rows per\ncrop, rate source, per-Ha head rows (GAP-667 to\n670, questions 58.1 to 58.4).", YELLOW)])


def f_dealer_quotations_employees() -> None:
    _columns(
        "78-dealer-quotations-and-employees", "A dealer as the buyer, and its employees",
        "A quotation with no lead for a dealer buying stock; the staff who look after a dealer.",
        "BUILT. FS-109 (BE-039, BE-040): migration 106. FS-110 makes the link grant the dealer's work (canvas 79).",
        [("s1", "staff: POST /quotations with partner_id, no lead_id;\nparty, place of supply, territory from the dealer", BLUE),
         ("s2", "priced at the dealer tier; discount approval\nas for a lead's quotation", BLUE),
         ("s3", "send: numbered from the dealer's state;\naccept, negotiation, revise: no lead moves", VIOLET),
         ("s4", "POST /orders from it: lead null, the dealer buys;\na mix with farmer quotations is refused", GREEN),
         ("s5", "partner form: employee_ids, the whole set;\nGET /partners?employee_id=, lookups ?mine=true", BLUE)],
        [("d1", "_lock_head: the quotation row is the first lock\nwhen there is no lead", GREY),
         ("d2", "partner_employees_set(): staff only, locks the\npartner, ends removed links, never deletes", GREEN),
         ("d3", "partner_employee_list(): names for partners the\ncaller can see; people_names is not widened", GREEN)],
        [("n1", "NEVER str() A NULL LEAD\n\nstr(None) is 'None'; the uuid cast is a 500.\nUse _lock_head and _stage_lead_of.", RED),
         ("n2", "A CLOSED DEALER STOPS THE QUOTATION\n\nsend, accept, revise and order ask\nquotation_buyer_open(): the caller may not see the dealer.", RED),
         ("n3", "Ours: readable dealers only, commercial or\nindustrial, buyer fixed\n(GAP-671 to 683, questions 59.1 to 59.9).", YELLOW)])


def f_client_answers_19dec() -> None:
    _columns(
        "79-client-answers-19dec", "The client's answers of 19 Dec: five changes",
        "GGRC rates from the list; a dealer's named staff; handover to the dealer; commission per lead; dispatch report.",
        "BUILT. FS-110: migrations 107 (dealer reach), 108 (commission), 109 (handover, dispatch index).",
        [("s1", "A: GGRC save (quotation subsidy, application)\nevery line a list item, its rate and unit on the price date", BLUE),
         ("s2", "B: a named employee sees the dealer's leads,\nquotations, orders; only the named quote or order for it", GREEN),
         ("s3", "C: handover dealer_leads=keep_with_dealer\nowner cleared where the dealer works leads; rest to a person", VIOLET),
         ("s4", "D: % on the lead; base less transport;\npayable full FP + 1 month; GET /dealer-commissions/mine", GREEN),
         ("s5", "E: GET /reports/dispatches: lines or groups,\nvalue = taxable share dispatched; staff only", BLUE)],
        [("d1", "rate_lock.check(): runs before the engine;\nproduct_required, rate_locked, uom_mismatch, product_not_priced", YELLOW),
         ("d2", "ScopeSpec.looked_after: one generated branch\non select, insert, update; never delete; partners read only", GREEN),
         ("d3", "dealer_document_guard(): trigger on quotation and\nsales_order; DLEMP is 403 not_dealer_employee", GREEN),
         ("d4", "lead_commission_pct_guard(): staff only, needs the\napplication's dealer, frozen once approved or paid", GREEN)],
        [("n1", "A PASTED GUARD MUST BE THE GENERATOR'S\n\n107 pins seven definers and refuses if the live set\ndiffers. test_every_live_guard_is_the_generators.", RED),
         ("n2", "THE TRIGGER EXEMPTS THE TABLE OWNER\n\nInserts inside definers pass because current_user\nowns the table. Keep app tables owned by the migration role.", RED),
         ("n3", "The calculator preview stays open to typed lines\n(GAP-690). Kept leads with nobody named are only\ncounted (GAP-685). Drip has no transport line (GAP-687).", YELLOW)])

def f_usage_api() -> None:
    _columns(
        "80-usage-api", "Usage counts for the managing agency",
        "Every finished day is counted once and kept. A key opens the month's figures.",
        "BUILT, OFF UNTIL A KEY IS SET. FS-111: migration 114.",
        [("s1", "worker, 00:40 IST:\nusage_save_days(today, accounts to leave out)", BLUE),
         ("s2", "usage_day: one row per finished day and group.\nCounts only, no person's id", GREEN),
         ("s3", "GET /usage?month=2026-12\nAuthorization: Bearer <usage key>", BLUE),
         ("s4", "limit, then key set?, then key right?\nall before a database connection", GREEN),
         ("s5", "accounts, highest accounts, active users,\nby type, by day", GREY)],
        [("d1", "an account's state on a past day: the first\naudit row after that day holds it", YELLOW),
         ("d2", "active: a sign-in or renewal row that day.\npeak: most logins in one 15 minutes", GREY),
         ("d3", "a missed night is filled by the next run", GREEN)],
        [("n1", "DAILY ACTIVE USERS CANNOT BE ADDED UP\n\nOne login appears on many days. Each day's row\ncarries its own count from the 1st.", RED),
         ("n2", "SIGN-IN RECORDS GO AFTER 90 DAYS\n\nA month starts only while its first records are at\nmost 85 days old. A saved day is never rewritten.", RED),
         ("n3", "BILL ONLY WHEN complete IS TRUE\n\nMonth end or highest accounts: GAP-694.", YELLOW)])

if __name__ == "__main__":
    print("generating flows:")
    f_system(); f_request(); f_permissions(); f_lead()
    f_approval(); f_subsidy(); f_outbox(); f_money(); f_pricing()
    f_quotation(); f_order(); f_auth(); f_admin(); f_tasks(); f_complaints(); f_bell_and_messages()
    f_subsidy_applications(); f_field_tracking(); f_payments(); f_stock(); f_partner_stock(); f_stock_import()
    f_reports(); f_targets()
    f_exports(); f_schemes(); f_rewards(); f_commission(); f_marketing()
    f_subsidy_follow_ups(); f_lead_small_gaps()
    f_campaigns(); f_customer_record(); f_consumer_portal(); f_assistant()
    f_settings_amend_reopen(); f_dealer_tasks(); f_whatsapp_webhook(); f_new_state_scheme()
    f_export_sample_orders(); f_ratings(); f_warranty()
    f_subsidised_orders(); f_subsidy_completion(); f_state_formulas(); f_subsidised_quotations()
    f_price_lists_by_sale_type(); f_excel_import(); f_ap_subsidy(); f_live_checks()
    f_partner_recruitment(); f_report_exports(); f_email_notices(); f_forecast_insights()
    f_district_offices(); f_website(); f_price_list_choice()
    f_partner_confirmed_win(); f_visits_km(); f_boq_templates()
    f_dealer_quotations_employees(); f_client_answers_19dec(); f_usage_api()
    print(f"\nwrote to {OUT}")
