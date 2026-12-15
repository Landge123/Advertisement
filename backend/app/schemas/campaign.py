from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None

    contact_list_id: UUID
    channel_id: UUID
    provider_account_id: UUID

    template_name: str = Field(min_length=1, max_length=512)
    template_language: str = Field(min_length=2, max_length=20)
    template_components: dict[str, Any] = Field(default_factory=dict)


class CampaignResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    created_by: UUID
    contact_list_id: UUID
    channel_id: UUID
    provider_account_id: UUID
    template_name: str
    template_language: str
    template_components: dict[str, Any]
    status: str
    scheduled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CampaignSchedule(BaseModel):
    scheduled_at: datetime



class EligibleRecipient(BaseModel):
    contact_id: UUID
    phone_number: str
    full_name: str | None = None


class ExcludedRecipient(BaseModel):
    contact_id: UUID
    reasons: list[str]


class CampaignRecipientEligibilityResponse(BaseModel):
    campaign_id: UUID
    total_contacts: int
    eligible_count: int
    excluded_count: int
    eligible: list[EligibleRecipient]
    excluded: list[ExcludedRecipient]
