from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.modules.campaigns.eligibility import (
    get_campaign_recipient_eligibility,
)
from app.modules.campaigns.delivery_service import (
    _check_current_eligibility,
)


def test_campaign_eligibility_uses_one_query():
    db = MagicMock()

    campaign = SimpleNamespace(

        created_by=uuid4(),
        id=uuid4(),
        contact_list_id=uuid4(),
        channel_id=uuid4(),
    )

    contact = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        phone_number=None,
        full_name="Test Contact",
        created_at=None,
    )

    db.execute.return_value.all.return_value = [
        (contact, False, False)
    ]

    result = get_campaign_recipient_eligibility(
        db,
        campaign,
    )

    assert db.execute.call_count == 1
    assert db.scalar.call_count == 0
    assert result["total_contacts"] == 1
    assert result["eligible_count"] == 0
    assert result["excluded_count"] == 1

    assert result["excluded"][0]["reasons"] == [
        "inactive_contact",
        "invalid_phone_number",
        "missing_or_revoked_consent",
    ]


def test_campaign_eligibility_handles_empty_list():
    db = MagicMock()

    campaign = SimpleNamespace(

        created_by=uuid4(),
        id=uuid4(),
        contact_list_id=uuid4(),
        channel_id=uuid4(),
    )

    db.execute.return_value.all.return_value = []

    result = get_campaign_recipient_eligibility(
        db,
        campaign,
    )

    assert db.execute.call_count == 1
    assert result["total_contacts"] == 0
    assert result["eligible_count"] == 0
    assert result["excluded_count"] == 0
    assert result["eligible"] == []
    assert result["excluded"] == []


def test_delivery_eligibility_uses_one_query():
    db = MagicMock()

    campaign = SimpleNamespace(

        created_by=uuid4(),
        contact_list_id=uuid4(),
        channel_id=uuid4(),
    )

    contact = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        phone_number=None,
    )

    db.execute.return_value.one_or_none.return_value = (
        contact,
        True,
        True,
        False,
    )

    result = _check_current_eligibility(
        db,
        campaign,
        contact.id,
    )

    assert result == (False, None)
    assert db.execute.call_count == 1
    assert db.scalar.call_count == 0


def test_delivery_eligibility_handles_missing_contact():
    db = MagicMock()

    campaign = SimpleNamespace(

        created_by=uuid4(),
        contact_list_id=uuid4(),
        channel_id=uuid4(),
    )

    db.execute.return_value.one_or_none.return_value = None

    result = _check_current_eligibility(
        db,
        campaign,
        uuid4(),
    )

    assert result == (False, None)
    assert db.execute.call_count == 1
