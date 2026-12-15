
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConsentCreate(BaseModel):
    contact_id: UUID
    channel_id: UUID
    status: str = "granted"
    source: str = Field(min_length=1, max_length=100)
    evidence_reference: str | None = None
    metadata_json: dict = Field(default_factory=dict)


class ConsentResponse(BaseModel):
    id: UUID
    contact_id: UUID
    channel_id: UUID
    status: str
    source: str
    evidence_reference: str | None
    captured_at: datetime
    revoked_at: datetime | None
    metadata_json: dict

    model_config = ConfigDict(from_attributes=True)
