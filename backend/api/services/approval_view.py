"""An approval chain as the API shows it, for any document the engine approves
(FS-011 orders, FS-013 quotations). A dealer sees each step's role, outcome and
time, never who decided or why."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.approvals import Approval, ApprovalStep
from api.schemas.leads import UserRef
from api.services import people


def _iso(v: Any) -> str | None:
    return None if v is None else v.isoformat()


async def load(db: AsyncSession, doc_type: str, entity_id: str, portal: bool,
               request_id: str | None = None) -> tuple[Approval | None, Any]:
    """The named request of the document, or its latest. The second value is the raw
    request and step rows, for callers that read more than the view."""
    req = (await db.execute(text(
        "SELECT id, status::text AS status, remark FROM approval_request "
        "WHERE doc_type = :d AND entity_id = CAST(:e AS uuid) "
        "AND (CAST(:r AS uuid) IS NULL OR id = CAST(:r AS uuid)) "
        "ORDER BY created_at DESC, id DESC LIMIT 1"),
        {"d": doc_type, "e": entity_id, "r": request_id})).one_or_none()
    if req is None:
        return None, None
    steps = (await db.execute(text(
        "SELECT s.id, s.seq, r.code::text AS role, dr.code::text AS decided_role, "
        "s.decision::text AS decision, s.approver_user_id, u.full_name, s.remark, s.decided_at "
        "FROM approval_step s JOIN role r ON r.id = s.approver_role_id "
        "LEFT JOIN role dr ON dr.id = s.decided_role_id "
        "LEFT JOIN app_user u ON u.id = s.approver_user_id "
        "WHERE s.request_id = CAST(:r AS uuid) ORDER BY s.seq"), {"r": str(req.id)})).all()
    names = (people.Names() if portal
             else await people.resolve(db, steps, [("approver_user_id", "full_name")]))
    # walk 10 Oct F-11: the step waiting now, when its own role has nobody to decide
    # it, is with a higher manager; the order page said "Waiting on District Manager"
    # for eight days while the State Manager had it in her inbox
    waiting = next((s for s in steps if s.decision is None), None)
    stalled_id = None
    if waiting is not None and req.status == "pending" and not portal and (await db.execute(
            text("SELECT approval_waiting_stalled(CAST(:r AS uuid))"),
            {"r": str(req.id)})).scalar_one():
        stalled_id = waiting.id
    # FS-099: the person the waiting step goes to, when the named chain picks one
    person = None
    if waiting is not None and req.status == "pending" and not portal and stalled_id is None:
        p = (await db.execute(text(
            "SELECT user_id, full_name FROM approval_waiting_person(CAST(:s AS uuid))"),
            {"s": str(waiting.id)})).one_or_none()
        if p is not None:
            person = UserRef(id=str(p.user_id), full_name=p.full_name)
    out = []
    for s in steps:
        out.append(ApprovalStep(
            id=str(s.id), seq=s.seq, role=s.role,
            decided_role=s.decided_role if s.decided_role and s.decided_role != s.role else None,
            decision=s.decision, by=None if portal else names.user(s.approver_user_id, s.full_name),
            remark=None if portal else s.remark, decided_at=_iso(s.decided_at),
            stalled=s.id == stalled_id,
            waiting_on_person=person if waiting is not None and s.id == waiting.id else None))
    return Approval(request_id=str(req.id), status=req.status, steps=out,
                    request_remark=None if portal else req.remark), (req, steps)
