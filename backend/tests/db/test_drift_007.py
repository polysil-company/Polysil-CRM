"""The definer bodies migration 007 pasted are what it says they are (ISS-071's
idiom, extended). Three things are held here:

* the visibility guard inside `authz_user_in_scope()` is the generator's text for
  the users module, so the five guarded functions cannot drift from the policies;
* every body 007 creates or replaces is what the live database holds, whitespace
  aside, so a hotfix applied by hand to the database shows up as drift;
* the two pickers that share a candidate's row are VOLATILE: a STABLE body with
  `FOR SHARE` creates cleanly and fails only when called (0A000, executed).
"""

from __future__ import annotations

import re

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.modules import SPECS
from api.authz.policy_sql import guard_sql
from tests.db.migration_grants import _load

pytestmark = pytest.mark.db

_HEAD = re.compile(r"CREATE (?:OR REPLACE )?FUNCTION (\w+)\(")


def _norm(s: str) -> str:
    return " ".join(s.split())


def _body(stmt: str) -> str:
    """The text between the dollar quotes, whichever tag delimits them: the
    migration writes $fn$, pg_get_functiondef() renders $function$."""
    tag = "$fn$" if "$fn$" in stmt else "$function$"
    first = stmt.index(tag) + len(tag)
    last = stmt.rindex(tag)
    return _norm(stmt[first:last])


def _statements() -> dict[str, str]:
    m = _load("007_administration")
    assert m is not None
    out: dict[str, str] = {}
    for stmt in [*m.FUNCTIONS, *m.REPLACED, *m.TRIGGER_FUNCTIONS, m.AUTH_CREATE_SESSION_007]:
        match = _HEAD.search(stmt)
        assert match, stmt[:80]
        out[match.group(1)] = stmt
    # a later migration that replaces a 007 body: the live body is the last one
    m15 = _load("015_public_lead_capture")
    if m15 is not None:
        for stmt in m15._assignee_functions(patched=True):
            match = _HEAD.search(stmt)
            assert match and match.group(1) in out, stmt[:80]
            out[match.group(1)] = stmt
    # 018 extends both to tasks (FS-014); its text is the live one
    m18 = _load("018_tasks_planner")
    if m18 is not None:
        for stmt in m18._after():
            match = _HEAD.search(stmt)
            if match and match.group(1) in out:
                out[match.group(1)] = stmt
    # 028 re-pastes the partners guard, which now reaches up and down (FS-020)
    m28 = _load("028_dealer_area_access")
    if m28 is not None:
        stmt = m28.counts_after().replace("CREATE OR REPLACE FUNCTION", "CREATE FUNCTION", 1)
        match = _HEAD.search(stmt)
        assert match and match.group(1) in out, stmt[:80]
        out[match.group(1)] = stmt
    # 042 patches authz_user_assignable from its live text (FS-037): the same swap
    m42 = _load("042_dealer_tasks")
    if m42 is not None:
        body = out["authz_user_assignable"]
        assert body.count(m42._ASSIGNABLE_OLD) == 1
        out["authz_user_assignable"] = body.replace(m42._ASSIGNABLE_OLD, m42._ASSIGNABLE_NEW)
    # 056 replaces lead_auto_owner: an officer inside a district-only lead's territory (walk F-6)
    m56 = _load("056_walk_fixes")
    if m56 is not None:
        stmt = next(s for s in m56.FUNCTIONS if "FUNCTION lead_auto_owner" in s)
        out["lead_auto_owner"] = stmt.replace("CREATE OR REPLACE FUNCTION", "CREATE FUNCTION", 1)
    # 088 adds the assigned districts (FS-086): the partner counts and the auto owner
    m88 = _load("088_held_districts")
    if m88 is not None:
        out["channel_partner_user_counts"] = out["channel_partner_user_counts"].replace(
            m88.OFFICE, m88.AREA)
        out["lead_auto_owner"] = m88.AUTO_OWNER.replace(
            "CREATE OR REPLACE FUNCTION", "CREATE FUNCTION", 1)
    # 102 patches the code guard and both lock readers from their live text (FS-102)
    m102 = _load("102_deposit_per_state")
    if m102 is not None:
        for name, pairs in (("territory_code_guard", m102.GUARD_PAIRS),
                            ("territory_code_locked", m102.LOCKED_PAIRS),
                            ("territory_codes_locked", m102.LOCKS_PAIRS)):
            body = out[name]
            for old, new in pairs:
                assert body.count(old) == 1, (name, old[:40])
                body = body.replace(old, new)
            out[name] = body
    # 107 (FS-110) widens the pasted partners guard with the looked-after branch,
    # swapping the whole guard in place
    m107 = _load("107_dealer_employee_reach")
    if m107 is not None:
        name = "channel_partner_user_counts"
        assert out[name].count(m107.OLD_GUARD["partners"]) == 1, "107's anchor moved"
        out[name] = out[name].replace(m107.OLD_GUARD["partners"], m107.NEW_GUARD["partners"])
    # 111 counts the open leads per owner, then checks each owner once (ISS-256). It
    # anchors on pg_get_functiondef's text, so the swap here is whitespace aside
    m111 = _load("111_slow_lookups")
    if m111 is not None:
        old, new = next((o, n) for sig, o, n in m111.SWAPS if sig == m111.OPEN_LEADS)
        body = _norm(out["user_open_leads_bulk"])
        assert body.count(_norm(old)) == 1, "111's anchor moved"
        out["user_open_leads_bulk"] = body.replace(_norm(old), _norm(new))
    return out


def test_the_users_guard_inside_authz_user_in_scope_is_the_generators() -> None:
    stmts = _statements()
    assert _norm(guard_sql(SPECS["users"])) in _norm(stmts["authz_user_in_scope"])


def test_the_partners_guard_inside_the_partner_counts_is_the_generators() -> None:
    stmts = _statements()
    assert _norm(guard_sql(SPECS["partners"])) in _norm(stmts["channel_partner_user_counts"])


def test_the_migration_names_twenty_two_bodies() -> None:
    """Thirteen new, five replaced, five trigger functions, and the session minter."""
    assert len(_statements()) == 24


@pytest.mark.parametrize("name", sorted(_statements()))
async def test_the_live_body_is_the_migration_text(db: AsyncSession, name: str) -> None:
    stmt = _statements()[name]
    live = (await db.execute(text(
        "SELECT pg_get_functiondef(p.oid) FROM pg_proc p "
        "JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'public' AND p.proname = :n"), {"n": name})).scalars().all()
    assert len(live) == 1, f"{name}: {len(live)} rows in pg_proc"
    assert _body(live[0]) == _body(stmt)


async def test_volatility_and_definer_flags(db: AsyncSession) -> None:
    rows = dict((await db.execute(text(
        "SELECT proname, CAST(provolatile AS text) || CASE WHEN prosecdef THEN 'd' ELSE 'i' END "
        "FROM pg_proc WHERE proname IN ('authz_user_assignable', 'lead_auto_owner', "
        "'staff_directory', 'app_user_role_family_check', 'app_user_admin_floor', "
        "'org_unit_close_guard', 'territory_code_guard', 'channel_partner_guarded_columns', "
        "'auth_locked_until', 'authz_user_in_scope', 'lead_state_code', "
        "'role_permission_admin_floor')"))).all())
    assert rows == {
        "authz_user_assignable": "vd", "lead_auto_owner": "vd", "staff_directory": "sd",
        "app_user_role_family_check": "vd", "app_user_admin_floor": "vd",
        "org_unit_close_guard": "vd", "territory_code_guard": "vd",
        "channel_partner_guarded_columns": "vd",
        "auth_locked_until": "sd", "authz_user_in_scope": "sd",
        "lead_state_code": "vd", "role_permission_admin_floor": "vd",
    }


async def test_the_two_private_helpers_are_granted_to_nobody(db: AsyncSession) -> None:
    """auth_locked_until is a lockout oracle and authz_user_in_scope a visibility
    oracle; both are reached only inside the definers that own them."""
    rows = (await db.execute(text(
        "SELECT p.proname, r.rolname FROM pg_proc p CROSS JOIN pg_roles r "
        "WHERE p.proname IN ('auth_locked_until', 'authz_user_in_scope') "
        "AND r.rolname IN ('app_role', 'app_anon', 'public') "
        "AND has_function_privilege(r.rolname, p.oid, 'EXECUTE')"))).all()
    assert rows == []
