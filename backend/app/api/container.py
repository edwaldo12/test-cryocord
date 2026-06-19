"""Composition root: constructs adapters and use cases once and wires them with
constructor injection. The only place concrete implementations are chosen."""

from __future__ import annotations

from app.application.use_cases.contracts import (
    CreateContract,
    GetContract,
    ListContracts,
    RetryInvoice,
    SignContract,
)
from app.application.use_cases.invoicing import ProcessInvoiceOutbox
from app.application.use_cases.leads import (
    CreateLead,
    GetLead,
    ListLeads,
    UpdateLeadStage,
)
from app.application.use_cases.payments import CreatePayment, HandlePaymentWebhook
from app.application.use_cases.reconcile import Reconcile
from app.application.use_cases.signing import HandleEsignatureWebhook, SendForSignature
from app.infrastructure.config import Settings
from app.infrastructure.db.session import create_all, make_engine, make_session_factory
from app.infrastructure.db.unit_of_work import SqlUnitOfWork
from app.infrastructure.erpnext.factory import build_erpnext
from app.infrastructure.providers.http import HttpEsignProvider, HttpPaymentGateway
from app.infrastructure.providers.mock import MockEsignProvider, MockPaymentGateway
from app.infrastructure.system import SystemClock, UuidGenerator


class Container:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine = make_engine(settings.database_url)
        self.session_factory = make_session_factory(self.engine)
        self.clock = SystemClock()
        self.ids = UuidGenerator()
        self.erpnext = build_erpnext(settings)

        # Provider sandboxes: the standalone HTTP server when a URL is configured
        # (it delivers the webhook back over the network), else fast in-process
        # mocks that fire the webhook synchronously via auto_callback.
        if settings.esign_provider_url:
            self.esign_provider = HttpEsignProvider(
                settings.esign_provider_url, settings.crm_public_url
            )
            esign_auto = False
        else:
            self.esign_provider = MockEsignProvider(self.ids)
            esign_auto = settings.esign_auto_sign

        if settings.payment_gateway_url:
            self.payment_gateway = HttpPaymentGateway(
                settings.payment_gateway_url, settings.crm_public_url
            )
            payment_auto = False
        else:
            self.payment_gateway = MockPaymentGateway(self.ids)
            payment_auto = settings.payment_auto_capture

        max_attempts = settings.outbox_max_attempts

        # Leads
        self.create_lead = CreateLead(self._uow, self.clock)
        self.update_lead_stage = UpdateLeadStage(self._uow, self.clock)
        self.get_lead = GetLead(self._uow)
        self.list_leads = ListLeads(self._uow)

        # Contracts
        self.create_contract = CreateContract(self._uow, self.clock, self.ids)
        self.sign_contract = SignContract(self._uow, self.clock, max_attempts)
        self.retry_invoice = RetryInvoice(self._uow, self.clock, max_attempts)
        self.get_contract = GetContract(self._uow)
        self.list_contracts = ListContracts(self._uow)

        # E-signature
        self.handle_esignature = HandleEsignatureWebhook(self._uow, self.clock, max_attempts)
        self.send_for_signature = SendForSignature(
            self._uow, self.clock, self.esign_provider, self.handle_esignature, esign_auto
        )

        # Payment
        self.handle_payment = HandlePaymentWebhook(self._uow, self.clock)
        self.create_payment = CreatePayment(
            self._uow, self.clock, self.payment_gateway, self.handle_payment, payment_auto
        )

        # Background jobs
        self.process_outbox = ProcessInvoiceOutbox(
            self._uow,
            self.clock,
            self.erpnext,
            batch_size=settings.outbox_batch_size,
            backoff_base_seconds=settings.outbox_backoff_base_seconds,
            backoff_factor=settings.outbox_backoff_factor,
            backoff_max_seconds=settings.outbox_backoff_max_seconds,
            lease_seconds=settings.outbox_lease_seconds,
        )
        self.reconcile = Reconcile(self._uow, self.clock, self.erpnext, max_attempts=max_attempts)

    def _uow(self) -> SqlUnitOfWork:
        return SqlUnitOfWork(self.session_factory)

    def create_all(self) -> None:
        create_all(self.engine)

    def dispose(self) -> None:
        close = getattr(self.erpnext, "close", None)
        if callable(close):
            close()
        self.engine.dispose()
