# alembic/env.py
import os
import sys

# Add the project root directory (containing 'backend') to the Python path
# This allows Alembic to find your models and other backend code.
sys.path.insert(0, os.path.realpath(os.path.join(os.path.dirname(__file__), '..')))

# --- The rest of your existing env.py file follows ---
import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine # For online mode

from alembic import context # Alembic's context object

# Import your Base model and settings from the backend application
# Adjust the import path if your backend structure is different
from backend.models import Base
from backend.config import settings

# This is the Alembic Config object, which provides
# access to the values within the alembic.ini file in use.
config = context.config

# Interpret the alembic.ini file for standard Python logging.
# This line sets up loggers basically.
# We comment this out if we want main.py's structlog config to handle everything,
# but it's often useful to let Alembic configure its own basic logging during migrations.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Add your model's MetaData object here
# for 'autogenerate' support (when Alembic compares models to DB)
# See: https://alembic.sqlalchemy.org/en/latest/autogenerate.html
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.

def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well. By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    # Get the database URL directly from our application settings
    # for consistency. Use the SYNCHRONOUS URL for offline mode.
    url = settings.DATABASE_URL
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True, # Render SQL parameters directly in statements
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """
    Helper function that runs the actual migrations within a transaction,
    given an active database connection.
    """
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.
    This uses the ASYNCHRONOUS URL from our settings.
    """
    # Create an asyncio engine
    connectable = create_async_engine(
        # FIX APPLIED HERE: Must use the ASYNC_DATABASE_URL 
        # (which uses the 'postgresql+asyncpg' scheme) with create_async_engine.
        settings.ASYNC_DATABASE_URL, # <--- CORRECTED LINE
        poolclass=pool.NullPool, # Don't need connection pooling for migrations
    )

    # Connect to the database asynchronously
    async with connectable.connect() as connection:
        # Run the actual migration logic within a synchronous context
        # that Alembic requires, using the established async connection.
        await connection.run_sync(do_run_migrations)

    # Dispose of the engine connection when done
    await connectable.dispose()


# Check if Alembic is running in offline or online mode
if context.is_offline_mode():
    print("Running migrations in offline mode...")
    run_migrations_offline()
else:
    print("Running migrations in online mode...")
    # Run the async online migration function using asyncio
    asyncio.run(run_migrations_online())