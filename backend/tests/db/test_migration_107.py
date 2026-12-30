"""Migration 107 (FS-110 Part B): the staff named on a dealer reach it from any area,
only they quote and order for it, and only admin changes the list. Every test runs in
the `db` fixture's transaction and is rolled back. API behaviour is in
tests/api/test_dealer_employee_reach.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db.conftest import Fixtures, make_partner_user, make_staff
from tests.db.test_migration_012 import _as, _as_owner, _grant, _lead, _quotation, _refused
from tests.db.test_migration_106 import _outside

pytestmark = [pytest.mark.db, pytest.mark.rls]


def _email(tag: str) -> str:
    return f"{tag}-{uuid.uuid4().hex[:8]}@polysil.test"


async def _name(db: AsyncSession, partner: str, user: str) -> None:
    await db.execute(text("INSERT INTO partner_employee (partner_id, user_id, started_by) "
                          "VALUES (CAST(:p AS uuid), CAST(:u AS uuid), CAST(:u AS uuid))"),
                     {"p": partner, "u": user})


async def _far_documents(db: AsyncSession, ids: Fixtures, far: str) -> tuple[str, str]:
    """A lead assigned to the far dealer, owned by nobody the test signs in as, and a
    quotation on it priced for that dealer. Made as the owner."""
    lead = await _lead(db, ids)
    await db.execute(text("UPDATE lead SET assigned_partner_id = CAST(:p AS uuid) WHERE id = CAST(:l AS uuid)"),
                     {"p": far, "l": lead})
    q = await _quotation(db, ids, lead)
    await db.execute(text("UPDATE quotation SET partner_id = CAST(:p AS uuid) WHERE id = CAST(:q AS uuid)"),
                     {"p": far, "q": q})
    return lead, q


async def _counts(db: AsyncSession, far: str, lead: str, q: str) -> tuple[int, int, int, bool, bool, bool]:
    row = (await db.execute(text(
        "SELECT (SELECT count(*) FROM channel_partner WHERE id = CAST(:p AS uuid)), "
        "(SELECT count(*) FROM lead WHERE id = CAST(:l AS uuid)), "
        "(SELECT count(*) FROM quotation WHERE id = CAST(:q AS uuid)), "
        "partner_visible_to_caller(CAST(:p AS uuid)), lead_visible(CAST(:l AS uuid)), "
        "quotation_visible(CAST(:q AS uuid))"), {"p": far, "l": lead, "q": q})).one()
    return int(row[0]), int(row[1]), int(row[2]), bool(row[3]), bool(row[4]), bool(row[5])


async def _own_scope(db: AsyncSession, ids: Fixtures) -> None:
    await _grant(db, ids.staff_role_id, "partners", ["view"], "org_subtree")
    await _grant(db, ids.staff_role_id, "leads", ["view", "edit"], "own")
    await _grant(db, ids.staff_role_id, "quotations", ["view", "create", "edit"], "own")


async def test_a_named_employee_reaches_a_far_dealer_and_its_documents_and_no_one_else_does(
        db: AsyncSession, ids: Fixtures) -> None:
    named = str(await make_staff(db, ids, email=_email("n107")))
    stranger = str(await make_staff(db, ids, email=_email("s107")))
    far = await _outside(db, ids)
    lead, q = await _far_documents(db, ids, far)
    await _name(db, far, named)
    await _own_scope(db, ids)

    await _as(db, named)
    assert await _counts(db, far, lead, q) == (1, 1, 1, True, True, True)
    await _as(db, stranger)
    assert await _counts(db, far, lead, q) == (0, 0, 0, False, False, False)


async def test_an_ended_link_or_a_switched_off_employee_reaches_nothing(
        db: AsyncSession, ids: Fixtures) -> None:
    named = str(await make_staff(db, ids, email=_email("e107")))
    far = await _outside(db, ids)
    lead, q = await _far_documents(db, ids, far)
    await _name(db, far, named)
    await _own_scope(db, ids)
    await db.execute(text("UPDATE partner_employee SET ended_at = now(), ended_by = CAST(:u AS uuid) "
                          "WHERE user_id = CAST(:u AS uuid)"), {"u": named})
    await _as(db, named)
    assert await _counts(db, far, lead, q) == (0, 0, 0, False, False, False)


async def test_a_dealer_login_named_by_hand_still_reaches_nothing(
        db: AsyncSession, ids: Fixtures) -> None:
    """Delta review R3: the helper answers for active staff only."""
    login = str(await make_partner_user(db, ids, mobile="9197" + f"{uuid.uuid4().int % 10**8:08d}"))
    far = await _outside(db, ids)
    await _name(db, far, login)
    await _as(db, login)
    assert (await db.execute(text("SELECT count(*) FROM app_looked_after_partners()"))).scalar_one() == 0


async def test_the_dealer_row_is_read_only_and_contact_edits_go_through_the_definer(
        db: AsyncSession, ids: Fixtures) -> None:
    named = str(await make_staff(db, ids, email=_email("c107")))
    stranger = str(await make_staff(db, ids, email=_email("x107")))
    far = await _outside(db, ids)
    await _name(db, far, named)
    await _grant(db, ids.staff_role_id, "partners", ["view", "edit", "delete"], "org_subtree")

    await _as(db, named)
    moved = (await db.execute(text(
        "UPDATE channel_partner SET price_tier = 'dealer' WHERE id = CAST(:p AS uuid) RETURNING id"),
        {"p": far})).all()
    assert moved == [], "EC-13: the tier is not a named employee's to change"
    gone = (await db.execute(text(
        "UPDATE channel_partner SET deleted_at = now() WHERE id = CAST(:p AS uuid) RETURNING id"),
        {"p": far})).all()
    assert gone == []
    assert (await db.execute(text(
        "SELECT partner_contact_update(CAST(:p AS uuid), ARRAY['mobile', 'address'], NULL, "
        "'919800000077', NULL, 'Station Road')"), {"p": far})).scalar_one() is True
    await _refused(db, "SELECT partner_contact_update(CAST(:p AS uuid), ARRAY['price_tier'], NULL, NULL, NULL, NULL)",
                   {"p": far}, "22023")
    await _as(db, stranger)
    await _refused(db, "SELECT partner_contact_update(CAST(:p AS uuid), ARRAY['mobile'], NULL, '919800000078', NULL, NULL)",
                   {"p": far}, "42501")
    await _as_owner(db)
    row = (await db.execute(text("SELECT mobile, address, price_tier::text FROM channel_partner "
                                 "WHERE id = CAST(:p AS uuid)"), {"p": far})).one()
    assert row == ("919800000077", "Station Road", "distributor")


async def test_with_named_staff_only_they_point_a_quotation_at_the_dealer(
        db: AsyncSession, ids: Fixtures) -> None:
    """Rule 5 (60.7, D-3), at the trigger: a re-point by an un-named colleague is
    refused; the named one passes; with nobody active named, anyone in scope does."""
    named = str(await make_staff(db, ids, email=_email("q107")))
    colleague = str(await make_staff(db, ids, email=_email("k107")))
    await _grant(db, ids.staff_role_id, "partners", ["view"], "org_subtree")
    await _grant(db, ids.staff_role_id, "leads", ["view"], "org_subtree")
    await _grant(db, ids.staff_role_id, "quotations", ["view", "create", "edit"], "org_subtree")
    q = await _quotation(db, ids, await _lead(db, ids))
    await _name(db, ids.dealer_id, named)

    repoint = "UPDATE quotation SET partner_id = CAST(:p AS uuid) WHERE id = CAST(:q AS uuid)"
    await _as(db, colleague)
    message = await _refused(db, repoint, {"p": ids.dealer_id, "q": q}, "DLEMP")
    assert "dealer's employees" in message
    await _as(db, named)
    await db.execute(text(repoint), {"p": ids.dealer_id, "q": q})

    # the named one leaves: the dealer is open again (EC-11)
    await _as_owner(db)
    await db.execute(text("UPDATE quotation SET partner_id = NULL WHERE id = CAST(:q AS uuid)"), {"q": q})
    # as someone else: nobody deactivates themselves
    await db.execute(text("SELECT set_config('app.current_user_id', :u, true)"), {"u": colleague})
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = CAST(:u AS uuid)"), {"u": named})
    await _as(db, colleague)
    await db.execute(text(repoint), {"p": ids.dealer_id, "q": q})


async def test_the_lead_dealer_counts_and_a_definer_insert_is_exempt(
        db: AsyncSession, ids: Fixtures) -> None:
    """D-3: a farmer lead assigned to the dealer is the dealer's too. An insert made
    as the owner (inside a definer, such as a complaint replacement) is not checked."""
    named = str(await make_staff(db, ids, email=_email("l107")))
    colleague = str(await make_staff(db, ids, email=_email("m107")))
    await _grant(db, ids.staff_role_id, "leads", ["view"], "org_subtree")
    await _grant(db, ids.staff_role_id, "quotations", ["view", "create", "edit"], "org_subtree")
    dealer_lead = await _lead(db, ids)
    await db.execute(text("UPDATE lead SET assigned_partner_id = CAST(:p AS uuid) WHERE id = CAST(:l AS uuid)"),
                     {"p": ids.dealer_id, "l": dealer_lead})
    other = await _quotation(db, ids, await _lead(db, ids))
    await _name(db, ids.dealer_id, named)
    # the owner's insert passes the trigger
    await _quotation(db, ids, dealer_lead)

    move = "UPDATE quotation SET lead_id = CAST(:l AS uuid) WHERE id = CAST(:q AS uuid)"
    await _as(db, colleague)
    await _refused(db, move, {"l": dealer_lead, "q": other}, "DLEMP")
    await _as(db, named)
    await db.execute(text(move), {"l": dealer_lead, "q": other})


async def test_can_act_answers_global_staff_and_the_dealers_own_login(
        db: AsyncSession, ids: Fixtures) -> None:
    named = str(await make_staff(db, ids, email=_email("g107")))
    colleague = str(await make_staff(db, ids, email=_email("h107")))
    login = str(await make_partner_user(db, ids, mobile="9196" + f"{uuid.uuid4().int % 10**8:08d}"))
    await _name(db, ids.dealer_id, named)
    act = "SELECT partner_employee_can_act(CAST(:p AS uuid), :m)"
    await _grant(db, ids.staff_role_id, "quotations", ["view"], "global")
    await _grant(db, ids.staff_role_id, "sales_orders", ["view"], "org_subtree")
    await _as(db, colleague)
    assert (await db.execute(text(act), {"p": ids.dealer_id, "m": "quotations"})).scalar_one() is True
    assert (await db.execute(text(act), {"p": ids.dealer_id, "m": "sales_orders"})).scalar_one() is False
    assert (await db.execute(text(act), {"p": None, "m": "sales_orders"})).scalar_one() is True
    await _as(db, login)
    assert (await db.execute(text(act), {"p": ids.dealer_id, "m": "sales_orders"})).scalar_one() is True


async def test_only_admin_changes_the_list_and_an_unchanged_save_passes(
        db: AsyncSession, ids: Fixtures) -> None:
    """60.5, EC-14."""
    editor = str(await make_staff(db, ids, email=_email("a107")))
    person = str(await make_staff(db, ids, email=_email("b107")))
    await _name(db, ids.dealer_id, person)
    await _grant(db, ids.staff_role_id, "partners", ["view", "edit"], "org_subtree")
    setter = "SELECT * FROM partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))"
    await _as(db, editor)
    same = (await db.execute(text(setter), {"p": ids.dealer_id, "u": [person]})).one()
    assert list(same.added) == [] and list(same.removed) == []
    message = await _refused(db, setter, {"p": ids.dealer_id, "u": [person, editor]}, "42501")
    assert "employees_admin_only" in message
    await _as_owner(db)
    await db.execute(text("UPDATE role_permission SET scope = 'global' WHERE role_id = CAST(:r AS uuid) "
                          "AND module = 'partners'"), {"r": ids.staff_role_id})
    await _as(db, editor)
    added = (await db.execute(text(setter), {"p": ids.dealer_id, "u": [person, editor]})).one()
    assert [str(x) for x in added.added] == [editor]


async def test_the_reach_is_one_subplan_per_statement_not_a_call_per_row(
        db: AsyncSession, ids: Fixtures) -> None:
    """Rule 8: the set is read once per statement."""
    named = str(await make_staff(db, ids, email=_email("p107")))
    await _grant(db, ids.staff_role_id, "quotations", ["view"], "own")
    await _as(db, named)
    plan = "\n".join(r[0] for r in (await db.execute(text(
        "EXPLAIN (VERBOSE) SELECT id FROM quotation"))).all())
    assert plan.count("app_looked_after_partners()") == 1, plan
    assert "OR (hashed SubPlan" in plan, plan
