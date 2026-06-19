"""Standalone worker process entrypoint (the dedicated `worker` container).

Runs the same outbox + reconciliation scheduler as the in-process dev worker, but
on its own so the API stays a thin, scalable request handler.
"""

from __future__ import annotations

import logging
import signal
import threading

from app.api.container import Container
from app.infrastructure.config import get_settings
from app.infrastructure.worker.scheduler import start_scheduler


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    container = Container(settings)
    container.create_all()
    scheduler = start_scheduler(container, settings)

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    stop.wait()
    scheduler.shutdown(wait=False)
    container.dispose()


if __name__ == "__main__":
    main()
