from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.container import Container
from app.api.dependencies import get_container
from app.api.schemas import (
    ContractCreate,
    ContractResponse,
    CreatePaymentResponse,
    SendForSignatureResponse,
)
from app.application.use_cases.contracts import CreateContractInput

router = APIRouter(prefix="/contracts", tags=["contracts"])


@router.post("", response_model=ContractResponse, status_code=status.HTTP_201_CREATED)
def create_contract(
    body: ContractCreate, c: Container = Depends(get_container)
) -> ContractResponse:
    contract = c.create_contract.execute(
        CreateContractInput(
            lead_id=body.lead_id,
            customer_name=body.customer_name,
            contract_title=body.contract_title,
            amount=body.amount,
            currency=body.currency,
            customer_email=body.customer_email,
        )
    )
    return ContractResponse.model_validate(contract)


@router.get("", response_model=list[ContractResponse])
def list_contracts(c: Container = Depends(get_container)) -> list[ContractResponse]:
    return [ContractResponse.model_validate(x) for x in c.list_contracts.execute()]


@router.get("/{contract_id}", response_model=ContractResponse)
def get_contract(contract_id: int, c: Container = Depends(get_container)) -> ContractResponse:
    return ContractResponse.model_validate(c.get_contract.execute(contract_id))


@router.post("/{contract_id}/sign", response_model=ContractResponse)
def sign_contract(contract_id: int, c: Container = Depends(get_container)) -> ContractResponse:
    """Manual signing (e-signature Option A). Triggers ERPNext invoice creation."""
    return ContractResponse.model_validate(c.sign_contract.execute(contract_id))


@router.post("/{contract_id}/send-for-signature", response_model=SendForSignatureResponse)
def send_for_signature(
    contract_id: int, c: Container = Depends(get_container)
) -> SendForSignatureResponse:
    """Mock e-signature provider sandbox: dispatch the contract and (by default)
    receive the signed callback."""
    contract, envelope = c.send_for_signature.execute(contract_id)
    return SendForSignatureResponse(
        envelope_id=envelope.envelope_id,
        signing_url=envelope.signing_url,
        provider_event_id=envelope.event_id,
        contract=ContractResponse.model_validate(contract),
    )


@router.post("/{contract_id}/create-payment", response_model=CreatePaymentResponse)
def create_payment(
    contract_id: int, c: Container = Depends(get_container)
) -> CreatePaymentResponse:
    """Mock payment gateway sandbox: create a payment intent and (by default)
    receive the paid callback."""
    contract, intent = c.create_payment.execute(contract_id)
    return CreatePaymentResponse(
        intent_id=intent.intent_id,
        payment_url=intent.payment_url,
        provider_event_id=intent.event_id,
        contract=ContractResponse.model_validate(contract),
    )


@router.post("/{contract_id}/retry-invoice", response_model=ContractResponse)
def retry_invoice(contract_id: int, c: Container = Depends(get_container)) -> ContractResponse:
    """Re-arm a FAILED ERPNext invoice job for another attempt."""
    return ContractResponse.model_validate(c.retry_invoice.execute(contract_id))
