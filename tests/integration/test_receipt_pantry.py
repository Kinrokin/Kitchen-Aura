import asyncio
from decimal import Decimal
from uuid import UUID, uuid4
import pytest
from sqlalchemy import func, select
from backend.models import InventoryItem, PantryItem, WasteLog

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
