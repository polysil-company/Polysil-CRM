"""Scheduled jobs.

Populated as features land. FS-001 contributes the retention purge for `session`
and `login_attempt` (EC-15): both hold IP addresses against named identifiers,
which is personal data under DPDP, and every other table here already has a
retention answer.
"""

from __future__ import annotations

from arq import cron

from worker.jobs.android import android_release_refresh
from worker.jobs.complaints import complaint_escalation
from worker.jobs.email import email_collect, email_drain, email_morning
from worker.jobs.leads import lead_dormancy
from worker.jobs.orders import order_render_due
from worker.jobs.outbox import outbox_drain, purge_expired_sessions
from worker.jobs.quotations import quotation_expire, quotation_render_due
from worker.jobs.schemes import scheme_nightly
from worker.jobs.tracking import (
    location_point_purge,
    tracking_auto_end,
    tracking_day_km,
    visit_auto_close,
)
from worker.jobs.usage import usage_nightly

CRON_JOBS: list = [
    # Every ten seconds. An OTP that arrives a minute after it was asked for is a
    # support call, and the query is a partial-index lookup that finds nothing
    # almost every time it runs.
    cron(outbox_drain, second={0, 10, 20, 30, 40, 50}, run_at_startup=True),
    # Nightly, off-peak. Deleting personal data is not urgent; doing it at all is.
    cron(purge_expired_sessions, hour=3, minute=17),
    # FS-005: a sent quotation's PDF, within seconds of the send. One lease per
    # document; the claim finds nothing almost every time it runs.
    cron(quotation_render_due, second={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55},
         run_at_startup=True),
    # 00:05 IST is 18:35 UTC. arq computes the next run from the process clock, so
    # worker/main.py asserts TZ is UTC (plan review R-18); the date itself is
    # passed in as today_ist(), never read from current_date.
    cron(quotation_expire, hour=18, minute=35),
    # FS-012: an approved order's PDF. Offset from the quotation tick so the two
    # renders do not start in the same second.
    cron(order_render_due, second={2, 7, 12, 17, 22, 27, 32, 37, 42, 47, 52, 57},
         run_at_startup=True),
    # FS-031: 00:20 IST is 18:50 UTC. Expire credits, then credit ended periods.
    cron(scheme_nightly, hour=18, minute=50),
    # FS-021: an idle duty ends and a day-old visit closes within five minutes;
    # points past retention go nightly, beside the session purge.
    cron(tracking_auto_end, minute=set(range(0, 60, 5))),
    cron(visit_auto_close, minute=set(range(1, 60, 5))),
    cron(location_point_purge, hour=3, minute=23),
    # FS-106: each person's km per day, from the days whose points changed. Minute 40
    # UTC is :10 IST, so yesterday is saved by 00:10. arq runs a tick once (unique id).
    cron(tracking_day_km, minute=40, timeout=280),
    # FS-035: 00:30 IST is 19:00 UTC, after the quotation expiry, so a quotation that
    # expired tonight no longer keeps its lead open.
    cron(lead_dormancy, hour=19, minute=0),
    # FS-028: a missed complaint target rings within five minutes; minutes 0 and 1
    # are tracking's, so this takes 2
    cron(complaint_escalation, minute=set(range(2, 60, 5))),
    # FS-078: email. Collect at minute 3, 8, 13 ..., clear of tracking and complaints;
    # the drain at seconds 15 and 45, between the WhatsApp ticks; the morning
    # summary every 10 minutes 02:00 to 05:50 UTC Monday to Saturday, and the job
    # itself keeps 08:00 to 11:00 IST
    cron(email_collect, minute=set(range(3, 60, 5))),
    cron(email_drain, second={15, 45}),
    cron(email_morning, weekday={0, 1, 2, 3, 4, 5}, hour={2, 3, 4, 5},
         minute={0, 10, 20, 30, 40, 50}),
    # FS-111: yesterday's usage counts at 00:40 IST, before the sign-in records' purge
    cron(usage_nightly, hour=19, minute=10),
    # FS-101: the Android release from GitHub at minute 4, 9, 14 ..., and at startup
    # so a deploy answers at once; 12 GitHub calls an hour
    cron(android_release_refresh, minute=set(range(4, 60, 5)), run_at_startup=True, timeout=90),
]
