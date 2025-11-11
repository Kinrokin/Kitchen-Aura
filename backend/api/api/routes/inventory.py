# backend/api/routes/inventory.py
# The Digital Pantry Shelf - Managing ingredients 🍎

from uuid import UUID
from fastapi import APIRouter, Depends, status
from typing import cast # For type casting response model

from backend.models import Chef # Renamed model
# Use the shared schemas via the re-export
from backend.api.schemas import PantryItemPublic # Renamed schema
# Renamed dependencies
from backend.api.dependencies import get_current_chef, get_pantry_service
from backend.services.inventory_service import PantryService # Renamed service

router = APIRouter()

@router.post(
    "/{item_id}/waste", # Corresponds to POST /api/v1/pantry/{item_id}/waste
    response_model=PantryItemPublic, # Return the updated item details
    summary="Mark Ingredient as Spoiled", # Themed summary
    description="Moves an 'fresh' ingredient to a 'spoiled' state and logs the waste." # Themed description
)
async def mark_ingredient_spoiled( # Renamed function
    item_id: UUID, # The specific item ID from the path
    current_chef: Chef = Depends(get_current_chef), # Ensure user is authenticated
    pantry_service: PantryService = Depends(get_pantry_service), # Get pantry logic service
) -> PantryItemPublic:
    """
    Marks a specific pantry item belonging to the current chef as 'spoiled'.
    This operation is concurrency-safe due to database locking in the service.
    """
    # Ask the PantryService to handle the logic (state change, logging)
    # Renamed service method, params, return value
    pantry_item, waste_log = await pantry_service.mark_item_spoiled(
        item_id=item_id, chef_id=current_chef.chef_id
    )
    # Cast to the Pydantic model for response validation
    return cast(PantryItemPublic, pantry_item)

@router.post(
    "/{item_id}/consume", # Corresponds to POST /api/v1/pantry/{item_id}/consume
    response_model=PantryItemPublic, # Return the updated item details
    summary="Mark Ingredient as Used", # Themed summary
    description="Moves a 'fresh' ingredient to a 'used' state." # Themed description
)
async def mark_ingredient_used( # Renamed function
    item_id: UUID,
    current_chef: Chef = Depends(get_current_chef),
    pantry_service: PantryService = Depends(get_pantry_service),
) -> PantryItemPublic:
    """
    Marks a specific pantry item belonging to the current chef as 'used'.
    This operation is concurrency-safe.
    """
    # Ask the PantryService to handle the state change
    # Renamed service method, params, return value
    pantry_item = await pantry_service.mark_item_used(
        item_id=item_id, chef_id=current_chef.chef_id
    )
    # Cast to the Pydantic model
    return cast(PantryItemPublic, pantry_item)

# Add other pantry endpoints here:
# - POST /api/v1/pantry/ (Add a new item)
# - GET /api/v1/pantry/ (List items, with filters for status etc.)
# - PUT /api/v1/pantry/{item_id} (Update details like best_before_date)
# - DELETE /api/v1/pantry/{item_id} (Remove an item manually - maybe?)