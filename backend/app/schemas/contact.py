
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ContactCreate(BaseModel):
    full_name: str | None = Field(default=None, max_length=150)
    phone_number: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    custom_fields: dict = Field(default_factory=dict)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("Name cannot be empty")
        return value


class ContactUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=150)
    phone_number: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    custom_fields: dict | None = None
    is_active: bool | None = None


class ContactResponse(BaseModel):
    id: UUID
    full_name: str | None
    phone_number: str | None
    email: EmailStr | None
    custom_fields: dict
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
