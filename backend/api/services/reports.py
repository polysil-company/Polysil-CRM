"""Reports (FS-024, ADR-047): live aggregates under dual enforcement.

Every query on a ScopeSpec table carries the module's `scope_predicate` and
an explicit `deleted_at IS NULL` (ADR-039; review B-2); RLS is the floor beneath
it. Tables with hand-written policies and no ScopeSpec (`visit`, `dispatch`,
`dispatch_line`, `payment_allocation`, `complaint_remedy`, `subsidy_application`)
are read under RLS alone, joined to a scoped set where one exists (ISS-111). A figure
whose module the caller lacks is None, never 0; a report whose primary module is
missing is 403 (review B-1). Names come through `people_names()` and
`partner_names()` only. Services never commit.
"""

# ruff: noqa: E501  (embedded SQL)

from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import sqlalchemy as sa
import structlog
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from api.authz.modules import SPECS
from api.authz.predicate import Caller, scope_predicate
from api.domain import leads as lead_domain
from api.domain import reports as domain
from api.domain import sales as sales_domain
from api.domain import tracking as tracking_domain
from api.errors import ForbiddenError, NotFoundError, ValidationFailed
from api.services import people, teams
from api.services.clock import today_ist
from api.services.leads import _id_list, _under
from api.services.ratings import average_text, rating_text
from api.services.teams import Team

log = structlog.get_logger()

_UUID = sa.Uuid
_TS = sa.DateTime(timezone=True)

L = sa.table("lead", sa.column("id", _UUID), sa.column("created_at", _TS), sa.column("stage"),
             sa.column("owner_user_id", _UUID), sa.column("owner_org_unit_id", _UUID),
             sa.column("territory_id", _UUID), sa.column("assigned_partner_id", _UUID),
             sa.column("lead_source_id", _UUID), sa.column("deleted_at", _TS), sa.column("won_at", _TS),
             sa.column("lost_at", _TS), sa.column("lost_reason_id", _UUID), sa.column("lost_from_stage"), sa.column("dormant_from_stage"),
             sa.column("mobile"), sa.column("inquiry_no"), sa.column("merged_into_id", _UUID),
             sa.column("campaign_id", _UUID))
ORD = sa.table("sales_order", sa.column("id", _UUID), sa.column("status"), sa.column("order_type"),
             sa.column("total", sa.Numeric), sa.column("submitted_at", _TS), sa.column("owner_user_id", _UUID),
             sa.column("owner_org_unit_id", _UUID), sa.column("territory_id", _UUID),
             sa.column("partner_id", _UUID), sa.column("lead_id", _UUID), sa.column("deleted_at", _TS),
             sa.column("approved_at", _TS), sa.column("fully_dispatched_at", _TS))
Q = sa.table("quotation", sa.column("id", _UUID), sa.column("quote_no"), sa.column("sent_at", _TS),
             sa.column("owner_user_id", _UUID), sa.column("owner_org_unit_id", _UUID),
             sa.column("territory_id", _UUID), sa.column("partner_id", _UUID), sa.column("lead_id", _UUID),
             sa.column("deleted_at", _TS))
T = sa.table("task", sa.column("id", _UUID), sa.column("lead_id", _UUID), sa.column("status"),
             sa.column("due_at", _TS), sa.column("assigned_to", _UUID), sa.column("owner_org_unit_id", _UUID),
             sa.column("completed_at", _TS), sa.column("partner_id", _UUID), sa.column("sales_order_id", _UUID))
C = sa.table("complaint", sa.column("id", _UUID), sa.column("status"), sa.column("severity"),
             sa.column("complaint_type_id", _UUID), sa.column("first_submitted_at", _TS),
             sa.column("resolved_at", _TS), sa.column("resolution_due_at", _TS),
             sa.column("response_due_at", _TS), sa.column("responded_at", _TS),
             sa.column("owner_user_id", _UUID), sa.column("owner_org_unit_id", _UUID),
             sa.column("partner_id", _UUID), sa.column("territory_id", _UUID), sa.column("lead_id", _UUID),
             sa.column("sales_order_id", _UUID), sa.column("deleted_at", _TS))
M = sa.table("complaint_remedy", sa.column("complaint_id", _UUID), sa.column("kind"), sa.column("status"),
             sa.column("amount", sa.Numeric))
P = sa.table("channel_partner", sa.column("id", _UUID), sa.column("parent_id", _UUID),
             sa.column("territory_id", _UUID), sa.column("deleted_at", _TS))

# rule 8 (GAP-226): orders that are sales
SALE_TYPES = ("commercial", "industrial", "export", "subsidised")
# the statuses an order is paid in (031 _PAYABLE)
PAYABLE = ("submitted", "approved", "partially_dispatched", "dispatched", "closed_short")
STAFF_ONLY = frozenset({"salesperson-performance", "follow-ups", "territory-performance",
                        "campaign-performance", "sales-forecast", "insights", "visits-km",
                        "dispatches"})


def _has(caller: Caller, module: str) -> bool:
    return module in caller.scopes


def _need(caller: Caller, report: str, *modules: str) -> None:
    if report in STAFF_ONLY and caller.partner_id is not None:
        raise ForbiddenError("This report is for staff.")
    missing = [m for m in modules if not _has(caller, m)]
    if missing:
        raise ForbiddenError(f"This report needs {', '.join(missing)}.")


class Filters:
    def __init__(self, *, start: dt.date | None, end: dt.date | None, territory_id: str | None,
                 owner_id: str | None, team: Team | None = None) -> None:
        try:
            self.start, self.end = domain.window(start, end, today_ist())
        except ValueError as exc:
            raise ValidationFailed(fields={"from": str(exc)}) from exc
        self.lo, self.hi = domain.instants(self.start, self.end)
        self.territories = _id_list(territory_id, "territory_id") if territory_id else []
        self.owner_id = owner_id
        # FS-082: the team filters, resolved to owner ids. None is no filter; an
        # empty list is an empty report, never "everyone" (plan review S-1)
        self.team = team
        # the reporting_lines() rows the team was worked out from, reused by the roster
        self.lines: list[Any] | None = None
        # owner_id and roles narrow together (code review F-2); team_of with owner_id
        # is refused in teams.resolve
        self.owners: list[str] | None
        if owner_id and team is not None:
            self.owners = [owner_id] if owner_id in team.owners else []
        elif owner_id:
            self.owners = [owner_id]
        else:
            self.owners = team.owners if team is not None else None
        self.sale_mode: sales_domain.Mode = sales_domain.DEFAULT

    async def load_sale_mode(self, db: AsyncSession) -> Filters:
        """FS-026: the company's sale setting, read once per request."""
        raw = (await db.execute(text("SELECT app_setting_text('sale_counted_at')"))).scalar_one()
        self.sale_mode = sales_domain.mode_of(raw)
        return self

    def area(self, column: Any) -> list[Any]:
        return [column.in_(_under("territory_closure", *self.territories))] if self.territories else []

    def owner(self, column: Any) -> list[Any]:
        if self.owners is None:
            return []
        return [column == sa.any_(sa.literal(self.owners, type_=sa.ARRAY(_UUID)))]

    @property
    def narrowed(self) -> bool:
        """An owner filter is set: one person, or a team."""
        return self.owners is not None

    def window(self, column: Any) -> list[Any]:
        return [column >= self.lo, column < self.hi]

    def out(self) -> dict[str, Any]:
        return {"from": self.start.isoformat(), "to": self.end.isoformat(),
                "territory_id": self.territories or None, "owner_id": self.owner_id,
                **self.team_out(), "sale_counted_at": self.sale_mode}

    def team_out(self) -> dict[str, Any]:
        return {"team_of": self.team.team_of if self.team else None,
                "roles": self.team.roles if self.team else None}


def _leads(caller: Caller, f: Filters) -> list[Any]:
    return [scope_predicate(SPECS["leads"], caller, L), L.c.deleted_at.is_(None),
            sa.cast(L.c.stage, sa.Text) != "merged", *f.area(L.c.territory_id), *f.owner(L.c.owner_user_id)]


def _sale_orders(caller: Caller) -> list[Any]:
    """The scoped sale orders. Never a draft (rejected or amended) or a cancelled
    order, nor a closed-short order with nothing shipped (FS-026 plan review B-2, B-3)."""
    status = sa.cast(ORD.c.status, sa.Text)
    return [scope_predicate(SPECS["sales_orders"], caller, ORD), ORD.c.deleted_at.is_(None),
            sa.cast(ORD.c.order_type, sa.Text).in_(SALE_TYPES), status.notin_(("draft", "cancelled")),
            sa.not_(sa.and_(status == "closed_short", ORD.c.fully_dispatched_at.is_(None))),
            ORD.c.submitted_at.is_not(None)]


def _orders(caller: Caller, f: Filters) -> list[Any]:
    return [*_sale_orders(caller), *f.area(ORD.c.territory_id), *f.owner(ORD.c.owner_user_id)]


def _sold_on(f: Filters) -> Any:
    """The date an order counts as a sale under the company's setting (FS-026);
    null exactly when it must not count, so the window drops it."""
    name = sales_domain.DATE_OF[f.sale_mode]
    return sa.func.order_paid_at(ORD.c.id) if name == "order_paid_at" else ORD.c[name]


def _sales(caller: Caller, f: Filters) -> list[Any]:
    """The orders that count as sales in the window."""
    return [*_orders(caller, f), *f.window(_sold_on(f))]


def _live_lead() -> list[Any]:
    """A task counts unless its lead is deleted or merged (follow-ups and
    salesperson-performance agree, review 10)."""
    return [sa.or_(T.c.lead_id.is_(None),
                   sa.and_(L.c.deleted_at.is_(None), sa.cast(L.c.stage, sa.Text) != "merged"))]


def _money(v: Any) -> str:
    return str(Decimal(v or 0).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _page(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    return rows[:domain.ROW_CAP], len(rows) > domain.ROW_CAP


async def _user_names(db: AsyncSession, ids: Sequence[str]) -> dict[str, str]:
    """Through people_names(): the people on rows the caller can see (review B-1)."""
    names = await people.resolve_ids(db, user_ids=[i for i in ids if i])
    return dict(names.users)


async def _partner_names(db: AsyncSession, ids: Sequence[str]) -> dict[str, str]:
    if not ids:
        return {}
    rows = (await db.execute(text("SELECT id::text AS id, name FROM partner_names(CAST(:i AS uuid[]))"),
                             {"i": list(ids)})).all()
    direct = (await db.execute(text("SELECT id::text AS id, name::text AS name FROM channel_partner WHERE id = ANY(CAST(:i AS uuid[]))"),
                               {"i": list(ids)})).all()
    return {r.id: r.name for r in [*rows, *direct]}


# ── lead conversion ─────────────────────────────────────────────────────────

_ORD = {s: i for i, s in enumerate(lead_domain.STAGES)}


def _reached(stage: str, from_stage: str | None, k: str) -> bool:
    """A stage at or past k, or lost or gone dormant from a stage at or past k
    (review B-4; ISS-201: 040 keeps `dormant_from_stage`). A won lead has passed
    every earlier stage (GAP-224)."""
    if stage == "won":
        return True
    if stage in ("lost", "dormant"):
        return from_stage is not None and _ORD.get(from_stage, -1) >= _ORD[k]
    return stage in _ORD and _ORD[stage] >= _ORD[k] and stage != "merged"


async def lead_conversion(db: AsyncSession, caller: Caller, f: Filters, group_by: str) -> dict[str, Any]:
    _need(caller, "lead-conversion", "leads")
    key = {"source": L.c.lead_source_id, "owner": L.c.owner_user_id, "territory": L.c.territory_id}.get(group_by)
    if key is None:
        raise ValidationFailed(fields={"group_by": "source, owner or territory"})
    rows = (await db.execute(sa.select(key.label("k"), sa.cast(L.c.stage, sa.Text).label("stage"),
                                       sa.cast(sa.func.coalesce(L.c.lost_from_stage, L.c.dormant_from_stage),
                                               sa.Text).label("lost_from"),
                                       sa.func.count().label("n"))
                             .where(*_leads(caller, f), *f.window(L.c.created_at))
                             .group_by(key, L.c.stage, L.c.lost_from_stage, L.c.dormant_from_stage))).all()
    groups: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        g = groups[str(r.k) if r.k else ""]
        g["leads"] += r.n
        for s in ("contacted", "qualified", "quoted"):
            if _reached(r.stage, r.lost_from, s):
                g[s] += r.n
        g["won"] += r.n if r.stage == "won" else 0
        g["lost"] += r.n if r.stage == "lost" else 0
    labels = await _labels(db, group_by, list(groups))
    out = [{"key": {"id": k or None, "label": labels.get(k, "Unassigned" if not k else "")},
            **{s: g[s] for s in ("leads", "contacted", "qualified", "quoted", "won", "lost")},
            "open": g["leads"] - g["won"] - g["lost"], "conversion_pct": str(domain.pct(g["won"], g["leads"]))}
           for k, g in sorted(groups.items(), key=lambda kv: -kv[1]["leads"])]
    total = sum(g["leads"] for g in groups.values())
    won = sum(g["won"] for g in groups.values())
    page, cut = _page(out)
    return {"group_by": group_by, "rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(),
            "totals": {"leads": total, "won": won, "conversion_pct": str(domain.pct(won, total))}}


async def _labels(db: AsyncSession, group_by: str, ids: list[str]) -> dict[str, str]:
    ids = [i for i in ids if i]
    if not ids:
        return {}
    if group_by == "owner":
        return await _user_names(db, ids)
    table = {"source": "lead_source", "territory": "territory", "reason": "won_lost_reason",
             "type": "complaint_type"}[group_by]
    rows = (await db.execute(text(f"SELECT id::text AS id, name FROM {table} WHERE id = ANY(CAST(:i AS uuid[]))"),
                             {"i": ids})).all()
    return {r.id: r.name for r in rows}


# ── lost leads ──────────────────────────────────────────────────────────────

async def lost_leads(db: AsyncSession, caller: Caller, f: Filters, group_by: str) -> dict[str, Any]:
    _need(caller, "lost-leads", "leads")
    key = {"reason": L.c.lost_reason_id, "owner": L.c.owner_user_id}.get(group_by)
    if key is None:
        raise ValidationFailed(fields={"group_by": "reason or owner"})
    rows = (await db.execute(sa.select(
        key.label("k"), sa.cast(L.c.lost_from_stage, sa.Text).label("from_stage"), sa.func.count().label("n"),
        sa.func.sum(sa.extract("epoch", L.c.lost_at - L.c.created_at) / 86400).label("days"))
        .where(*_leads(caller, f), sa.cast(L.c.stage, sa.Text) == "lost", *f.window(L.c.lost_at))
        .group_by(key, L.c.lost_from_stage))).all()
    groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "days": 0.0, "by_stage": defaultdict(int)})
    for r in rows:
        g = groups[str(r.k) if r.k else ""]
        g["count"] += r.n
        g["days"] += float(r.days or 0)
        g["by_stage"][r.from_stage or "unknown"] += r.n
    total = sum(g["count"] for g in groups.values())
    labels = await _labels(db, group_by, list(groups))
    out = [{"key": {"id": k or None, "label": labels.get(k, "Unassigned" if not k else "")},
            "count": g["count"], "share_pct": str(domain.pct(g["count"], total)),
            "avg_days_to_loss": f"{g['days'] / g['count']:.1f}" if g["count"] else None,
            "by_stage": dict(g["by_stage"])}
           for k, g in sorted(groups.items(), key=lambda kv: -kv[1]["count"])]
    page, cut = _page(out)
    return {"group_by": group_by, "rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(), "totals": {"lost": total}}


# ── salesperson performance ─────────────────────────────────────────────────

async def salesperson_performance(db: AsyncSession, caller: Caller, f: Filters) -> dict[str, Any]:
    _need(caller, "salesperson-performance", "leads")
    per: dict[str, dict[str, Any]] = defaultdict(dict)

    def put(rows: Sequence[Any], **cols: str) -> None:
        for r in rows:
            for out_name, attr in cols.items():
                per[str(r.k) if r.k else ""][out_name] = getattr(r, attr)

    put((await db.execute(sa.select(L.c.owner_user_id.label("k"), sa.func.count().label("n"))
                          .where(*_leads(caller, f), *f.window(L.c.created_at)).group_by(L.c.owner_user_id))).all(),
        leads_created="n")
    put((await db.execute(sa.select(L.c.owner_user_id.label("k"), sa.func.count().label("n"))
                          .where(*_leads(caller, f), sa.cast(L.c.stage, sa.Text) == "won", *f.window(L.c.won_at))
                          .group_by(L.c.owner_user_id))).all(), leads_won="n")
    has_q, has_o = _has(caller, "quotations"), _has(caller, "sales_orders")
    has_t, has_v = _has(caller, "tasks"), _has(caller, "tracking")
    if has_q:
        put((await db.execute(sa.select(Q.c.owner_user_id.label("k"), sa.func.count(sa.distinct(Q.c.quote_no)).label("n"))
                              .where(scope_predicate(SPECS["quotations"], caller, Q), Q.c.deleted_at.is_(None),
                                     *f.window(Q.c.sent_at), *f.area(Q.c.territory_id), *f.owner(Q.c.owner_user_id))
                              .group_by(Q.c.owner_user_id))).all(), quotations_sent="n")
    if has_o:
        put((await db.execute(sa.select(ORD.c.owner_user_id.label("k"), sa.func.count().label("n"),
                                        sa.func.sum(ORD.c.total).label("v"))
                              .where(*_sales(caller, f))
                              .group_by(ORD.c.owner_user_id))).all(), orders="n", order_value="v")
    if has_t:
        put((await db.execute(sa.select(T.c.assigned_to.label("k"),
                                        sa.func.count().filter(sa.and_(sa.cast(T.c.status, sa.Text) == "done",
                                                                       T.c.completed_at >= f.lo, T.c.completed_at < f.hi)).label("done"),
                                        sa.func.count().filter(sa.and_(sa.cast(T.c.status, sa.Text) == "open",
                                                                       T.c.due_at < sa.func.now())).label("overdue"))
                              .select_from(T.outerjoin(L, L.c.id == T.c.lead_id))
                              .where(scope_predicate(SPECS["tasks"], caller, T), *_live_lead(), *f.owner(T.c.assigned_to),
                                     *f.area(L.c.territory_id))
                              .group_by(T.c.assigned_to))).all(), tasks_done="done", tasks_overdue="overdue")
    if has_v:
        # GAP-227: a visit has no territory, so the territory filter does not reach it
        put((await db.execute(text(
            "SELECT user_id AS k, count(*) AS n FROM visit WHERE checkin_at >= :lo AND checkin_at < :hi "
            "AND (CAST(:narrowed AS boolean) IS FALSE OR user_id = ANY(CAST(:o AS uuid[]))) GROUP BY user_id"),
            {"lo": f.lo, "hi": f.hi, "narrowed": f.narrowed, "o": f.owners or []})).all(), visits="n")
    # FS-082 B: everyone in the caller's team gets a row, zeros included
    people = {p.id: p for p in await teams.roster(db, caller, rows=f.lines, owners=f.owners,
                                                   territories=f.territories)}
    for pid in people:
        per.setdefault(pid, {})
    names = await _user_names(db, [k for k in per if k])
    out = []
    def sees(module: str, person: str) -> bool:
        # ADR-047: a functional role holds tasks at `own` scope, so another person's
        # task figure would read as a false 0; it is null unless the scope reaches them
        scope = caller.scopes.get(module)
        return scope is not None and (scope != "own" or person == caller.user_id)

    for k, v in sorted(per.items(), key=lambda kv: (-(kv[1].get("leads_created") or 0), names.get(kv[0], ""))):
        who = people.get(k)
        out.append({"user": {"id": k or None, "full_name": names.get(k) or (who.full_name if who else ("Unassigned" if not k else ""))},
                    "role": {"code": who.role_code, "name": who.role_name} if who and who.role_code else None,
                    "office": {"id": who.org_unit_id, "name": who.org_unit_name} if who and who.org_unit_id else None,
                    "leads_created": v.get("leads_created", 0), "leads_won": v.get("leads_won", 0),
                    "quotations_sent": v.get("quotations_sent", 0) if has_q else None,
                    "orders": v.get("orders", 0) if has_o else None,
                    "order_value": _money(v.get("order_value")) if has_o else None,
                    "visits": v.get("visits", 0) if sees("tracking", k) else None,
                    "tasks_done": v.get("tasks_done", 0) if sees("tasks", k) else None,
                    "tasks_overdue": v.get("tasks_overdue", 0) if sees("tasks", k) else None})
    page, cut = _page(out)
    return {"rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(),
            "totals": {"leads_created": sum(r["leads_created"] for r in out),
                       "leads_won": sum(r["leads_won"] for r in out)}}


# ── follow-ups ──────────────────────────────────────────────────────────────

async def follow_ups(db: AsyncSession, caller: Caller, f: Filters) -> dict[str, Any]:
    _need(caller, "follow-ups", "tasks")
    now = dt.datetime.now(dt.UTC)
    rows = (await db.execute(sa.select(T.c.assigned_to, T.c.due_at)
                             .select_from(T.outerjoin(L, L.c.id == T.c.lead_id))
                             .where(scope_predicate(SPECS["tasks"], caller, T), sa.cast(T.c.status, sa.Text) == "open",
                                    T.c.due_at < domain.instants(today_ist(), today_ist())[1],
                                    *_live_lead(), *f.owner(T.c.assigned_to)))).all()
    buckets = ("due_today", *(b[0] for b in domain.AGEING))
    per: dict[str, dict[str, Any]] = defaultdict(lambda: dict.fromkeys(buckets, 0) | {"oldest_due_at": None})
    for r in rows:
        b = domain.ageing_bucket(r.due_at, now)
        if b is None:
            continue
        g = per[str(r.assigned_to)]
        g[b] += 1
        if g["oldest_due_at"] is None or r.due_at < g["oldest_due_at"]:
            g["oldest_due_at"] = r.due_at
    names = await _user_names(db, list(per))
    out = [{"user": {"id": k, "full_name": names.get(k, "")}, **{b: g[b] for b in buckets},
            "oldest_due_at": g["oldest_due_at"].isoformat() if g["oldest_due_at"] else None}
           for k, g in sorted(per.items(), key=lambda kv: kv[1]["oldest_due_at"] or now)]
    page, cut = _page(out)
    return {"rows": page, "truncated": cut, "row_count": len(out), "filters": {"as_of": now.isoformat(), "owner_id": f.owner_id, **f.team_out()},
            "totals": {b: sum(r[b] for r in out) for b in buckets}}


# ── dealer performance ──────────────────────────────────────────────────────

# FS-103: 051's own gate on dealer_rating(), written out so the function runs only
# where it would answer. In a CASE with a scalar subquery: a LATERAL with this as its
# WHERE is pulled up into a join filter and the function runs first (plan review B-1).
# Under channel_partner RLS the EXISTS can only be narrower than the definer's, which
# gives a null, never a raise.
_RATING = """SELECT p::text AS k, CASE WHEN
         ((app_has_permission('payments', 'view') AND app_scope('payments') = 'global')
          OR (partner_visible_to_caller(p) AND app_has_permission('payments', 'view')))
         AND EXISTS (SELECT 1 FROM channel_partner c WHERE c.id = p AND c.deleted_at IS NULL)
       THEN (SELECT to_jsonb(d) FROM dealer_rating(p) d) END AS r
  FROM unnest(CAST(:ids AS uuid[])) p"""


async def _ratings(db: AsyncSession, rows: list[dict[str, Any]]) -> None:
    """The card's rating and feedback on the page's rows (FS-103 rule 4); null where
    the card would refuse (rule 2). A raise anyway leaves the report standing."""
    try:
        async with db.begin_nested():
            got = (await db.execute(text(_RATING), {"ids": [r["partner"]["id"] for r in rows]})).all()
    except DBAPIError as exc:
        log.error("reports.dealer_rating_failed", rows=len(rows),
                  sqlstate=getattr(exc.orig, "sqlstate", None))
        return
    found = {g.k: (json.loads(g.r) if isinstance(g.r, str) else g.r) for g in got if g.r is not None}
    for row in rows:
        d = found.get(row["partner"]["id"])
        if d is not None:
            row.update(rating=rating_text(d["rating"]), feedback_average=average_text(d["feedback_average"]),
                       feedback_count=d["feedback_count"])

async def dealer_performance(db: AsyncSession, caller: Caller, f: Filters) -> dict[str, Any]:
    _need(caller, "dealer-performance", "sales_orders", "partners")
    orders = (await db.execute(sa.select(ORD.c.partner_id.label("k"), sa.func.count().label("n"),
                                         sa.func.sum(ORD.c.total).label("v"))
                               .where(*_sales(caller, f), ORD.c.partner_id.is_not(None))
                               .group_by(ORD.c.partner_id))).all()
    per: dict[str, dict[str, Any]] = defaultdict(dict)
    for r in orders:
        per[str(r.k)].update(orders=r.n, order_value=r.v)
    ids = list(per)
    if ids:
        # the value shipped in the window, on the scoped sale orders only (review B-2):
        # each line's total in proportion to the quantity sent
        scoped = [str(x) for x in (await db.execute(
            sa.select(ORD.c.id).where(*_orders(caller, f), ORD.c.partner_id.in_(ids)))).scalars().all()]
        sent = (await db.execute(text(
            "SELECT o.partner_id::text AS k, sum(dl.qty / NULLIF(l.qty, 0) * l.total) AS v "
            "FROM dispatch_line dl JOIN dispatch d ON d.id = dl.dispatch_id AND d.voided_at IS NULL "
            "JOIN order_line l ON l.id = dl.order_line_id JOIN sales_order o ON o.id = d.sales_order_id "
            "WHERE o.id = ANY(CAST(:o AS uuid[])) AND d.dispatched_at >= :lo AND d.dispatched_at < :hi "
            "GROUP BY o.partner_id"), {"o": scoped, "lo": f.lo, "hi": f.hi})).all()
        for r in sent:
            per[r.k]["dispatched_value"] = r.v
    has_l, has_p, has_c = _has(caller, "leads"), _has(caller, "payments"), _has(caller, "complaints")
    if has_l and ids:
        for lr in (await db.execute(sa.select(L.c.assigned_partner_id.label("k"), sa.func.count().label("n"))
                                    .where(*_leads(caller, f), L.c.assigned_partner_id.in_(ids), *f.window(L.c.created_at))
                                    .group_by(L.c.assigned_partner_id))).all():
            per[str(lr.k)]["leads_assigned"] = lr.n
    if has_p and ids:
        # all-time positions (rule 9): the payable total of the dealer's live orders in
        # the caller's scope, and the receipts allocated to those same orders (review 1)
        payable = (await db.execute(sa.select(ORD.c.id, ORD.c.partner_id)
                                    .where(scope_predicate(SPECS["sales_orders"], caller, ORD), ORD.c.deleted_at.is_(None),
                                           sa.cast(ORD.c.status, sa.Text).in_(PAYABLE), ORD.c.partner_id.in_(ids)))).all()
        # one definition of owed and received: the payments position (total less
        # benefits, ADR-050), over the same scoped orders for both (review 1)
        for r in (await db.execute(text(
                "SELECT o.partner_id::text AS k, sum(p.payable) AS payable, sum(p.received) AS received "
                "FROM sales_order o CROSS JOIN LATERAL order_payment_position(o.id, :d) p "
                "WHERE o.id = ANY(CAST(:o AS uuid[])) GROUP BY o.partner_id"),
                {"o": [str(r.id) for r in payable], "d": today_ist()})).all():
            per[r.k].update(payable=r.payable, received=r.received)
    if has_c and ids:
        for cr in (await db.execute(sa.select(C.c.partner_id.label("k"), sa.func.count().label("n"))
                                    .where(scope_predicate(SPECS["complaints"], caller, C), C.c.deleted_at.is_(None),
                                           C.c.partner_id.in_(ids), *f.window(C.c.first_submitted_at))
                                    .group_by(C.c.partner_id))).all():
            per[str(cr.k)]["complaints"] = cr.n
    names = await _partner_names(db, ids)
    out = [{"partner": {"id": k, "name": names.get(k, "")}, "orders": v.get("orders", 0),
            "order_value": _money(v.get("order_value")), "dispatched_value": _money(v.get("dispatched_value")),
            "leads_assigned": v.get("leads_assigned", 0) if has_l else None,
            "received": _money(v.get("received")) if has_p else None,
            "balance": _money(Decimal(v.get("payable") or 0) - Decimal(v.get("received") or 0)) if has_p else None,
            "complaints": v.get("complaints", 0) if has_c else None}
           for k, v in sorted(per.items(), key=lambda kv: -Decimal(kv[1].get("order_value") or 0))]
    page, cut = _page(out)
    # FS-103: null unless the rating fills them (ADR-047: hidden is empty, not 0)
    for row in page:
        row.update(rating=None, feedback_average=None, feedback_count=None)
    if has_p and page:
        await _ratings(db, page)
    return {"rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(),
            "totals": {"orders": sum(r["orders"] for r in out),
                       "order_value": _money(sum(Decimal(r["order_value"]) for r in out))}}


# ── campaign performance (FS-040) ───────────────────────────────────────────

async def campaign_figures(db: AsyncSession, caller: Caller, f: Filters, *, windowed: bool,
                           ids: Sequence[str] | None = None, sales: bool = True
                           ) -> dict[str, dict[str, Any]]:
    """Per campaign: the scoped leads that name it (created in the window when
    `windowed`), how far they got, and their orders that count as sales under the
    company's setting, whenever sold (rule 6). Sales are absent without sales_orders."""
    lw = [*_leads(caller, f), L.c.campaign_id.is_not(None)]
    if windowed:
        lw += f.window(L.c.created_at)
    if ids is not None:
        lw.append(L.c.campaign_id.in_(list(ids)))
    per: dict[str, dict[str, Any]] = defaultdict(lambda: defaultdict(int))
    rows = (await db.execute(sa.select(L.c.campaign_id.label("k"), sa.cast(L.c.stage, sa.Text).label("stage"),
                                       sa.cast(sa.func.coalesce(L.c.lost_from_stage, L.c.dormant_from_stage),
                                               sa.Text).label("lost_from"),
                                       sa.func.count().label("n"))
                             .where(*lw)
                             .group_by(L.c.campaign_id, L.c.stage, L.c.lost_from_stage, L.c.dormant_from_stage))).all()
    for r in rows:
        g = per[str(r.k)]
        g["leads"] += r.n
        g["qualified"] += r.n if _reached(r.stage, r.lost_from, "qualified") else 0
        g["won"] += r.n if r.stage == "won" else 0
        g["lost"] += r.n if r.stage == "lost" else 0
    if sales and _has(caller, "sales_orders") and per:
        sold = (await db.execute(sa.select(L.c.campaign_id.label("k"), sa.func.count(ORD.c.id).label("n"),
                                            sa.func.sum(ORD.c.total).label("v"))
                                  .select_from(ORD.join(L, L.c.id == ORD.c.lead_id))
                                  # the area and owner pick the leads; an order on one counts
                                  # wherever it was raised (FS-040 edge case 6)
                                  .where(*lw, *_sale_orders(caller), _sold_on(f).is_not(None))
                                  .group_by(L.c.campaign_id))).all()
        for sr in sold:
            per[str(sr.k)].update(sales_count=sr.n, sales_value=sr.v)
    return per


def campaign_cost(planned: Any, actual: Any) -> Decimal:
    """Rule 7: the actual cost once entered, else the planned one."""
    return Decimal(actual if actual is not None else planned or 0)


def per_unit(cost: Decimal | None, n: int) -> str | None:
    return _money(cost / n) if cost is not None and n else None


async def campaign_performance(db: AsyncSession, caller: Caller, f: Filters) -> dict[str, Any]:
    _need(caller, "campaign-performance", "leads")
    per = await campaign_figures(db, caller, f, windowed=True)
    # a campaign whose dates overlap the window shows with zeros, so money spent for
    # nothing is visible. No end date is a one-day campaign (edge case 4). Under an area
    # filter: campaigns over it, under it or with no area (edge case 11). An owner filter
    # is about leads, so it shows only campaigns with some.
    overlap = "" if f.narrowed else (
        " OR (c.start_date <= :hi AND coalesce(c.end_date, c.start_date) >= :lo"
        + (" AND (c.territory_id IS NULL OR EXISTS (SELECT 1 FROM territory_closure tc "
           "WHERE tc.ancestor_id = ANY(CAST(:t AS uuid[])) AND tc.descendant_id = c.territory_id "
           "OR tc.descendant_id = ANY(CAST(:t AS uuid[])) AND tc.ancestor_id = c.territory_id)))"
           if f.territories else ")"))
    camps = (await db.execute(text(
        "SELECT c.id::text AS id, c.name::text AS name, c.type, c.start_date, c.end_date, c.is_active, "
        "c.cost_planned, c.cost_actual FROM campaign c "
        f"WHERE c.id = ANY(CAST(:ids AS uuid[])){overlap}"),
        {"ids": list(per), "lo": f.start, "hi": f.end, "t": f.territories})).all()
    see_cost, see_sales = _has(caller, "campaigns"), _has(caller, "sales_orders")
    out = []
    for c in camps:
        g = per.get(c.id) or defaultdict(int)
        cost = campaign_cost(c.cost_planned, c.cost_actual) if see_cost else None
        out.append({
            "campaign": {"id": c.id, "name": c.name, "type": c.type, "start_date": c.start_date.isoformat(),
                         "end_date": c.end_date.isoformat() if c.end_date else None, "is_active": c.is_active},
            "leads": g["leads"], "qualified": g["qualified"], "won": g["won"], "lost": g["lost"],
            "open": g["leads"] - g["won"] - g["lost"], "conversion_pct": str(domain.pct(g["won"], g["leads"])),
            "sales_count": g["sales_count"] if see_sales else None,
            "sales_value": _money(g.get("sales_value")) if see_sales else None,
            "cost_planned": _money(c.cost_planned) if see_cost else None,
            "cost_actual": _money(c.cost_actual) if see_cost and c.cost_actual is not None else None,
            "cost": _money(cost) if cost is not None else None,
            "cost_per_lead": per_unit(cost, g["leads"]), "cost_per_won": per_unit(cost, g["won"])})
    out.sort(key=lambda r: (-r["leads"], r["campaign"]["name"].lower()))
    page, cut = _page(out)
    totals: dict[str, Any] = {"leads": sum(r["leads"] for r in out), "won": sum(r["won"] for r in out),
                              "sales_value": _money(sum(Decimal(r["sales_value"]) for r in out)) if see_sales else None,
                              "cost": _money(sum(Decimal(r["cost"]) for r in out)) if see_cost else None}
    return {"rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(), "totals": totals}


# ── territory performance ───────────────────────────────────────────────────

async def territory_performance(db: AsyncSession, caller: Caller, f: Filters, level: str) -> dict[str, Any]:
    _need(caller, "territory-performance", "leads")
    if level not in ("district", "taluka"):
        raise ValidationFailed(fields={"level": "district or taluka"})
    tc = sa.table("territory_closure", sa.column("ancestor_id", _UUID), sa.column("descendant_id", _UUID))
    tt = sa.table("territory", sa.column("id", _UUID), sa.column("level"), sa.column("name"))
    area = (sa.select(tc.c.descendant_id.label("leaf"), tc.c.ancestor_id.label("at"))
            .select_from(tc.join(tt, tt.c.id == tc.c.ancestor_id))
            .where(sa.cast(tt.c.level, sa.Text) == level).subquery())
    leads = (await db.execute(sa.select(area.c.at.label("k"), sa.func.count().label("n"),
                                        sa.func.count().filter(sa.cast(L.c.stage, sa.Text) == "won").label("won"))
                              .select_from(L.outerjoin(area, area.c.leaf == L.c.territory_id))
                              .where(*_leads(caller, f), *f.window(L.c.created_at)).group_by(area.c.at))).all()
    per: dict[str, dict[str, Any]] = defaultdict(dict)
    for r in leads:
        per[str(r.k)].update(leads=r.n, won=r.won)
    has_o = _has(caller, "sales_orders")
    if has_o:
        for r in (await db.execute(sa.select(area.c.at.label("k"), sa.func.count().label("n"), sa.func.sum(ORD.c.total).label("v"))
                                   .select_from(ORD.outerjoin(area, area.c.leaf == ORD.c.territory_id))
                                   .where(*_sales(caller, f)).group_by(area.c.at))).all():
            per[str(r.k)].update(orders=r.n, order_value=r.v)
    labels = await _labels(db, "territory", [k for k in per if k != "None"])
    labels["None"] = "Above this level"
    out = [{"territory": {"id": None if k == "None" else k, "name": labels.get(k, "")}, "leads": v.get("leads", 0), "won": v.get("won", 0),
            "conversion_pct": str(domain.pct(v.get("won", 0), v.get("leads", 0))),
            "orders": v.get("orders", 0) if has_o else None,
            "order_value": _money(v.get("order_value")) if has_o else None}
           for k, v in sorted(per.items(), key=lambda kv: -(kv[1].get("leads") or 0))]
    page, cut = _page(out)
    return {"level": level, "rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(),
            "totals": {"leads": sum(r["leads"] for r in out), "won": sum(r["won"] for r in out)}}


# ── complaints ──────────────────────────────────────────────────────────────

async def complaints(db: AsyncSession, caller: Caller, f: Filters, group_by: str) -> dict[str, Any]:
    _need(caller, "complaints", "complaints")
    key = {"type": C.c.complaint_type_id, "status": sa.cast(C.c.status, sa.Text),
           "severity": sa.cast(C.c.severity, sa.Text)}.get(group_by)
    if key is None:
        raise ValidationFailed(fields={"group_by": "type, status or severity"})
    now = sa.func.now()
    where = [scope_predicate(SPECS["complaints"], caller, C), C.c.deleted_at.is_(None),
             sa.cast(C.c.status, sa.Text).notin_(("draft", "cancelled")), *f.window(C.c.first_submitted_at),
             *f.area(C.c.territory_id), *f.owner(C.c.owner_user_id)]
    rows = (await db.execute(sa.select(
        key.label("k"), sa.func.count().label("n"),
        sa.func.count().filter(C.c.resolved_at.is_not(None)).label("resolved"),
        sa.func.count().filter(sa.and_(C.c.resolved_at.is_not(None), C.c.resolved_at <= C.c.resolution_due_at)).label("in_sla"),
        sa.func.count().filter(sa.or_(C.c.responded_at > C.c.response_due_at,
                                      sa.and_(C.c.responded_at.is_(None), C.c.response_due_at < now))).label("breaches"))
        .where(*where).group_by(key))).all()
    ids = [str(r.k) for r in rows]
    labels = await _labels(db, "type", ids) if group_by == "type" else {i: i for i in ids}
    refunds = (await db.execute(sa.select(sa.func.count().label("n"), sa.func.coalesce(sa.func.sum(M.c.amount), 0).label("v"))
                                .select_from(M.join(C, C.c.id == M.c.complaint_id))
                                .where(sa.cast(M.c.kind, sa.Text) == "refund", sa.cast(M.c.status, sa.Text) == "completed",
                                       *where))).one()
    out = [{"key": {"id": str(r.k), "label": labels.get(str(r.k), str(r.k))}, "count": r.n, "resolved": r.resolved,
            "resolved_within_sla_pct": str(domain.pct(r.in_sla, r.resolved)), "response_breaches": r.breaches}
           for r in sorted(rows, key=lambda x: -x.n)]
    return {"group_by": group_by, "rows": out, "truncated": False, "row_count": len(out), "filters": f.out(),
            "totals": {"count": sum(r["count"] for r in out), "resolved": sum(r["resolved"] for r in out),
                       "refunds": {"count": refunds.n, "amount": _money(refunds.v)}}}


# ── the dispatch report (FS-110 Part E, 60.21, 60.22) ───────────────────────

DSP = sa.table("dispatch", sa.column("id", _UUID), sa.column("sales_order_id", _UUID),
               sa.column("dispatch_no"), sa.column("dispatched_at", _TS), sa.column("voided_at", _TS))
DSL = sa.table("dispatch_line", sa.column("dispatch_id", _UUID), sa.column("order_line_id", _UUID),
               sa.column("qty", sa.Numeric))
OLN = sa.table("order_line", sa.column("id", _UUID), sa.column("sales_order_id", _UUID),
               sa.column("product_id", _UUID), sa.column("description"), sa.column("uom"),
               sa.column("qty", sa.Numeric), sa.column("taxable", sa.Numeric))
DISPATCH_GROUPS = ("product", "category", "dealer", "district", "office", "state", "month", "order_type")
DISPATCH_LINE_CAP = 1000


def _ancestor(level: str) -> Any:
    """The order territory's ancestor at a level, or null (an export order, EC-26).
    `level` is one of two literals from the grouping table, never caller input."""
    assert level in ("district", "state")
    return sa.literal_column(
        f"(SELECT tc.ancestor_id FROM territory_closure tc JOIN territory t "
        f"ON t.id = tc.ancestor_id WHERE tc.descendant_id = sales_order.territory_id "
        f"AND t.level = '{level}' LIMIT 1)")


async def dispatches(db: AsyncSession, caller: Caller, f: Filters, group_by: str | None, *,
                     product_id: str | None = None, category_id: str | None = None,
                     partner_id: str | None = None, org_unit_id: str | None = None,
                     order_type: str | None = None) -> dict[str, Any]:
    """Live dispatch lines in the window, by dispatch date in IST, in the caller's
    order scope. Value = the line's taxable amount times the share dispatched, half-up
    to the paisa per line (EC-25); order charges are left out. Voided dispatches are
    left out."""
    _need(caller, "dispatches", "dispatch", "sales_orders")
    if group_by is not None and group_by not in DISPATCH_GROUPS:
        raise ValidationFailed(fields={"group_by": ", ".join(DISPATCH_GROUPS)})
    value = sa.func.round(OLN.c.taxable * DSL.c.qty / sa.func.nullif(OLN.c.qty, 0), 2)
    ist = sa.func.timezone("Asia/Kolkata", DSP.c.dispatched_at)
    base = (DSL.join(DSP, DSP.c.id == DSL.c.dispatch_id)
            .join(ORD, ORD.c.id == DSP.c.sales_order_id)
            .join(OLN, OLN.c.id == DSL.c.order_line_id))
    where = [scope_predicate(SPECS["sales_orders"], caller, ORD), ORD.c.deleted_at.is_(None),
             DSP.c.voided_at.is_(None), *f.window(DSP.c.dispatched_at), *f.area(ORD.c.territory_id)]
    if product_id:
        where.append(OLN.c.product_id == product_id)
    if category_id:
        where.append(sa.text("order_line.product_id IN (SELECT id FROM product "
                             "WHERE product_category_id = CAST(:cat AS uuid))").bindparams(cat=category_id))
    if partner_id:
        where.append(ORD.c.partner_id == partner_id)
    if org_unit_id:
        where.append(ORD.c.owner_org_unit_id == org_unit_id)
    if order_type:
        types = [t.strip() for t in order_type.split(",") if t.strip()]
        where.append(sa.cast(ORD.c.order_type, sa.Text).in_(types))

    if group_by is None:
        rows = (await db.execute(
            sa.select(DSP.c.dispatch_no, ist.label("at"), ORD.c.partner_id, OLN.c.product_id,
                      OLN.c.description, OLN.c.uom, DSL.c.qty, value.label("value"),
                      sa.cast(ORD.c.order_type, sa.Text).label("order_type"))
            .select_from(base).where(*where)
            .order_by(DSP.c.dispatched_at, DSP.c.dispatch_no).limit(DISPATCH_LINE_CAP + 1))).all()
        truncated = len(rows) > DISPATCH_LINE_CAP
        rows = rows[:DISPATCH_LINE_CAP]
        names = await _partner_names(db, sorted({str(r.partner_id) for r in rows if r.partner_id}))
        out = [{"dispatch_no": r.dispatch_no, "dispatched_on": r.at.date().isoformat(),
                "dealer": {"id": str(r.partner_id), "name": names.get(str(r.partner_id))}
                if r.partner_id else None,
                "product": {"id": str(r.product_id) if r.product_id else None, "name": r.description},
                "uom": r.uom, "qty": _qty(r.qty), "value": _money(r.value), "order_type": r.order_type}
               for r in rows]
        if truncated:
            # code review F-6: the totals cover every line in the window, not the first 1,000
            whole = (await db.execute(
                sa.select(OLN.c.uom, sa.func.sum(DSL.c.qty), sa.func.sum(value))
                .select_from(base).where(*where).group_by(OLN.c.uom))).all()
            totals = _dispatch_totals([(u, q, v) for u, q, v in whole])
        else:
            totals = _dispatch_totals([(r.uom, r.qty, r.value) for r in rows])
        return {"group_by": None, "rows": out, "truncated": truncated, "row_count": len(out),
                "filters": f.out(), "totals": totals}

    key, label = {
        "product": (OLN.c.product_id, sa.func.min(OLN.c.description)),
        # literal_column, not text(): the key is labelled (a TextClause cannot be)
        "category": (sa.literal_column(
            "(SELECT product_category_id FROM product WHERE id = order_line.product_id)"), None),
        "dealer": (ORD.c.partner_id, None),
        "district": (_ancestor("district"), None),
        "state": (_ancestor("state"), None),
        "office": (ORD.c.owner_org_unit_id, None),
        "month": (sa.func.to_char(ist, "YYYY-MM"), None),
        "order_type": (sa.cast(ORD.c.order_type, sa.Text), None),
    }[group_by]
    cols = [key.label("k"), OLN.c.uom, sa.func.sum(DSL.c.qty).label("qty"),
            sa.func.sum(value).label("value"), sa.func.count(sa.distinct(DSP.c.id)).label("n")]
    if label is not None:
        cols.append(label.label("label"))
    rows = (await db.execute(sa.select(*cols).select_from(base).where(*where)
                             .group_by(key, OLN.c.uom))).all()
    labels = await _dispatch_labels(db, group_by, {str(r.k) for r in rows if r.k is not None})
    grouped: dict[str | None, dict[str, Any]] = {}
    for r in rows:
        k = None if r.k is None else str(r.k)
        g = grouped.setdefault(k, {"key": {"id": k, "label": (getattr(r, "label", None)
                                                              or labels.get(k or "", k))
                                           if k is not None else _NO_KEY[group_by]},
                                   "qty_by_uom": {}, "value": Decimal(0), "dispatches": 0})
        g["qty_by_uom"][r.uom] = _qty(r.qty)
        g["value"] += Decimal(r.value or 0)
        g["dispatches"] += r.n   # per unit: a dispatch with two units counts in each (EC-25)
    out = []
    for g in sorted(grouped.values(), key=lambda x: -x["value"]):
        g["value"] = _money(g["value"])
        if group_by == "product" and len(g["qty_by_uom"]) == 1:
            (g["uom"], g["qty"]), = g["qty_by_uom"].items()
        g["qty_units"] = _units(g["qty_by_uom"])   # one cell for the export
        out.append(g)
    totals = _dispatch_totals([(r.uom, r.qty, r.value) for r in rows])
    return {"group_by": group_by, "rows": out, "truncated": False, "row_count": len(out),
            "filters": f.out(), "totals": totals}


_NO_KEY = {"product": "No product", "category": "No category", "dealer": "No dealer",
           "district": "No district", "state": "No state", "office": "No office",
           "month": "No date", "order_type": "No type"}


def _qty(v: Any) -> str:
    return format(Decimal(v or 0).normalize(), "f")


def _dispatch_totals(rows: list[tuple[Any, Any, Any]]) -> dict[str, Any]:
    by_uom: dict[str, Decimal] = {}
    total = Decimal(0)
    for uom, qty, value in rows:
        by_uom[uom] = by_uom.get(uom, Decimal(0)) + Decimal(qty or 0)
        total += Decimal(value or 0)
    units = {u: _qty(q) for u, q in sorted(by_uom.items())}
    return {"qty_by_uom": units, "qty_units": _units(units), "value": _money(total)}


def _units(by_uom: dict[str, str]) -> str:
    return ", ".join(f"{q} {u}" for u, q in by_uom.items())


async def _dispatch_labels(db: AsyncSession, group_by: str, ids: set[str]) -> dict[str, str]:
    if group_by in ("month", "order_type", "product"):
        return {i: i for i in ids}
    if group_by == "dealer":
        return await _partner_names(db, sorted(ids))
    table = {"category": "product_category", "district": "territory", "state": "territory",
             "office": "org_unit"}[group_by]
    rows = (await db.execute(text(f"SELECT id::text AS id, name::text AS name FROM {table} "
                                  "WHERE id = ANY(CAST(:i AS uuid[]))"), {"i": sorted(ids)})).all()
    return {r.id: r.name for r in rows}


# ── the 360° lead view ──────────────────────────────────────────────────────

async def lead_360(db: AsyncSession, caller: Caller, lead_id: str) -> dict[str, Any]:
    if not (await db.execute(text("SELECT lead_visible(CAST(:l AS uuid))"), {"l": lead_id})).scalar_one():
        raise NotFoundError("No such lead.")
    lead = (await db.execute(text(
        "SELECT id::text AS id, inquiry_no::text AS inquiry_no, farmer_name, mobile, stage::text AS stage "
        "FROM lead WHERE id = CAST(:l AS uuid)"), {"l": lead_id})).one()
    related = (await db.execute(sa.select(L.c.id, L.c.inquiry_no, sa.cast(L.c.stage, sa.Text).label("stage"))
                                .where(scope_predicate(SPECS["leads"], caller, L), L.c.deleted_at.is_(None),
                                       sa.cast(L.c.stage, sa.Text) != "merged", L.c.mobile == lead.mobile,
                                       L.c.id != lead_id).limit(20))).all()
    q = (await db.execute(text("SELECT count(DISTINCT quote_no) FROM quotation WHERE lead_id = CAST(:l AS uuid) AND deleted_at IS NULL"),
                          {"l": lead_id})).scalar_one() if _has(caller, "quotations") else None
    orders = None
    if _has(caller, "sales_orders"):
        mode = (await Filters(start=None, end=None, territory_id=None, owner_id=None).load_sale_mode(db)).sale_mode
        name = sales_domain.DATE_OF[mode]
        sold = "order_paid_at(id)" if name == "order_paid_at" else name   # from a fixed map, never input
        orders = (await db.execute(text(
            "SELECT count(*) AS n, COALESCE(sum(total), 0) AS v FROM sales_order WHERE lead_id = CAST(:l AS uuid) "
            "AND deleted_at IS NULL AND status NOT IN ('draft', 'cancelled') "
            "AND NOT (status = 'closed_short' AND fully_dispatched_at IS NULL) "
            f"AND {sold} IS NOT NULL"), {"l": lead_id})).one()
    received = None
    if _has(caller, "payments"):
        received = (await db.execute(text(
            "SELECT COALESCE(sum(a.amount), 0) FROM payment_allocation a JOIN sales_order o ON o.id = a.sales_order_id "
            "WHERE o.lead_id = CAST(:l AS uuid) AND NOT a.voided"), {"l": lead_id})).scalar_one()
    complaints_n = (await db.execute(text("SELECT count(*) FROM complaint WHERE lead_id = CAST(:l AS uuid) AND deleted_at IS NULL"),
                                     {"l": lead_id})).scalar_one() if _has(caller, "complaints") else None
    visits = (await db.execute(text("SELECT count(*) FROM visit WHERE lead_id = CAST(:l AS uuid)"),
                               {"l": lead_id})).scalar_one() if _has(caller, "tracking") else None
    tasks = (await db.execute(text("SELECT count(*) FROM task WHERE lead_id = CAST(:l AS uuid) AND status = 'open'"),
                              {"l": lead_id})).scalar_one() if _has(caller, "tasks") else None
    subsidy = (await db.execute(text(
        "SELECT max(d.seq) FROM subsidy_application a JOIN subsidy_stage_def d ON d.id = a.current_stage_id "
        "WHERE a.lead_id = CAST(:l AS uuid)"),
        {"l": lead_id})).scalar_one() if _has(caller, "subsidy") else None
    return {"lead": dict(lead._mapping),
            "related_leads": [{"id": str(r.id), "inquiry_no": r.inquiry_no, "stage": r.stage, "relation": "same_mobile"}
                              for r in related],
            "summary": {"quotations": q, "orders": None if orders is None else orders.n,
                        "order_value": None if orders is None else _money(orders.v),
                        "received": None if received is None else _money(received),
                        "complaints": complaints_n, "visits": visits, "open_tasks": tasks, "subsidy_stage": subsidy}}

# ── visits and km (FS-106) ──────────────────────────────────────────────────

_KM0 = Decimal("0.0")


def _hours(minutes: float) -> str:
    return str(Decimal(repr(minutes / 60)).quantize(Decimal("0.1"), ROUND_HALF_UP))


def _duty_minutes(rows: Sequence[Any], lo: dt.datetime, hi: dt.datetime,
                  now: dt.datetime) -> dict[str, dict[dt.date, float]]:
    """Each person's duty minutes per IST day, clipped to [lo, hi) and an open duty
    to now (EC-12)."""
    out: dict[str, dict[dt.date, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        a = max(r.started_at, lo)
        b = min(r.ended_at or now, hi, now)
        while a < b:
            day = a.astimezone(tracking_domain.IST).date()
            _, day_end = tracking_domain.day_bounds(day)
            cut = min(b, day_end)
            out[str(r.user_id)][day] += (cut - a).total_seconds() / 60
            a = cut
    return out


async def visits_km(db: AsyncSession, caller: Caller, f: Filters) -> dict[str, Any]:
    """Per person over the window: days on duty, duty hours, visits, km. Saved days
    from tracking_day, today live; everything under the caller's tracking policies."""
    _need(caller, "visits-km", "tracking")
    from api.services.tracking import _people_in_scope  # kept local: tracking is a heavy module
    today = today_ist()
    now = dt.datetime.now(dt.UTC)
    p: dict[str, Any] = {"lo": f.lo, "hi": f.hi, "a": f.start, "b": f.end, "today": today}
    # active trackers in scope who ever went on duty or consented, and anyone with a
    # visible row in the window: a person who left or moved still shows (EC-6)
    ids = {str(r[0]) for r in (await db.execute(text(f"""
        SELECT u.id FROM app_user u WHERE {_people_in_scope(caller)}
           AND (EXISTS (SELECT 1 FROM duty_session d WHERE d.user_id = u.id)
                OR EXISTS (SELECT 1 FROM tracking_consent c WHERE c.user_id = u.id))
        UNION SELECT user_id FROM tracking_day WHERE day >= :a AND day <= :b
        UNION SELECT user_id FROM visit WHERE checkin_at >= :lo AND checkin_at < :hi
        UNION SELECT user_id FROM duty_session WHERE started_at < :hi AND (ended_at IS NULL OR ended_at > :lo)"""),
        p)).all()}
    if f.owners is not None:
        ids &= {o.lower() for o in f.owners}
    p["ids"] = sorted(ids)
    days = (await db.execute(text(
        "SELECT user_id, day, km, kept_points, mock_points FROM tracking_day "
        "WHERE user_id = ANY(CAST(:ids AS uuid[])) AND day >= :a AND day <= :b AND day < :today"), p)).all()
    visits = (await db.execute(text(
        "SELECT user_id, lead_id, partner_id, auto_closed FROM visit "
        "WHERE user_id = ANY(CAST(:ids AS uuid[])) AND checkin_at >= :lo AND checkin_at < :hi"), p)).all()
    duty = (await db.execute(text(
        "SELECT user_id, started_at, ended_at FROM duty_session WHERE user_id = ANY(CAST(:ids AS uuid[])) "
        "AND started_at < :hi AND (ended_at IS NULL OR ended_at > :lo)"), p)).all()
    minutes = _duty_minutes(duty, f.lo, f.hi, now)
    saved: dict[str, dict[dt.date, Any]] = defaultdict(dict)
    for d in days:
        saved[str(d.user_id)][d.day] = d
    live: dict[str, tuple[Decimal, int, int]] = {}
    if f.start <= today <= f.end and ids:
        # today in one query for everyone, the route's own order and filter (EC-11)
        a, b = tracking_domain.day_bounds(today)
        pts = (await db.execute(text(
            "SELECT user_id, recorded_at, lat, lng, accuracy_m, is_mock FROM location_point "
            "WHERE user_id = ANY(CAST(:ids AS uuid[])) AND recorded_at >= :pa AND recorded_at < :pb "
            "ORDER BY user_id, recorded_at, id"), {**p, "pa": a, "pb": b})).all()
        per: dict[str, list[Any]] = defaultdict(list)
        for r in pts:
            per[str(r.user_id)].append(r)
        for uid, rows in per.items():
            kept, _ = tracking_domain.route_fixes([tracking_domain.Fix(
                r.recorded_at, float(r.lat), float(r.lng),
                None if r.accuracy_m is None else float(r.accuracy_m)) for r in rows])
            live[uid] = (tracking_domain.km(tracking_domain.distance_m(kept)), len(kept),
                         sum(1 for r in rows if r.is_mock))
    who = {str(r.id): r for r in (await db.execute(text(
        "SELECT u.id, u.full_name, u.is_active AND u.deleted_at IS NULL AS active, r.code AS role_code, "
        "r.name AS role_name, ou.id AS office_id, ou.name AS office_name FROM app_user u "
        "LEFT JOIN role r ON r.id = u.role_id LEFT JOIN org_unit ou ON ou.id = u.org_unit_id "
        "WHERE u.id = ANY(CAST(:ids AS uuid[]))"), p)).all()}
    names = await people.resolve_ids(db, [i for i in ids if i not in who])
    per_visit: dict[str, list[Any]] = defaultdict(list)
    for v in visits:
        per_visit[str(v.user_id)].append(v)

    out: list[dict[str, Any]] = []
    for uid in ids:
        u = who.get(uid)
        dm = minutes.get(uid, {})
        duty_days = {d for d, m in dm.items() if m > 0}
        day_km: dict[dt.date, tuple[Decimal, int, int]] = {
            d: (Decimal(r.km), r.kept_points, r.mock_points) for d, r in saved.get(uid, {}).items()}
        if uid in live:
            day_km[today] = live[uid]
        km = sum((k for k, _, _ in day_km.values()), _KM0)
        km_on_duty = sum((day_km[d][0] for d in duty_days if d in day_km), _KM0)
        vs = per_visit.get(uid, [])
        out.append({
            "user": {"id": uid, "full_name": u.full_name if u else names.users.get(uid, ""),
                     "is_active": bool(u.active) if u else None},
            "role": {"code": u.role_code, "name": u.role_name} if u and u.role_code else None,
            "office": {"id": str(u.office_id), "name": u.office_name} if u and u.office_id else None,
            "days_on_duty": len(duty_days), "duty_hours": _hours(sum(dm.values())),
            "visits": len(vs), "visits_lead": sum(1 for v in vs if v.lead_id),
            "visits_partner": sum(1 for v in vs if v.partner_id),
            "visits_other": sum(1 for v in vs if not v.lead_id and not v.partner_id),
            "visits_auto_closed": sum(1 for v in vs if v.auto_closed),
            "km": str(km), "km_per_duty_day": (str((km_on_duty / len(duty_days)).quantize(Decimal("0.1"), ROUND_HALF_UP))
                                               if duty_days else None),
            "days_without_km": sum(1 for d in duty_days if d not in day_km or day_km[d][1] < 2),
            "days_with_mock": sum(1 for _, _, mk in day_km.values() if mk > 0),
            "km_today_live": f.start <= today <= f.end,
            "_km_on_duty": km_on_duty, "_minutes": sum(dm.values()),
        })
    out.sort(key=lambda r: (str(r["user"]["full_name"]).lower(), r["user"]["id"]))
    page, cut = _page(out)
    duty_days_total = sum(r["days_on_duty"] for r in out)
    km_on_duty_total = sum((r.pop("_km_on_duty") for r in out), _KM0)
    minutes_total = sum(r.pop("_minutes") for r in out)
    totals = {k: sum(r[k] for r in out) for k in ("days_on_duty", "visits", "visits_lead", "visits_partner",
                                                   "visits_other", "visits_auto_closed", "days_without_km",
                                                   "days_with_mock")}
    totals |= {"duty_hours": _hours(minutes_total),
               "km": str(sum((Decimal(r["km"]) for r in out), _KM0)),
               "km_per_duty_day": (str((km_on_duty_total / duty_days_total).quantize(Decimal("0.1"), ROUND_HALF_UP))
                                   if duty_days_total else None)}
    # FS-021 rule 11: one row per other person the caller now sees, with the range
    seen = [r["user"]["id"] for r in page if r["user"]["id"] != caller.user_id]
    if seen:
        await db.execute(text(
            "INSERT INTO tracking_view_log (viewer_id, subject_user_id, what, viewed_date, viewed_to) "
            "SELECT CAST(:me AS uuid), s, 'km_report', :a, :b FROM unnest(CAST(:s AS uuid[])) s"),
            {"me": caller.user_id, "s": seen, "a": f.start, "b": f.end})
    return {"rows": page, "truncated": cut, "row_count": len(out), "filters": f.out(), "totals": totals}

