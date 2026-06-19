from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.container import Container
from app.api.dependencies import get_container
from app.api.schemas import HealthResponse, ReconcileResponse

router = APIRouter(tags=["admin"])


@router.get("/health", response_model=HealthResponse)
def health(c: Container = Depends(get_container)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        erpnext_mode=c.settings.erpnext_mode,
        erpnext_reachable=c.erpnext.health(),
    )


@router.post("/admin/reconcile", response_model=ReconcileResponse)
def reconcile(c: Container = Depends(get_container)) -> ReconcileResponse:
    """Reconcile CRM state against ERPNext (recover lost invoice responses, sync
    payments, re-queue failed jobs)."""
    return ReconcileResponse(**c.reconcile.execute().as_dict())


@router.post("/admin/process-outbox")
def process_outbox(c: Container = Depends(get_container)) -> dict:
    """Drain due invoice jobs now (useful in tests / when no worker runs in-process)."""
    return {"processed": c.process_outbox.run_once()}
