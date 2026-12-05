from decimal import Decimal
import pytest
from backend.pillar1.llm_client import NeedsReview, parse_line


@pytest.mark.parametrize("text,name,qty,unit", [
    ("Milk $4.79", "Milk", "1", "EACH"), ("Bread loaf $2.99", "Bread", "1", "EACH"),
    ("2 large eggs $1.50", "Large eggs", "2", "EACH"), ("Almond milk $4.79", "Almond milk", "1", "EACH"),
    ("Milk 1/2 gallon $2.49", "Milk", ".5", "GALLON"), ("Milk 2 gal $5.20", "Milk", "2", "GALLON"),
    ("2 x 500 ml oat milk $6.00", "Oat milk", "1", "LITER"), ("12 eggs 4.79", "Eggs", "12", "EACH"),
    ("Milk 2 x 500 ml $4.90", "Milk", "1", "LITER"),
    ("Cheese 3 oz $4.79", "Cheese", ".1875", "POUND"),
    ("Milk 1 fl oz $1.00", "Milk", ".0078125", "GALLON"),
    ("Cheese 1 1/2 lb $4.79", "Cheese", "1.5", "POUND"),
    *[(f"Cheese 16 {u} $2.50", "Cheese", "1", "POUND") for u in ("oz", "OZ", "ounces")],
])
def test_ordinary_receipts(text, name, qty, unit):
    item = parse_line(text)
    assert (item.item_name, item.quantity, item.unit.value) == (name, Decimal(qty), unit)


@pytest.mark.parametrize("line", ["Milk 0 gal $4.00","Milk 1/0 gal $2.00","Milk 1/3 gal $4.00",
                                  "Milk 2 boxes $4.00","Pretend milk chocolate $4.00",
                                  "Eggs 1/2 each $4.00","3 x 2 x 1 kg cheese $4.50","Milk 3 gal"])
def test_needs_review(line):
    with pytest.raises(NeedsReview):
        parse_line(line)



def test_spaced_shelf_unit_and_price_separators():
    item = parse_line("Cheese 8  -  oz  $  2.50")
    assert (item.item_name, item.quantity, item.price) == ("Cheese", Decimal(".5"), Decimal("2.50"))
    with pytest.raises(NeedsReview):
        parse_line("Milk 2   boxes  $  5.40")
