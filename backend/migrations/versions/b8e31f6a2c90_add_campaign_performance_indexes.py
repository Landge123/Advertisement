
"""add campaign performance indexes

Revision ID: b8e31f6a2c90
Revises: a7c4e9b21d63
Create Date: 2026-12-16
"""

from alembic import op
from sqlalchemy import text


revision = "b8e31f6a2c90"
down_revision = "a7c4e9b21d63"
branch_labels = None
depends_on = None


def upgrade():
    # Contact-list recipient lookups
    op.create_index(
        "ix_contact_list_members_list_contact",
        "contact_list_members",
        ["contact_list_id", "contact_id"],
    )

    # Consent eligibility lookups
    op.create_index(
        "ix_consent_contact_channel_status_revoked",
        "consent_records",
        [
            "contact_id",
            "channel_id",
            "status",
            "revoked_at",
        ],
    )

    # Campaign reconciliation
    op.create_index(
        "ix_campaigns_status",
        "campaigns",
        ["status"],
    )

    # Stale processing delivery recovery
    op.create_index(
        "ix_deliveries_processing_updated_at",
        "deliveries",
        ["updated_at"],
        postgresql_where=text("status = 'processing'"),
    )

    # Pending campaign delivery lookup
    op.create_index(
        "ix_deliveries_pending_campaign_next_attempt",
        "deliveries",
        ["campaign_id", "next_attempt_at"],
        postgresql_where=text("status = 'pending'"),
    )


def downgrade():
    op.drop_index(
        "ix_deliveries_pending_campaign_next_attempt",
        table_name="deliveries",
    )

    op.drop_index(
        "ix_deliveries_processing_updated_at",
        table_name="deliveries",
    )

    op.drop_index(
        "ix_campaigns_status",
        table_name="campaigns",
    )

    op.drop_index(
        "ix_consent_contact_channel_status_revoked",
        table_name="consent_records",
    )

    op.drop_index(
        "ix_contact_list_members_list_contact",
        table_name="contact_list_members",
    )
