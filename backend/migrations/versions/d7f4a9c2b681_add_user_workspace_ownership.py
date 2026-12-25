"""Add per-user workspace ownership to contacts, lists, channels and providers.

Revision ID: d7f4a9c2b681
Revises: c4d92a81e730
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d7f4a9c2b681"
down_revision = "c4d92a81e730"
branch_labels = None
depends_on = None


ADMIN_USER_ID = "fbc54f8c-9cee-4934-90f2-5d384854eac3"


def upgrade():
    admin_id = ADMIN_USER_ID

    # Add nullable ownership columns first so existing rows can be backfilled.
    for table in (
        "contacts",
        "contact_lists",
        "channels",
        "provider_accounts",
    ):
        op.add_column(
            table,
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                nullable=True,
            ),
        )

        op.execute(
            sa.text(
                f'UPDATE "{table}" SET user_id = CAST(:admin_id AS uuid) '
                "WHERE user_id IS NULL"
            ).bindparams(admin_id=admin_id)
        )

        op.alter_column(
            table,
            "user_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=False,
        )

        op.create_foreign_key(
            f"fk_{table}_user_id_users",
            table,
            "users",
            ["user_id"],
            ["id"],
            ondelete="RESTRICT",
        )

        op.create_index(
            f"ix_{table}_user_id",
            table,
            ["user_id"],
        )

    # Replace global contact phone uniqueness with per-user uniqueness.
    op.drop_index(
        "uq_contacts_phone_number",
        table_name="contacts",
    )

    op.create_index(
        "uq_contacts_user_phone_number",
        "contacts",
        ["user_id", "phone_number"],
        unique=True,
        postgresql_where=sa.text("phone_number IS NOT NULL"),
    )

    # Replace globally unique list names with per-user unique names.
    op.drop_constraint(
        "contact_lists_name_key",
        "contact_lists",
        type_="unique",
    )

    op.create_unique_constraint(
        "uq_contact_lists_user_name",
        "contact_lists",
        ["user_id", "name"],
    )

    # Replace globally unique channel names with per-user unique names.
    op.drop_constraint(
        "channels_name_key",
        "channels",
        type_="unique",
    )

    op.create_unique_constraint(
        "uq_channels_user_name",
        "channels",
        ["user_id", "name"],
    )


def downgrade():
    bind = op.get_bind()

    # Refuse downgrade if restoring global uniqueness would fail.
    duplicate_phone = bind.execute(
        sa.text(
            """
            SELECT phone_number
            FROM contacts
            WHERE phone_number IS NOT NULL
            GROUP BY phone_number
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()

    duplicate_list_name = bind.execute(
        sa.text(
            """
            SELECT name
            FROM contact_lists
            GROUP BY name
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()

    duplicate_channel_name = bind.execute(
        sa.text(
            """
            SELECT name
            FROM channels
            GROUP BY name
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()

    if duplicate_phone or duplicate_list_name or duplicate_channel_name:
        raise RuntimeError(
            "Cannot downgrade workspace ownership: different users may "
            "now have duplicate phone numbers, contact-list names, or "
            "channel names. Resolve duplicates before retrying."
        )

    # Restore the original global uniqueness rules.
    op.drop_index(
        "uq_contacts_user_phone_number",
        table_name="contacts",
    )

    op.create_index(
        "uq_contacts_phone_number",
        "contacts",
        ["phone_number"],
        unique=True,
        postgresql_where=sa.text("phone_number IS NOT NULL"),
    )

    op.drop_constraint(
        "uq_contact_lists_user_name",
        "contact_lists",
        type_="unique",
    )

    op.create_unique_constraint(
        "contact_lists_name_key",
        "contact_lists",
        ["name"],
    )

    op.drop_constraint(
        "uq_channels_user_name",
        "channels",
        type_="unique",
    )

    op.create_unique_constraint(
        "channels_name_key",
        "channels",
        ["name"],
    )

    # Remove ownership foreign keys, indexes and columns.
    for table in (
        "provider_accounts",
        "channels",
        "contact_lists",
        "contacts",
    ):
        op.drop_index(
            f"ix_{table}_user_id",
            table_name=table,
        )

        op.drop_constraint(
            f"fk_{table}_user_id_users",
            table,
            type_="foreignkey",
        )

        op.drop_column(table, "user_id")
