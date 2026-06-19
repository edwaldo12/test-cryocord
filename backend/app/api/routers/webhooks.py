from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.container import Container
from app.api.dependencies import get_container
from app.api.schemas import ContractResponse, EsignatureWebhook, PaymentWebhook

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/esignature", response_model=ContractResponse)
def esignature_webhook(
    body: EsignatureWebhook, c: Container = Depends(get_container)
) -> ContractResponse:
    """E-signature provider callback (Option B). Idempotent on provider_event_id;
    a SIGNED event triggers ERPNext invoice creation exactly once."""
    contract = c.handle_esignature.execute(
        contract_id=body.contract_id,
        signature_status=body.signature_status,
        provider_event_id=body.provider_event_id,
    )
    return ContractResponse.model_validate(contract)


@router.post("/payment", response_model=ContractResponse)
def payment_webhook(
    body: PaymentWebhook, c: Container = Depends(get_container)
) -> ContractResponse:
    """Payment gateway callback. Idempotent; updates payment state only and never
    creates another invoice."""
    contract = c.handle_payment.execute(
        contract_id=body.contract_id,
        payment_status=body.payment_status,
        provider_event_id=body.provider_event_id,
        amount=body.amount,
        currency=body.currency,
    )
    return ContractResponse.model_validate(contract)
