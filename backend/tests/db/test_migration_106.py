"""Migration 106 (FS-109): quotations with a dealer as the buyer, and the employees
who look after a partner. Every test runs in the `db` fixture's transaction and is
rolled back. Behaviour over the API is in tests/api/test_dealer_quotations.py and
tests/api/test_partner_employees.py."""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz import activity
from tests.db.conftest import Fixtures, make_partner_user, make_staff
from tests.db.test_migration_012 import _as, _as_owner, _grant, _lead, _quotation, _refused
from tests.db.test_migration_076 import _block, _chain, _send

pytestmark = [pytest.mark.db, pytest.mark.rls]


async def _dealer_buys(db: AsyncSession, ids: Fixtures, territory: str | None = None) -> str:
    """A draft made on a lead, then turned into the dealer's own purchase."""
    q = await _quotation(db, ids, await _lead(db, ids))
    await db.execute(text(
        "UPDATE quotation SET lead_id = NULL, partner_id = CAST(:p AS uuid), "
        "territory_id = COALESCE(CAST(:t AS uuid), territory_id) WHERE id = CAST(:q AS uuid)"),
        {"p": ids.dealer_id, "t": territory, "q": q})
    return q


async def test_a_quotation_keeps_a_lead_or_a_partner_and_a_dealers_is_commercial_or_industrial(
        db: AsyncSession, ids: Fixtures) -> None:
    q = await _dealer_buys(db, ids)
    message = await _refused(db, "UPDATE quotation SET partner_id = NULL WHERE id = CAST(:q AS uuid)",
                             {"q": q}, "23514")
    assert "ck_quotation_buyer" in message
    message = await _refused(db, "UPDATE quotation SET sales_type = 'marketing' WHERE id = CAST(:q AS uuid)",
                             {"q": q}, "23514")
    assert "ck_quotation_partner_buyer_type" in message
    await db.execute(text("UPDATE quotation SET sales_type = 'industrial' WHERE id = CAST(:q AS uuid)"),
                     {"q": q})


async def test_a_quotation_event_needs_no_lead_and_the_check_matches_its_generator(
        db: AsyncSession, ids: Fixtures) -> None:
    q = await _dealer_buys(db, ids)
    await db.execute(text(
        "INSERT INTO activity_event (entity_type, entity_id, lead_id, kind, payload) "
        "VALUES ('quotation', CAST(:q AS uuid), NULL, 'quotation.created', '{}')"), {"q": q})
    assert "quotation" not in activity.ENTITY_REFS
    assert "quotation" in activity.ENTITY_BY_ID
    live = (await db.execute(text(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conname = 'ck_activity_event_reference'"))).scalar_one()
    assert "'quotation'" not in live


async def test_the_print_block_names_the_dealer_once_and_places_it_by_its_own_territory(
        db: AsyncSession, ids: Fixtures) -> None:
    chain = await _chain(db, ids)
    q = await _dealer_buys(db, ids, chain["district"])
    got = await _block(db, q)
    assert got["partner_buyer"] is True
    assert got["dealer_name"] is None and got["dealer_mobile"] is None
    district, state = (await db.execute(text(
        "SELECT (SELECT name FROM territory WHERE id = CAST(:d AS uuid)), "
        "(SELECT name FROM territory WHERE id = CAST(:s AS uuid))"),
        {"d": chain["district"], "s": chain["state"]})).one()
    assert got["district"] == district and got["state"] == state

    # a lead's quotation is unchanged: its dealer prints, partner_buyer is false
    await _as_owner(db)
    lead_q = await _quotation(db, ids, await _lead(db, ids))
    await db.execute(text("UPDATE quotation SET partner_id = CAST(:p AS uuid) WHERE id = CAST(:q AS uuid)"),
                     {"p": ids.dealer_id, "q": lead_q})
    got = await _block(db, lead_q)
    assert got["partner_buyer"] is False and got["dealer_name"] == "Demo Dealer"


async def test_lead_stage_from_quotation_moves_nothing_for_a_dealers_purchase(
        db: AsyncSession, ids: Fixtures) -> None:
    q = await _dealer_buys(db, ids)
    await _send(db, q)
    staff = str(await make_staff(db, ids, email=f"s106-{uuid.uuid4().hex[:8]}@polysil.test"))
    await _grant(db, ids.staff_role_id, "quotations", ["view", "edit"], "global")
    await _as(db, staff)
    assert (await db.execute(text("SELECT lead_stage_from_quotation(CAST(:q AS uuid), 'quoted')"),
                             {"q": q})).scalar_one() is None


async def test_partner_employee_is_written_only_through_its_definer(
        db: AsyncSession, ids: Fixtures) -> None:
    editor = str(await make_staff(db, ids, email=f"e106-{uuid.uuid4().hex[:8]}@polysil.test"))
    officer = str(await make_staff(db, ids, email=f"o106-{uuid.uuid4().hex[:8]}@polysil.test"))
    dealer_user = await make_partner_user(db, ids, mobile="9197" + f"{uuid.uuid4().int % 10**8:08d}")
    await _grant(db, ids.staff_role_id, "partners", ["view", "edit"], "global")

    await _as(db, editor)
    await _refused(db, "INSERT INTO partner_employee (partner_id, user_id, started_by) "
                       "VALUES (CAST(:p AS uuid), CAST(:u AS uuid), CAST(:u AS uuid))",
                   {"p": ids.dealer_id, "u": officer}, "42501")
    got = (await db.execute(text(
        "SELECT added, removed FROM partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))"),
        {"p": ids.dealer_id, "u": [officer]})).one()
    assert [str(x) for x in got.added] == [officer] and got.removed == []
    # the same set again changes nothing
    got = (await db.execute(text(
        "SELECT added, removed FROM partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))"),
        {"p": ids.dealer_id, "u": [officer, officer]})).one()
    assert got.added == [] and got.removed == []
    listed = (await db.execute(text(
        "SELECT user_id, is_active FROM partner_employee_list(CAST(:p AS uuid[]))"),
        {"p": [ids.dealer_id]})).all()
    assert [(str(r.user_id), r.is_active) for r in listed] == [(officer, True)]

    # a partner's user is not staff; eleven ids are too many
    message = await _refused(db, "SELECT partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))",
                             {"p": ids.dealer_id, "u": [dealer_user]}, "22023")
    assert "not an active staff user" in message
    message = await _refused(db, "SELECT partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))",
                             {"p": ids.dealer_id, "u": [str(uuid.uuid4()) for _ in range(11)]},
                             "22023")
    assert "at most 10" in message

    # removing ends the link, never deletes it
    await db.execute(text("SELECT partner_employees_set(CAST(:p AS uuid), '{}'::uuid[])"),
                     {"p": ids.dealer_id})
    await _as_owner(db)
    ended = (await db.execute(text(
        "SELECT count(*) FROM partner_employee WHERE partner_id = CAST(:p AS uuid) "
        "AND user_id = CAST(:u AS uuid) AND ended_at IS NOT NULL AND ended_by = CAST(:e AS uuid)"),
        {"p": ids.dealer_id, "u": officer, "e": editor})).scalar_one()
    assert ended == 1


async def test_a_switched_off_employee_stays_but_cannot_be_added(
        db: AsyncSession, ids: Fixtures) -> None:
    editor = str(await make_staff(db, ids, email=f"e106-{uuid.uuid4().hex[:8]}@polysil.test"))
    kept = str(await make_staff(db, ids, email=f"k106-{uuid.uuid4().hex[:8]}@polysil.test"))
    gone = str(await make_staff(db, ids, email=f"g106-{uuid.uuid4().hex[:8]}@polysil.test",
                                is_active=False))
    await _grant(db, ids.staff_role_id, "partners", ["view", "edit"], "global")
    await _as(db, editor)
    await db.execute(text("SELECT partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))"),
                     {"p": ids.dealer_id, "u": [kept]})
    await _as_owner(db)
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = CAST(:u AS uuid)"),
                     {"u": kept})
    await _as(db, editor)
    # EC-4: the leaver already on the list does not block the save
    await db.execute(text("SELECT partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))"),
                     {"p": ids.dealer_id, "u": [kept, editor]})
    listed = {str(r.user_id): r.is_active for r in (await db.execute(text(
        "SELECT user_id, is_active FROM partner_employee_list(CAST(:p AS uuid[]))"),
        {"p": [ids.dealer_id]})).all()}
    assert listed == {kept: False, editor: True}
    await _refused(db, "SELECT partner_employees_set(CAST(:p AS uuid), CAST(:u AS uuid[]))",
                   {"p": ids.dealer_id, "u": [kept, editor, gone]}, "22023")


async def test_a_partner_login_cannot_set_the_list(db: AsyncSession, ids: Fixtures) -> None:
    dealer_user = await make_partner_user(db, ids, mobile="9197" + f"{uuid.uuid4().int % 10**8:08d}")
    await _as(db, dealer_user)
    await _refused(db, "SELECT partner_employees_set(CAST(:p AS uuid), '{}'::uuid[])",
                   {"p": ids.dealer_id}, "42501")


async def _outside(db: AsyncSession, ids: Fixtures) -> str:
    """A distributor in a district of its own, outside the fixture office's area."""
    far = (await db.execute(text(
        "INSERT INTO territory (level, name) VALUES ('district', :n) RETURNING id"),
        {"n": ids.unique("far")})).scalar_one()
    return str((await db.execute(text(
        "INSERT INTO channel_partner (partner_type, code, name, territory_id, price_tier) "
        "VALUES ('distributor', :c, 'Far Distributor', :t, 'distributor') RETURNING id"),
        {"c": ids.unique("FAR"), "t": far})).scalar_one())


async def test_nobody_reads_or_sets_the_list_of_a_partner_outside_their_area(
        db: AsyncSession, ids: Fixtures) -> None:
    """Code review F-2: the negative cases, at office scope, not global."""
    editor = str(await make_staff(db, ids, email=f"e106-{uuid.uuid4().hex[:8]}@polysil.test"))
    officer = str(await make_staff(db, ids, email=f"o106-{uuid.uuid4().hex[:8]}@polysil.test"))
    dealer_user = str(await make_partner_user(db, ids, mobile="9197" + f"{uuid.uuid4().int % 10**8:08d}"))
    far = await _outside(db, ids)
    for partner in (far, ids.dealer_id):
        await db.execute(text("INSERT INTO partner_employee (partner_id, user_id, started_by) "
                              "VALUES (CAST(:p AS uuid), CAST(:u AS uuid), CAST(:u AS uuid))"),
                         {"p": partner, "u": officer})
    await _grant(db, ids.staff_role_id, "partners", ["view", "edit"], "org_subtree")

    await _as(db, editor)
    assert (await db.execute(text(
        "SELECT count(*) FROM partner_employee WHERE partner_id = CAST(:p AS uuid)"),
        {"p": far})).scalar_one() == 0
    listed = (await db.execute(text(
        "SELECT partner_id FROM partner_employee_list(CAST(:p AS uuid[]))"),
        {"p": [far, ids.dealer_id]})).scalars().all()
    assert [str(x) for x in listed] == [str(ids.dealer_id)]
    await _refused(db, "SELECT partner_employees_set(CAST(:p AS uuid), '{}'::uuid[])",
                   {"p": far}, "42501")
    # B8: the dealer's own login reads its own list, not another partner's
    await _as(db, dealer_user)
    listed = (await db.execute(text(
        "SELECT partner_id FROM partner_employee_list(CAST(:p AS uuid[]))"),
        {"p": [far, ids.dealer_id]})).scalars().all()
    assert [str(x) for x in listed] == [str(ids.dealer_id)]


async def test_quotation_buyer_open_answers_only_for_a_visible_quotation(
        db: AsyncSession, ids: Fixtures) -> None:
    q = await _dealer_buys(db, ids)
    lead_q = await _quotation(db, ids, await _lead(db, ids))
    stranger = str(await make_staff(db, ids, email=f"x106-{uuid.uuid4().hex[:8]}@polysil.test"))
    await _as(db, stranger)   # no quotations permission
    assert (await db.execute(text("SELECT quotation_buyer_open(CAST(:q AS uuid))"),
                             {"q": q})).scalar_one() is None
    await _as_owner(db)
    await _grant(db, ids.staff_role_id, "quotations", ["view"], "global")
    await _as(db, stranger)
    assert (await db.execute(text("SELECT quotation_buyer_open(CAST(:q AS uuid))"),
                             {"q": q})).scalar_one() is True
    assert (await db.execute(text("SELECT quotation_buyer_open(CAST(:q AS uuid))"),
                             {"q": lead_q})).scalar_one() is True
    await _as_owner(db)
    await db.execute(text("UPDATE channel_partner SET is_active = false WHERE id = CAST(:p AS uuid)"),
                     {"p": ids.dealer_id})
    await _as(db, stranger)
    assert (await db.execute(text("SELECT quotation_buyer_open(CAST(:q AS uuid))"),
                             {"q": q})).scalar_one() is False
