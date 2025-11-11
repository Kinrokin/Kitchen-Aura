# Location: backend/pillar1/llm_client.py (FINAL CANONICAL VERSION)

from typing import Protocol, List, Tuple, Dict, Any, Optional
from decimal import Decimal
import re
from uuid import UUID
from fastapi import Depends
from functools import lru_cache

from backend.config import settings

# Import the new, purified schemas
from .schemas import (
    SentinelOutputContract, ParsedItem, FailedItem, 
    CanonicalUnitEnum, FailureCodeEnum
)

# --- THE SENTINEL'S ALCHEMY TOOLS ---

class TaxonomyMock:
    """
    Mocks the service that maps text to the ProductTaxonomy table.
    In a real system, this would query product_taxonomy.
    """
    MAPPING = {
        "milk": (1, "Whole Milk (Gallon)"), # taxonomy_id=1
        "bread": (2, "Sourdough Loaf"), # taxonomy_id=2
        "cheese": (3, "Cheddar Cheese Block"), # taxonomy_id=3
        "eggs": (4, "Dozen Large Eggs") # taxonomy_id=4
    }
    
    def classify(self, text: str) -> Optional[Tuple[int, str]]:
        text_lower = text.lower()
        for keyword, (tax_id, product_name) in self.MAPPING.items():
            if keyword in text_lower:
                return tax_id, product_name
        return None

class ParserUtility:
    """Handles the extraction and unit normalization from raw text."""
    
    UNIT_MAPPING = {
        r'\s(gal|gallon)s?': CanonicalUnitEnum.GALLON,
        r'\s(lb|pound)s?': CanonicalUnitEnum.POUND,
        r'\s(oz|ounce)s?': CanonicalUnitEnum.POUND, # Note: Normalizing oz to POUND
        r'\s(l|liter|ltr)s?': CanonicalUnitEnum.LITER,
        r'\s(kg|kilogram)s?': CanonicalUnitEnum.KILOGRAM,
        r'\s(ea|each)s?': CanonicalUnitEnum.EACH,
        r'\s(ct|count)s?': CanonicalUnitEnum.EACH,
    }

    def extract_price(self, text: str) -> Optional[Decimal]:
        match = re.search(r'[$]?(\d{1,4}\.\d{2})[^\d]*$', text.strip())
        if match:
            return Decimal(match.group(1))
        return None

    def extract_quantity_and_unit(self, text: str) -> Tuple[Decimal, CanonicalUnitEnum, str]:
        unit = CanonicalUnitEnum.EACH
        unit_match = ""
        
        for pattern, canonical_unit in self.UNIT_MAPPING.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                unit = canonical_unit
                unit_match = match.group(0)
                if unit == CanonicalUnitEnum.POUND and 'oz' in unit_match:
                    # Convert ounces to pounds
                    pass # Handled below
                break
        
        quantity = Decimal("1.0")
        qty_match = re.search(r'(?<!\$)\b(\d+(\.\d*)?)[\s\x00-\x1F]*[xX]?', text.strip())
        
        if qty_match and qty_match.group(1):
            if not self.is_likely_price(text, qty_match.group(1)):
                quantity = Decimal(qty_match.group(1))

        # Handle oz -> lb conversion
        if unit == CanonicalUnitEnum.POUND and 'oz' in unit_match:
            quantity = quantity / Decimal("16.0") # Convert quantity to pounds

        return quantity, unit, unit_match

    def is_likely_price(self, text: str, number_str: str) -> bool:
        if re.search(r'\.\d{2}', number_str) and re.search(r'\b' + re.escape(number_str) + r'[^\d]*$', text.strip()):
            return True
        return False
        
class NormalizationEngine:
    """
    The true Forge. Aligned with the Canonical Blueprint.
    Outputs a SentinelOutputContract.
    """
    def __init__(self, api_key: str):
        print(f"NormalizationEngine initialized. (API Key: {api_key[:4]}...)")
        self.taxonomy = TaxonomyMock()
        self.parser = ParserUtility()

    async def process_raw_text(
        self, 
        source_event_id: UUID, 
        text: str
    ) -> SentinelOutputContract:
        
        successes: List[ParsedItem] = []
        failures: List[FailedItem] = []
        raw_lines = text.strip().split('\n')

        for line in raw_lines:
            line = line.strip()
            if not line:
                continue

            try:
                # 1. CLASSIFY
                classification_result = self.taxonomy.classify(line)
                if not classification_result:
                    raise ValueError("ITEM_NOT_CLASSIFIED")
                
                taxonomy_id, product_name = classification_result

                # 2. EXTRACT PRICE
                price = self.parser.extract_price(line)
                if price is None:
                    raise ValueError("VALUE_NOT_FOUND")

                # 3. EXTRACT QTY & UNIT
                quantity, unit, unit_match = self.parser.extract_quantity_and_unit(line)
                
                successes.append(
                    ParsedItem(
                        raw_text=line,
                        product_taxonomy_id=taxonomy_id,
                        item_name=product_name,
                        quantity=quantity,
                        unit=unit,
                        price=price
                    )
                )
            except Exception as e:
                # 3. ACTIVE LEARNING HOOK (Canonical)
                error_str = str(e)
                failure_code = FailureCodeEnum.UNHANDLED_EXCEPTION
                
                if "ITEM_NOT_CLASSIFIED" in error_str:
                    failure_code = FailureCodeEnum.ITEM_NOT_CLASSIFIED
                elif "VALUE_NOT_FOUND" in error_str:
                    failure_code = FailureCodeEnum.VALUE_NOT_FOUND
                
                failures.append(
                    FailedItem(
                        raw_line_item_text=line, # Aligned with models.py
                        failure_code=failure_code, # Aligned with models.py
                        failure_metadata={"error": str(e), "raw_line": line} # Aligned with models.py
                    )
                )
            
        return SentinelOutputContract(
            source_event_id=source_event_id,
            parsed_items=successes,
            failed_items=failures
        )

# --- The Sentinel's Interface Protocol ---

class ILLMClient(Protocol):
    """The abstract interface for The Forge."""
    async def process_raw_text(
        self, 
        source_event_id: UUID, 
        text: str
    ) -> SentinelOutputContract:
        ...

# --- Dependency Injection for the Client (The Gateway to The Forge) ---

def get_llm_client() -> ILLMClient:
    """Returns the functional NormalizationEngine."""
    return NormalizationEngine(api_key=settings.OPENAI_API_KEY or "dev_stub_key")