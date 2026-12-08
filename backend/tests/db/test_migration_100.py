"""Migration 100 (FS-099): reports_to_user_id, its guard, and the lock it takes.

Each test builds a small office tree (a state office over two district offices)
and people with the seeded roles, in the `db` fixture's transaction, rolled back.
The approval and complaint walks are proved end to end in tests/api/test_reports_to.py.
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = [pytest.mark.db, pytest.mark.rls]


@dataclass
class Tree:
    state: str
    district: str
    other: str
    people: dict[str, str]


async def _office(db: AsyncSession, level: int, parent: str | None) -> str:
    return str((await db.execute(text(
        "INSERT INTO org_unit (name, role_level, parent_id) VALUES (:n, :l, CAST(:p AS uuid)) RETURNING id"),
        {"n": f"rt_{uuid.uuid4().hex[:8]}", "l": level, "p": parent})).scalar_one())


async def _person(db: AsyncSession, role: str, office: str, manager: str | None = None) -> str:
    return str((await db.execute(text(
        "INSERT INTO app_user (user_type, email, full_name, role_id, org_unit_id, reports_to_user_id) "
        "SELECT 'staff', :e, :n, r.id, CAST(:o AS uuid), CAST(:m AS uuid) FROM role r WHERE r.code = :c RETURNING id"),
        {"e": f"rt_{uuid.uuid4().hex[:10]}@polysil.in", "n": f"{role.replace('_', ' ').title()} {uuid.uuid4().hex[:4]}",
         "c": role, "o": office, "m": manager})).scalar_one())


@pytest_asyncio.fixture
async def tree(db: AsyncSession) -> Tree:
    state = await _office(db, 3, None)
    district = await _office(db, 2, state)
    other = await _office(db, 2, state)
    p: dict[str, str] = {}
    p["sm"] = await _person(db, "state_manager", state)
    p["dm"] = await _person(db, "district_manager", district, p["sm"])
    p["dm_other"] = await _person(db, "district_manager", other)
    p["fo"] = await _person(db, "field_officer", district, p["dm"])
    p["qc"] = await _person(db, "qc_manager", state)
    return Tree(state, district, other, p)


async def _refused(db: AsyncSession, stmt: str, state: str, **params: object) -> str:
    async with db.begin_nested() as sp:
        with pytest.raises(DBAPIError) as err:
            await db.execute(text(stmt), params)
        await sp.rollback()
    assert getattr(err.value.orig, "sqlstate", None) == state, err.value
    return str(err.value)


_POINT = "UPDATE app_user SET reports_to_user_id = CAST(:m AS uuid) WHERE id = CAST(:p AS uuid)"


async def test_the_column_its_checks_index_and_foreign_key(db: AsyncSession) -> None:
    fk = (await db.execute(text(
        "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_attribute a "
        "ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
        "WHERE c.conrelid = 'app_user'::regclass AND c.contype = 'f' AND a.attname = 'reports_to_user_id'"))).scalar_one()
    assert "ON DELETE SET NULL" in fk, "C-11: hard deletes in tests and scripts"
    names = {n for (n,) in (await db.execute(text(
        "SELECT conname FROM pg_constraint WHERE conrelid = 'app_user'::regclass AND conname LIKE 'ck_app_user_reports_to%'"))).all()}
    assert names == {"ck_app_user_reports_to_self", "ck_app_user_reports_to_staff"}
    assert (await db.execute(text("SELECT 1 FROM pg_indexes WHERE indexname = 'ix_app_user_reports_to'"))).first()


@pytest.mark.parametrize(("who", "manager", "says"), [
    ("dm", "dm_other", "higher level"),
    ("fo", "qc", "functional"),
    ("dm", "fo", "higher level"),
])
async def test_the_guard_refuses_a_pick_that_breaks_rule_two(db: AsyncSession, tree: Tree, who: str,
                                                            manager: str, says: str) -> None:
    got = await _refused(db, _POINT, "USRRT", p=tree.people[who], m=tree.people[manager])
    assert says in got


async def test_a_manager_outside_the_office_line_is_refused(db: AsyncSession, tree: Tree) -> None:
    sm_elsewhere = await _person(db, "state_manager", await _office(db, 3, None))
    got = await _refused(db, _POINT, "USRRT", p=tree.people["dm"], m=sm_elsewhere)
    assert "office" in got




async def test_themselves_and_partner_users_are_refused_by_the_checks(db: AsyncSession, tree: Tree) -> None:
    # the guard answers first, with the reason; ck_app_user_reports_to_self is the floor
    assert "themselves" in await _refused(db, _POINT, "USRRT", p=tree.people["dm"], m=tree.people["dm"])
    got = await _refused(db, "UPDATE app_user SET user_type = 'partner_user' WHERE id = CAST(:p AS uuid)", "23514",
                         p=tree.people["fo"])
    assert "reports_to" in got or "partner" in got or "check" in got.lower()


async def test_an_inactive_manager_is_refused_as_a_new_pick_only(db: AsyncSession, tree: Tree) -> None:
    """EC-5: a name fix, the same manager resent, and a reactivation all save."""
    sm2 = await _person(db, "state_manager", tree.state)
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = ANY(CAST(:i AS uuid[]))"),
                     {"i": [sm2, tree.people["sm"]]})
    assert "not an active" in await _refused(db, _POINT, "USRRT", p=tree.people["dm"], m=sm2)
    await db.execute(text("UPDATE app_user SET full_name = 'Renamed Dm', reports_to_user_id = reports_to_user_id, "
                          "role_id = role_id WHERE id = CAST(:p AS uuid)"), {"p": tree.people["dm"]})
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": tree.people["dm"]})
    await db.execute(text("UPDATE app_user SET is_active = true WHERE id = CAST(:p AS uuid)"), {"p": tree.people["dm"]})


async def test_a_move_that_breaks_a_line_below_is_refused(db: AsyncSession, tree: Tree) -> None:
    """Rule 3: the DM's office moves away from the FO, or the DM is demoted."""
    got = await _refused(db, "UPDATE app_user SET org_unit_id = CAST(:o AS uuid) WHERE id = CAST(:p AS uuid)", "USRRB",
                         o=tree.other, p=tree.people["dm"])
    assert "reports to this person" in got
    await _refused(db, "UPDATE app_user SET role_id = (SELECT id FROM role WHERE code = 'field_officer') "
                   "WHERE id = CAST(:p AS uuid)", "USRRB", p=tree.people["dm"])


async def test_an_inactive_dependent_counts_and_a_deleted_one_does_not(db: AsyncSession, tree: Tree) -> None:
    """EC-6."""
    move = "UPDATE app_user SET org_unit_id = CAST(:o AS uuid) WHERE id = CAST(:p AS uuid)"
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": tree.people["fo"]})
    await _refused(db, move, "USRRB", o=tree.other, p=tree.people["dm"])
    await db.execute(text("UPDATE app_user SET deleted_at = now() WHERE id = CAST(:p AS uuid)"), {"p": tree.people["fo"]})
    await db.execute(text(move), {"o": tree.other, "p": tree.people["dm"]})


async def test_the_chain_reads_up_past_inactive_people(db: AsyncSession, tree: Tree) -> None:
    await db.execute(text("UPDATE app_user SET is_active = false WHERE id = CAST(:p AS uuid)"), {"p": tree.people["dm"]})
    rows = (await db.execute(text("SELECT user_id, usable, depth FROM reports_chain(CAST(:p AS uuid))"),
                             {"p": tree.people["fo"]})).all()
    assert [(str(r.user_id), r.usable, r.depth) for r in rows] == [
        (tree.people["dm"], False, 1), (tree.people["sm"], True, 2)]


async def test_no_new_function_is_executable_by_public(db: AsyncSession) -> None:
    """C-4: only the service's wrappers are granted, and only to app_role."""
    rows = (await db.execute(text(
        "SELECT p.proname, has_function_privilege('public', p.oid, 'EXECUTE') AS pub, "
        "has_function_privilege('app_role', p.oid, 'EXECUTE') AS app "
        "FROM pg_proc p WHERE p.proname IN ('reports_chain', 'reports_to_rule', 'reports_to_check', "
        "'reports_to_breaks', 'approval_step_target', 'complaint_check_target', 'approval_waiting_person', "
        "'complaint_waiting_checker', 'user_reports_to', 'reports_to_choices', 'approval_refusal_for', "
        "'approval_step_stalled_for', 'app_user_reports_to_guard')"))).all()
    assert len(rows) == 13
    assert not [r.proname for r in rows if r.pub]
    granted = {r.proname for r in rows if r.app}
    assert granted == {"reports_to_check", "reports_to_breaks", "approval_waiting_person",
                       "complaint_waiting_checker", "user_reports_to", "reports_to_choices"}


async def test_a_deactivation_takes_no_line_lock(sessions: Callable[[], AsyncSession]) -> None:
    """Plan review B-1: handover, delete and the cascade lock the row and then
    deactivate. With lock 14 held elsewhere, the deactivation must still go through."""
    holder, other = sessions(), sessions()
    setup = sessions()
    try:
        state = await _office(setup, 3, None)
        sm = await _person(setup, "state_manager", state)
        dm = await _person(setup, "district_manager", state, sm)
        await setup.commit()
        await holder.execute(text("SELECT pg_advisory_xact_lock(14, 0)"))
        await other.execute(text("SET LOCAL lock_timeout = '3s'"))
        await asyncio.wait_for(other.execute(text(
            "UPDATE app_user SET is_active = false WHERE id = ANY(CAST(:i AS uuid[]))"), {"i": [dm, sm]}), 10)
        await other.rollback()
        await holder.rollback()
    finally:
        await other.rollback()
        await holder.rollback()
        await setup.execute(text("DELETE FROM app_user WHERE id = ANY(CAST(:i AS uuid[]))"), {"i": [dm, sm]})
        await setup.execute(text("DELETE FROM org_unit WHERE id = CAST(:o AS uuid)"), {"o": state})
        await setup.commit()
        for s in (holder, other, setup):
            await s.close()


async def test_a_partner_user_never_has_a_manager(db: AsyncSession, tree: Tree) -> None:
    """Code review F-3: a valid partner user, so only the staff-only CHECK can refuse it."""
    partner = (await db.execute(text(
        "SELECT cp.id FROM channel_partner cp WHERE cp.partner_type = 'dealer' AND cp.deleted_at IS NULL "
        "AND cp.is_active LIMIT 1"))).scalar_one()
    got = await _refused(db, "INSERT INTO app_user (user_type, mobile, full_name, role_id, partner_id, reports_to_user_id) "
                         "SELECT 'partner_user', :m, 'Dealer Person', r.id, CAST(:p AS uuid), CAST(:s AS uuid) "
                         "FROM role r WHERE r.code = 'dealer'", "23514",
                         m="9198" + f"{uuid.uuid4().int % 10**8:08d}", p=str(partner), s=tree.people["sm"])
    assert "ck_app_user_reports_to_staff" in got


async def _two_people(sessions: Callable[[], AsyncSession]) -> tuple[AsyncSession, str, str, str]:
    setup = sessions()
    state = await _office(setup, 3, None)
    sm = await _person(setup, "state_manager", state)
    dm = await _person(setup, "district_manager", state)
    await setup.commit()
    return setup, state, sm, dm


async def _drop(setup: AsyncSession, state: str, people: list[str]) -> None:
    await setup.execute(text("UPDATE app_user SET reports_to_user_id = NULL WHERE id = ANY(CAST(:i AS uuid[]))"), {"i": people})
    await setup.execute(text("DELETE FROM app_user WHERE id = ANY(CAST(:i AS uuid[]))"), {"i": people})
    await setup.execute(text("DELETE FROM org_unit WHERE id = CAST(:o AS uuid)"), {"o": state})
    await setup.commit()
    await setup.close()


async def test_the_pair_lock_keeps_a_handover_and_a_pick_apart(sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-2: a handover locks both people FOR UPDATE in id order. A pick
    locks the person and the manager the same way, so it waits rather than holding
    one of them: the handover then takes its second lock at once."""
    setup, state, sm, dm = await _two_people(sessions)
    low, high = sorted([sm, dm])
    handover, pick = sessions(), sessions()
    try:
        await handover.execute(text("SELECT 1 FROM app_user WHERE id = CAST(:i AS uuid) FOR UPDATE"), {"i": low})

        async def point() -> None:
            await pick.execute(text("SELECT pg_advisory_xact_lock(14, 0)"))
            await pick.execute(text("SELECT reports_to_lock_pair(CAST(:p AS uuid), CAST(:m AS uuid))"), {"p": dm, "m": sm})
            await pick.execute(text("UPDATE app_user SET reports_to_user_id = CAST(:m AS uuid) WHERE id = CAST(:p AS uuid)"),
                               {"p": dm, "m": sm})

        task = asyncio.create_task(point())
        await asyncio.sleep(1)
        assert not task.done(), "the pick waits on the first lock"
        await handover.execute(text("SET LOCAL lock_timeout = '3s'"))
        await handover.execute(text("SELECT 1 FROM app_user WHERE id = CAST(:i AS uuid) FOR UPDATE"), {"i": high})
        await handover.commit()
        await asyncio.wait_for(task, 15)
        await pick.commit()
    finally:
        await handover.rollback()
        await pick.rollback()
        await handover.close()
        await pick.close()
        await _drop(setup, state, [dm, sm])


async def test_lock_14_makes_a_pick_see_a_demotion_that_won_the_race(sessions: Callable[[], AsyncSession]) -> None:
    """Code review F-4 and EC-7: the demotion holds lock 14; the pick waits for it and
    then reads the manager as a Field Officer, so it is refused."""
    setup, state, sm, dm = await _two_people(sessions)
    demote, pick = sessions(), sessions()
    try:
        await demote.execute(text("UPDATE app_user SET role_id = (SELECT id FROM role WHERE code = 'field_officer') "
                                  "WHERE id = CAST(:i AS uuid)"), {"i": sm})
        task = asyncio.create_task(pick.execute(text(
            "UPDATE app_user SET reports_to_user_id = CAST(:m AS uuid) WHERE id = CAST(:p AS uuid)"), {"p": dm, "m": sm}))
        await asyncio.sleep(1)
        assert not task.done(), "the pick waits on lock 14"
        await demote.commit()
        with pytest.raises(DBAPIError) as err:
            await asyncio.wait_for(task, 15)
        assert getattr(err.value.orig, "sqlstate", None) == "USRRT", err.value
    finally:
        await demote.rollback()
        await pick.rollback()
        await demote.close()
        await pick.close()
        await _drop(setup, state, [dm, sm])
