from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.pillar1.schemas import RawIngestionInput, ReviewedLineInput, SentinelOutputContract
from backend.pillar1.service import Pillar1Service
from backend.pillar1.llm_client import ILLMClient, get_llm_client

from backend.database import get_pantry_session
from backend.models import Chef
from backend.api.dependencies import get_current_chef

router = APIRouter(
    prefix="/api/v1/ingest/pillar1",
    tags=["Pillar 1 - Ingestion"]
)


def get_pillar1_service(
    llm_client: ILLMClient = Depends(get_llm_client)
) -> Pillar1Service:
    """Constructs the orchestrating service (no repository)."""
    return Pillar1Service(llm_client=llm_client)


@router.post(
    "/", 
    response_model=SentinelOutputContract, 
    status_code=status.HTTP_201_CREATED
)
async def ingest_data(
    payload: RawIngestionInput,
    service: Pillar1Service = Depends(get_pillar1_service),
    session: AsyncSession = Depends(get_pantry_session),
    current_user: Chef = Depends(get_current_chef)
):
    """Normalize and store a receipt in the signed-in chef's pantry."""
    return await service.ingest_raw_data(session, payload, current_user.chef_id)


@router.post("/{event_id}/held/{failure_number}/review", response_model=SentinelOutputContract,
             status_code=status.HTTP_201_CREATED)
async def review_held_item(event_id: UUID, failure_number: int, payload: ReviewedLineInput,
                           service: Pillar1Service = Depends(get_pillar1_service),
                           session: AsyncSession = Depends(get_pantry_session),
                           current_user: Chef = Depends(get_current_chef)):
    """Confirm one held item from the original failed_items list, numbered from one."""
    return await service.review_failed_line(session, current_user.chef_id, event_id, failure_number,
                                            payload.corrected_line)


@router.get("/{event_id}/held/{failure_number}/review", response_model=SentinelOutputContract)
async def read_held_item_review(event_id: UUID, failure_number: int,
                                service: Pillar1Service = Depends(get_pillar1_service),
                                session: AsyncSession = Depends(get_pantry_session),
                                current_user: Chef = Depends(get_current_chef)):
    """Reopen the saved correction for one held receipt line."""
    return await service.review_failed_line(session, current_user.chef_id, event_id, failure_number)
