"""FS-080: building the org chart from reporting_lines() rows. No database."""
# ruff: noqa: E501  (expected values inline)

from __future__ import annotations

import time

from api.domain import org_chart as chart
from api.domain.org_chart import Person, build, team


def _p(pid: str, name: str, level: int, managers: tuple[str, ...] = (), relation: str = "other",
       role: str | None = None) -> Person:
    code = role or {1: "field_officer", 2: "district_manager", 3: "state_manager",
                    4: "regional_manager", 5: "md_ceo"}[level]
    return Person(pid, name, code, code.replace("_", " ").title(), level, "o", "Office", managers, relation)


# md
# └ rm
#   └ sm
#     ├ dm_a ─┬ fo1 (shared by dm_a and dm_b)
#     └ dm_b ─┴ fo2 (dm_b only)
ROWS = [
    _p("md", "Meera", 5),
    _p("rm", "Rakesh", 4, ("md",)),
    _p("sm", "Suresh", 3, ("rm",)),
    _p("dma", "Asha", 2, ("sm",)),
    _p("dmb", "Bharat", 2, ("sm",)),
    _p("fo1", "Ravi", 1, ("dma", "dmb")),
    _p("fo2", "Kiran", 1, ("dmb",)),
]


def test_the_company_view_counts_a_shared_report_once_for_anyone_above_both() -> None:
    chart = build(ROWS, None)
    nodes = {n.person.id: n for n in chart.people}
    assert chart.subject is None and chart.managers == []
    assert [n.person.id for n in chart.people] == ["md", "rm", "sm", "dma", "dmb", "fo2", "fo1"]
    assert (nodes["dma"].direct_reports, nodes["dma"].team_size) == (1, 1)
    assert (nodes["dmb"].direct_reports, nodes["dmb"].team_size) == (2, 2)
    assert (nodes["sm"].direct_reports, nodes["sm"].team_size) == (2, 4)
    assert nodes["md"].team_size == 6
    assert chart.by_role == [("md_ceo", "Md Ceo", 1), ("regional_manager", "Regional Manager", 1),
                             ("state_manager", "State Manager", 1),
                             ("district_manager", "District Manager", 2), ("field_officer", "Field Officer", 2)]
    assert chart.co_managers == []


def test_a_subject_sees_the_chain_above_and_only_their_own_team() -> None:
    chart = build(ROWS, "dma")
    assert chart.subject is not None and chart.subject.id == "dma"
    assert [[p.id for p in step] for step in chart.managers] == [["sm"], ["rm"], ["md"]]
    assert [n.person.id for n in chart.people] == ["fo1"]
    # fo1's second manager is not in the picture otherwise: named as a co-manager
    assert [p.id for p in chart.co_managers] == ["dmb"]
    assert chart.by_role == [("field_officer", "Field Officer", 1)]


def test_a_two_person_step_is_sorted_by_name_then_id_and_climbs_once() -> None:
    rows = [_p("z", "Admin", 5), _p("a", "Admin", 5), _p("b", "Chandra", 5),
            _p("rm", "R", 4, ("a", "b", "z"))]
    chart = build(rows, "rm")
    assert [[p.id for p in step] for step in chart.managers] == [["a", "z", "b"]]


def test_a_field_officer_has_managers_and_no_team() -> None:
    chart = build(ROWS, "fo2")
    assert [[p.id for p in step] for step in chart.managers] == [["dmb"], ["sm"], ["rm"], ["md"]]
    assert chart.people == [] and chart.by_role == [] and chart.co_managers == []


def test_unplaced_people_are_listed_apart_and_not_counted() -> None:
    rows = [*ROWS, _p("x", "Nobody", 1, relation="unplaced")]
    chart = build(rows, None)
    assert [p.id for p in chart.unplaced] == ["x"]
    assert "x" not in {n.person.id for n in chart.people}
    assert sum(n for _c, _n, n in chart.by_role) == len(chart.people) == 7


def test_three_thousand_people_build_quickly() -> None:
    rows = [_p("md", "MD", 5)]
    for r in range(5):
        rows.append(_p(f"r{r}", f"RM {r}", 4, ("md",)))
        for s in range(6):
            sid = f"r{r}s{s}"
            rows.append(_p(sid, f"SM {sid}", 3, (f"r{r}",)))
            for d in range(10):
                did = f"{sid}d{d}"
                rows.append(_p(did, f"DM {did}", 2, (sid,)))
                for f in range(9):
                    rows.append(_p(f"{did}f{f}", f"FO {did}{f}", 1, (did,)))
    assert len(rows) > 3000
    start = time.perf_counter()
    chart = build(rows, None)
    assert time.perf_counter() - start < 1.0
    assert next(n for n in chart.people if n.person.id == "md").team_size == len(rows) - 1


def test_a_team_is_the_person_and_everyone_below_them() -> None:
    """FS-082 rule 1: shared reports belong to both managers' teams."""
    assert team(ROWS, "dma") == {"dma", "fo1"}
    assert team(ROWS, "dmb") == {"dmb", "fo1", "fo2"}
    assert team(ROWS, "sm") == {"sm", "dma", "dmb", "fo1", "fo2"}
    assert team(ROWS, "fo2") == {"fo2"}


def test_an_unplaced_person_is_in_nobodys_team() -> None:
    rows = [*ROWS, _p("lost", "Lost", 1, ("dma",), relation="unplaced")]
    assert "lost" not in team(rows, "dma")


# ── FS-107: teams under a subject ────────────────────────────────────────────

def _tp(pid: str, *managers: str, relation: str = "below", name: str | None = None) -> chart.Person:
    return chart.Person(id=pid, full_name=name or pid.upper(), role_code="r", role_name="R", level=1,
                        org_unit_id="o", org_unit_name="O", manager_ids=tuple(managers), relation=relation)


def test_group_teams_overlaps_drops_empty_rows_and_keeps_others() -> None:
    """Rule 4: a person under two leads is in both rows; a lead with nobody counted
    is left out; the unplaced and the counted outside every team go to others; a
    person with no reports is a team of one."""
    rows = [_tp("s", relation="self"), _tp("a", "s"), _tp("b", "s"), _tp("c", "s"), _tp("x", "a", "b"),
            _tp("y", "a"), _tp("u", relation="unplaced"), _tp("z", "elsewhere")]
    got = chart.group_teams(rows, "s", {"s", "a", "b", "x", "y", "u", "z"})
    assert [(k, None if lead is None else lead.id, sorted(m)) for k, lead, m in got] == [
        ("self", "s", ["s"]), ("team", "a", ["a", "x", "y"]), ("team", "b", ["b", "x"]),
        ("others", None, ["u", "z"])], "c counted nobody; x is in both"


def test_group_teams_never_puts_the_subject_in_its_own_team() -> None:
    """EC-9: a loop through the subject; and no self row when the subject is not counted."""
    rows = [_tp("s", "a", relation="self"), _tp("a", "s")]
    got = chart.group_teams(rows, "s", {"s", "a"})
    assert [(k, sorted(m)) for k, _, m in got] == [("self", ["s"]), ("team", ["a"])]
    assert [k for k, _, _ in chart.group_teams(rows, "s", {"a"})] == ["team"]


def test_group_teams_orders_leads_by_name_then_id() -> None:
    rows = [_tp("s", relation="self"), _tp("b2", "s", name="Same"), _tp("b1", "s", name="Same"), _tp("a", "s", name="Alpha")]
    got = chart.group_teams(rows, "s", {"a", "b1", "b2"})
    assert [lead.id for _, lead, _ in got if lead is not None] == ["a", "b1", "b2"]


def test_a_loop_through_the_subject_never_joins_two_teams() -> None:
    """Code review 1: s reports to a (a stale level), and s manages a and b. a's row
    must not walk back through s into b's team."""
    rows = [_tp("s", "a", relation="self"), _tp("a", "s"), _tp("b", "s"), _tp("y", "b")]
    got = chart.group_teams(rows, "s", {"s", "a", "b", "y"})
    assert [(k, None if lead is None else lead.id, sorted(m)) for k, lead, m in got] == [
        ("self", "s", ["s"]), ("team", "a", ["a"]), ("team", "b", ["b", "y"])]

