"""FastAPI application factory.

Owns the app lifecycle: build the container, create tables, optionally run the
outbox/reconcile worker in-process (dev), and expose Swagger UI at /docs.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.container import Container
from app.api.errors import register_error_handlers
from app.api.routers import admin, contracts, leads, webhooks
from app.infrastructure.config import get_settings
from app.infrastructure.worker.scheduler import start_scheduler

DESCRIPTION = """
Custom CRM that integrates with **ERPNext** as the accounting backend.

Pipeline: **Lead → Contract → E-signature → ERPNext Sales Invoice → Payment**.

The CRM owns leads, contracts and the pipeline; ERPNext owns invoices and
accounting. Invoice creation runs through a transactional outbox + worker with
retries, idempotency and reconciliation.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    container = Container(settings)
    container.create_all()
    app.state.container = container

    scheduler = start_scheduler(container, settings) if settings.run_worker_in_process else None
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        container.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=DESCRIPTION,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(leads.router)
    app.include_router(contracts.router)
    app.include_router(webhooks.router)
    app.include_router(admin.router)
    return app


app = create_app()
