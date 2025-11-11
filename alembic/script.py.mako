# alembic/script.py.mako
# Template used by Alembic to generate new migration files. 📝
"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | repr}
Create Date: ${create_date}

"""
# --- Alembic Boilerplate ---
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
# Import specific SQLAlchemy types if needed for migrations, e.g.:
# from sqlalchemy.dialects import postgresql

${imports if imports else ""} # Placeholder for any auto-detected imports

# revision identifiers, used by Alembic.
revision: str = ${repr(up_revision)}
down_revision: Union[str, None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}
# --- End Alembic Boilerplate ---


def upgrade() -> None:
    """
    Commands to apply the migration changes.
    Run when upgrading the database schema.
    """
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    """
    Commands to undo the migration changes.
    Run when downgrading the database schema.
    """
    ${downgrades if downgrades else "pass"}