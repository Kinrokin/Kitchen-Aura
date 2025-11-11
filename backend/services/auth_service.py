# Location: backend/services/auth_service.py (FINAL ALIGNED VERSION)

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from uuid import UUID
import logging 

from backend.database import get_pantry_session 
from backend.models import Chef 
# --- CRITICAL FIX: Import the correct SecurityService class ---
from backend.services.security_service import SecurityService 
# -----------------------------------------------------------

logger = logging.getLogger(__name__)

# --- STUBBED USER DATA ---
STUB_CHEF_ID = UUID("00000000-0000-0000-0000-000000000001") 
STUB_CHEF_EMAIL = "test_chef@example.com"
STUB_PASSWORD = "stubpassword" 

async def get_stub_chef(session: AsyncSession) -> Chef:
    """
    Finds or CREATES a stub Chef for testing purposes.
    Uses the actual SecurityService for hashing.
    """
    stmt = select(Chef).where(Chef.chef_id == STUB_CHEF_ID)
    result = await session.execute(stmt)
    chef = result.scalars().first()
    
    if not chef:
        logger.warning(f"Stub Chef {STUB_CHEF_ID} not found. Creating...")
        try:
            # --- CRITICAL FIX: Use the imported SecurityService instance ---
            security_service = SecurityService() # Instantiate the service
            hashed_password = security_service.hash_password(STUB_PASSWORD) # Use its method
            # -------------------------------------------------------------
            chef = Chef(
                chef_id=STUB_CHEF_ID,
                email=STUB_CHEF_EMAIL,
                hashed_password=hashed_password,
                is_active=True 
            )
            session.add(chef)
            await session.flush() 
            await session.refresh(chef) 
            logger.info(f"Successfully created stub Chef {STUB_CHEF_ID}.")
        except Exception as e:
             logger.error(f"Failed to create stub Chef {STUB_CHEF_ID}: {e}", exc_info=True)
             raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create necessary stub user."
             )

    return chef

# --- THE REQUIRED DEPENDENCY FUNCTION ---

async def get_current_user(
    session: AsyncSession = Depends(get_pantry_session)
) -> Chef:
    """
    FastAPI dependency stub that returns or creates the test Chef.
    """
    user = await get_stub_chef(session)
    return user