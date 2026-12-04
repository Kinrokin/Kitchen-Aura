"""Retain purchased quantities and source-scoped repeatable results."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261204_receipt_pantry"
down_revision = "c8bf7094730a"
branch_labels = depends_on = None


def upgrade():
    op.alter_column("inventory_item", "canonical_value", type_=sa.Numeric(16, 9), existing_type=sa.Numeric(10, 3))
    op.add_column("raw_ocr_events_log", sa.Column("client_source_id", sa.String(255)))
    op.add_column("raw_ocr_events_log", sa.Column("result", JSONB()))
    op.create_unique_constraint("uq_receipt_chef_source", "raw_ocr_events_log", ["user_id", "client_source_id"])
    op.add_column("pantry_item", sa.Column("receipt_inventory_id", sa.Uuid(), sa.ForeignKey("inventory_item.inventory_item_id"), unique=True))
    op.add_column("pantry_item", sa.Column("remaining_quantity", sa.Numeric(16, 9)))
    op.add_column("pantry_item", sa.Column("unit", sa.String(16)))
    op.add_column("pantry_item", sa.Column("item_name", sa.Text()))
    op.add_column("waste_log", sa.Column("pantry_item_id", sa.Uuid(), sa.ForeignKey("pantry_item.item_id")))
    op.add_column("waste_log", sa.Column("quantity", sa.Numeric(16, 9)))
    op.add_column("waste_log", sa.Column("unit", sa.String(16)))
    op.create_table("pantry_adjustment", sa.Column("chef_id", sa.Uuid(), sa.ForeignKey("chef.chef_id"), primary_key=True),
                    sa.Column("operation_id", sa.Uuid(), primary_key=True), sa.Column("item_id", sa.Uuid(), nullable=False),
                    sa.Column("action", sa.String(16), nullable=False), sa.Column("quantity", sa.Numeric(16, 9), nullable=False),
                    sa.Column("result", JSONB()))
    # The historical seeder supplied explicit serial IDs without advancing its sequence.
    op.execute("""SELECT setval(pg_get_serial_sequence('product_taxonomy','taxonomy_id'),
               GREATEST(COALESCE(MAX(taxonomy_id), 0), nextval(pg_get_serial_sequence('product_taxonomy','taxonomy_id'))))
               FROM product_taxonomy""")


def downgrade():
    # A precision downgrade can silently round valid live purchases. Decline it explicitly.
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM inventory_item WHERE canonical_value <> round(canonical_value, 3))")).scalar():
        raise RuntimeError("A historical purchase needs more than three decimal places.")
    op.alter_column("inventory_item", "canonical_value", type_=sa.Numeric(10, 3), existing_type=sa.Numeric(16, 9))
    op.drop_table("pantry_adjustment")
    for table, columns in {"waste_log": ["unit", "quantity", "pantry_item_id"],
                           "pantry_item": ["item_name", "unit", "remaining_quantity", "receipt_inventory_id"],
                           "raw_ocr_events_log": ["result", "client_source_id"]}.items():
        for column in columns:
            op.drop_column(table, column)
