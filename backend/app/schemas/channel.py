from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    channel_type: str = Field(min_length=1, max_length=30)
    provider_name: str = Field(min_length=1, max_length=100)
    capabilities: dict = Field(default_factory=dict)
    is_active: bool = False


class ChannelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    channel_type: str | None = Field(default=None, min_length=1, max_length=30)
    provider_name: str | None = Field(default=None, min_length=1, max_length=100)
    capabilities: dict | None = None
    is_active: bool | None = None


class ChannelResponse(BaseModel):
    id: UUID
    name: str
    channel_type: str
    provider_name: str
    capabilities: dict
    is_active: bool

    model_config = ConfigDict(from_attributes=True)