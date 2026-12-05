"""Evaluate every clear and held synthetic line against the frozen reading key."""
import csv
from decimal import Decimal
from pathlib import Path
import pytest
from backend.pillar1.llm_client import NeedsReview, parse_line

DATA = Path(__file__).parents[1] / "fixtures/receipt_readings.csv"
with DATA.open(encoding="utf-8", newline="") as handle:
    READINGS = list(csv.DictReader(handle))


@pytest.mark.parametrize("case", READINGS, ids=[row["receipt_line"] for row in READINGS])
def test_frozen_receipt_reading(case):
    if not case["product"]:
        with pytest.raises(NeedsReview):
            parse_line(case["receipt_line"])
        return
    item = parse_line(case["receipt_line"])
    assert (item.item_name, item.quantity, item.unit.value, item.price) == (
        case["product"], Decimal(case["quantity"]), case["unit"], Decimal(case["line_total"])
    )
