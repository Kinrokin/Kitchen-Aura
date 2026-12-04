from decimal import Decimal
# kitchen_schemas/schemas.py
# Our Shared Recipe Cards & Ingredient Lists (Pydantic Models) 📜

import enum
from uuid import UUID
from datetime import datetime, date
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from typing import Optional

# --- Ingredient Status (Enum) ---
# Represents the lifecycle of a perishable item.
class IngredientStatusEnum(str, enum.Enum):
    fresh = "active"     # Just bought or still good
    used = "consumed"    # Cooked or eaten!
    spoiled = "wasted"   # Past its prime, unfortunately

# --- User/Chef Schemas ---

class ChefBase(BaseModel):
    # Basic info needed for a chef
    email: EmailStr

class ChefCreate(ChefBase):
    # Info needed to register a new chef
    password: str = Field(..., min_length=8, description="Chef's secret passcode (min 8 chars)")

class ChefPublic(ChefBase):
    # Publicly viewable chef details
    chef_id: UUID # Renamed user_id
    created_at: datetime
    is_active: bool # Is the chef currently active in the kitchen?
    model_config = ConfigDict(from_attributes=True) # Read from SQLAlchemy model

# --- Authentication Token Schemas ---

class AccessToken(BaseModel):
    # The short-lived "kitchen pass"
    access_token: str
    token_type: str = "Bearer"

class TokenRequest(BaseModel):
    # What's needed to request tokens (login)
    email: EmailStr
    password: str

class TokenResponse(AccessToken):
    # What the kitchen gives back on successful login
    # Includes the long-lived key for getting new passes
    refresh_token: str

class RefreshResponse(AccessToken):
    # What the kitchen gives back when refreshing a pass
    refresh_token: str

# --- Pantry Item Schemas ---

class PantryItemPublic(BaseModel):
    # Publicly viewable details of an item in the pantry
    item_id: UUID
    chef_id: UUID # Renamed user_id
    ingredient_def_id: UUID # Renamed item_def_id
    item_name: Optional[str] = None
    remaining_quantity: Optional[Decimal] = None
    unit: Optional[str] = None
    purchase_date: date
    best_before_date: Optional[date] = None # Renamed behavioral_expiry_date
    status: IngredientStatusEnum
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
