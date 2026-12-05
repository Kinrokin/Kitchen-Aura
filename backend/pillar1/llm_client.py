"""Deterministic normalization for supported receipt lines."""
import re
from decimal import Decimal
from fractions import Fraction
from typing import Protocol
from uuid import UUID

from .schemas import CanonicalUnitEnum as Unit, FailedItem, FailureCodeEnum as Code, ParsedItem, SentinelOutputContract

PRICE = re.compile(r"(?<![\w.\-])(?:\$\s*)?(\d{1,8}\.\d{2})\s*$")
NUMBER = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+)"
MEASURE = re.compile(
    r"(?<![\w.])(?:(?P<packs>\d+)\s*[x×]\s*)?(?P<amount>" + NUMBER + r")\s*(?:-\s*)?"
    r"(?P<unit>fl\s*oz|oz|ounces?|lbs?|pounds?|kg|kilograms?|g|grams?|ml|milliliters?|"
    r"l|liters?|litres?|gal|gallons?|ea|each|ct|count|dozen)\b", re.I
)
COUNT = re.compile(r"^(" + NUMBER + r")\s+(?=[a-z]|2%)", re.I)
BARE_DOZEN = re.compile(r"\bdozen\b", re.I)
PRODUCTS = {
    "milk": "Milk", "whole milk": "Whole milk", "almond milk": "Almond milk",
    "oat milk": "Oat milk", "skim milk": "Skim milk", "bread": "Bread",
    "2% milk": "2% milk", "milk 2%": "2% milk", "bread loaves": "Bread",
    "bread loaf": "Bread", "loaves bread": "Bread", "loaves of bread": "Bread",
    "sourdough loaf": "Sourdough loaf", "cheese": "Cheese", "cheddar cheese": "Cheddar cheese",
    "cheddar cheese block": "Cheddar cheese block", "egg": "Eggs", "eggs": "Eggs",
    "large eggs": "Large eggs", "eggs large": "Large eggs",
}
UNITS = {}
for unit, factor, aliases in (
    (Unit.POUND, Fraction(1, 16), "oz ounce ounces"),
    (Unit.POUND, 1, "lb lbs pound pounds"), (Unit.KILOGRAM, 1, "kg kilogram kilograms"),
    (Unit.KILOGRAM, Fraction(1, 1000), "g gram grams"),
    (Unit.GALLON, 1, "gal gallon gallons"), (Unit.GALLON, Fraction(1, 128), "floz"),
    (Unit.LITER, 1, "l liter liters litre litres"), (Unit.LITER, Fraction(1, 1000), "ml milliliter milliliters"),
    (Unit.EACH, 1, "ea each ct count"), (Unit.EACH, 12, "dozen"),
):
    for alias in aliases.split():
        UNITS[alias] = unit, factor


class NeedsReview(ValueError):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


def amount(text):
    try:
        return sum(Fraction(n) for n in text.split())
    except (ValueError, ZeroDivisionError):
        raise NeedsReview(Code.AMBIGUOUS_UNIT, "Invalid quantity")


def parse_line(line):
    price = PRICE.search(line)
    if not price:
        raise NeedsReview(Code.VALUE_NOT_FOUND, "A trailing line total with two decimal places is required")
    body = line[:price.start()].strip()
    measure = MEASURE.search(body)
    unit, qty = Unit.EACH, Fraction(1)
    if measure:
        unit, factor = UNITS[re.sub(r"\s", "", measure["unit"].lower())]
        qty = amount(measure["amount"]) * amount(measure["packs"] or "1") * factor
        body = " ".join((body[:measure.start()], body[measure.end():])).strip()
    else:
        dozen = BARE_DOZEN.search(body)
        if dozen:
            qty = Fraction(12)
            body = " ".join((body[:dozen.start()], body[dozen.end():])).strip()
        else:
            count = COUNT.match(body)
            if count:
                qty = amount(count[1])
                body = body[count.end():].strip()
    name = PRODUCTS.get(" ".join(body.casefold().split()))
    if not name:
        raise NeedsReview(Code.ITEM_NOT_CLASSIFIED, "Product or package description needs review")
    scaled = qty * 10**9
    if qty <= 0 or scaled.denominator != 1 or scaled >= 10**16 or (unit == Unit.EACH and qty.denominator != 1):
        raise NeedsReview(Code.AMBIGUOUS_UNIT, "Quantity cannot be represented exactly in pantry units")
    return ParsedItem(raw_text=line, item_name=name, quantity=Decimal(scaled.numerator).scaleb(-9).normalize(),
                      unit=unit, price=Decimal(price[1]))


class NormalizationEngine:
    def __init__(self, api_key: str | None = None):
        # Optional argument retained for existing callers of the local normalizer.
        pass

    async def process_raw_text(self, source_event_id: UUID, text: str) -> SentinelOutputContract:
        items, failures = [], []
        for raw in text.splitlines():
            if not raw.strip():
                continue
            try:
                items.append(parse_line(raw))
            except NeedsReview as exc:
                failures.append(FailedItem(raw_line_item_text=raw, failure_code=exc.code,
                                           failure_metadata={"reason": str(exc)}))
        return SentinelOutputContract(source_event_id=source_event_id, parsed_items=items, failed_items=failures)


class ILLMClient(Protocol):
    async def process_raw_text(self, source_event_id: UUID, text: str) -> SentinelOutputContract: ...


def get_llm_client() -> ILLMClient:
    return NormalizationEngine()
