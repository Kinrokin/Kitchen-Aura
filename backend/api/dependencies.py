# backend/api/dependencies.py
# Gathering the necessary tools and helpers for our API endpoints 🛠️

from uuid import UUID
from functools import lru_cache # For caching stateless services
from typing import AsyncGenerator, Callable # Type hinting
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

# Import our pantry connection and chef model
from backend.database import get_pantry_session # Renamed function
from backend.models import Chef # Renamed class

# Import the repository interfaces (contracts) and implementations (actual tools)
from backend.repositories import (
    IChefRepository,                # Renamed
    IRefreshTokenRepository,
    IPantryRepository,              # Renamed
    IWasteLogRepository,
    IIngredientDefinitionRepository,# Added
    ChefRepository,                 # Renamed
    RefreshTokenRepository,
    PantryRepository,               # Renamed
    WasteLogRepository,
    IngredientDefinitionRepository  # Added
)
# Import our kitchen managers (services)
from backend.services.user_service import ChefService # Renamed class
from backend.services.inventory_service import PantryService # Renamed class
from backend.services.security_service import (
    SecurityService,
    InvalidTokenError
)

# --- Dependency Providers for Repositories ---
# These functions provide the actual repository implementations,
# automatically injecting the database session managed by get_pantry_session.

async def get_chef_repository( # Renamed
    session: AsyncSession = Depends(get_pantry_session)
) -> IChefRepository:
    """Provides an instance of the ChefRepository for the current request."""
    return ChefRepository(session=session)

async def get_token_repository(
    session: AsyncSession = Depends(get_pantry_session)
) -> IRefreshTokenRepository:
    """Provides an instance of the RefreshTokenRepository."""
    return RefreshTokenRepository(session=session)

async def get_pantry_repository( # Renamed
    session: AsyncSession = Depends(get_pantry_session)
) -> IPantryRepository:
    """Provides an instance of the PantryRepository."""
    return PantryRepository(session=session)

async def get_waste_log_repository(
    session: AsyncSession = Depends(get_pantry_session)
) -> IWasteLogRepository:
    """Provides an instance of the WasteLogRepository."""
    return WasteLogRepository(session=session)

async def get_ingredient_definition_repository( # Added
    session: AsyncSession = Depends(get_pantry_session)
) -> IIngredientDefinitionRepository:
    """Provides an instance of the IngredientDefinitionRepository."""
    return IngredientDefinitionRepository(session=session)


# --- Dependency Providers for Services ---
# These functions provide instances of our business logic services,
# injecting the necessary repositories and other services.

@lru_cache() # Cache this because SecurityService is stateless
def get_security_service() -> SecurityService:
    """Provides a singleton instance of the SecurityService."""
    return SecurityService()

async def get_chef_service( # Renamed
    chef_repo: IChefRepository = Depends(get_chef_repository), # Renamed dep
    token_repo: IRefreshTokenRepository = Depends(get_token_repository),
    security_service: SecurityService = Depends(get_security_service)
) -> ChefService: # Renamed return type
    """Provides an instance of the ChefService."""
    return ChefService( # Renamed class
        chef_repo=chef_repo, # Renamed arg
        token_repo=token_repo,
        security_service=security_service
    )

async def get_pantry_service( # Renamed
    pantry_repo: IPantryRepository = Depends(get_pantry_repository), # Renamed dep
    waste_log_repo: IWasteLogRepository = Depends(get_waste_log_repository),
    # Might need ingredient repo later for adding items?
    # ingredient_repo: IIngredientDefinitionRepository = Depends(get_ingredient_definition_repository)
) -> PantryService: # Renamed return type
    """Provides an instance of the PantryService."""
    return PantryService( # Renamed class
        pantry_repo=pantry_repo, # Renamed arg
        waste_log_repo=waste_log_repo
    )


# --- Security Dependency: Getting the Current Authenticated Chef ---
# Defines how FastAPI gets the bearer token from the Authorization header
bearer_scheme = HTTPBearer(auto_error=False, description="Use the access_token returned by POST /api/v1/tokens/.")


async def get_current_chef( # Renamed function
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), # Extracts the token from the header
    chef_repo: IChefRepository = Depends(get_chef_repository), # Needs DB access
    security_service: SecurityService = Depends(get_security_service) # Needs token decoding
) -> Chef: # Returns the authenticated Chef model
    """
    Dependency that verifies the JWT access token and returns the
    corresponding Chef database object. Raises 401 if invalid/expired.
    """

    # Standard error for authentication failures
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate kitchen pass. Please log in.", # Themed detail
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise credentials_exception

    try:
        # Ask the security service to decode and validate the token (pass)
        payload = security_service.decode_kitchen_pass(credentials.credentials)
        # The 'sub' (subject) claim holds the Chef's ID
        chef_id_str: str | None = payload.get("sub")
        if chef_id_str is None:
            # Token is missing the required identifier
            raise credentials_exception

    except InvalidTokenError:
        # Security service indicated the token is invalid (expired, bad signature, etc.)
        raise credentials_exception

    try:
        # Convert the string ID from the token into a UUID object
        chef_id = UUID(chef_id_str)
    except ValueError:
        # The 'sub' claim wasn't a valid UUID format
        raise credentials_exception

    # Fetch the chef from the database using the ID from the token
    chef = await chef_repo.get_by_id(chef_id)

    # Check if the chef exists and is marked as active in the system
    if chef is None or not chef.is_active:
        raise credentials_exception

    # Success! Return the authenticated Chef object
    return chef
