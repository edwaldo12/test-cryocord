from __future__ import annotations

import pytest

from app.domain.enums import ContractStatus, LeadStage
from app.domain.state_machine import (
    can_manually_set_stage,
    is_forward_stage,
    is_forward_status,
)


@pytest.mark.parametrize(
    "current,target",
    [
        (LeadStage.NEW, LeadStage.CONTACTED),
        (LeadStage.CONTACTED, LeadStage.QUALIFIED),
        (LeadStage.QUALIFIED, LeadStage.NEGOTIATION),
        (LeadStage.NEW, LeadStage.NEGOTIATION),  # forward skip allowed
    ],
)
def test_manual_stage_forward_moves_allowed(current, target):
    assert can_manually_set_stage(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        (LeadStage.CONTACTED, LeadStage.NEW),  # backward
        (LeadStage.CONTACTED, LeadStage.CONTACTED),  # duplicate
        (LeadStage.NEGOTIATION, LeadStage.CONTRACT_CREATED),  # system-owned target
        (LeadStage.QUALIFIED, LeadStage.SIGNED),  # system-owned target
    ],
)
def test_manual_stage_invalid_or_duplicate_rejected(current, target):
    assert not can_manually_set_stage(current, target)


def test_lead_pipeline_is_forward_only():
    assert is_forward_stage(LeadStage.NEW, LeadStage.PAID)
    assert not is_forward_stage(LeadStage.PAID, LeadStage.NEW)
    assert not is_forward_stage(LeadStage.SIGNED, LeadStage.SIGNED)


def test_contract_status_is_forward_only():
    assert is_forward_status(ContractStatus.DRAFT, ContractStatus.SIGNED)
    assert is_forward_status(ContractStatus.SIGNED, ContractStatus.INVOICED)
    assert not is_forward_status(ContractStatus.INVOICED, ContractStatus.SIGNED)
