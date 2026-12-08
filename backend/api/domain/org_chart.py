"""The org chart, built from the rows `reporting_lines()` returns (FS-080).

Pure: no database. The database decides who manages whom and who the caller may
see; this module turns those rows into one subject's picture, or the company's.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Person:
    id: str
    full_name: str
    role_code: str | None
    role_name: str | None
    level: int | None
    org_unit_id: str | None
    org_unit_name: str | None
    manager_ids: tuple[str, ...]
    relation: str              # self, above, below, co_manager, other, unplaced


@dataclass
class Node:
    person: Person
    direct_reports: int
    team_size: int


@dataclass
class Chart:
    subject: Person | None
    managers: list[list[Person]]
    people: list[Node]
    co_managers: list[Person]
    by_role: list[tuple[str, str, int]]      # code, name, count
    unplaced: list[Person] = field(default_factory=list)


def _name_key(p: Person) -> tuple[str, str]:
    return (p.full_name, p.id)


def _people_key(p: Person) -> tuple[int, str, str]:
    # highest level first, then name, then id (spec section 4)
    return (-(p.level or 0), p.full_name, p.id)


def _below(start: Iterable[str], children: dict[str, list[str]]) -> set[str]:
    seen: set[str] = set()
    stack = list(start)
    while stack:
        pid = stack.pop()
        for c in children.get(pid, ()):
            if c not in seen:
                seen.add(c)
                stack.append(c)
    return seen


def build(rows: Sequence[Person], subject_id: str | None) -> Chart:
    """One subject's picture, or with `subject_id` None the whole company.

    The caller has already checked that the subject may be shown.
    """
    index = {p.id: p for p in rows}
    placed = [p for p in rows if p.relation != "unplaced"]
    children: dict[str, list[str]] = {}
    for p in placed:
        for m in p.manager_ids:
            children.setdefault(m, []).append(p.id)

    subject = index[subject_id] if subject_id is not None else None
    managers: list[list[Person]] = []
    if subject is not None:
        member_ids = _below([subject.id], children)
        step = subject.manager_ids
        seen: set[str] = set()
        while step:
            people_step = sorted((index[i] for i in step if i in index and i not in seen),
                                 key=_name_key)
            if not people_step:
                break
            managers.append(people_step)
            seen.update(p.id for p in people_step)
            step = tuple(dict.fromkeys(m for p in people_step for m in p.manager_ids))
        unplaced: list[Person] = []
    else:
        member_ids = {p.id for p in placed}
        unplaced = sorted((p for p in rows if p.relation == "unplaced"), key=_name_key)

    members = sorted((index[i] for i in member_ids), key=_people_key)
    direct, team = _counts(members, member_ids)

    shown = set(member_ids) | {p.id for step in managers for p in step}
    if subject is not None:
        shown.add(subject.id)
    named = {m for p in members for m in p.manager_ids}
    co = sorted((index[i] for i in named - shown if i in index), key=_name_key)

    roles: dict[str, tuple[str, int, int]] = {}
    for p in members:
        code = p.role_code or ""
        name, level, n = roles.get(code, (p.role_name or "", p.level or 0, 0))
        roles[code] = (name, level, n + 1)
    by_role = [(code, name, n) for code, (name, _level, n)
               in sorted(roles.items(), key=lambda kv: (-kv[1][1], kv[0]))]

    return Chart(subject=subject, managers=managers,
                 people=[Node(p, direct[p.id], team[p.id]) for p in members],
                 co_managers=co, by_role=by_role, unplaced=unplaced)


def _counts(members: list[Person], member_ids: set[str]) -> tuple[dict[str, int], dict[str, int]]:
    """Direct reports and team size inside the chart, in one bottom-up pass.

    Levels strictly rise up a chain, so lowest level first visits every report
    before its managers. A report shared by two managers counts once for each of
    them, and once for anyone above both (sets, not sums).
    """
    direct = {p.id: 0 for p in members}
    below: dict[str, set[str]] = {p.id: set() for p in members}
    for p in sorted(members, key=lambda q: q.level or 0):
        for m in p.manager_ids:
            if m in member_ids:
                direct[m] += 1
                below[m].add(p.id)
                below[m] |= below[p.id]
    return direct, {i: len(s) for i, s in below.items()}


def team(rows: Sequence[Person], subject_id: str) -> set[str]:
    """FS-082 rule 1: the subject and everyone below them, over the manager edges.
    Unplaced people are in nobody's team."""
    children: dict[str, list[str]] = {}
    for p in rows:
        if p.relation != "unplaced":
            for m in p.manager_ids:
                children.setdefault(m, []).append(p.id)
    return {subject_id} | _below([subject_id], children)


def group_teams(rows: Sequence[Person], subject_id: str,
                counted: set[str]) -> list[tuple[str, Person | None, set[str]]]:
    """FS-107: the subject's own row, a row per direct report (that person and
    everyone below them), and the counted people in none of them.

    `counted` is who the caller may see and the filters keep; a row holds only
    them, and a row with nobody is left out. A person with no reports is a team of
    one. Someone under two leads is in both rows. The subject is never inside one of
    their own teams, even through a chart loop (EC-9)."""
    children: dict[str, list[str]] = {}
    placed = {p.id: p for p in rows if p.relation != "unplaced"}
    for p in placed.values():
        if p.id == subject_id:
            continue   # a loop back through the subject would join two teams (code review 1)
        for m in p.manager_ids:
            children.setdefault(m, []).append(p.id)
    out: list[tuple[str, Person | None, set[str]]] = []
    if subject_id in counted:
        out.append(("self", placed.get(subject_id), {subject_id}))
    direct = set(children.get(subject_id, ())) - {subject_id}
    leads = sorted((placed[c] for c in direct), key=_name_key)
    in_a_team: set[str] = set()
    for lead in leads:
        members = (({lead.id} | _below([lead.id], children)) - {subject_id}) & counted
        if members:
            out.append(("team", lead, members))
            in_a_team |= members
    others = counted - in_a_team - {subject_id}
    if others:
        out.append(("others", None, others))
    return out

