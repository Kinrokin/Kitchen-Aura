# Location: backend/pillar1/router.py (REPLACE ALL CONTENTS)

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from backend.pillar1.schemas import RawIngestionInput, SentinelOutputContract
from backend.pillar1.service import Pillar1Service
from backend.pillar1.llm_client import ILLMClient, get_llm_client

# Import Canonical Dependencies
from backend.database import get_pantry_session 
from backend.models import Chef # Aligned with your models.py
from backend.api.dependencies import get_current_chef

# Define the router
router = APIRouter(
    prefix="/api/v1/ingest/pillar1",
    tags=["Pillar 1 - Ingestion"]
)

# --- Dependency Injection for the Service ---

def get_pillar1_service(
    llm_client: ILLMClient = Depends(get_llm_client)
) -> Pillar1Service:
    """Constructs the orchestrating service (no repository)."""
    return Pillar1Service(llm_client=llm_client)


# --- The API Endpoint (Re-Integrated) ---

@router.post(
    "/", 
    response_model=SentinelOutputContract, 
    status_code=status.HTTP_201_CREATED
)
async def ingest_data(
    payload: RawIngestionInput,
    service: Pillar1Service = Depends(get_pillar1_service),
    session: AsyncSession = Depends(get_pantry_session),
    current_user: Chef = Depends(get_current_chef) # <-- Aligned with models.py
):
    """Normalize and store a receipt in the signed-in chef's pantry."""
    return await service.ingest_raw_data(session, payload, current_user.chef_id)
