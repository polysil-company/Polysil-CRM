"""Put failed quotation and order PDFs back in the render queue.

    python scripts/requeue_pdfs.py
    python scripts/requeue_pdfs.py --remake-orders 4 [--dry-run]
    python scripts/requeue_pdfs.py --restore-orders [--dry-run]

A render that fails five times stays `failed` (FS-005, FS-012). Before R2 existed on
staging every render failed that way (ISS-094), so once storage works those
documents need one more go. This resets them to `pending` with a fresh attempt
count; the worker renders them on its next pass.

A quotation's share link goes out after its render while
`WHATSAPP_TEMPLATE_QUOTATION_SHARE` is set, so only live quotations come back: the
current version, not deleted, and sent, viewed or in negotiation. A superseded,
expired, rejected or accepted one keeps its failed PDF rather than sending the
farmer a late link to a dead quotation (PR 11 review). An order's messages went
out at approval, not at render.

Run it only once storage works on the box (the API reports `storage_available` on
`GET /complaints/stats`): otherwise each render fails five times again. The tools
container cannot check that itself, because compose gives it no R2 settings, and
it needs none to reset rows.

With `--remake-orders N` it does one other job and nothing else: orders whose PDFs are
ready are rendered again when they have N items or more (BE-063: a changed layout).
The figures are the stored ones. Until the worker gets to it, seconds each, such an
order says its PDF is being made. The old file stays in storage. Run it after the
deploy, or the old worker prints the old layout again. `--dry-run` only lists them.
Start with a high N, so one or two orders show that it works.

A remake that fails is tried again for over an hour, then the order is `failed` and
nobody can open its PDF, though the old file is still there. `--restore-orders` gives
those orders their old file back. A failed order that still has a file is always a
failed remake: an amendment clears both files.

Runs as the table owner (the tools container's connection), like
`sync_message_templates.py`. Cancelled orders are left alone: their PDF is
withdrawn on cancel.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# run as `python scripts/...`: the repository root is not on the path otherwise
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from typing import Any  # noqa: E402

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from api.db.session import async_session_factory  # noqa: E402


async def requeue_rows(session: AsyncSession) -> tuple[list[Any], list[Any]]:
    """Reset the failed renders that may still render; the caller owns the transaction."""
    quotations = (await session.execute(text(
        "UPDATE quotation SET pdf_state = 'pending', pdf_attempts = 0, pdf_error = NULL, "
        "pdf_next_attempt_at = now(), pdf_lease_until = NULL, pdf_lease_token = NULL "
        "WHERE pdf_state = 'failed' AND superseded_by_id IS NULL AND deleted_at IS NULL "
        "AND status IN ('sent', 'viewed', 'negotiation') RETURNING id"))).all()
    orders = (await session.execute(text(
        "UPDATE sales_order SET pdf_state = 'pending', pdf_attempts = 0, pdf_error = NULL, "
        "pdf_next_attempt_at = now(), pdf_lease = NULL, pdf_lease_until = NULL "
        "WHERE pdf_state = 'failed' AND status <> 'cancelled' RETURNING id"))).all()
    # FS-091 (plan review R-3): an internal copy that gave up on a ready order; the
    # customer copy is left as it is
    internal = (await session.execute(text(
        "UPDATE sales_order SET pdf_internal_attempts = 0, pdf_internal_error = NULL, "
        "pdf_next_attempt_at = now(), pdf_lease = NULL, pdf_lease_until = NULL "
        "WHERE pdf_state = 'ready' AND pdf_internal_key IS NULL AND status <> 'cancelled' "
        "AND deleted_at IS NULL AND pdf_internal_attempts >= 5 "
        # a live render keeps its lease (code review F-3)
        "AND COALESCE(pdf_lease_until, '-infinity') < now() RETURNING id"))).all()
    return list(quotations), list(orders) + [r for r in internal if r not in orders]


async def remake_order_rows(session: AsyncSession, min_items: int) -> list[Any]:
    """Ready orders with this many items or more, back in the queue for both copies. A
    cancelled order has no PDF, and one being rendered now is left to finish."""
    return list((await session.execute(text(
        "UPDATE sales_order o SET pdf_state = 'pending', pdf_attempts = 0, pdf_error = NULL, "
        "pdf_internal_attempts = 0, pdf_internal_error = NULL, pdf_next_attempt_at = now(), "
        "pdf_lease = NULL, pdf_lease_until = NULL "
        "WHERE o.pdf_state = 'ready' AND o.status <> 'cancelled' AND o.deleted_at IS NULL "
        "AND COALESCE(o.pdf_lease_until, '-infinity') < now() "
        "AND (SELECT count(*) FROM order_line l WHERE l.sales_order_id = o.id) >= :n "
        "RETURNING o.id, o.order_no::text AS order_no"), {"n": min_items})).all())


async def restore_order_rows(session: AsyncSession) -> list[Any]:
    """Orders whose remake did not work, back on the file they had. One waiting for its
    next try after a failure counts; one being rendered now is left to finish."""
    return list((await session.execute(text(
        "UPDATE sales_order o SET pdf_state = 'ready', pdf_attempts = 0, pdf_error = NULL, "
        "pdf_lease = NULL, pdf_lease_until = NULL "
        "WHERE (o.pdf_state = 'failed' OR (o.pdf_state = 'pending' AND o.pdf_error IS NOT NULL)) "
        "AND o.pdf_key IS NOT NULL AND o.status <> 'cancelled' AND o.deleted_at IS NULL "
        "RETURNING o.id, o.order_no::text AS order_no"))).all())


async def change_orders(min_items: int | None, *, dry_run: bool) -> int:
    """Remake the orders with this many items or more; with None, restore."""
    async with async_session_factory() as session, session.begin() as tx:
        orders = await (restore_order_rows(session) if min_items is None
                        else remake_order_rows(session, min_items))
        if dry_run:
            await tx.rollback()
    for no in sorted(str(r.order_no) for r in orders):
        print(f"  {no}")
    what = ("back on their old PDF" if min_items is None
            else f"with {min_items} items or more to make again")
    print(f"requeue-pdfs: {len(orders)} order(s) {what}"
          + ("; dry run, nothing was changed" if dry_run else ""))
    return 0


async def requeue() -> int:
    async with async_session_factory() as session, session.begin():
        quotations, orders = await requeue_rows(session)
    print(f"requeue-pdfs: {len(quotations)} quotation(s) and {len(orders)} order(s) "
          "back in the queue")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Put order and quotation PDFs back in the queue.")
    parser.add_argument("--remake-orders", type=int, metavar="N",
                        help="render ready orders with N items or more again")
    parser.add_argument("--restore-orders", action="store_true",
                        help="orders whose remake failed: back on the PDF they had")
    parser.add_argument("--dry-run", action="store_true",
                        help="with --remake-orders or --restore-orders: only list")
    args = parser.parse_args()
    if args.remake_orders is not None and args.remake_orders < 1:
        parser.error("--remake-orders takes 1 or more")
    if args.remake_orders is not None and args.restore_orders:
        parser.error("one of --remake-orders and --restore-orders")
    if args.remake_orders is None and not args.restore_orders:
        if args.dry_run:
            parser.error("--dry-run goes with --remake-orders or "
                         "--restore-orders")
        raise SystemExit(asyncio.run(requeue()))
    raise SystemExit(asyncio.run(change_orders(args.remake_orders, dry_run=args.dry_run)))
