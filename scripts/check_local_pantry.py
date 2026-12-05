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

def check(condition, message):
    if not condition:
        raise RuntimeError(message)


identity = {"email": f"{uuid4()}@example.org", "password": str(uuid4())}
request("/api/v1/chefs/", identity)
token = request("/api/v1/tokens/", identity)["access_token"]
endpoint = "/api/v1/ingest/pillar1/"
receipt = {"source_id": "offline-smoke", "raw_receipt_text": "Cheese 2 x 8-oz $4.99\nMilk 2 boxes $5.40"}
accepted = request(endpoint, receipt)
check(accepted == request(endpoint, receipt), "Original receipt replay changed")
check(len(accepted["parsed_items"]) == len(accepted["failed_items"]) == 1, "Mixed receipt failed")
cheese = accepted["parsed_items"][0]
check(cheese["unit"] == "POUND" and Decimal(cheese["quantity"]) == 1, "Incorrect cheese quantity")
review_path = f"{endpoint}{accepted['source_event_id']}/held/1/review"
correction = {"corrected_line": "2% milk 2 x 500 ml $5.40"}
reviewed = request(review_path, correction)
check(reviewed == request(review_path, correction) == request(review_path), "Saved correction changed")
milk = reviewed["parsed_items"][0]
check(milk["unit"] == "LITER" and Decimal(milk["quantity"]) == 1, "Incorrect milk quantity")
path = "/api/v1/pantry/" + milk["pantry_item_id"]
amount = {"quantity": "0.5", "operation_id": str(uuid4())}
adjusted = request(path + "/waste", amount)
check(adjusted == request(path + "/waste", amount), "Waste replay changed")
stored = request(path)
check(stored["status"] == "active" and Decimal(stored["remaining_quantity"]) == Decimal(".5"),
      "Reopened milk quantity was incorrect")
check(len(request("/api/v1/pantry/")) == 2, "Unexpected pantry item count after retries")
check(accepted == request(endpoint, receipt), "Correction altered the original receipt")
print("Signup and login passed. Stored one pound of cheese, reviewed one liter of milk, and reopened half a liter.")
