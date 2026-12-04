# backend/models.py
# Defining the structure of our digital pantry shelves (Database Models) 📝

import enum
from datetime import datetime, date
from uuid import UUID, uuid4
from typing import List, Optional # Type hinting for clarity
from decimal import Decimal
import uuid
import datetime

# Primary SQLAlchemy Imports
import sqlalchemy as sa
from sqlalchemy import (
    String, Index, DateTime, ForeignKey, func,
    Enum as SQLEnum, # Rename to avoid conflict with Python's Enum
    Boolean, Integer, Date
)
from sqlalchemy.orm import relationship, Mapped, mapped_column, DeclarativeBase

# PostgreSQL Dialect Imports (Corrected)
from sqlalchemy.dialects.postgresql import UUID as PgUUID, UUID, JSONB, TIMESTAMP, ENUM 

# --- Base Class for all our models ---
class Base(DeclarativeBase):
    pass

# --- Shared Status Enum ---
# Defined in schemas, but needed here for the DB column type
from kitchen_schemas.schemas import IngredientStatusEnum

# --- Reusable Timestamp Mixin ---
# Automatically adds 'created_at' and 'updated_at' fields to models
class TimestampMixin:
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now() # Automatically updates on modification
    )

# --- Chef (User) Model ---
class Chef(Base, TimestampMixin): # Renamed class
    __tablename__ = "chef" # Renamed table

    chef_id: Mapped[UUID] = mapped_column( # Renamed column
        PgUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships to other tables (what does a chef own/relate to?)
    refresh_tokens: Mapped[List["RefreshToken"]] = relationship(
        back_populates="chef", cascade="all, delete-orphan" # If chef is deleted, tokens go too
    )
    ingredient_definitions: Mapped[List["IngredientDefinition"]] = relationship( # Renamed
        back_populates="chef"
    )
    pantry_items: Mapped[List["PantryItem"]] = relationship( # Renamed
        back_populates="chef"
    )
    # pantry_staples: Mapped[List["PantryStaple"]] = relationship(
    #     back_populates="chef"
    # ) # Assuming staples might be different or removed
    waste_logs: Mapped[List["WasteLog"]] = relationship(
        back_populates="chef"
    )

# --- Refresh Token Model ---
# Represents the long-lived key for getting new kitchen passes
class RefreshToken(Base):
    __tablename__ = "refresh_token"

    token_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    # Store a secure hash of the token, not the token itself
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Link to the Chef who owns this token
    chef_id: Mapped[UUID] = mapped_column( # Renamed column
        ForeignKey("chef.chef_id", ondelete="CASCADE"), nullable=False # Renamed table/column
    )

    # --- Token Rotation Chain ---
    # Link to the token used *before* this one (helps detect reuse)
    previous_token_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("refresh_token.token_id", ondelete="SET NULL"), # If previous is deleted, just nullify the link
        nullable=True,
        index=True
    )
    # All tokens created in a single login session share this ID
    family_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), default=uuid4, index=True
    )
    # Has this specific token been used/revoked?
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # --- Relationships ---
    chef: Mapped["Chef"] = relationship(back_populates="refresh_tokens") # Renamed relationship
    # Self-referential relationships to see the chain
    previous_token: Mapped[Optional["RefreshToken"]] = relationship(
        "RefreshToken", remote_side=[token_id], back_populates="next_token"
    )
    next_token: Mapped[Optional["RefreshToken"]] = relationship(
        "RefreshToken", back_populates="previous_token" # Corrected back_populates
    )


# --- Ingredient Definition Model ---
# Represents the canonical knowledge about an ingredient type (e.g., "Apple", "Flour")
class IngredientDefinition(Base, TimestampMixin): # Renamed class
    __tablename__ = "ingredient_definition" # Renamed table

    ingredient_def_id: Mapped[UUID] = mapped_column( # Renamed column
        PgUUID(as_uuid=True), primary_key=True, default=uuid4
    )

    # Link to the Chef who defined this (or maybe it's global? For now, linked)
    chef_id: Mapped[UUID] = mapped_column( # Renamed column
        ForeignKey("chef.chef_id", ondelete="RESTRICT"), nullable=False # Renamed table/column
        # RESTRICT: Cannot delete a chef if they have defined ingredients still in use.
    )

    # The name the user gives it (e.g., "Granny Smith Apples")
    canonical_name: Mapped[str] = mapped_column(String, nullable=False)
    # A cleaned-up version for searching/grouping (e.g., "apple")
    normalized_name: Mapped[str] = mapped_column(String, nullable=False)

    # --- Relationships ---
    chef: Mapped["Chef"] = relationship(back_populates="ingredient_definitions") # Renamed relationship

    # Ensure a chef can't define the same normalized ingredient twice
    __table_args__ = (
        Index("idx_chef_normalized_name", "chef_id", "normalized_name", unique=True), # Renamed index/columns
    )

# --- Pantry Item Model ---
# Represents a specific instance of a perishable ingredient in the pantry
class PantryItem(Base, TimestampMixin): # Renamed class
    __tablename__ = "pantry_item" # Renamed table

    item_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid4
    )

    # Link to the Chef who owns this item
    chef_id: Mapped[UUID] = mapped_column( # Renamed column
        ForeignKey("chef.chef_id", ondelete="RESTRICT"), nullable=False, index=True # Renamed table/column
    )

    # Link to the Ingredient Definition (what type of item is this?)
    ingredient_def_id: Mapped[UUID] = mapped_column( # Renamed column
        ForeignKey("ingredient_definition.ingredient_def_id", ondelete="RESTRICT"), # Renamed table/column
        nullable=False,
        index=True
        # RESTRICT: Cannot delete a definition if items of that type exist in pantries.
    )

    receipt_inventory_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("inventory_item.inventory_item_id"), unique=True)
    remaining_quantity: Mapped[Optional[Decimal]] = mapped_column(sa.Numeric(16, 9))
    unit: Mapped[Optional[str]] = mapped_column(sa.String(16))
    item_name: Mapped[Optional[str]] = mapped_column(sa.Text)
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    best_before_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True) # Renamed column
    status: Mapped[IngredientStatusEnum] = mapped_column( # Use the enum
        SQLEnum(IngredientStatusEnum), default=IngredientStatusEnum.fresh, nullable=False
    )

    # --- Relationships ---
    chef: Mapped["Chef"] = relationship(back_populates="pantry_items") # Renamed relationship
    definition: Mapped["IngredientDefinition"] = relationship() # Link to definition details

    # Index for common queries (e.g., show all fresh items for a chef)
    __table_args__ = (
        Index("idx_pantry_chef_status", "chef_id", "status"), # Renamed index/columns
    )

# --- Waste Log Model ---
# Records when perishable items become spoiled
class WasteLog(Base):
    __tablename__ = "waste_log"

    log_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid4
    )

    # Link to the Chef
    chef_id: Mapped[UUID] = mapped_column( # Renamed column
        ForeignKey("chef.chef_id", ondelete="RESTRICT"), nullable=False, index=True # Renamed table/column
    )

    # Link to the Ingredient Definition
    ingredient_def_id: Mapped[UUID] = mapped_column( # Renamed column
        ForeignKey("ingredient_definition.ingredient_def_id", ondelete="RESTRICT"), # Renamed table/column
        nullable=False,
        index=True
        # RESTRICT: Protect historical data if a definition is deleted.
    )

    pantry_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("pantry_item.item_id"))
    quantity: Mapped[Optional[Decimal]] = mapped_column(sa.Numeric(16, 9))
    unit: Mapped[Optional[str]] = mapped_column(sa.String(16))
    days_kept: Mapped[int] = mapped_column(Integer, nullable=False) # How long it lasted
    created_at: Mapped[datetime.datetime] = mapped_column( # Only need created_at for logs
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # --- Relationships ---
    chef: Mapped["Chef"] = relationship(back_populates="waste_logs") # Renamed relationship
    definition: Mapped["IngredientDefinition"] = relationship()

    # Index for ML training or analysis queries
    __table_args__ = (
        Index("idx_waste_log_chef_ingredient_def", "chef_id", "ingredient_def_id"), # Renamed index/columns
    )


# --- PILLAR 1: NATIVE POSTGRES ENUM DEFINITIONS ---
# We define the ENUMs here so Alembic can manage them.
# We will tell Alembic to create these *before* the tables.

T_IngestionStatus = ENUM(
    'PENDING', 'PROCESSING', 'PROCESSED', 'FAILED',
    name='t_ingestion_status', create_type=True
)
T_SentinelFailureCode = ENUM(
    'AMBIGUOUS_UNIT', 'VALUE_NOT_FOUND', 'ITEM_NOT_CLASSIFIED', 'UNHANDLED_EXCEPTION',
    name='t_sentinel_failure_code', create_type=True
)
T_CanonicalUnit = ENUM(
    'EACH', 'KILOGRAM', 'POUND', 'LITER', 'GALLON',
    name='t_canonical_unit', create_type=True
)
# --- PILLAR 1: TABLE 1 (Taxonomy) ---
class ProductTaxonomy(Base):
    __tablename__ = 'product_taxonomy'
    taxonomy_id: Mapped[int] = mapped_column(sa.Integer, primary_key=True, autoincrement=True)
    canonical_name: Mapped[str] = mapped_column(sa.Text, nullable=False, unique=True)
    parent_category: Mapped[str] = mapped_column(sa.Text, nullable=True)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    created_at_utc: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
    )
# --- PILLAR 1: TABLE 2 (Immutable Ledger) ---
class RawOcrEventLog(Base):
    __tablename__ = 'raw_ocr_events_log'
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # Assumes your 'User' model defines 'users.user_id' -> CHANGED TO 'chef.chef_id'
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey('chef.chef_id'), nullable=False
    )
    client_source_id: Mapped[Optional[str]] = mapped_column(sa.String(255))
    result: Mapped[Optional[dict]] = mapped_column(JSONB)
    __table_args__ = (sa.UniqueConstraint("user_id", "client_source_id", name="uq_receipt_chef_source"),)
    receipt_image_path: Mapped[str] = mapped_column(sa.Text, nullable=True)
    raw_ocr_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(T_IngestionStatus, nullable=False, default='PENDING')
    received_at_utc: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
    )
    processed_at_utc: Mapped[datetime.datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
# --- PILLAR 1: TABLE 3 (Active Learning Log) ---
class SentinelFailureLog(Base):
    __tablename__ = 'sentinel_failure_log'
    failure_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey('raw_ocr_events_log.event_id'), nullable=False
    )
    raw_line_item_text: Mapped[str] = mapped_column(sa.Text, nullable=False)
    failure_code: Mapped[str] = mapped_column(T_SentinelFailureCode, nullable=False)
    failure_metadata: Mapped[dict] = mapped_column(JSONB, nullable=True)
    logged_at_utc: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
    )
# --- PILLAR 1: TABLE 4 (Coherent Fact Table) ---
class InventoryItem(Base):
    __tablename__ = 'inventory_item'
    inventory_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey('raw_ocr_events_log.event_id'), nullable=False
    )
    processed_at_utc: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey('chef.chef_id'), nullable=False # CHANGED TO 'chef.chef_id'
    )
    product_taxonomy_id: Mapped[int] = mapped_column(
        sa.Integer, sa.ForeignKey('product_taxonomy.taxonomy_id'), nullable=False
    )
    canonical_value: Mapped[Decimal] = mapped_column(sa.DECIMAL(16, 9), nullable=False)
    canonical_unit_of_measure: Mapped[str] = mapped_column(T_CanonicalUnit, nullable=False)
    predicted_expiry_utc: Mapped[datetime.datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    is_consumed: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    consumed_at_utc: Mapped[datetime.datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=True)


class PantryAdjustment(Base):
    __tablename__ = "pantry_adjustment"
    chef_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chef.chef_id"), primary_key=True)
    operation_id: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(sa.Numeric(16, 9))
    result: Mapped[Optional[dict]] = mapped_column(JSONB)
