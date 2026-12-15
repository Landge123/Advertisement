
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImportUploadResponse(BaseModel):
    id: UUID
    original_filename: str
    file_type: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ImportColumnMapping(BaseModel):
    full_name: str | None = None
    phone_number: str | None = None
    email: str | None = None


class ImportPreviewRequest(BaseModel):
    column_mapping: ImportColumnMapping


class ImportRecordPreview(BaseModel):
    row_number: int
    full_name: str | None = None
    phone_number: str | None = None
    email: str | None = None
    is_valid: bool
    errors: list[str] = Field(default_factory=list)


class ImportPreviewResponse(BaseModel):
    upload_id: UUID
    total_records: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    records: list[ImportRecordPreview]


class ImportConfirmRequest(BaseModel):
    confirm: bool
