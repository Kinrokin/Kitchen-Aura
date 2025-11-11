# File: kitchen_schemas/ingestion.py

from pydantic import BaseModel, Field, condecimal
from enum import Enum
from uuid import UUID
from typing import List
from decimal import Decimal

# === CONTRACT 1: MIRROR OF T_CANONICAL_UNIT ===
class CanonicalUnitEnum(str, Enum):
    EACH = "EACH"
    KILOGRAM = "KILOGRAM"
    POUND = "POUND"
    LITER = "LITER"
    GALLON = "GALLON"

# === CONTRACT 2: MIRROR OF T_SENTINEL_FAILURE_CODE ===
class SentinelFailureCodeEnum(str, Enum):
    AMBIGUOUS_UNIT = "AMBIGUOUS_UNIT"
    VALUE_NOT_FOUND = "VALUE_NOT_FOUND"
    ITEM_NOT_CLASSIFIED = "ITEM_NOT_CLASSIFIED"
    UNHANDLED_EXCEPTION = "UNHANDLED_EXCEPTION"

# === MODEL 1: THE COHERENT FACT (TRANSPORT) ===
class NormalizedItem(BaseModel):
    product_taxonomy_id: int = Field(...)
    canonical_value: condecimal(gt=Decimal(0), max_digits=10, decimal_places=3) = Field(...)
    canonical_unit_of_measure: CanonicalUnitEnum

    class Config:
        from_attributes = True

# === MODEL 2: THE FAILED ITEM (TRANSPORT) ===
class FailedItem(BaseModel):
    raw_line_item_text: str = Field(...)
    failure_code: SentinelFailureCodeEnum

    class Config:
        from_attributes = True

# === MODEL 3: THE MAIN PAYLOAD (THE OFFERING) ===
class SentinelOutputContract(BaseModel):
    source_event_id: UUID = Field(...)
    user_id: UUID
    successful_items: List[NormalizedItem] = Field(default_factory=list)
    failed_items: List[FailedItem] = Field(default_factory=list)