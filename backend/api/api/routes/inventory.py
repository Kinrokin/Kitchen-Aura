from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.dependencies import get_current_chef, get_pantry_service
from backend.api.schemas import PantryItemPublic
from backend.database import get_pantry_session
from backend.models import Chef, PantryItem, PantryAdjustment
from backend.services.exceptions import ItemNotFoundError, InvalidStateError
from backend.services.inventory_service import PantryService

router = APIRouter()


class Portion(BaseModel):
    operation_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=16, decimal_places=9)


@router.get("/", response_model=list[PantryItemPublic])
async def list_items(current_chef: Chef = Depends(get_current_chef), session: AsyncSession = Depends(get_pantry_session),
                     limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)):
    rows = await session.scalars(select(PantryItem).where(PantryItem.chef_id == current_chef.chef_id)
                                 .order_by(PantryItem.created_at, PantryItem.item_id).offset(offset).limit(limit))
    return rows.all()


@router.get("/{item_id}", response_model=PantryItemPublic)
async def get_item(item_id: UUID, current_chef: Chef = Depends(get_current_chef),
                   session: AsyncSession = Depends(get_pantry_session)):
    item = await session.scalar(select(PantryItem).where(PantryItem.chef_id == current_chef.chef_id, PantryItem.item_id == item_id))
    if item is None:
        raise ItemNotFoundError("Item not found in this pantry.")
    return item


async def adjust(action, item_id, chef_id, portion, service, session):
    if portion:
        key = (chef_id, portion.operation_id)
        reserve = insert(PantryAdjustment).values(chef_id=chef_id, operation_id=portion.operation_id,
            item_id=item_id, action=action, quantity=portion.quantity).on_conflict_do_nothing().returning(PantryAdjustment.operation_id)
        if await session.scalar(reserve) is None:
            prior = await session.get(PantryAdjustment, key)
            if (prior.item_id, prior.action, prior.quantity) != (item_id, action, portion.quantity) or prior.result is None:
                raise InvalidStateError("This operation_id already refers to a different adjustment.")
            return PantryItemPublic.model_validate(prior.result)
    quantity = portion.quantity if portion else None
    if action == "waste":
        item, _ = await service.mark_item_spoiled(item_id, chef_id, quantity)
    else:
        item = await service.mark_item_used(item_id, chef_id, quantity)
    await session.flush()
    await session.refresh(item)
    result = PantryItemPublic.model_validate(item)
    if portion:
        await session.execute(update(PantryAdjustment).where(PantryAdjustment.chef_id == chef_id,
            PantryAdjustment.operation_id == portion.operation_id).values(result=result.model_dump(mode="json")))
    return result


@router.post("/{item_id}/waste", response_model=PantryItemPublic)
async def mark_ingredient_spoiled(item_id: UUID, portion: Portion | None = None,
                                  current_chef: Chef = Depends(get_current_chef), pantry_service: PantryService = Depends(get_pantry_service),
                                  session: AsyncSession = Depends(get_pantry_session)):
    return await adjust("waste", item_id, current_chef.chef_id, portion, pantry_service, session)


@router.post("/{item_id}/consume", response_model=PantryItemPublic)
async def mark_ingredient_used(item_id: UUID, portion: Portion | None = None,
                              current_chef: Chef = Depends(get_current_chef), pantry_service: PantryService = Depends(get_pantry_service),
                                  session: AsyncSession = Depends(get_pantry_session)):
    return await adjust("consume", item_id, current_chef.chef_id, portion, pantry_service, session)
