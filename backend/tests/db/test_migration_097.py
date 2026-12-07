"""Migration 097 (FS-096): website codes and accounts, the portal's profile,
complaint and feedback, and general ratings. Every test runs in the `db` fixture's
transaction and is rolled back. The sign-in end to end is in
tests/api/test_website_sign_in.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import enter_role
from tests.db import test_migration_013 as m13
from tests.db.conftest import Fixtures, make_partner_user

pytestmark = [pytest.mark.db]

ISSUE = text("SELECT auth_issue_website_otp(:m, NULL, '123456', 10)")


def _number() -> str:
    return "9198" + f"{uuid.uuid4().int % 10**8:08d}"


async def _portal(db: AsyncSession, on: bool = True) -> None:
    await db.execute(text("UPDATE app_setting SET value = to_jsonb(CAST(:v AS text)) "
                          "WHERE key = 'consumer_portal'"), {"v": "on" if on else "off"})


async def _issue(db: AsyncSession, mobile: str) -> str | None:
    return (await db.execute(ISSUE, {"m": mobile})).scalar_one()


async def _farmer(db: AsyncSession, w: m13.World) -> tuple[str, str, str]:
    """A website account whose profile is complete, in the world's district:
    (mobile, customer id, account id)."""
    mobile = _number()
    customer = str((await db.execute(text("SELECT website_consumer_create(:m)"), {"m": mobile})).scalar_one())
    user = str((await db.execute(text("SELECT id FROM app_user WHERE customer_id = CAST(:c AS uuid)"),
                                 {"c": customer})).scalar_one())
    await _as_farmer(db, user)
    await db.execute(text("SELECT portal_profile_complete('Ramesh Patel', CAST(:t AS uuid), 'Vadod')"),
                     {"t": w.district})
    await m13._as_owner(db)
    return mobile, customer, user


async def _as_farmer(db: AsyncSession, user: str) -> None:
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": user})
    await enter_role(db, "app_role")


async def _sqlstate(db: AsyncSession, sql: str, params: dict[str, Any]) -> str:
    try:
        async with db.begin_nested():
            await db.execute(text(sql), params)
    except DBAPIError as exc:
        return str(getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None))
    raise AssertionError(f"accepted: {sql[:60]}")


# ── grants ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("fn", "anon", "app"), [
    ("auth_issue_website_otp(text, inet, text, integer)", True, False),
    ("website_consumer_create(text)", True, False),
    ("portal_profile_complete(text, uuid, text)", False, True),
    ("portal_lead_link(uuid)", False, True),
    ("portal_lookups()", False, True),
    ("portal_complaint_raise(text, text)", False, True),
    ("portal_feedback(integer, text)", False, True),
    ("complaint_submit_apply(uuid)", False, False),
])
async def test_each_function_is_granted_to_its_role_only(db: AsyncSession, fn: str, anon: bool, app: bool) -> None:
    got = (await db.execute(text(
        "SELECT has_function_privilege('app_anon', :f, 'EXECUTE'), "
        "has_function_privilege('app_role', :f, 'EXECUTE'), "
        "has_function_privilege('public', :f, 'EXECUTE')"), {"f": fn})).one()
    assert tuple(got) == (anon, app, False)


# ── who gets a website code (B-1) ────────────────────────────────────────────

async def test_a_new_number_gets_a_website_code_only_while_the_portal_is_on(db: AsyncSession) -> None:
    m = _number()
    await _portal(db, on=False)
    assert await _issue(db, m) is None
    await _portal(db)
    assert await _issue(db, m) == "website"
    purpose = (await db.execute(text(
        "SELECT purpose FROM login_attempt WHERE identifier = :m AND kind = 'otp_issue'"), {"m": m})).scalar_one()
    assert purpose == "website"
    queued = (await db.execute(text(
        "SELECT count(*) FROM notification_outbox WHERE recipient = :m AND template_key = 'auth.otp' "
        "AND state = 'pending'"), {"m": m})).scalar_one()
    assert queued == 1


async def test_numbers_that_are_not_new_get_no_website_code(db: AsyncSession, ids: Fixtures) -> None:
    await _portal(db)
    foreign = "4479" + f"{uuid.uuid4().int % 10**8:08d}"
    assert await _issue(db, foreign) is None, "not an Indian mobile"
    staff_mobile = _number()
    w = await m13._world(db)
    await db.execute(text("UPDATE app_user SET mobile = :m WHERE id = CAST(:u AS uuid)"),
                     {"m": staff_mobile, "u": w.dm})
    assert await _issue(db, staff_mobile) is None, "staff sign in with email"
    dealer_mobile = _number()
    dealer = await make_partner_user(db, ids, mobile=dealer_mobile)
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = CAST(:u AS uuid)"), {"u": dealer})
    assert await _issue(db, dealer_mobile) is None, "an inactive dealer"
    customer_only = _number()
    await db.execute(text("ALTER TABLE customer DISABLE TRIGGER trg_customer_consumer_account"))
    await db.execute(text("INSERT INTO customer (name, mobile) VALUES ('No Account', :m)"),
                     {"m": "+" + customer_only})
    await db.execute(text("ALTER TABLE customer ENABLE TRIGGER trg_customer_consumer_account"))
    assert await _issue(db, customer_only) is None, "a customer with no account"


async def test_a_known_farmer_gets_an_account_code_as_today(db: AsyncSession) -> None:
    await _portal(db)
    m = _number()
    await db.execute(text("SELECT website_consumer_create(:m)"), {"m": m})
    assert await _issue(db, m) == "account"


async def test_the_website_cap_stops_codes_to_new_numbers(db: AsyncSession) -> None:
    await _portal(db)
    await db.execute(text("UPDATE app_setting SET value = to_jsonb(0) WHERE key = 'website_otp_hourly_cap'"))
    assert await _issue(db, _number()) == "capped", "0 sends none"
    await db.execute(text("UPDATE app_setting SET value = to_jsonb(1) WHERE key = 'website_otp_hourly_cap'"))
    await db.execute(text("DELETE FROM login_attempt WHERE purpose = 'website'"))
    assert await _issue(db, _number()) == "website"
    assert await _issue(db, _number()) == "capped", "the hour's one is spent"


# ── the account (B-2, R-4) ───────────────────────────────────────────────────

async def test_the_account_is_made_for_a_new_number_only_and_starts_incomplete(db: AsyncSession) -> None:
    await _portal(db)
    m = _number()
    customer = (await db.execute(text("SELECT website_consumer_create(:m)"), {"m": m})).scalar_one()
    assert customer is not None
    row = (await db.execute(text(
        "SELECT c.name, c.profile_completed_at, u.is_active, u.full_name FROM customer c "
        "JOIN app_user u ON u.customer_id = c.id WHERE c.id = :c"), {"c": customer})).one()
    assert (row.name, row.profile_completed_at, row.is_active) == ("Website visitor", None, True)
    assert (await db.execute(text("SELECT website_consumer_create(:m)"), {"m": m})).scalar_one() is None
    await _portal(db, on=False)
    assert (await db.execute(text("SELECT website_consumer_create(:m)"), {"m": _number()})).scalar_one() is None


async def test_a_customer_made_any_other_way_is_complete(db: AsyncSession) -> None:
    m = "+" + _number()
    await db.execute(text("INSERT INTO customer (name, mobile) VALUES ('Qualified Farmer', :m)"), {"m": m})
    done = (await db.execute(text("SELECT profile_completed_at FROM customer WHERE mobile = :m"),
                             {"m": m})).scalar_one()
    assert done is not None


async def test_a_qualified_lead_completes_a_website_account(db: AsyncSession) -> None:
    """Edge case 12: the officer's lead gives the name the farmer never did."""
    await _portal(db)
    w = await m13._world(db)
    m = _number()
    customer = (await db.execute(text("SELECT website_consumer_create(:m)"), {"m": m})).scalar_one()
    await db.execute(text(
        "INSERT INTO lead (inquiry_no, stage, inquiry_type, mis_system_id, lead_source_id, farmer_name, "
        "mobile, territory_id, owner_org_unit_id) VALUES (:no, 'qualified', 'commercial', "
        "(SELECT id FROM mis_system WHERE code = 'drip'), (SELECT id FROM lead_source WHERE code = 'employee'), "
        "'Suresh Desai', :m, CAST(:t AS uuid), CAST(:o AS uuid))"),
        {"no": "POL-" + uuid.uuid4().hex[:10], "m": "+" + m, "t": w.district, "o": w.office})
    row = (await db.execute(text(
        "SELECT c.name, c.profile_completed_at IS NOT NULL AS done, c.territory_id::text AS terr, u.full_name "
        "FROM customer c JOIN app_user u ON u.customer_id = c.id WHERE c.id = :c"), {"c": customer})).one()
    assert (row.name, row.done, row.terr, row.full_name) == ("Suresh Desai", True, w.district, "Suresh Desai")


# ── the portal ───────────────────────────────────────────────────────────────

async def test_the_profile_is_given_once_and_portal_me_shows_the_state(db: AsyncSession) -> None:
    await _portal(db)
    w = await m13._world(db)
    m = _number()
    customer = (await db.execute(text("SELECT website_consumer_create(:m)"), {"m": m})).scalar_one()
    user = str((await db.execute(text("SELECT id FROM app_user WHERE customer_id = :c"), {"c": customer})).scalar_one())
    await _as_farmer(db, user)
    me = (await db.execute(text("SELECT portal_me()"))).scalar_one()
    assert (me["name"], me["profile_complete"]) == ("", False)
    await db.execute(text("SELECT portal_profile_complete('Ramesh Patel', CAST(:t AS uuid), 'Vadod')"),
                     {"t": w.district})
    me = (await db.execute(text("SELECT portal_me()"))).scalar_one()
    assert (me["name"], me["profile_complete"], me["territory_id"]) == ("Ramesh Patel", True, w.district)
    state = await _sqlstate(db, "SELECT portal_profile_complete('Again', CAST(:t AS uuid), NULL)", {"t": w.district})
    assert state == "PRFDN"
    await m13._as_owner(db)


async def test_staff_cannot_use_the_farmers_functions(db: AsyncSession) -> None:
    w = await m13._world(db)
    await m13._as(db, w.officer)
    assert await _sqlstate(db, "SELECT portal_feedback(5, 'x')", {}) == "42501"
    assert await _sqlstate(db, "SELECT portal_complaint_raise(NULL, 'x')", {}) == "42501"
    await m13._as_owner(db)


async def test_a_website_complaint_is_submitted_without_lines_and_its_resubmit_needs_them(
        db: AsyncSession) -> None:
    """B-3 and rule 10."""
    await _portal(db)
    w = await m13._world(db)
    _, _, user = await _farmer(db, w)
    await _as_farmer(db, user)
    raw = (await db.execute(text("SELECT portal_complaint_raise(NULL, 'Pipes leaking at the joints')"))).scalar_one()
    await m13._as_owner(db)
    out = raw if isinstance(raw, dict) else json.loads(raw)
    c = (await db.execute(text(
        "SELECT c.id, c.status::text AS status, c.contact_name, c.raised_by::text AS raised_by, "
        "c.owner_org_unit_id::text AS office, ct.code::text AS type FROM complaint c "
        "JOIN complaint_type ct ON ct.id = c.complaint_type_id WHERE c.complaint_no::text = :n"),
        {"n": out["complaint_no"]})).one()
    assert (c.status, c.contact_name, c.raised_by, c.office, c.type) == (
        "submitted", "Ramesh Patel", user, w.office, "website")
    # the farmer sees it without an order
    await _as_farmer(db, user)
    listed = (await db.execute(text("SELECT portal_complaints()"))).scalar_one()
    assert [x["complaint_no"] for x in listed] == [out["complaint_no"]]
    await m13._as_owner(db)
    # returned for correction, then resubmitted: every gate applies
    await db.execute(text("UPDATE complaint SET status = 'draft' WHERE id = :c"), {"c": c.id})
    await m13._as(db, w.dm)
    assert await _sqlstate(db, "SELECT complaint_submit(CAST(:c AS uuid))", {"c": str(c.id)}) == "CMPMS"
    await m13._as_owner(db)


async def test_a_complaint_on_another_farmers_order_is_refused(db: AsyncSession) -> None:
    await _portal(db)
    w = await m13._world(db)
    _, _, user = await _farmer(db, w)
    order = await m13._order(db, w)
    no = (await db.execute(text("SELECT order_no FROM sales_order WHERE id = :o"), {"o": order})).scalar_one()
    await _as_farmer(db, user)
    assert await _sqlstate(db, "SELECT portal_complaint_raise(:n, 'x')", {"n": no or "SO/X/1"}) == "PRONY"
    await m13._as_owner(db)


async def test_an_incomplete_profile_cannot_complain_or_give_feedback(db: AsyncSession) -> None:
    await _portal(db)
    customer = (await db.execute(text("SELECT website_consumer_create(:m)"), {"m": _number()})).scalar_one()
    user = str((await db.execute(text("SELECT id FROM app_user WHERE customer_id = :c"), {"c": customer})).scalar_one())
    await _as_farmer(db, user)
    assert await _sqlstate(db, "SELECT portal_feedback(5, 'Good')", {}) == "PRFRQ"
    assert await _sqlstate(db, "SELECT portal_complaint_raise(NULL, 'x')", {}) == "PRFRQ"
    await m13._as_owner(db)


async def test_the_lead_link_takes_only_this_transactions_intake_lead_on_the_farmers_mobile(
        db: AsyncSession) -> None:
    """R-A: keyed on created_at = now(), the intake principal and the mobile."""
    await _portal(db)
    w = await m13._world(db)
    mobile, customer, user = await _farmer(db, w)
    lead_sql = ("INSERT INTO lead (inquiry_no, stage, inquiry_type, mis_system_id, lead_source_id, farmer_name, "
                "mobile, territory_id, owner_org_unit_id, created_by) VALUES (:no, 'new', 'commercial', "
                "(SELECT id FROM mis_system WHERE code = 'other'), (SELECT id FROM lead_source WHERE code = 'website'), "
                "'Ramesh Patel', :m, CAST(:t AS uuid), CAST(:o AS uuid), CAST(:by AS uuid)) RETURNING id")
    intake = "3f962ae5-f0d3-5583-91b5-5cea037139fc"
    params = {"t": w.district, "o": w.office}
    mine = (await db.execute(text(lead_sql), {**params, "no": "POL-" + uuid.uuid4().hex[:10], "m": "+" + mobile, "by": intake})).scalar_one()
    other = (await db.execute(text(lead_sql), {**params, "no": "POL-" + uuid.uuid4().hex[:10], "m": "+" + _number(), "by": intake})).scalar_one()
    by_staff = (await db.execute(text(lead_sql), {**params, "no": "POL-" + uuid.uuid4().hex[:10], "m": "+" + mobile, "by": w.officer})).scalar_one()
    await _as_farmer(db, user)
    link = text("SELECT portal_lead_link(CAST(:l AS uuid))")
    assert (await db.execute(link, {"l": str(other)})).scalar_one() is False, "another farmer's mobile"
    assert (await db.execute(link, {"l": str(by_staff)})).scalar_one() is False, "not the intake principal's"
    assert (await db.execute(link, {"l": str(mine)})).scalar_one() is True
    assert (await db.execute(link, {"l": str(mine)})).scalar_one() is False, "once"
    await m13._as_owner(db)
    linked = (await db.execute(text("SELECT customer_id::text FROM lead WHERE id = :l"), {"l": mine})).scalar_one()
    assert linked == customer


# ── general feedback (B-4) ───────────────────────────────────────────────────

async def test_general_feedback_is_seen_by_managers_of_the_area_and_not_elsewhere(
        db: AsyncSession, ids: Fixtures) -> None:
    await _portal(db)
    w, elsewhere = await m13._world(db), await m13._world(db)
    _, customer, user = await _farmer(db, w)
    await _as_farmer(db, user)
    raw = (await db.execute(text("SELECT portal_feedback(4, 'Good service at the depot')"))).scalar_one()
    await m13._as_owner(db)
    rid = (raw if isinstance(raw, dict) else json.loads(raw))["id"]
    row = (await db.execute(text(
        "SELECT target, customer_id::text, territory_id::text, contact_name, rated_by, entered_via "
        "FROM rating WHERE id = CAST(:r AS uuid)"), {"r": rid})).one()
    assert tuple(row) == ("general", customer, w.district, "Ramesh Patel", "customer", "portal")

    async def sees(who: str) -> bool:
        await m13._as(db, who)
        n = (await db.execute(text("SELECT count(*) FROM rating WHERE id = CAST(:r AS uuid)"), {"r": rid})).scalar_one()
        await m13._as_owner(db)
        return bool(n)

    assert await sees(w.dm), "the area's manager"
    assert not await sees(elsewhere.dm), "a manager elsewhere"
    dealer = await make_partner_user(db, ids, mobile=_number())
    assert not await sees(dealer), "a dealer never"
    head_office = (await db.execute(text(
        "SELECT u.id::text FROM app_user u JOIN role_permission rp ON rp.role_id = u.role_id "
        "WHERE rp.module = 'complaints' AND rp.action = 'view' AND rp.scope = 'global' "
        "AND rp.deleted_at IS NULL AND u.is_active AND u.deleted_at IS NULL AND u.user_type = 'staff' LIMIT 1"))).scalar_one_or_none()
    if head_office:
        assert await sees(head_office), "head office"


async def test_a_general_rating_names_no_document(db: AsyncSession) -> None:
    w = await m13._world(db)
    order = await m13._approved(db, w)
    state = await _sqlstate(db, (
        "INSERT INTO rating (target, sales_order_id, customer_id, rated_by, score, entered_by, entered_via) "
        "VALUES ('general', CAST(:o AS uuid), (SELECT id FROM customer LIMIT 1), 'customer', 5, CAST(:u AS uuid), 'portal')"),
        {"o": order, "u": w.officer})
    assert state == "23514"


# ── code review F-1, F-2, F-4 ────────────────────────────────────────────────

async def _farmers_order(db: AsyncSession, w: m13.World, mobile: str, customer: str, *,
                         partner: str | None = None) -> str:
    """A numbered order on a lead of the farmer's: what portal_orders() lists."""
    lead = str((await db.execute(text(
        "INSERT INTO lead (inquiry_no, stage, inquiry_type, mis_system_id, lead_source_id, farmer_name, "
        "mobile, territory_id, owner_org_unit_id, customer_id) VALUES (:no, 'won', 'commercial', "
        "(SELECT id FROM mis_system WHERE code = 'drip'), (SELECT id FROM lead_source WHERE code = 'employee'), "
        "'Ramesh Patel', :m, CAST(:t AS uuid), CAST(:o AS uuid), CAST(:c AS uuid)) RETURNING id"),
        {"no": "POL-" + uuid.uuid4().hex[:10], "m": "+" + mobile, "t": w.district, "o": w.office,
         "c": customer})).scalar_one())
    order = await m13._order(db, w, lead=lead, partner=partner)
    await db.execute(text("UPDATE sales_order SET order_no = :n WHERE id = CAST(:o AS uuid)"),
                     {"n": f"SO/{w.state_code}/2026-27/{uuid.uuid4().int % 10**5:05d}", "o": order})
    return order


async def _order_no(db: AsyncSession, order: str) -> str:
    return str((await db.execute(text("SELECT order_no::text FROM sales_order WHERE id = CAST(:o AS uuid)"),
                                 {"o": order})).scalar_one())


async def test_only_the_farmers_own_non_dealer_order_can_be_named(db: AsyncSession, ids: Fixtures) -> None:
    await _portal(db)
    w = await m13._world(db)
    mobile, customer, user = await _farmer(db, w)
    other_mobile, other_customer, _ = await _farmer(db, w)
    theirs = await _order_no(db, await _farmers_order(db, w, other_mobile, other_customer))
    dealers = await _order_no(db, await _farmers_order(db, w, mobile, customer, partner=ids.dealer_id))
    mine = await _farmers_order(db, w, mobile, customer)
    await db.execute(text(
        "INSERT INTO dispatch (sales_order_id, dispatch_no, dc_no, dc_date, dispatched_at, dispatched_by) "
        "VALUES (CAST(:o AS uuid), :n, 'DC-1', DATE '2026-11-20', now(), CAST(:u AS uuid))"),
        {"o": mine, "n": "D-" + uuid.uuid4().hex[:8], "u": w.dispatcher})
    mine_no = await _order_no(db, mine)
    await _as_farmer(db, user)
    assert await _sqlstate(db, "SELECT portal_complaint_raise(:n, 'x')", {"n": theirs}) == "PRONY", "another farmer's"
    assert await _sqlstate(db, "SELECT portal_complaint_raise(:n, 'x')", {"n": dealers}) == "PRONY", "a dealer's"
    raw = (await db.execute(text("SELECT portal_complaint_raise(:n, 'Drippers blocked')"),
                            {"n": mine_no})).scalar_one()
    await m13._as_owner(db)
    out = raw if isinstance(raw, dict) else json.loads(raw)
    row = (await db.execute(text(
        "SELECT sales_order_id::text AS o, dc_no, supply_date::text AS supply FROM complaint "
        "WHERE complaint_no::text = :n"), {"n": out["complaint_no"]})).one()
    assert (row.o, row.dc_no, row.supply) == (mine, "DC-1", "2026-11-20")


async def test_a_website_complaint_cannot_be_approved_until_returned_and_filled_in(db: AsyncSession) -> None:
    """F-2: approve needs the details; return names an owner the officer then sees."""
    await _portal(db)
    w = await m13._world(db)
    _, _, user = await _farmer(db, w)
    await _as_farmer(db, user)
    raw = (await db.execute(text("SELECT portal_complaint_raise(NULL, 'Pipes split')"))).scalar_one()
    await m13._as_owner(db)
    no = (raw if isinstance(raw, dict) else json.loads(raw))["complaint_no"]
    cid = str((await db.execute(text("SELECT id FROM complaint WHERE complaint_no::text = :n"), {"n": no})).scalar_one())
    check = ("SELECT complaint_check(CAST(:c AS uuid), :d, 'Please add the lines', NULL, "
             "CAST(:o AS uuid), NULL)")
    await m13._as(db, w.dm)
    assert await _sqlstate(db, check, {"c": cid, "d": "approve", "o": w.officer}) == "CMPMS"
    await m13._as_owner(db)

    await m13._as(db, w.officer)
    hidden = (await db.execute(text("SELECT count(*) FROM complaint WHERE id = CAST(:c AS uuid)"), {"c": cid})).scalar_one()
    await m13._as_owner(db)
    assert hidden == 0, "no owner yet: the officer cannot see it"

    await m13._as(db, w.dm)
    await db.execute(text(check), {"c": cid, "d": "return", "o": w.officer})
    await m13._as_owner(db)
    row = (await db.execute(text("SELECT status::text, owner_user_id::text FROM complaint WHERE id = CAST(:c AS uuid)"),
                            {"c": cid})).one()
    assert tuple(row) == ("draft", w.officer)
    await m13._as(db, w.officer)
    seen = (await db.execute(text("SELECT count(*) FROM complaint WHERE id = CAST(:c AS uuid)"), {"c": cid})).scalar_one()
    await m13._as_owner(db)
    assert seen == 1, "the named owner fills it in"


async def test_an_owner_on_a_return_only_when_there_is_none(db: AsyncSession) -> None:
    await _portal(db)
    w = await m13._world(db)
    _, _, user = await _farmer(db, w)
    await _as_farmer(db, user)
    raw = (await db.execute(text("SELECT portal_complaint_raise(NULL, 'Leak')"))).scalar_one()
    await m13._as_owner(db)
    no = (raw if isinstance(raw, dict) else json.loads(raw))["complaint_no"]
    await db.execute(text("UPDATE complaint SET owner_user_id = CAST(:o AS uuid) WHERE complaint_no::text = :n"),
                     {"o": w.officer, "n": no})
    cid = str((await db.execute(text("SELECT id FROM complaint WHERE complaint_no::text = :n"), {"n": no})).scalar_one())
    await m13._as(db, w.dm)
    state = await _sqlstate(db, "SELECT complaint_check(CAST(:c AS uuid), 'return', 'x', NULL, CAST(:o AS uuid), NULL)",
                            {"c": cid, "o": w.dm})
    await m13._as_owner(db)
    assert state == "CMPBD"


async def test_a_deactivated_farmer_gets_no_website_code(db: AsyncSession) -> None:
    await _portal(db)
    m = _number()
    await db.execute(text("SELECT website_consumer_create(:m)"), {"m": m})
    await db.execute(text("UPDATE app_user SET is_active = false WHERE mobile = :m AND user_type = 'consumer'"),
                     {"m": m})
    assert await _issue(db, m) is None


async def test_the_daily_caps_on_complaints_and_feedback(db: AsyncSession) -> None:
    await _portal(db)
    w = await m13._world(db)
    _, _, user = await _farmer(db, w)
    await db.execute(text("UPDATE app_setting SET value = to_jsonb(1) "
                          "WHERE key IN ('portal_complaints_per_day', 'portal_feedback_per_day')"))
    await _as_farmer(db, user)
    await db.execute(text("SELECT portal_complaint_raise(NULL, 'one')"))
    await db.execute(text("SELECT portal_feedback(5, 'one')"))
    assert await _sqlstate(db, "SELECT portal_complaint_raise(NULL, 'two')", {}) == "PRTMN"
    assert await _sqlstate(db, "SELECT portal_feedback(4, 'two')", {}) == "PRTMN"
    await m13._as_owner(db)


async def test_the_cap_answers_capped(db: AsyncSession) -> None:
    await _portal(db)
    await db.execute(text("UPDATE app_setting SET value = to_jsonb(0) WHERE key = 'website_otp_hourly_cap'"))
    assert await _issue(db, _number()) == "capped"
