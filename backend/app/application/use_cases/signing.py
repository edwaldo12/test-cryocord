from __future__ import annotations

from app.application.ports.clock import Clock
from app.application.ports.providers import EsignProvider, SignatureEnvelope
from app.application.services import complete_signing
from app.application.types import UowFactory
from app.domain.entities import Contract
from app.domain.enums import SignatureStatus
from app.domain.errors import NotFoundError

ESIGN_PROVIDER = "esignature"


class HandleEsignatureWebhook:
    """Idempotent e-signature callback. A repeated provider_event_id is a no-op,
    so duplicate webhooks never create a second invoice."""

    def __init__(self, uow_factory: UowFactory, clock: Clock, max_attempts: int) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._max_attempts = max_attempts

    def execute(
        self, *, contract_id: int, signature_status: SignatureStatus, provider_event_id: str
    ) -> Contract:
        now = self._clock.now()
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")

            if uow.processed_events.exists(ESIGN_PROVIDER, provider_event_id):
                return contract

            uow.processed_events.add(ESIGN_PROVIDER, provider_event_id, now)

            if signature_status == SignatureStatus.SIGNED:
                complete_signing(uow, contract, now=now, max_attempts=self._max_attempts)
            elif signature_status == SignatureStatus.DECLINED:
                contract.signature_status = SignatureStatus.DECLINED
                contract.updated_at = now
                uow.contracts.update(contract)

            uow.commit()
            return contract


class SendForSignature:
    """Mock e-signature *provider sandbox*: simulates dispatching the contract to a
    DocuSign-style provider. When ``auto_callback`` is on, it immediately fires the
    signed webhook back, mimicking the provider's asynchronous callback."""

    def __init__(
        self,
        uow_factory: UowFactory,
        clock: Clock,
        esign_provider: EsignProvider,
        webhook: HandleEsignatureWebhook,
        auto_callback: bool,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._provider = esign_provider
        self._webhook = webhook
        self._auto_callback = auto_callback

    def execute(self, contract_id: int) -> tuple[Contract, SignatureEnvelope]:
        now = self._clock.now()
        with self._uow_factory() as uow:
            contract = uow.contracts.get(contract_id)
            if contract is None:
                raise NotFoundError(f"Contract {contract_id} not found")
            customer = uow.customers.get(contract.customer_id)
            customer_name = customer.name if customer else "Customer"

            envelope = self._provider.send_for_signature(
                contract_id=contract_id, customer_name=customer_name, title=contract.title
            )
            contract.mark_sent_for_signature(now)
            contract.extra = {**contract.extra, "esign_envelope_id": envelope.envelope_id}
            uow.contracts.update(contract)
            uow.commit()

        if self._auto_callback:
            contract = self._webhook.execute(
                contract_id=contract_id,
                signature_status=SignatureStatus.SIGNED,
                provider_event_id=envelope.event_id,
            )
        return contract, envelope
