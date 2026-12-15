
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ContactListCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None


class ContactListUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None


class ContactListResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ContactListMemberAdd(BaseModel):
    contact_id: UUID
