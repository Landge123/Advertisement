
"""add delivery retry schedule

Revision ID: a7c4e9b21d63
Revises: f2c9a7d41b60
Create Date: 2026-12-16
"""

from alembic import op
import sqlalchemy as sa


revision = "a7c4e9b21d63"
down_revision = "f2c9a7d41b60"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "deliveries",
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_deliveries_status_next_attempt",
        "deliveries",
        ["status", "next_attempt_at"],
    )


def downgrade():
    op.drop_index(
        "ix_deliveries_status_next_attempt",
        table_name="deliveries",
    )

    op.drop_column(
        "deliveries",
        "next_attempt_at",
    )
