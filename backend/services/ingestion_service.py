from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import IngredientDefinition, InventoryItem, PantryItem, ProductTaxonomy, RawOcrEventLog, SentinelFailureLog
from backend.pillar1.schemas import SentinelOutputContract


class IngestionService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def persist_sentinel_contract(self, user_id: UUID, raw_event_id: UUID,
                                        contract: SentinelOutputContract) -> bool:
        # Acquire shared catalog keys in a stable order across simultaneous receipts.
        names = sorted({item.item_name for item in contract.parsed_items})
        definitions = {}
        for name in names:
            catalog = insert(ProductTaxonomy).values(canonical_name=name, version=1, is_active=True)
            await self.session.execute(catalog.on_conflict_do_nothing(index_elements=["canonical_name"]))
            taxonomy_id = await self.session.scalar(select(ProductTaxonomy.taxonomy_id).where(
                ProductTaxonomy.canonical_name == name))
            normalized = name.casefold()
            definition = insert(IngredientDefinition).values(chef_id=user_id, canonical_name=name, normalized_name=normalized)
            await self.session.execute(definition.on_conflict_do_nothing(index_elements=["chef_id", "normalized_name"]))
            definition_id = await self.session.scalar(select(IngredientDefinition.ingredient_def_id).where(
                IngredientDefinition.chef_id == user_id, IngredientDefinition.normalized_name == normalized))
            definitions[name] = taxonomy_id, definition_id

        for item in contract.parsed_items:
            taxonomy_id, definition_id = definitions[item.item_name]
            item_id = uuid4()
            self.session.add(InventoryItem(inventory_item_id=item_id, user_id=user_id, source_event_id=raw_event_id,
                product_taxonomy_id=taxonomy_id, canonical_value=item.quantity, canonical_unit_of_measure=item.unit.value))
            await self.session.flush()
            self.session.add(PantryItem(item_id=item_id, receipt_inventory_id=item_id, chef_id=user_id,
                ingredient_def_id=definition_id, purchase_date=date.today(), remaining_quantity=item.quantity,
                unit=item.unit.value, item_name=item.item_name))
            item.product_taxonomy_id = taxonomy_id
            item.pantry_item_id = item_id
        for failure in contract.failed_items:
            self.session.add(SentinelFailureLog(source_event_id=raw_event_id,
                raw_line_item_text=failure.raw_line_item_text, failure_code=failure.failure_code.value,
                failure_metadata=failure.failure_metadata))
        await self.session.flush()
        await self.session.execute(update(RawOcrEventLog).where(RawOcrEventLog.event_id == raw_event_id).values(
            status="PROCESSED", processed_at_utc=func.now(), result=contract.model_dump(mode="json")))
        return True
