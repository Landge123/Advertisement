from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProviderAccountCreate(BaseModel):
    channel_id: UUID
    provider_key: Literal["mock", "msg91"]
    display_name: str = Field(min_length=1, max_length=150)
    config: dict = Field(default_factory=dict)
    is_active: bool = False


class ProviderAccountUpdate(BaseModel):
    display_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
    )
    config: dict | None = None
    is_active: bool | None = None


class ProviderAccountResponse(BaseModel):
    id: UUID
    channel_id: UUID
    provider_key: str
    display_name: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)