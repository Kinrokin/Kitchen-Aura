# kitchen_schemas/inventory.py

from enum import Enum
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field

# --- Phase 1 Dependency: Unit ENUM ---
# This ENUM would typically be defined in your models/enums file 
# and imported here, but is defined inline for clarity.

class ItemUnit(str, Enum):
    """
    Defines the standardized units for all inventory items.
    Maps directly to a PostgreSQL ENUM or constraint.
    """
    UNIT = "unit"      # For items sold by count (e.g., apples, eggs)
    LB = "lb"          # Pounds
    OZ = "oz"          # Ounces
    G = "g"            # Grams
    KG = "kg"          # Kilograms
    FL_OZ = "fl_oz"    # Fluid Ounces
    ML = "ml"          # Milliliters
    L = "l"            # Liters
    PACK = "pack"      # For items sold as a fixed pack/container


class InventoryItemCreate(BaseModel):
    """
    The Pydantic Schema that defines the output of the OCR Normalization
    and the input contract for the Inventory Repository (DB Insertion).
    """
    # Required: The standardized, de-duplicated name (e.g., "Spinach" vs "Baby Spinach")
    item_name_normalized: str = Field(
        ..., 
        min_length=1, 
        max_length=128,
        description="The standardized, canonical name of the item."
    )
    
    # Required: The amount purchased, supporting decimals for weight/volume.
    quantity: Decimal = Field(
        ...,
        gt=Decimal(0),
        max_digits=10,
        decimal_places=4,
        description="The numerical amount of the item purchased."
    )
    
    # Required: The standardized unit, referencing the ItemUnit ENUM.
    unit: ItemUnit = Field(
        ...,
        description="The standardized unit of measure (e.g., 'kg', 'unit', 'pack')."
    )
    
    # Optional: Critical for auditing the normalization process (Zero-Doubt).
    raw_ocr_line: Optional[str] = Field(
        None,
        description="The raw line of text from the receipt used to generate this item."
    )
    
    class Config:
        # Allows for input types to be converted (e.g., float input to Decimal)
        # essential for robustness against API client variation.
        from_attributes = True 
        json_encoders = {Decimal: str}