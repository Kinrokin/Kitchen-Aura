# Kitchen-Aura

Kitchen-Aura is a PostgreSQL-backed FastAPI prototype for reconciling a grocery receipt with the groceries a cook can still use. A signed-in chef can submit receipt lines, reopen the resulting pantry lots, and record a whole or partial use or loss. Its local normalizer supports a bounded grocery vocabulary. An unfamiliar product or ambiguous package is returned for review and adds no stock.

## Run locally

Clone `https://github.com/Kinrokin/Kitchen-Aura.git`. Install Python 3.11, the project's dependencies (including cryptography), Docker and Compose. From the checkout on a POSIX shell:

```sh
cp .env.example .env
python scripts/local_keys.py
KITCHEN_LOCAL_UID="$(id -u)" KITCHEN_LOCAL_GID="$(id -g)" docker compose up --build
```

In PowerShell use `Copy-Item .env.example .env` and `docker compose up --build`. The POSIX user and group settings let the API read the generated owner-only key. A new installation needs its own local signing keys. The generator refuses to replace existing keys. Set a local-only PostgreSQL password in the three matching fields in .env. The Compose ports bind to loopback. The database volume persists between ordinary Compose stops. Use your installation's backup procedure before migrating populated data. API documentation is at <http://localhost:8000/docs>.

## Follow a receipt into the pantry

1. Register through `POST /api/v1/chefs/` with email and password. Use the same JSON at `POST /api/v1/tokens/`. In the interactive documentation, paste the access token into the Authorize dialog. In an HTTP client use the returned access token as `Authorization: Bearer <token>` on pantry and receipt requests.
2. Submit the following JSON to `POST /api/v1/ingest/pillar1/`:

   ```json
   {"source_id":"grocery-run-001","raw_receipt_text":"Cheese 16 ounces $4.99\nMilk 2 boxes $5.40"}
   ```

   The cheese line yields one pound and a pantry item ID. The unspecified box size goes to the review list. Supported counts default to one purchase unit when a line gives only a priced product. This does not assert its package size. A trailing monetary amount is the line total. Units and fractional conversions must fit the nine-decimal storage precision exactly.
3. Read `GET /api/v1/pantry/{item_id}` or the paginated `GET /api/v1/pantry/?limit=100&offset=0`.
4. Submit a partial loss to `POST /api/v1/pantry/{item_id}/waste` with `{"quantity":"0.5","operation_id":"886a3c28-8261-4663-b2e3-d6fb5cbefd8c"}`. Read the lot again to find half a pound and an active status. `consume` uses the same body. Generate a fresh operation ID for each new intent and reuse the same one only when retrying. An empty body retains the existing whole-lot operation.
5. Retrying the receipt with its original chef, source ID and exact input returns its original result. A conflicting payload returns HTTP 409. Another chef has a separate receipt namespace and pantry.

## Tests and compatibility

Install the project with development dependencies. Generate temporary keys and point `APP_PRIVATE_KEY_PATH` and `APP_PUBLIC_KEY_PATH` at those files. Run `python -m pytest -q tests`. Integration tests use a fresh PostgreSQL container or a **new, empty, disposable database** specified by `KITCHEN_TEST_DATABASE_URL` (a synchronous PostgreSQL SQLAlchemy URL). Each request gets a separate database transaction. CI runs migrations, registration and login, duplicate submissions, readback, reconciliation, and concurrent adjustments.

The migration is additive for an installation at the previous head. Older manually recorded pantry items retain their existing status and whole-lot operations. Earlier raw receipts and inventory entries keep their original amounts and identities. The old build neither recorded a reliable package interpretation nor a verifiable pantry link. Reconcile those historical items against source receipts before deciding how much remains. Reusing an older source ID is refused to avoid adding the purchase twice.

The release establishes an API workflow. Photo capture, generalized OCR, household sharing and production operating guarantees require separate acceptance. Any installation that ever used signing material from the repository should replace its key pair and invalidate the associated sessions through its operator.
