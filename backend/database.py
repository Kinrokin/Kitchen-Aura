# Setting up the connection to our digital pantry (Database) 🗄️

import logging # Standard logging for early setup phase
import structlog
from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import create_engine # For synchronous Alembic connection
from backend.config import settings

logger = structlog.get_logger(__name__)

# --- The Asynchronous Pantry Connection (for FastAPI) ---
try:
    logger.info("Creating asynchronous pantry connection engine...")
    async_pantry_engine = create_async_engine(
        settings.ASYNC_DATABASE_URL,
        pool_pre_ping=True,
        echo=False
    )
    # The session factory: how we get individual pantry access sessions
    AsyncPantrySessionLocal = async_sessionmaker(
        bind=async_pantry_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False
    )
    # CRITICAL FIX: Alias the defined session factory name to the name expected by main.py and the Seeder.
    # main.py and other files expect 'AsyncSessionLocal'.
    AsyncSessionLocal = AsyncPantrySessionLocal  # <-- INJECTED ALIAS
    
    logger.info("✅ Asynchronous pantry connection ready.")
except Exception as e:
    logging.critical("❌ FATAL: Failed to create async database engine.", exc_info=e)
    raise

async def get_pantry_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides a transactional pantry session.
    Manages the session lifecycle (commit/rollback) automatically.
    """
    # Uses the alias/name that is now exposed at the top level
    db_session = AsyncSessionLocal() 
    logger.debug("Pantry session opened.")
    try:
        yield db_session
        await db_session.commit()
        logger.debug("Pantry session committed.")
    except Exception as e:
        logger.error("Pantry session error. Rolling back.", exc_info=True)
        await db_session.rollback()
        raise e
    finally:
        await db_session.close()
        logger.debug("Pantry session closed.")

# --- The Synchronous Pantry Connection (for Alembic Migrations) ---
# Alembic needs a traditional (sync) key to rearrange the shelves.
# The 'create_engine' import was moved to the top for clean structure.
try:
    logger.info("Creating synchronous pantry connection engine (for Alembic)...")
    sync_pantry_engine = create_engine(settings.DATABASE_URL)
    # Test connection (optional but good practice)
    with sync_pantry_engine.connect() as connection:
        logger.info("✅ Synchronous pantry connection (for Alembic) ready.")
except Exception as e:
    logging.critical("❌ FATAL: Failed to create sync database engine for Alembic.", exc_info=e)
    raise