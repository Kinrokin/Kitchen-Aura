"""Original pantry tables, frozen independently of later ORM additions."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = depends_on = None


def timestamps():
    return [sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
            for name in ("created_at", "updated_at")]


def key(name):
    return sa.Column(name, sa.Uuid(), primary_key=True)


def owner(cascade="RESTRICT"):
    return sa.Column("chef_id", sa.Uuid(), sa.ForeignKey("chef.chef_id", ondelete=cascade), nullable=False)


def ingredient():
    return sa.Column("ingredient_def_id", sa.Uuid(), sa.ForeignKey("ingredient_definition.ingredient_def_id",
                     ondelete="RESTRICT"), nullable=False, index=True)


def upgrade():
    op.create_table("chef", key("chef_id"), sa.Column("email", sa.String(255), unique=True, index=True, nullable=False),
                    sa.Column("hashed_password", sa.String(255), nullable=False), sa.Column("is_active", sa.Boolean(), nullable=False), *timestamps())
    op.create_table("refresh_token", key("token_id"), sa.Column("token_hash", sa.String(255), unique=True, index=True, nullable=False),
                    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False), timestamps()[0], owner("CASCADE"),
                    sa.Column("previous_token_id", sa.Uuid(), sa.ForeignKey("refresh_token.token_id", ondelete="SET NULL"), index=True),
                    sa.Column("family_id", sa.Uuid(), index=True, nullable=False), sa.Column("revoked", sa.Boolean(), nullable=False))
    op.create_table("ingredient_definition", key("ingredient_def_id"), owner(), sa.Column("canonical_name", sa.String(), nullable=False),
                    sa.Column("normalized_name", sa.String(), nullable=False), *timestamps())
    op.create_index("idx_chef_normalized_name", "ingredient_definition", ["chef_id", "normalized_name"], unique=True)
    op.create_table("pantry_item", key("item_id"), owner(), ingredient(), sa.Column("purchase_date", sa.Date(), nullable=False),
                    sa.Column("best_before_date", sa.Date()), sa.Column("status", sa.Enum("fresh", "used", "spoiled", name="ingredientstatusenum"), nullable=False),
                    *timestamps())
    op.create_index("ix_pantry_item_chef_id", "pantry_item", ["chef_id"])
    op.create_index("idx_pantry_chef_status", "pantry_item", ["chef_id", "status"])
    op.create_table("waste_log", key("log_id"), owner(), ingredient(), sa.Column("days_kept", sa.Integer(), nullable=False), timestamps()[0])
    op.create_index("ix_waste_log_chef_id", "waste_log", ["chef_id"])
    op.create_index("idx_waste_log_chef_ingredient_def", "waste_log", ["chef_id", "ingredient_def_id"])


def downgrade():
    for name in ("waste_log", "pantry_item", "ingredient_definition", "refresh_token", "chef"):
        op.drop_table(name)
    sa.Enum(name="ingredientstatusenum").drop(op.get_bind(), checkfirst=True)
