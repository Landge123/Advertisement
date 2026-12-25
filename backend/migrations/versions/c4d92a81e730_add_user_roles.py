
"""Add user roles.

Revision ID: c4d92a81e730
Revises: b8e31f6a2c90
"""

from alembic import op
import sqlalchemy as sa

revision = "c4d92a81e730"
down_revision = "b8e31f6a2c90"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=20),
            server_default=sa.text("'user'"),
            nullable=False,
        ),
    )

    op.create_check_constraint(
        "ck_users_role_valid",
        "users",
        "role IN ('admin', 'user')",
    )


def downgrade():
    op.drop_constraint(
        "ck_users_role_valid",
        "users",
        type_="check",
    )
    op.drop_column("users", "role")
