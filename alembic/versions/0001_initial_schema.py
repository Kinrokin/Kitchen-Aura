"""initial schema



Revision ID: 0001

Revises: 

Create Date: 2025-10-23 10:00:00.000000

"""

from alembic import op

import sqlalchemy as sa

from sqlalchemy.dialects import postgresql



# Revision identifiers, used by Alembic.

revision = '0001'

down_revision = None

branch_labels = None

depends_on = None



# Import the Base class from your application models

from backend.models import Base



def upgrade() -> None:

    # This command creates ALL tables defined in backend.models.py

    # This is standard practice for the first migration.

    Base.metadata.create_all(op.get_bind())

    



def downgrade() -> None:

    # This command drops ALL tables created above.

    Base.metadata.drop_all(op.get_bind())