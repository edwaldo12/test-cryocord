"""Single source of truth for legal lead-pipeline and contract transitions.

Pure and deterministic so it can be exhaustively unit-tested and cannot be
bypassed — the entities call into it rather than mutating state directly.
"""

from __future__ import annotations

from app.domain.enums import ContractStatus, LeadStage

LEAD_STAGE_ORDER: tuple[LeadStage, ...] = (
    LeadStage.NEW,
    LeadStage.CONTACTED,
    LeadStage.QUALIFIED,
    LeadStage.NEGOTIATION,
    LeadStage.CONTRACT_CREATED,
    LeadStage.SIGNED,
    LeadStage.INVOICED,
    LeadStage.PAID,
)

# Stages a human may set via PATCH /leads/{id}/stage. Everything from
# CONTRACT_CREATED onward is system-driven to keep CRM/ERPNext state honest.
MANUAL_LEAD_STAGES: frozenset[LeadStage] = frozenset(
    {LeadStage.CONTACTED, LeadStage.QUALIFIED, LeadStage.NEGOTIATION}
)


def is_forward_stage(current: LeadStage, target: LeadStage) -> bool:
    return LEAD_STAGE_ORDER.index(target) > LEAD_STAGE_ORDER.index(current)


def can_manually_set_stage(current: LeadStage, target: LeadStage) -> bool:
    """Reject non-manual targets, backward moves, and duplicate (same-stage) moves."""
    return target in MANUAL_LEAD_STAGES and is_forward_stage(current, target)


CONTRACT_STATUS_ORDER: tuple[ContractStatus, ...] = (
    ContractStatus.DRAFT,
    ContractStatus.SIGNED,
    ContractStatus.INVOICED,
    ContractStatus.PAID,
)


def is_forward_status(current: ContractStatus, target: ContractStatus) -> bool:
    return CONTRACT_STATUS_ORDER.index(target) > CONTRACT_STATUS_ORDER.index(current)
