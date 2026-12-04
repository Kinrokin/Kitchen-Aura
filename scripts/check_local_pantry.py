"""Exercise the documented local Compose API using a disposable grocery receipt."""
import json
from decimal import Decimal
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

base = "http://127.0.0.1:8000"
token = None


def request(path, payload=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(base + path, data=data, headers=headers), timeout=5) as response:
        return json.load(response)


deadline = monotonic() + 60
while True:
    try:
        if request("/health") == {"status": "ok"}:
            break
    except (OSError, URLError):
        if monotonic() >= deadline:
            raise
    if monotonic() >= deadline:
        raise TimeoutError("API health check did not pass")
    sleep(1)

identity = {"email": f"{uuid4()}@example.org", "password": str(uuid4())}
request("/api/v1/chefs/", identity)
token = request("/api/v1/tokens/", identity)["access_token"]
receipt = {"source_id": "offline-smoke", "raw_receipt_text": "Cheese 16 OZ $4.99"}
accepted = request("/api/v1/ingest/pillar1/", receipt)
assert accepted == request("/api/v1/ingest/pillar1/", receipt)
lot = accepted["parsed_items"][0]
assert lot["unit"] == "POUND" and Decimal(lot["quantity"]) == 1
path = "/api/v1/pantry/" + lot["pantry_item_id"]
amount = {"quantity": "0.5", "operation_id": str(uuid4())}
adjusted = request(path + "/waste", amount)
assert adjusted == request(path + "/waste", amount)
stored = request(path)
assert stored["status"] == "active" and Decimal(stored["remaining_quantity"]) == Decimal(".5")
print("Live local HTTP passed: signup, login, one pound received, matching retries, half a pound reopened.")
