from decimal import Decimal
# backend/services/inventory_service.py
# The Pantry Manager - Business logic for handling ingredients. 🥫🥕

import structlog
from datetime import date
from uuid import UUID
from typing import Tuple # For type hinting return values

# Import pantry structures (models)
from backend.models import (
    PantryItem, # Renamed model
    WasteLog,
    IngredientStatusEnum # Use enum from shared schemas via model re-export? Better direct.
)
from kitchen_schemas.schemas import IngredientStatusEnum # Import enum directly

# Import pantry organizers (repositories) and known mishaps (exceptions)
from backend.repositories import IPantryRepository, IWasteLogRepository # Renamed repo
from backend.services.exceptions import ItemNotFoundError, InvalidStateError

logger = structlog.get_logger(__name__) # Get our configured logger

class PantryService: # Renamed class
    """
    Encapsulates all business logic for managing the pantry inventory.
    Ensures ingredients are handled correctly and atomically.
    """
    def __init__(
        self,
        pantry_repo: IPantryRepository, # Renamed repo
        waste_log_repo: IWasteLogRepository
    ):
        """Initializes the Pantry Manager with its organizers."""
        self.pantry_repo = pantry_repo
        self.waste_log_repo = waste_log_repo

    async def mark_item_spoiled( # Renamed method
        self, item_id: UUID, chef_id: UUID, quantity: Decimal | None = None
    ) -> Tuple[PantryItem, WasteLog]:
        """
        Marks an ingredient as spoiled. This is the only correct way to do it.
        Ensures atomicity using database locks provided by the repository.
        Creates a log entry for tracking waste.
        """
        logger.debug("service.pantry.mark_spoiled.started", item_id=item_id, chef_id=chef_id)

        # 1. Ask the pantry organizer to find the item and lock it for changes
        pantry_item = await self.pantry_repo.get_item_by_id_for_chef( # Renamed method/params
            item_id=item_id,
            chef_id=chef_id,
            for_update=True # CRITICAL: Acquire the lock!
        )

        # 2. Check if the ingredient exists and is in the right state
        if not pantry_item:
            logger.warning("service.pantry.mark_spoiled.not_found", item_id=item_id, chef_id=chef_id)
            raise ItemNotFoundError(f"Ingredient {item_id} not found in this chef's pantry.")

        if pantry_item.status != IngredientStatusEnum.fresh: # Check if it's 'fresh' (active)
            logger.warning(
                "service.pantry.mark_spoiled.invalid_state",
                item_id=item_id,
                current_status=pantry_item.status.value
            )
            raise InvalidStateError(
                f"Ingredient {item_id} cannot be marked spoiled; it is already '{pantry_item.status.value}'."
            )

        # 3. Update the ingredient's status (since we hold the lock, this is safe)
        amount = self._remove_quantity(pantry_item, quantity, IngredientStatusEnum.spoiled)
        logger.debug("service.pantry.mark_spoiled.status_updated", item_id=item_id)

        # 4. Create a waste log entry
        days_kept = (date.today() - pantry_item.purchase_date).days
        if days_kept < 0: days_kept = 0 # Handle potential clock skew or future purchase dates

        new_log = WasteLog(
            chef_id=chef_id, # Renamed field
            ingredient_def_id=pantry_item.ingredient_def_id, # Renamed field
            days_kept=days_kept, pantry_item_id=item_id, quantity=amount, unit=pantry_item.unit
        )

        # 5. Ask the waste log organizer to record the entry
        await self.waste_log_repo.add_log(new_log) # Renamed method
        logger.debug("service.pantry.mark_spoiled.log_added", item_id=item_id, log_id=new_log.log_id)

        # The pantry session (Unit of Work) will commit both the item update
        # and the new log entry together when the request finishes.

        logger.info(
            "ingredient.spoiled", # Use more semantic log event names
            item_id=str(item_id),
            chef_id=str(chef_id),
            ingredient_def_id=str(pantry_item.ingredient_def_id),
            days_kept=days_kept
        )
        return pantry_item, new_log

    async def mark_item_used(self, item_id: UUID, chef_id: UUID, quantity: Decimal | None = None) -> PantryItem: # Renamed method/params
        """
        Marks an ingredient as used/consumed. This is the only correct way.
        Ensures atomicity using database locks.
        """
        logger.debug("service.pantry.mark_used.started", item_id=item_id, chef_id=chef_id)

        # 1. Ask the pantry organizer to find the item and lock it
        pantry_item = await self.pantry_repo.get_item_by_id_for_chef( # Renamed method/params
            item_id=item_id,
            chef_id=chef_id,
            for_update=True # CRITICAL: Acquire lock!
        )

        # 2. Check if the ingredient exists and is in the right state
        if not pantry_item:
            logger.warning("service.pantry.mark_used.not_found", item_id=item_id, chef_id=chef_id)
            raise ItemNotFoundError(f"Ingredient {item_id} not found in this chef's pantry.")

        if pantry_item.status != IngredientStatusEnum.fresh:
            logger.warning(
                "service.pantry.mark_used.invalid_state",
                item_id=item_id,
                current_status=pantry_item.status.value
            )
            raise InvalidStateError(
                f"Ingredient {item_id} cannot be marked used; it is already '{pantry_item.status.value}'."
            )

        # 3. Update the ingredient's status
        self._remove_quantity(pantry_item, quantity, IngredientStatusEnum.used)
        logger.debug("service.pantry.mark_used.status_updated", item_id=item_id)

        # The pantry session will commit the change when the request finishes.
        # No separate log entry is created for consumption in this design, but could be added.

        logger.info(
            "ingredient.used", # Semantic log event
            item_id=str(item_id),
            chef_id=str(chef_id),
            ingredient_def_id=str(pantry_item.ingredient_def_id)
        )
        return pantry_item

    @staticmethod
    def _remove_quantity(item, requested, final_status):
        available = item.remaining_quantity
        if requested is not None and (available is None or requested <= 0 or requested > available):
            raise InvalidStateError("Requested quantity is unavailable for this pantry item.")
        if requested is not None and item.unit == "EACH" and requested != requested.to_integral_value():
            raise InvalidStateError("Counted items require whole quantities.")
        amount = available if requested is None else requested
        if available is not None:
            item.remaining_quantity = available - amount
        if item.remaining_quantity is None or item.remaining_quantity == 0:
            item.status = final_status
        return amount
