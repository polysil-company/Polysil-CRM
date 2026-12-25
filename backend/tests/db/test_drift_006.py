"""The definer bodies migration 006 pasted are what the generator emits today
(ISS-071). The policy drift suite covers policies; these cover the two function
bodies the generator also owns: the parent guard and the visibility guard inside
lead_visible(). Whitespace is normalised; anything else is drift."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.modules import SPECS
from api.authz.policy_sql import guard_sql, parent_guard_ddl
from tests.db.migration_grants import _load

LEADS = SPECS["leads"]


def _norm(s: str) -> str:
    return " ".join(s.split())


def test_the_parent_guard_snapshot_matches_the_generator() -> None:
    m = _load("006_leads")
    assert m is not None
    assert [_norm(x) for x in parent_guard_ddl(LEADS)] == [_norm(x) for x in m.LEAD_PARENT_GUARD]


def test_lead_visible_embeds_the_generated_guard() -> None:
    """006 pasted the guard; 107 (FS-110) swaps it for the one with the
    looked-after branch. 006's text is 107's anchor, and 107's is the generator's."""
    m = _load("006_leads")
    m107 = _load("107_dealer_employee_reach")
    assert m is not None and m107 is not None
    body = next(f for f in m.FUNCTIONS if "FUNCTION lead_visible" in f)
    assert m107.OLD_GUARD["leads"] in body
    assert m107.NEW_GUARD["leads"] == guard_sql(LEADS)


async def test_every_live_guard_is_the_generators(db: AsyncSession) -> None:
    """FS-110: every definer that pastes one of the four dealer guards holds today's
    text, the looked-after branch included, and none holds the old one."""
    m107 = _load("107_dealer_employee_reach")
    assert m107 is not None
    for sig, module in m107._guarded():
        body = (await db.execute(text("SELECT pg_get_functiondef(CAST(:f AS regprocedure))"),
                                 {"f": sig})).scalar_one()
        assert guard_sql(SPECS[module]) in body.replace("\r\n", "\n"), sig
    for module, old in m107.OLD_GUARD.items():
        stale = (await db.execute(text(
            "SELECT count(*) FROM pg_proc WHERE strpos(prosrc, :g) > 0"), {"g": old})).scalar_one()
        assert stale == 0, module
