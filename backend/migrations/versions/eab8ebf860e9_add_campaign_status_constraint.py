
"""add campaign status constraint

Revision ID: eab8ebf860e9
Revises: 36b18d953bf7
Create Date: 2026-12-15 00:03:44.267385
"""

from typing import Sequence, Union

from alembic import op

revision: str = "eab8ebf860e9"
down_revision: Union[str, Sequence[str], None] = "36b18d953bf7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_campaigns_valid_status",
        "campaigns",
        "status IN ('draft', 'scheduled', 'running', 'completed', 'failed', 'cancelled')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_campaigns_valid_status",
        "campaigns",
        type_="check",
    )
