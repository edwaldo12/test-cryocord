from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.domain.entities import Contract, Lead
from app.domain.enums import ContractStatus, InvoiceStatus, LeadStage, PaymentStatus
from app.domain.errors import InvalidStageTransition, ValidationError

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _contract() -> Contract:
    return Contract.create(
        lead_id=1,
        customer_id=1,
        title="Service Package A",
        amount=Decimal("50000"),
        currency="myr",
        idempotency_key="key-1",
        now=NOW,
    )


def test_contract_create_normalizes_and_validates():
    c = _contract()
    assert c.currency == "MYR"
    assert c.status == ContractStatus.DRAFT
    with pytest.raises(ValidationError):
        Contract.create(
            lead_id=1, customer_id=1, title="x", amount=Decimal("0"),
            currency="MYR", idempotency_key="k", now=NOW,
        )


def test_sign_is_idempotent():
    c = _contract()
    assert c.sign(NOW) is True
    assert c.status == ContractStatus.SIGNED
    assert c.sign(NOW) is False  # duplicate signing -> no transition


def test_can_create_invoice_only_after_signing():
    c = _contract()
    assert c.can_create_invoice() is False  # DRAFT
    c.sign(NOW)
    assert c.can_create_invoice() is True


def test_mark_invoice_created_is_idempotent_and_advances_status():
    c = _contract()
    c.sign(NOW)
    c.begin_invoice(NOW)
    assert c.mark_invoice_created("ACC-SINV-2026-00001", NOW) is True
    assert c.status == ContractStatus.INVOICED
    assert c.invoice_status == InvoiceStatus.CREATED
    # second delivery does not overwrite or duplicate
    assert c.mark_invoice_created("OTHER", NOW) is False
    assert c.erpnext_invoice_id == "ACC-SINV-2026-00001"


def test_mark_paid_idempotent_and_requires_invoiced_to_advance_status():
    c = _contract()
    c.sign(NOW)
    # paid before invoicing: payment recorded but status stays SIGNED
    assert c.mark_paid(NOW, amount=Decimal("50000")) is True
    assert c.payment_status == PaymentStatus.PAID
    assert c.status == ContractStatus.SIGNED
    assert c.mark_paid(NOW) is False  # idempotent


def test_lead_manual_stage_rejects_backward():
    lead = Lead.create(
        name="A", email=None, phone=None, source=None, assigned_to=None, now=NOW
    )
    lead.change_stage_manually(LeadStage.QUALIFIED, NOW)
    with pytest.raises(InvalidStageTransition):
        lead.change_stage_manually(LeadStage.CONTACTED, NOW)
