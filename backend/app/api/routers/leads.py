from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.container import Container
from app.api.dependencies import get_container
from app.api.schemas import LeadCreate, LeadResponse, LeadStageUpdate
from app.application.use_cases.leads import CreateLeadInput

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
def create_lead(body: LeadCreate, c: Container = Depends(get_container)) -> LeadResponse:
    lead = c.create_lead.execute(
        CreateLeadInput(
            name=body.name,
            email=body.email,
            phone=body.phone,
            source=body.source,
            assigned_to=body.assigned_to,
        )
    )
    return LeadResponse.model_validate(lead)


@router.get("", response_model=list[LeadResponse])
def list_leads(c: Container = Depends(get_container)) -> list[LeadResponse]:
    return [LeadResponse.model_validate(lead) for lead in c.list_leads.execute()]


@router.get("/{lead_id}", response_model=LeadResponse)
def get_lead(lead_id: int, c: Container = Depends(get_container)) -> LeadResponse:
    return LeadResponse.model_validate(c.get_lead.execute(lead_id))


@router.patch("/{lead_id}/stage", response_model=LeadResponse)
def update_stage(
    lead_id: int, body: LeadStageUpdate, c: Container = Depends(get_container)
) -> LeadResponse:
    return LeadResponse.model_validate(c.update_lead_stage.execute(lead_id, body.stage))
