import asyncio
from decimal import Decimal
from uuid import UUID, uuid4
import pytest
from sqlalchemy import func, select
from backend.models import InventoryItem, PantryItem, RawOcrEventLog, WasteLog

@pytest.mark.asyncio
async def test_signed_in_receipt_reopen_retry_and_partial_waste(client, db_session):
    auth = []
    for _ in range(2):
        credentials = {"email": f"{uuid4()}@example.org", "password": "test-kitchen-password"}
        signup = await client.post("/api/v1/chefs/", json=credentials)
        assert signup.status_code == 201, signup.text
        login = await client.post("/api/v1/tokens/", json=credentials)
        assert login.status_code == 200, login.text
        auth.append({"Authorization": "Bearer " + login.json()["access_token"]})
    payload = {"source_id": "receipt-1", "raw_receipt_text":"Cheese 16 ounces $4.99\nMilk 2 boxes $5.40"}
    receipt = "/api/v1/ingest/pillar1/"
    assert (await client.post(receipt, json=payload)).status_code == 401
    replies = await asyncio.gather(*(client.post(receipt, json=payload, headers=auth[0]) for _ in range(2)))
    assert [r.status_code for r in replies] == [201, 201], [r.text for r in replies]
    result = replies[0].json()
    assert result == replies[1].json() and len(result["failed_items"]) == 1
    lot = result["parsed_items"][0]
    assert lot["unit"] == "POUND" and Decimal(lot["quantity"]) == 1
    item_id = lot["pantry_item_id"]
    item = "/api/v1/pantry/" + item_id
    assert (await client.get(item, headers=auth[1])).status_code == 404
    other = await client.post(receipt, json=payload, headers=auth[1])
    assert other.json()["parsed_items"][0]["pantry_item_id"] != item_id
    assert (await client.post(receipt, json={**payload, "raw_receipt_text":"Milk $2.00"}, headers=auth[0])).status_code == 409
    portion = {"quantity": ".5", "operation_id": str(uuid4())}
    results = await asyncio.gather(*(client.post(item+"/waste", json=portion, headers=auth[0]) for _ in range(2)))
    assert [r.status_code for r in results] == [200,200], [r.text for r in results]
    assert results[0].json() == results[1].json()
    current = (await client.get(item, headers=auth[0])).json()
    assert current["item_name"] == "Cheese" and current["status"] == "active"
    assert Decimal(current["remaining_quantity"]) == Decimal(".5")
    assert (await client.post(item+"/consume", json=portion, headers=auth[0])).status_code == 409
    assert (await client.get("/api/v1/pantry/", headers=auth[0])).json()[0]["item_id"] == item_id
    logs = (await db_session.scalars(select(WasteLog).where(WasteLog.pantry_item_id==UUID(item_id)))).all()
    assert [(row.quantity,row.unit) for row in logs] == [(Decimal(".5"),"POUND")]
    assert (await client.post(item+"/consume", headers=auth[0])).json()["status"] == "consumed"
    assert (await client.post(receipt, json=payload, headers=auth[0])).json() == result

@pytest.mark.asyncio
async def test_upgrade_preserves_historical_purchase_and_blocks_duplicate_stock(client, db_session):
    from backend.services.security_service import SecurityService
    owner = UUID("a0000000-0000-4000-8000-000000000001")
    prior = await db_session.get(InventoryItem, UUID("a0000000-0000-4000-8000-000000000003"))
    assert prior.canonical_value == 16 and prior.canonical_unit_of_measure == "POUND"
    token = SecurityService().create_kitchen_pass("historical@example.org", owner)
    response = await client.post("/api/v1/ingest/pillar1/", headers={"Authorization": "Bearer " + token},
                                 json={"source_id":"old-receipt","raw_receipt_text":"Cheese 16 ounces $2.00"})
    assert response.status_code == 409
    assert await db_session.scalar(select(func.count()).select_from(PantryItem).where(PantryItem.chef_id == owner)) == 0
    raw = await db_session.get(RawOcrEventLog, prior.source_event_id)
    assert raw.client_source_id is None and raw.raw_ocr_payload["raw_text"] == "Cheese 16 ounces $2.00"


@pytest.mark.asyncio
async def test_interrupted_write_rolls_back_and_retries_once(client, auth_headers, db_session, test_chef, monkeypatch):
    from backend.services.exceptions import ServiceError
    from backend.services.ingestion_service import IngestionService
    original = IngestionService.persist_sentinel_contract
    async def interrupted(service, *args):
        await original(service, *args)
        raise ServiceError("Fictional interruption before commit.")
    receipt = "/api/v1/ingest/pillar1/"
    body = {"source_id":"interrupted","raw_receipt_text":"Milk 2 x 500 ml $4.79"}
    with monkeypatch.context() as patch:
        patch.setattr(IngestionService, "persist_sentinel_contract", interrupted)
        assert (await client.post(receipt, headers=auth_headers, json=body)).status_code == 500
    for model, key in [(PantryItem, PantryItem.chef_id), (RawOcrEventLog, RawOcrEventLog.user_id)]:
        assert await db_session.scalar(select(func.count()).select_from(model).where(key == test_chef.chef_id)) == 0
    replay = await client.post(receipt, headers=auth_headers, json=body)
    assert replay.status_code == 201
    assert Decimal(replay.json()["parsed_items"][0]["quantity"]) == 1
    assert (await client.post(receipt, headers=auth_headers, json=body)).json() == replay.json()
    assert await db_session.scalar(select(func.count()).select_from(PantryItem).where(PantryItem.chef_id == test_chef.chef_id)) == 1
