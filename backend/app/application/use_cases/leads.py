from __future__ import annotations

from dataclasses import dataclass

from app.application.ports.clock import Clock
from app.application.types import UowFactory
from app.domain.entities import Lead
from app.domain.enums import LeadStage
from app.domain.errors import NotFoundError


@dataclass(frozen=True)
class CreateLeadInput:
    name: str
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    assigned_to: str | None = None


class CreateLead:
    def __init__(self, uow_factory: UowFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(self, data: CreateLeadInput) -> Lead:
        with self._uow_factory() as uow:
            lead = Lead.create(
                name=data.name,
                email=data.email,
                phone=data.phone,
                source=data.source,
                assigned_to=data.assigned_to,
                now=self._clock.now(),
            )
            lead = uow.leads.add(lead)
            uow.commit()
            return lead


class UpdateLeadStage:
    def __init__(self, uow_factory: UowFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(self, lead_id: int, target: LeadStage) -> Lead:
        with self._uow_factory() as uow:
            lead = uow.leads.get(lead_id)
            if lead is None:
                raise NotFoundError(f"Lead {lead_id} not found")
            lead.change_stage_manually(target, self._clock.now())
            lead = uow.leads.update(lead)
            uow.commit()
            return lead


class GetLead:
    def __init__(self, uow_factory: UowFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self, lead_id: int) -> Lead:
        with self._uow_factory() as uow:
            lead = uow.leads.get(lead_id)
            if lead is None:
                raise NotFoundError(f"Lead {lead_id} not found")
            return lead


class ListLeads:
    def __init__(self, uow_factory: UowFactory) -> None:
        self._uow_factory = uow_factory

    def execute(self) -> list[Lead]:
        with self._uow_factory() as uow:
            return uow.leads.list()
