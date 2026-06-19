"""APScheduler wiring for the two background jobs: draining the invoice outbox
and periodic reconciliation. Used both in-process (dev) and in the dedicated
worker container (production-grade queue)."""

from __future__ import annotations

import logging
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler

from app.api.container import Container
from app.infrastructure.config import Settings

logger = logging.getLogger("crm.worker")


def _safe(fn: Callable[[], object], name: str) -> None:
    try:
        fn()
    except Exception:
        logger.exception("scheduled job '%s' failed", name)


def start_scheduler(container: Container, settings: Settings) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        lambda: _safe(container.process_outbox.run_once, "outbox"),
        trigger="interval",
        seconds=settings.outbox_poll_interval_seconds,
        id="outbox",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        lambda: _safe(container.reconcile.execute, "reconcile"),
        trigger="interval",
        seconds=settings.reconcile_interval_seconds,
        id="reconcile",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info(
        "worker started: outbox every %ss, reconcile every %ss",
        settings.outbox_poll_interval_seconds,
        settings.reconcile_interval_seconds,
    )
    return scheduler
