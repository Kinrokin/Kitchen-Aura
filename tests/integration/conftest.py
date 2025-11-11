# tests/integration/conftest.py
# Setting up our Test Kitchen Environment 🧪

import pytest
import pytest_asyncio
import asyncio
from uuid import uuid4
from datetime import date
from typing import AsyncGenerator, Generator, Dict # Added Dict
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from testcontainers.postgres import PostgresContainer # To spin up a temporary DB
from alembic.config import Config
from alembic import command # To run migrations

from backend.main import app # The FastAPI app instance
from backend.database import get_pantry_session # The DB session dependency we need to override
from backend.models import Base, Chef, IngredientDefinition, PantryItem # Renamed models
from kitchen_schemas.schemas import IngredientStatusEnum # Import from shared schemas
from backend.config import settings
from backend.services.security_service import SecurityService # For creating test tokens/users

# --- Test Kitchen Event Loop ---
@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Ensure asyncio event loop is managed correctly for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

# --- Temporary Pantry (PostgreSQL Container) ---
@pytest.fixture(scope="session")
def postgres_container() -> Generator[PostgresContainer, None, None]:
    """Spins up a fresh PostgreSQL database in a Docker container for the test session."""
    print("\nSpinning up temporary pantry (PostgreSQL container)...")
    with PostgresContainer("postgres:15-alpine") as postgres:
        print("Temporary pantry is ready.")
        # Get connection URLs for both sync (Alembic) and async (App/Tests) drivers
        sync_url = postgres.get_connection_url()
        async_url = sync_url.replace("postgresql+psycopg2", "postgresql+asyncpg")

        # --- IMPORTANT: Override settings for the duration of the tests ---
        original_sync_url = settings.DATABASE_URL
        original_async_url = settings.ASYNC_DATABASE_URL
        settings.DATABASE_URL = sync_url
        settings.ASYNC_DATABASE_URL = async_url

        yield postgres # Provide the container object to the tests

        # --- Teardown ---
        print("\nCleaning up temporary pantry...")
        # Restore original settings after tests finish
        settings.DATABASE_URL = original_sync_url
        settings.ASYNC_DATABASE_URL = original_async_url
    print("Temporary pantry removed.")


# --- Test Pantry Engine & Migrations ---
@pytest_asyncio.fixture(scope="session")
async def test_engine(
    postgres_container: PostgresContainer # Depends on the running container
) -> AsyncGenerator[AsyncSession, None]:
    """Creates the SQLAlchemy engine for tests and applies Alembic migrations."""
    print("Connecting test engine to temporary pantry and applying migrations...")
    engine = create_async_engine(settings.ASYNC_DATABASE_URL)

    # Configure Alembic to use the temporary database URL
    alembic_cfg = Config("alembic.ini") # Assumes alembic.ini is in the root
    alembic_cfg.set_main_option("sqlalchemy.url", settings.DATABASE_URL) # Use sync URL

    # Run migrations asynchronously
    async with engine.begin() as conn:
        # Alembic commands need to run in a sync context
        await conn.run_sync(
            lambda sync_conn: command.upgrade(alembic_cfg, "head") # Apply all migrations
        )
    print("Migrations applied.")

    yield engine # Provide the engine to other fixtures

    # --- Teardown ---
    print("Disconnecting test engine...")
    # Optional: Downgrade migrations if needed, but dropping is faster
    # async with engine.begin() as conn:
    #     await conn.run_sync(
    #         lambda sync_conn: command.downgrade(alembic_cfg, "base")
    #     )
    await engine.dispose() # Close all connections


@pytest_asyncio.fixture(scope="session")
async def test_sessionmaker(
    test_engine: AsyncSession # Depends on the migrated engine
) -> async_sessionmaker[AsyncSession]:
    """Creates the session factory connected to the test database."""
    print("Creating test session maker...")
    TestingSessionLocal = async_sessionmaker(
        bind=test_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False
    )
    return TestingSessionLocal

# --- Test API Client & Session Management ---

@pytest_asyncio.fixture(scope="function") # Function scope: new session for each test
async def db_session(
    test_sessionmaker: async_sessionmaker[AsyncSession]
) -> AsyncGenerator[AsyncSession, None]:
    """Provides a clean, transaction-scoped database session for each test function."""
    async with test_sessionmaker() as session:
        # Start a transaction explicitly if needed, though session usually manages it.
        # await session.begin()
        yield session
        # Rollback any changes made during the test to ensure isolation
        await session.rollback()


@pytest_asyncio.fixture(scope="function") # Function scope: new client for each test
async def client(
    db_session: AsyncSession # Depends on the function-scoped session
) -> AsyncGenerator[AsyncClient, None]:
    """
    Provides an HTTPX test client configured to talk to our FastAPI app,
    with the database dependency overridden to use the isolated test session.
    """

    # This is the core of the integration test setup: replacing the real DB dependency
    async def override_get_pantry_session() -> AsyncGenerator[AsyncSession, None]: # Renamed override
        """Overrides the `get_pantry_session` dependency for a single request."""
        try:
            # Provide the function-scoped test session (`db_session`)
            yield db_session
            # If the request handler using this session succeeds, commit it.
            # This allows tests to verify data persistence within a single test case.
            await db_session.commit()
        except Exception:
            # If the request handler raised an error, roll back.
            await db_session.rollback()
            raise # Re-raise the error so the test can assert on it

    # Replace the app's dependency with our override
    app.dependency_overrides[get_pantry_session] = override_get_pantry_session

    # Create the test client
    async with AsyncClient(app=app, base_url="http://test-kitchen") as test_client:
        yield test_client # Provide the client to the test function

    # --- Teardown ---
    # Remove the dependency override after the test finishes
    del app.dependency_overrides[get_pantry_session]

# --- Test Data Fixtures ---

@pytest_asyncio.fixture(scope="function")
async def test_chef(db_session: AsyncSession) -> Chef: # Renamed fixture/type
    """Creates a standard test chef in the database for tests to use."""
    security = SecurityService() # Need this to hash password
    chef = Chef( # Renamed model
        chef_id=uuid4(), # Generate ID locally for predictability if needed
        email="testchef@example.com", # Themed email
        hashed_password=security.hash_password("password123"),
        is_active=True
    )
    db_session.add(chef)
    await db_session.commit() # Commit this user so they exist for subsequent requests
    await db_session.refresh(chef) # Load any DB-generated fields
    return chef

@pytest.fixture(scope="function")
def auth_headers(test_chef: Chef) -> Dict[str, str]: # Renamed fixture param
    """Generates valid JWT Authorization headers for the `test_chef`."""
    security = SecurityService()
    # Create a fresh kitchen pass (access token)
    token = security.create_kitchen_pass( # Renamed method
        email=test_chef.email,
        chef_id=test_chef.chef_id
    )
    return {"Authorization": f"Bearer {token}"}

@pytest_asyncio.fixture(scope="function")
async def fresh_pantry_item( # Renamed fixture
    db_session: AsyncSession,
    test_chef: Chef # Depends on the test chef existing
) -> PantryItem: # Renamed return type
    """Creates an ingredient definition and a 'fresh' pantry item owned by `test_chef`."""
    # 1. Create the definition
    definition = IngredientDefinition( # Renamed model
        chef_id=test_chef.chef_id,
        canonical_name="Test Apple",
        normalized_name="test apple"
    )
    # 2. Create the pantry item linked to the definition
    item = PantryItem( # Renamed model
        chef_id=test_chef.chef_id,
        definition=definition, # Link relationship directly
        purchase_date=date.today(),
        status=IngredientStatusEnum.fresh # Start as fresh
    )
    db_session.add_all([definition, item]) # Add both
    await db_session.commit() # Commit to DB
    await db_session.refresh(item) # Refresh to get item_id etc.
    await db_session.refresh(definition) # Refresh definition too
    # Ensure relationship is loaded correctly after commit (sometimes needed)
    item.definition = definition
    return item