
"""normalize offer families

Revision ID: b5d599b6ddfa
Revises: a93e298205e8
Create Date: 2026-12-09 09:35:43.916780

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b5d599b6ddfa'
down_revision: Union[str, Sequence[str], None] = 'a93e298205e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Normalise les familles des offres."""
    op.execute("""
        UPDATE offers
        SET family = CASE
            WHEN category = 'internet' THEN 'data'
            WHEN category IN ('appels', 'sms') THEN 'voix_sms'
            WHEN category = 'mixte' THEN 'mixte'
            ELSE 'data'
        END
    """)


def downgrade() -> None:
    """Aucune modification inverse nécessaire."""
    pass
