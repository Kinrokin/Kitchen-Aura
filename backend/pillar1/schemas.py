# Location: backend/pillar1/schemas.py (FINAL CANONICAL VERSION)
from pydantic import BaseModel, Field
from decimal import Decimal
from enum import Enum
from typing import List, Dict, Any
from uuid import UUID

# --- ENUMS ALIGNED WITH backend/models.py ---

class CanonicalUnitEnum(str, Enum):
    """Aligned with T_CanonicalUnit in models.py"""
    EACH = "EACH"
    KILOGRAM = "KILOGRAM"
    POUND = "POUND"
    LITER = "LITER"
    GALLON = "GALLON"

class FailureCodeEnum(str, Enum):
    """Aligned with T_SentinelFailureCode in models.py"""
    AMBIGUOUS_UNIT = "AMBIGUOUS_UNIT"
    VALUE_NOT_FOUND = "VALUE_NOT_FOUND"
    ITEM_NOT_CLASSIFIED = "ITEM_NOT_CLASSIFIED"
    UNHANDLED_EXCEPTION = "UNHANDLED_EXCEPTION"

# --- The Coherent Contracts (Output of The Forge) ---

class ParsedItem(BaseModel):
    """
    A single, successfully parsed item.
    This contract maps to the InventoryItem table.
    """
    raw_text: str = Field(description="The original line item text.")
    product_taxonomy_id: int | None = None
    pantry_item_id: UUID | None = None
    item_name: str = Field(description="The canonical product name.")
    quantity: Decimal = Field(max_digits=16, decimal_places=9)
    unit: CanonicalUnitEnum
    price: Decimal = Field(max_digits=10, decimal_places=2)

class FailedItem(BaseModel):
    """
    A failed item, captured for active learning.
    This contract maps to the sentinel_failure_log table.
    """
    raw_line_item_text: str # Aligned with models.py
    failure_code: FailureCodeEnum # Aligned with models.py
    failure_metadata: Dict[str, Any] # Aligned with models.py

class SentinelOutputContract(BaseModel):
    """
    The Sentinel's final offering, replacing the old LLMForgeOutput.
    This is handed to the Zen Master's IngestionService.
    """
    source_event_id: UUID # The event_id from raw_ocr_events_log
    parsed_items: List[ParsedItem]
    failed_items: List[FailedItem]

# --- Input Schema for the API ---

class RawIngestionInput(BaseModel):
    """
    The raw data payload accepted by the API endpoint.
    This is used to create the RawOcrEventLog entry.
    """
    source_id: str = Field(min_length=1, max_length=255, pattern=r"\S", description="A unique client-side ID for this event.")
    raw_receipt_text: str = Field(min_length=1, max_length=100000, pattern=r"\S")


class ReviewedLineInput(BaseModel):
    corrected_line: str = Field(min_length=1, max_length=2000,
        description="One complete receipt line verified against the package or store record.")
