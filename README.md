# Kitchen-Aura

Kitchen-Aura is a PostgreSQL-backed FastAPI prototype for reconciling a grocery receipt with the groceries a cook can still use. A signed-in chef can submit receipt lines, reopen the resulting pantry lots, and record a whole or partial use or loss. Its local normalizer supports a bounded grocery vocabulary. An unfamiliar product or ambiguous package is returned for review and adds no stock.


## What enters the pantry

A grocery receipt says `Cheese 2 x 8-oz $4.99` and `Milk 2 boxes $5.40`. Kitchen-Aura puts one pound of cheese in stock and holds the milk. If the cook checks the cartons and confirms two 500 mL containers of 2% milk, it records one liter. After half a liter is used, the cook can reopen the lot and find the remaining half. The original receipt retains both lines as submitted.

| Receipt line | Pantry reading | Why |
| --- | --- | --- |
| `2% milk $3.79` | 1 purchase unit of 2% milk | The percentage describes the product. Its volume is unspecified. |
| `Cheese 2 x 8-oz $4.37` | 1 lb of cheese | Two packages contain 16 oz in total. |
| `EGGS LARGE DOZEN $3.25` | 12 large eggs | Dozen gives a count. |
| `2 bread loaves $5.48` | 2 loaves | Each loaf counts once. |
| `Milk 2 boxes $5.10` | Held | The box size needs confirmation before recording a volume. |

## Run locally

Clone `https://github.com/Kinrokin/Kitchen-Aura.git`. Install Python 3.11, the project's dependencies (including cryptography), Docker and Compose. From the checkout on a POSIX shell:

```sh
cp .env.example .env
python scripts/local_keys.py
KITCHEN_LOCAL_UID="$(id -u)" KITCHEN_LOCAL_GID="$(id -g)" docker compose up --build
```

In PowerShell use `Copy-Item .env.example .env` and `docker compose up --build`. The POSIX user and group settings let the API read the generated owner-only key. A new installation needs its own local signing keys. The generator refuses to replace existing keys. Set a local-only PostgreSQL password in the three matching fields in .env. The Compose ports bind to loopback. The database volume persists between ordinary Compose stops. Use your installation's backup procedure before migrating populated data. API documentation is at <http://localhost:8000/docs>.

## Follow a receipt into the pantry

1. Register through `POST /api/v1/chefs/` with email and password. Use the same JSON at `POST /api/v1/tokens/`. In the interactive documentation, paste the access token into the Authorize dialog. An HTTP client sends `Authorization: Bearer <token>`.
2. Submit the mixed receipt to `POST /api/v1/ingest/pillar1/`.

   ```json
   {"source_id":"grocery-run-001","raw_receipt_text":"Cheese 2 x 8-oz $4.99\nMilk 2 boxes $5.40"}
   ```

   The response includes a `source_event_id`, the cheese lot’s `pantry_item_id`, and the milk in `failed_items`. The trailing price is the whole line total. A priced product without a stated size represents one purchase unit. Conversion must fit nine decimal places exactly.
3. If you can confirm the milk package, post `{"corrected_line":"2% milk 2 x 500 ml $5.40"}` to `/api/v1/ingest/pillar1/{source_event_id}/held/1/review`. The number starts at one in the original `failed_items` list. Each occurrence has its own number, even when two lines have the same wording. The response includes the new milk lot ID. Leave the line held if the package is uncertain.
4. Reopen a saved correction with `GET` at the same review URL. Retrying the identical correction returns its existing stock entry. Conflicting wording returns HTTP 409. Each correction belongs to the signed-in chef. Replaying the original receipt returns its original result.
5. Send `{"quantity":"0.5","operation_id":"886a3c28-8261-4663-b2e3-d6fb5cbefd8c"}` to `POST /api/v1/pantry/{milk_item_id}/consume`. Reopen `GET /api/v1/pantry/{milk_item_id}` to find 0.5 L remaining. Use a fresh operation ID for each new use or loss. The `waste` endpoint handles a loss the same way. An empty body retains the existing whole-lot operation. List lots through `GET /api/v1/pantry/?limit=100&offset=0`.

With Compose running, `python scripts/check_local_pantry.py` exercises the mixed receipt from sign-up through review, two retries, and reopening the remaining milk.

## Tests and compatibility

Install the project with development dependencies. Generate temporary keys and point `APP_PRIVATE_KEY_PATH` and `APP_PUBLIC_KEY_PATH` at those files. Run `python -m pytest -q tests`. Integration tests use a fresh PostgreSQL container or a **new, empty, disposable database** specified by `KITCHEN_TEST_DATABASE_URL` (a synchronous PostgreSQL SQLAlchemy URL). Each request gets a separate database transaction. CI runs migrations, registration and login, duplicate submissions, readback, reconciliation, and concurrent adjustments.

The [receipt reading key](tests/fixtures/receipt_readings.csv) contains 24 interpretable grocery lines and 12 lines that require review. On the previous revision (`1248b11`), 9 of 24 interpretable lines matched the expected product, quantity, unit and price. This version matches all 24. Both versions held all 12 ambiguous lines. These deliberately selected synthetic examples measure the listed behaviors. They provide no estimate of accuracy on real household receipts. Run `python -m pytest -q tests/unit/test_receipt_readings.py` to repeat the evaluation.

The migration is additive for an installation at the previous head. Older manually recorded pantry items retain their existing status and whole-lot operations. Earlier raw receipts and inventory entries keep their original amounts and identities. The old build neither recorded a reliable package interpretation nor a verifiable pantry link. Reconcile those historical items against source receipts before deciding how much remains. Reusing an older source ID is refused to avoid adding the purchase twice.

The release establishes an API workflow. Photo capture, generalized OCR, household sharing and production operating guarantees require separate acceptance. Any installation that ever used signing material from the repository should replace its key pair and invalidate the associated sessions through its operator.
