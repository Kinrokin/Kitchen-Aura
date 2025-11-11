# Location: backend/pillar1/service.py (FINAL ALIGNED VERSION)

from sqlalchemy.ext.asyncio import AsyncSession 
from uuid import UUID
import logging 
from sqlalchemy import update, func 

from backend.pillar1.schemas import RawIngestionInput, SentinelOutputContract
from backend.pillar1.llm_client import ILLMClient
# Use the correct canonical model name from your models.py
from backend.models import RawOcrEventLog 
# Use the correct canonical service name
from backend.services.ingestion_service import IngestionService 

logger = logging.getLogger(__name__) 

class Pillar1Service:
    """
    Orchestrates the flow (Canonical): Aligned with final models.py.
    """
    def __init__(self, llm_client: ILLMClient):
        self.llm_client = llm_client

    async def ingest_raw_data(
        self,
        db_session: AsyncSession, 
        input_data: RawIngestionInput,
        user_id: UUID 
    ) -> SentinelOutputContract:
        
        raw_event = None 
        try: 
            # 1. FULFILL RESILIENCE MANDATE (Mandate 2.1)
            print("Service: Creating RawOcrEventLog log...")
            
            # --- CRITICAL FIX: Instantiate using ONLY valid fields ---
            raw_event = RawOcrEventLog(
                user_id=user_id,
                # Store the client's source_id and raw text within the JSONB payload
                raw_ocr_payload={
                    "client_source_id": input_data.source_id, 
                    "raw_text": input_data.raw_receipt_text
                },
                status="PROCESSING" 
                # event_id is auto-generated
                # received_at_utc is auto-generated
            )
            # ---------------------------------------------------------

            db_session.add(raw_event)
            
            print(f"Service: Attempting flush for RawOcrEventLog (client_source_id={input_data.source_id})...") 
            await db_session.flush() 
            # Use the correct primary key field name 'event_id' from your models.py
            print(f"Service: Flush SUCCEEDED. Raw event ID: {raw_event.event_id}") 
            
            # --- If flush succeeds, proceed ---

            # 2. CALL THE FORGE (Mandate 2.3)
            print("Service: Calling The Forge (NormalizationEngine)...")
            coherent_contract = await self.llm_client.process_raw_text(
                source_event_id=raw_event.event_id, # Pass the DB-generated PK UUID
                text=input_data.raw_receipt_text
            )

            # 3. CALL THE ZEN MASTER (Mandate 2.4)
            print("Service: Calling Zen Master (IngestionService)...")
            ingestion_service = IngestionService(session=db_session)
            
            await ingestion_service.persist_sentinel_contract(
                user_id=user_id,
                raw_event_id=raw_event.event_id, # Pass the DB-generated PK UUID
                contract=coherent_contract
            )
            
            # 4. Return the contract as the API response
            return coherent_contract

        except Exception as e: 
            logger.error(f"Pillar1Service FAILED during ingestion for client_source_id={input_data.source_id}", exc_info=True)
            
            # Attempt to mark the original event as FAILED if it exists and has an ID
            # Use the correct primary key field name 'event_id'
            if raw_event and hasattr(raw_event, 'event_id') and raw_event.event_id: 
                 try:
                    if db_session.is_active:
                         await db_session.execute(
                            update(RawOcrEventLog)
                            .where(RawOcrEventLog.event_id == raw_event.event_id)
                            # Use the correct field name 'processed_at_utc'
                            .values(status="FAILED", processed_at_utc=func.now()) 
                         )
                         await db_session.flush() 
                         print(f"Service: Marked RawOcrEventLog {raw_event.event_id} as FAILED due to error.")
                    else:
                         print(f"Service: Session inactive, cannot mark RawOcrEventLog {raw_event.event_id} as FAILED.")
                 except Exception as update_err:
                     logger.error(f"Failed to even mark RawOcrEventLog {raw_event.event_id} as FAILED: {update_err}", exc_info=True)
            
            raise e # Re-raise to trigger rollback via get_pantry_session