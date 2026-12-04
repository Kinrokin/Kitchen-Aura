"""Use an isolated PostgreSQL database; every API request gets its own transaction."""
import os
from contextlib import nullcontext
from datetime import date
from uuid import uuid4

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.postgres import PostgresContainer

from backend.config import settings
from backend.database import get_pantry_session
from backend.main import app
from backend.models import Chef, IngredientDefinition, PantryItem
from backend.services.security_service import SecurityService
from kitchen_schemas.schemas import IngredientStatusEnum


@pytest.fixture(scope="session")
def test_sessionmaker():
    url = os.getenv("KITCHEN_TEST_DATABASE_URL")
    container = nullcontext() if url else PostgresContainer("postgres:15-alpine")
    with container as postgres:
        sync_url = make_url(url or postgres.get_connection_url())
        sync_engine = create_engine(sync_url)
        try:
            if inspect(sync_engine).get_table_names():
                raise RuntimeError("Supply a fresh disposable test database")
        finally:
            sync_engine.dispose()
        async_url = sync_url.set(drivername="postgresql+asyncpg").render_as_string(hide_password=False)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(settings, "ASYNC_DATABASE_URL", async_url)
            cfg = Config("alembic.ini")
            command.upgrade(cfg, "c8bf7094730a")
            # Materialize the prior data shape before exercising the deployed upgrade.
            previous = create_engine(sync_url)
            try:
                with previous.begin() as conn:
                    conn.execute(text("""INSERT INTO chef(chef_id,email,hashed_password,is_active)
                        VALUES ('a0000000-0000-4000-8000-000000000001','historical@example.org','fixture-only',true)"""))
                    conn.execute(text("""INSERT INTO product_taxonomy(taxonomy_id,canonical_name,version,is_active)
                        VALUES (99,'Historical cheese',1,true)"""))
                    conn.execute(text("""INSERT INTO raw_ocr_events_log(event_id,user_id,raw_ocr_payload,status)
                        VALUES ('a0000000-0000-4000-8000-000000000002','a0000000-0000-4000-8000-000000000001',
                        '{"client_source_id":"old-receipt","raw_text":"Cheese 16 ounces $2.00"}','PROCESSED')"""))
                    conn.execute(text("""INSERT INTO inventory_item(inventory_item_id,source_event_id,user_id,product_taxonomy_id,
                        canonical_value,canonical_unit_of_measure,is_consumed) VALUES
                        ('a0000000-0000-4000-8000-000000000003','a0000000-0000-4000-8000-000000000002',
                        'a0000000-0000-4000-8000-000000000001',99,16.000,'POUND',false)"""))
            finally:
                previous.dispose()
            command.upgrade(cfg, "head")
        engine = create_async_engine(async_url, poolclass=NullPool)
        yield async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(test_sessionmaker):
    async with test_sessionmaker() as session:
        yield session


@pytest_asyncio.fixture
async def client(test_sessionmaker):
    async def request_session():
        async with test_sessionmaker.begin() as session:
            yield session
    app.dependency_overrides[get_pantry_session] = request_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test-kitchen") as api:
            yield api
    finally:
        app.dependency_overrides.pop(get_pantry_session)


@pytest_asyncio.fixture
async def test_chef(db_session):
    service = SecurityService()
    chef = Chef(email=f"{uuid4()}@example.org", hashed_password=service.hash_password("temporary-demo-password"))
    db_session.add(chef)
    await db_session.commit()
    return chef


@pytest.fixture
def auth_headers(test_chef):
    token = SecurityService().create_kitchen_pass(test_chef.email, test_chef.chef_id)
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def fresh_pantry_item(db_session, test_chef):
    definition = IngredientDefinition(chef_id=test_chef.chef_id, canonical_name="Test apple", normalized_name="test apple")
    item = PantryItem(chef_id=test_chef.chef_id, definition=definition, purchase_date=date.today(), status=IngredientStatusEnum.fresh)
    db_session.add(item)
    await db_session.commit()
    return item
