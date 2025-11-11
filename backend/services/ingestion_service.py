# Location: backend/services/ingestion_service.py (ADD EXCEPTION LOGGING)

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update, func
from uuid import UUID
from typing import List, Dict, Any
import logging # <-- ADD STANDARD LOGGING FOR DETAILED TRACEBACK

# Import the Canonical Models and the Sentinel's Contract
from backend.models import InventoryItem, SentinelFailureLog, RawOcrEventLog
from backend.pillar1.schemas import SentinelOutputContract

# --- ADD LOGGER ---
logger = logging.getLogger(__name__) 
# ------------------

class IngestionService:
    """
    The Zen Master's Ingestion Service. 
    Implements the Atomic Commit Logic (Mandate 2.4).
    """
    def __init__(self, session: AsyncSession):
        self.session = session

    async def persist_sentinel_contract(
        self,
        user_id: UUID,
        raw_event_id: UUID, 
        contract: SentinelOutputContract
    ) -> bool:
        """
        Takes the Sentinel's purified contract and performs the atomic write.
        NOW INCLUDES DETAILED EXCEPTION LOGGING.
        """
        try: # <--- START TRY BLOCK
            # 1. Prepare Inventory Items 
            if contract.parsed_items:
                inventory_data: List[Dict[str, Any]] = [
                    # ... (mapping logic remains the same) ...
                     {
                        "user_id": user_id,
                        "source_event_id": raw_event_id,
                        "product_taxonomy_id": item.product_taxonomy_id,
                        "canonical_value": item.quantity,
                        "canonical_unit_of_measure": item.unit.value,
                        "item_name": item.item_name,
                        "purchase_price": item.price,
                    }
                    for item in contract.parsed_items
                ]
                
                print("IngestionService: Attempting bulk insert into InventoryItem...") # Debug Print
                await self.session.run_sync(
                    lambda sync_session: sync_session.bulk_insert_mappings(
                        InventoryItem, 
                        inventory_data
                    )
                )
                print("IngestionService: Bulk insert into InventoryItem SUCCEEDED.") # Debug Print

            # 2. Prepare Failed Items 
            if contract.failed_items:
                failure_data: List[Dict[str, Any]] = [
                    # ... (mapping logic remains the same) ...
                    {
                        "source_event_id": raw_event_id,
                        "raw_line_item_text": item.raw_line_item_text,
                        "failure_code": item.failure_code.value,
                        "failure_metadata": item.failure_metadata,
                    }
                    for item in contract.failed_items
                ]

                print("IngestionService: Attempting bulk insert into SentinelFailureLog...") # Debug Print
                await self.session.run_sync(
                    lambda sync_session: sync_session.bulk_insert_mappings(
                        SentinelFailureLog, 
                        failure_data
                    )
                )
                print("IngestionService: Bulk insert into SentinelFailureLog SUCCEEDED.") # Debug Print
                
            # 3. Update the Source of Truth Status 
            print("IngestionService: Attempting to update RawOcrEventLog status...") # Debug Print
            await self.session.execute(
                update(RawOcrEventLog)
                .where(RawOcrEventLog.event_id == raw_event_id)
                .values(status="PROCESSED", processed_at_utc=func.now())
            )
            print("IngestionService: Update RawOcrEventLog status SUCCEEDED.") # Debug Print

            print(f"IngestionService: [CANONICAL COMMIT] Processed Event {raw_event_id}. Inserted {len(contract.parsed_items)} items to InventoryItem and {len(contract.failed_items)} logs to SentinelFailureLog.")
            return True
            
        except Exception as e: # <--- START CATCH BLOCK
            # --- CRITICAL FIX: LOG THE SPECIFIC EXCEPTION WITH TRACEBACK ---
            logger.error(f"INGESTION SERVICE CRITICAL FAILURE during persistence for event {raw_event_id}", exc_info=True)
            # ---------------------------------------------------------------
            
            # Mark the source event as FAILED explicitly here
            # We do this within the same try/except in case the update fails too,
            # although that's less likely. A nested try/except could be used for more robustness.
            try:
                print(f"IngestionService: Attempting to mark event {raw_event_id} as FAILED due to error.") # Debug Print
                await self.session.execute(
                    update(RawOcrEventLog)
                    .where(RawOcrEventLog.event_id == raw_event_id)
                    .values(status="FAILED", processed_at_utc=func.now())
                )
                # We need to flush here to ensure the FAILED status is attempted 
                # before the rollback triggered by re-raising the exception.
                await self.session.flush() 
                print(f"IngestionService: Successfully marked event {raw_event_id} as FAILED.") # Debug Print
            except Exception as update_err:
                 logger.error(f"Failed to even mark event {raw_event_id} as FAILED: {update_err}", exc_info=True)

            raise e # Re-raise the original exception to trigger the session rollback
            # No return False needed here, the exception stops execution