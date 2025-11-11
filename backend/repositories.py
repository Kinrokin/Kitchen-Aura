# backend/repositories.py
# The Pantry Organizers - Managing access to our stored ingredients (Database) 🗄️

from abc import ABC, abstractmethod
from uuid import UUID
from datetime import datetime, timezone
from typing import Optional, List # For type hinting
from sqlalchemy import select, delete, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

# Import our pantry shelf structures (models)
from backend.models import Chef, RefreshToken, PantryItem, WasteLog, IngredientDefinition
# Import the status enum
from kitchen_schemas.schemas import IngredientStatusEnum

# --- Interfaces (Contracts for our Organizers) ---
# These define *what* an organizer can do, not *how*.

class IChefRepository(ABC): # Renamed
    """Manages access to Chef data."""
    @abstractmethod
    async def get_by_email(self, email: str) -> Optional[Chef]: ...
    @abstractmethod
    async def get_by_id(self, chef_id: UUID) -> Optional[Chef]: ... # Renamed param
    @abstractmethod
    async def add(self, chef: Chef) -> None: ... # Renamed param

class IRefreshTokenRepository(ABC):
    """Manages access to Refresh Tokens (long-lived keys)."""
    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> Optional[RefreshToken]: ...
    @abstractmethod
    async def get_by_token_hash_with_chef( # Renamed method
        self, token_hash: str
    ) -> Optional[RefreshToken]: ...
    @abstractmethod
    async def add(self, token: RefreshToken) -> None: ...
    @abstractmethod
    async def revoke_family(self, family_id: UUID) -> None: ...
    @abstractmethod
    async def cleanup_expired(self) -> int: ...

class IPantryRepository(ABC): # Renamed
    """Manages access to individual Pantry Items."""
    @abstractmethod
    async def get_item_by_id_for_chef( # Renamed method/params
        self,
        item_id: UUID,
        chef_id: UUID,
        for_update: bool = False # Option to lock the item during changes
    ) -> Optional[PantryItem]: ...

    @abstractmethod
    async def add_item(self, item: PantryItem) -> None: ... # Renamed method

    # Maybe add methods like:
    # async def list_items_by_chef(...) -> List[PantryItem]: ...
    # async def list_items_by_status(...) -> List[PantryItem]: ...

class IWasteLogRepository(ABC):
    """Manages access to Waste Log entries."""
    @abstractmethod
    async def add_log(self, log: WasteLog) -> None: ... # Renamed method

class IIngredientDefinitionRepository(ABC): # Added
    """Manages access to Ingredient Definitions."""
    @abstractmethod
    async def get_by_normalized_name_for_chef(self, normalized_name: str, chef_id: UUID) -> Optional[IngredientDefinition]: ...
    @abstractmethod
    async def add_definition(self, definition: IngredientDefinition) -> None: ...


# --- SQLAlchemy Implementations (The Actual Organizers using SQLAlchemy) ---
# These know *how* to talk to the database using SQLAlchemy sessions.

class ChefRepository(IChefRepository): # Renamed
    def __init__(self, session: AsyncSession):
        self._session = session # Keep a reference to the current transaction session

    async def get_by_email(self, email: str) -> Optional[Chef]:
        stmt = select(Chef).filter(Chef.email == email)
        result = await self._session.scalars(stmt)
        return result.first() # Returns one Chef or None

    async def get_by_id(self, chef_id: UUID) -> Optional[Chef]: # Renamed param
        # Use session.get for primary key lookups (often faster)
        return await self._session.get(Chef, chef_id)

    async def add(self, chef: Chef) -> None: # Renamed param
        # Add the new Chef object to the session's tracking
        self._session.add(chef)
        # The actual save happens when the session is committed (in get_pantry_session)

class RefreshTokenRepository(IRefreshTokenRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_token_hash(self, token_hash: str) -> Optional[RefreshToken]:
        stmt = select(RefreshToken).filter(RefreshToken.token_hash == token_hash)
        result = await self._session.scalars(stmt)
        return result.first()

    async def get_by_token_hash_with_chef( # Renamed method
        self, token_hash: str
    ) -> Optional[RefreshToken]:
        # Eagerly load the related Chef details in the same query
        stmt = (
            select(RefreshToken)
            .options(joinedload(RefreshToken.chef)) # Renamed relationship
            .filter(RefreshToken.token_hash == token_hash)
        )
        result = await self._session.scalars(stmt)
        return result.first()

    async def add(self, token: RefreshToken) -> None:
        self._session.add(token)

    async def revoke_family(self, family_id: UUID) -> None:
        # Mark all tokens in a family as revoked
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id)
            .values(revoked=True)
            # Make sure this update doesn't fetch the rows back
            .execution_options(synchronize_session=False)
        )
        await self._session.execute(stmt)

    async def cleanup_expired(self) -> int:
        # Delete tokens whose expiry date is in the past
        stmt = delete(RefreshToken).where(
            RefreshToken.expires_at < datetime.now(timezone.utc)
        )
        result = await self._session.execute(stmt)
        # Return the number of rows deleted
        return result.rowcount

class PantryRepository(IPantryRepository): # Renamed
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_item_by_id_for_chef( # Renamed method/params
        self,
        item_id: UUID,
        chef_id: UUID,
        for_update: bool = False
    ) -> Optional[PantryItem]:

        stmt = (
            select(PantryItem)
            # Eagerly load the ingredient definition details
            .options(joinedload(PantryItem.definition))
            .filter(
                PantryItem.item_id == item_id,
                PantryItem.chef_id == chef_id # Renamed column
            )
        )

        if for_update:
            # Add "FOR UPDATE" to the SQL query to lock the row
            # This prevents race conditions when changing item status
            stmt = stmt.with_for_update(of=PantryItem)

        result = await self._session.scalars(stmt)
        return result.first()

    async def add_item(self, item: PantryItem) -> None: # Renamed method
        self._session.add(item)

class WasteLogRepository(IWasteLogRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def add_log(self, log: WasteLog) -> None: # Renamed method
        self._session.add(log)

class IngredientDefinitionRepository(IIngredientDefinitionRepository): # Added
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_normalized_name_for_chef(self, normalized_name: str, chef_id: UUID) -> Optional[IngredientDefinition]:
        stmt = select(IngredientDefinition).filter(
            IngredientDefinition.normalized_name == normalized_name,
            IngredientDefinition.chef_id == chef_id
        )
        result = await self._session.scalars(stmt)
        return result.first()

    async def add_definition(self, definition: IngredientDefinition) -> None:
        self._session.add(definition)