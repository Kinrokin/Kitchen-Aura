# backend/api/api/routes/users.py
# The Chef Registry - Managing chef accounts 🧑‍🍳

from fastapi import (
    APIRouter, Depends, HTTPException, status, Request, BackgroundTasks
)
from sqlalchemy.ext.asyncio import AsyncSession

# Use the shared schemas via the re-export
from backend.api.schemas import ChefCreate, ChefPublic # Renamed schemas
from backend.database import get_pantry_session # Renamed dependency
# Renamed dependencies
from backend.api.dependencies import get_chef_service, get_current_chef
from backend.services.user_service import ChefService # Renamed service
from backend.services.exceptions import UserAlreadyExistsError # Keep exception name generic
from backend.models import Chef # Renamed model
# --- FINAL FIX: Import limiter from isolated utility file ---
from backend.utils.limiter import limiter # <--- NEW CORRECT IMPORT

router = APIRouter()

@router.post(
    "/", # Corresponds to POST /api/v1/chefs/
    response_model=ChefPublic, # Return public chef info
    status_code=status.HTTP_201_CREATED, # Standard code for resource creation
    summary="Register a New Chef", # Themed summary
    description="Creates a new chef account in the system." # Themed description
)
@limiter.limit("5/hour") 
async def register_chef( # Renamed function
    request: Request, # Needed by limiter
    chef_data: ChefCreate, # Incoming JSON payload with email/password
    background_tasks: BackgroundTasks, # For sending welcome email etc.
    session: AsyncSession = Depends(get_pantry_session), # Get DB session
    chef_service: ChefService = Depends(get_chef_service), # Get chef logic service
) -> Chef: # Return the created Chef model (FastAPI converts it via response_model)
    """
    Creates a new chef account. Requires email and password.
    Sends a welcome email in the background.
    """
    try:
        # Ask the ChefService to create the new chef
        new_chef = await chef_service.create_chef( # Renamed service method
            email=chef_data.email,
            password=chef_data.password,
            background_tasks=background_tasks # Pass background tasks handler
        )
        # We need to refresh the object to load DB-generated values (like ID, timestamps)
        await session.flush()
        await session.refresh(new_chef)
        return new_chef # Return the complete Chef object

    except UserAlreadyExistsError as e:
        # If a chef with that email already exists, raise a 409 Conflict error
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e) # Use the error message from the service
        )

@router.get(
    "/me", # Corresponds to GET /api/v1/chefs/me
    response_model=ChefPublic, # Return public chef info
    summary="Get Current Chef's Profile", # Themed summary
    description="Retrieves the profile information for the currently authenticated chef." # Themed description
)
async def get_my_chef_profile( # Renamed function
    # This dependency handles token verification and fetching the user
    current_chef: Chef = Depends(get_current_chef) # Renamed dependency
) -> Chef:
    """
    Returns the profile data of the chef making the request,
    identified by the Bearer token in the Authorization header.
    """
    return current_chef
