from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DeliveryHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    campaign_id: UUID
    status: str
    attempt_count: int
    provider_message_id: str | None
    created_at: datetime
    updated_at: datetime
    sent_at: datetime | None
    has_error: bool


class DeliveryHistoryResponse(BaseModel):
    items: list[DeliveryHistoryItem]
    total: int
    limit: int
    offset: int


class CampaignAnalyticsResponse(BaseModel):
    campaign_id: UUID
    campaign_status: str
    total_deliveries: int
    by_status: dict[str, int]
    sent: int
    pending: int
    processing: int
    failed: int
    unknown: int
    skipped: int
    success_rate: float