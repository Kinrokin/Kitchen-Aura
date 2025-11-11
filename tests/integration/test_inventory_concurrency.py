# tests/integration/test_inventory_concurrency.py
# Taste Testing Concurrent Pantry Operations 🥄🥄

import pytest
import asyncio
from httpx import AsyncClient
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

# Use themed/renamed models and schemas
from backend.models import PantryItem, WasteLog
from kitchen_schemas.schemas import IngredientStatusEnum

# Mark all tests in this file to run with asyncio support
pytestmark = pytest.mark.asyncio

async def test_mark_spoiled_concurrently_prevents_race_condition( # Renamed test
    client: AsyncClient,                    # The test API client
    auth_headers: dict[str, str],           # Auth headers for test_chef
    fresh_pantry_item: PantryItem,          # A fresh item created by the fixture
    db_session: AsyncSession                # The test DB session
) -> None:
    """
    VERIFICATION TEST FOR H2 (Pessimistic Locking).

    Simulates two chefs trying to mark the *same* ingredient spoiled
    at the *exact same time*. Proves that our database lock prevents
    a race condition where the item might be marked spoiled twice or
    two waste logs created.
    """
    item_id = fresh_pantry_item.item_id
    url = f"/api/v1/pantry/{item_id}/waste" # The endpoint to test

    print(f"\nTesting concurrent waste requests for item: {item_id}")

    # 1. Prepare two identical requests to run concurrently
    task1 = client.post(url, headers=auth_headers)
    task2 = client.post(url, headers=auth_headers)

    # 2. Run both requests simultaneously and wait for both to complete
    print("Sending concurrent requests...")
    responses = await asyncio.gather(task1, task2)
    print("Concurrent requests finished.")

    # 3. Analyze the results - what happened?
    status_codes = sorted([r.status_code for r in responses])
    print(f"Received status codes: {status_codes}")

    # 4. Assert the expected outcome (The Lock Worked!)
    # One request MUST succeed (HTTP 200 OK). It acquired the lock first,
    # changed the status to 'spoiled', and committed.
    # The second request MUST fail (HTTP 409 Conflict). It waited for the lock,
    # and by the time it acquired it, the service layer found the item was
    # *already* spoiled, raising an `InvalidStateError`, which our main.py
    # exception handler maps to a 409 status code.
    assert status_codes == [
        status.HTTP_200_OK,
        status.HTTP_409_CONFLICT
    ]
    print("✅ Assertion successful: One success (200), one conflict (409). Lock verified!")

    # 5. Verify the final state in the database (Double-Check)
    print("Verifying final database state...")
    # Refresh the item state from the database within our test session
    await db_session.refresh(fresh_pantry_item)

    # Check the item's final status
    assert fresh_pantry_item.status == IngredientStatusEnum.spoiled
    print(f"  - Item status is correctly '{IngredientStatusEnum.spoiled.value}'.")

    # Check that *only one* waste log was created for this item's definition
    log_stmt = select(WasteLog).filter(
        WasteLog.ingredient_def_id == fresh_pantry_item.ingredient_def_id # Use correct FK name
    )
    logs = (await db_session.scalars(log_stmt)).all()

    assert len(logs) == 1
    assert logs[0].days_kept >= 0 # Should be 0 if run same day
    print(f"  - Exactly one waste log created (Days kept: {logs[0].days_kept}).")
    print("✅ Database state verified.")

# Add similar concurrency tests for `mark_item_used` if desired.