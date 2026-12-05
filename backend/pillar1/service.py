from uuid import UUID, uuid4, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import RawOcrEventLog
from backend.pillar1.llm_client import ILLMClient
from backend.pillar1.schemas import RawIngestionInput, SentinelOutputContract
from backend.services.exceptions import InvalidStateError, ItemNotFoundError
from backend.services.ingestion_service import IngestionService


class Pillar1Service:
    def __init__(self, llm_client: ILLMClient):
        self.llm_client = llm_client

    async def ingest_raw_data(self, db_session: AsyncSession, input_data: RawIngestionInput,
                              user_id: UUID) -> SentinelOutputContract:
        # Earlier releases stored only the source_id inside the raw payload. They
        # did not preserve enough information to replay a trustworthy response.
        legacy = select(RawOcrEventLog.event_id).where(
            RawOcrEventLog.user_id == user_id, RawOcrEventLog.client_source_id.is_(None),
            RawOcrEventLog.raw_ocr_payload["client_source_id"].astext == input_data.source_id,
        ).limit(1)
        if await db_session.scalar(legacy):
            raise InvalidStateError("This historical receipt needs reconciliation before it can be reused.")

        event_id = uuid4()
        payload = {"client_source_id": input_data.source_id, "raw_text": input_data.raw_receipt_text}
        statement = insert(RawOcrEventLog).values(
            event_id=event_id, user_id=user_id, client_source_id=input_data.source_id,
            raw_ocr_payload=payload, status="PROCESSING",
        ).on_conflict_do_nothing(index_elements=["user_id", "client_source_id"]).returning(RawOcrEventLog.event_id)
        if await db_session.scalar(statement) is None:
            prior = (await db_session.scalars(select(RawOcrEventLog).where(
                RawOcrEventLog.user_id == user_id, RawOcrEventLog.client_source_id == input_data.source_id
            ))).one()
            if prior.raw_ocr_payload != payload or prior.result is None:
                raise InvalidStateError("This source_id already belongs to a different or incomplete receipt.")
            return SentinelOutputContract.model_validate(prior.result)
        contract = await self.llm_client.process_raw_text(event_id, input_data.raw_receipt_text)
        await IngestionService(db_session).persist_sentinel_contract(user_id, event_id, contract)
        return contract

    async def review_failed_line(self, db_session: AsyncSession, user_id: UUID, event_id: UUID,
                                 failure_number: int, corrected_line: str | None = None) -> SentinelOutputContract:
        receipt = await db_session.scalar(select(RawOcrEventLog).where(
            RawOcrEventLog.event_id == event_id, RawOcrEventLog.user_id == user_id))
        if receipt is None or receipt.result is None:
            raise ItemNotFoundError("Receipt was not found in this pantry.")
        failures = SentinelOutputContract.model_validate(receipt.result).failed_items
        if failure_number < 1 or failure_number > len(failures):
            raise ItemNotFoundError("No held line has that number on this receipt.")

        # One immutable correction per held line. Ordinary receipt IDs use UUIDv4.
        review_id = uuid5(event_id, f"kitchen-aura/held-line/v1/{failure_number}")
        if corrected_line is None:
            prior = await db_session.get(RawOcrEventLog, review_id)
            if prior is None or prior.user_id != user_id or prior.result is None:
                raise ItemNotFoundError("This held line has no saved correction.")
            return SentinelOutputContract.model_validate(prior.result)

        if len(corrected_line.splitlines()) != 1 or not corrected_line.strip():
            raise InvalidStateError("Supply one corrected line for this held item.")
        payload = {"review_of": str(event_id), "failed_item_number": failure_number,
                   "original_line": failures[failure_number - 1].raw_line_item_text, "raw_text": corrected_line}
        reserve = insert(RawOcrEventLog).values(
            event_id=review_id, user_id=user_id, raw_ocr_payload=payload, status="PROCESSING"
        ).on_conflict_do_nothing(index_elements=["event_id"]).returning(RawOcrEventLog.event_id)
        if await db_session.scalar(reserve) is None:
            prior = await db_session.get(RawOcrEventLog, review_id)
            if prior is None or prior.user_id != user_id or prior.raw_ocr_payload != payload or prior.result is None:
                raise InvalidStateError("This held line already has a different or incomplete correction.")
            return SentinelOutputContract.model_validate(prior.result)

        contract = await self.llm_client.process_raw_text(review_id, corrected_line)
        if len(contract.parsed_items) != 1 or contract.failed_items:
            raise InvalidStateError("This wording still needs review. No stock was added.")
        await IngestionService(db_session).persist_sentinel_contract(user_id, review_id, contract)
        return contract
