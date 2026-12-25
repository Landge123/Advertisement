from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.contact import Contact
from app.models.contact_list import ContactList
from app.models.contact_list_member import ContactListMember
from app.models.import_upload import ImportUpload
from app.models.user import User
from app.modules.contacts.service import normalize_phone_number
from app.modules.consent.service import add_attested_whatsapp_consents
from app.modules.imports.parsers.parser_registry import parse_file
from app.modules.imports.storage.local_storage import local_storage
from app.modules.imports.validators.file_validator import validate_uploaded_file


router = APIRouter(
    prefix="/imports",
    tags=["Contact Imports"],
    dependencies=[Depends(get_current_user)],
)

MAX_IMPORT_RECORDS = 10000
PREVIEW_LIMIT = 100
email_adapter = TypeAdapter(EmailStr)


class ColumnMapping(BaseModel):
    full_name: str | None = None
    phone_number: str | None = None
    email: str | None = None


class PreviewRequest(BaseModel):
    column_mapping: ColumnMapping


class ConfirmRequest(BaseModel):
    column_mapping: ColumnMapping
    contact_list_id: UUID | None = None
    confirm: bool = True


def _get_owned_upload(
    db: Session,
    upload_id: UUID,
    user: User,
) -> ImportUpload:
    upload = db.scalar(
        select(ImportUpload).where(
            ImportUpload.id == upload_id,
            ImportUpload.uploaded_by == user.id,
        )
    )

    if not upload:
        raise HTTPException(status_code=404, detail="Import upload not found")

    return upload


def _read_records(upload: ImportUpload) -> list[dict]:
    path = Path(upload.storage_path).resolve()

    if not path.is_file():
        raise HTTPException(
            status_code=410,
            detail="Uploaded file is no longer available",
        )

    try:
        content = path.read_bytes()
        records = parse_file(upload.original_filename, content)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if len(records) > MAX_IMPORT_RECORDS:
        raise HTTPException(
            status_code=422,
            detail=f"Import is limited to {MAX_IMPORT_RECORDS} records per file",
        )

    return records


def _mapped_record(record: dict, mapping: ColumnMapping) -> dict:
    result = {}

    for target in ("full_name", "phone_number", "email"):
        source = getattr(mapping, target)
        value = record.get(source) if source else None

        if value is not None:
            value = str(value).strip()

        result[target] = value or None

    return result


def _validate_record(record: dict) -> tuple[dict, list[str]]:
    errors = []
    normalized = dict(record)

    name = normalized.get("full_name")
    phone = normalized.get("phone_number")
    email = normalized.get("email")

    if name and len(name) > 150:
        errors.append("Name exceeds 150 characters")

    if not phone and not email:
        errors.append("A phone number or email address is required")

    if phone:
        try:
            normalized["phone_number"] = normalize_phone_number(phone)
        except ValueError:
            errors.append("Invalid phone number")

    if email:
        try:
            normalized["email"] = str(
                email_adapter.validate_python(email)
            ).lower()
        except ValidationError:
            errors.append("Invalid email address")

    return normalized, errors


def _classify_import_records(
    db: Session,
    records: list[dict],
    mapping: ColumnMapping,
    user_id,
) -> list[dict]:
    """
    Apply identical validation and duplicate rules to preview and confirmation.

    Existing identifiers are fetched only when present in the uploaded file.
    Queries are batched to avoid loading the entire contacts table.

    Invalid records take precedence over duplicate classification.
    Only valid records reserve their identifiers for later rows.
    """

    prepared = []
    candidate_phones = set()
    candidate_emails = set()

    # Validate and normalize the uploaded rows first.
    for index, raw in enumerate(records, start=1):
        row_number = int(raw.get("_row_number", index))
        mapped = _mapped_record(raw, mapping)
        normalized, validation_errors = _validate_record(mapped)

        phone = normalized.get("phone_number")
        email = normalized.get("email")

        if phone:
            candidate_phones.add(phone)

        if email:
            candidate_emails.add(email.strip().lower())

        prepared.append(
            {
                "row_number": row_number,
                "mapped": mapped,
                "normalized": normalized,
                "validation_errors": list(validation_errors),
            }
        )

    # Fetch only identifiers that occur in this upload.
    existing_phones = set()
    existing_emails = set()
    batch_size = 500

    phone_values = list(candidate_phones)
    for offset in range(0, len(phone_values), batch_size):
        batch = phone_values[offset:offset + batch_size]

        existing_phones.update(
            db.scalars(
                select(Contact.phone_number).where(
                    Contact.user_id == user_id,
                    Contact.phone_number.in_(batch),
                )
            ).all()
        )

    email_values = list(candidate_emails)
    for offset in range(0, len(email_values), batch_size):
        batch = email_values[offset:offset + batch_size]

        existing_emails.update(
            db.scalars(
                select(func.lower(func.trim(Contact.email))).where(
                    Contact.user_id == user_id,
                    func.lower(func.trim(Contact.email)).in_(batch),
                )
            ).all()
        )

    seen_phones = set()
    seen_emails = set()
    classified = []

    # Preserve the original row-by-row duplicate rules.
    for item in prepared:
        normalized = item["normalized"]
        phone = normalized.get("phone_number")
        email = normalized.get("email")

        validation_errors = item["validation_errors"]
        errors = list(validation_errors)
        duplicate_errors = []

        if phone and (
            phone in existing_phones or phone in seen_phones
        ):
            duplicate_errors.append("Duplicate phone number")

        if email and (
            email in existing_emails or email in seen_emails
        ):
            duplicate_errors.append("Duplicate email address")

        errors.extend(duplicate_errors)

        if validation_errors:
            classification = "invalid"
        elif duplicate_errors:
            classification = "duplicate"
        else:
            classification = "valid"

        if classification == "valid":
            if phone:
                seen_phones.add(phone)

            if email:
                seen_emails.add(email)

        classified.append(
            {
                "row_number": item["row_number"],
                "mapped": item["mapped"],
                "normalized": normalized,
                "errors": errors,
                "classification": classification,
            }
        )

    return classified

def _cleanup_saved_upload(stored_filename: str | None) -> None:
    """Best-effort cleanup when upload metadata cannot be persisted."""
    if not stored_filename:
        return

    try:
        local_storage.delete_file(stored_filename)
    except Exception:
        # Never hide the original database or upload exception.
        pass

@router.post("/uploads", status_code=status.HTTP_201_CREATED)
async def upload_import_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filename = Path(file.filename or "").name
    stored_filename = None

    try:
        content = await file.read()
        extension = validate_uploaded_file(filename, content)
        records = parse_file(filename, content)

        if not records:
            raise ValueError("The file contains no usable records")

        if len(records) > MAX_IMPORT_RECORDS:
            raise ValueError(
                f"Import is limited to {MAX_IMPORT_RECORDS} records per file"
            )

        stored_filename, storage_path = local_storage.save_file(
            content,
            extension,
        )

        upload = ImportUpload(
            original_filename=filename[:255],
            stored_filename=stored_filename,
            storage_path=storage_path,
            file_type=extension,
            file_size=len(content),
            status="uploaded",
            uploaded_by=current_user.id,
        )

        db.add(upload)
        db.commit()
        db.refresh(upload)

        return {
            "id": str(upload.id),
            "original_filename": upload.original_filename,
            "file_type": upload.file_type,
            "file_size": upload.file_size,
            "total_records": len(records),
            "available_columns": sorted(
                {
                    str(key)
                    for record in records
                    for key in record.keys()
                    if key != "_row_number"
                }
            ),
            "status": upload.status,
        }

    except ValueError as exc:
        db.rollback()
        _cleanup_saved_upload(stored_filename)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        _cleanup_saved_upload(stored_filename)
        raise HTTPException(
            status_code=409,
            detail="Could not save import record",
        ) from exc
    except Exception:
        db.rollback()
        _cleanup_saved_upload(stored_filename)
        raise
    finally:
        await file.close()


@router.post("/{upload_id}/preview")
def preview_import(
    upload_id: UUID,
    payload: PreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    upload = _get_owned_upload(db, upload_id, current_user)

    if upload.status == "imported":
        raise HTTPException(
            status_code=409,
            detail="This import has already been completed",
        )

    records = _read_records(upload)

    classified = _classify_import_records(
        db,
        records,
        payload.column_mapping,
        current_user.id,
    )

    valid_count = sum(
        item["classification"] == "valid" for item in classified
    )
    duplicate_count = sum(
        item["classification"] == "duplicate" for item in classified
    )
    invalid_count = sum(
        item["classification"] == "invalid" for item in classified
    )

    upload.status = "previewed"
    db.commit()

    return {
        "upload_id": str(upload.id),
        "total_records": len(records),
        "valid_records": valid_count,
        "invalid_records": invalid_count,
        "duplicate_records": duplicate_count,
        "preview_limit": PREVIEW_LIMIT,
        "available_columns": sorted(
            {
                str(key)
                for record in records
                for key in record.keys()
                if key != "_row_number"
            }
        ),
        "records": [
            {
                "row_number": item["row_number"],
                **item["mapped"],
                "is_valid": item["classification"] == "valid",
                "errors": item["errors"],
            }
            for item in classified[:PREVIEW_LIMIT]
        ],
    }


@router.post("/{upload_id}/confirm")
def confirm_import(
    upload_id: UUID,
    payload: ConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    upload = _get_owned_upload(db, upload_id, current_user)

    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Import confirmation was not provided",
        )

    if upload.status == "imported":
        raise HTTPException(
            status_code=409,
            detail="This import has already been completed",
        )

    contact_list = None

    if payload.contact_list_id:
        contact_list = db.scalar(
            select(ContactList).where(
                ContactList.id == payload.contact_list_id,
                ContactList.user_id == current_user.id,
            )
        )

        if not contact_list:
            raise HTTPException(
                status_code=404,
                detail="Contact list not found",
            )

    records = _read_records(upload)

    classified = _classify_import_records(
        db,
        records,
        payload.column_mapping,
        current_user.id,
    )

    valid_records = [
        item
        for item in classified
        if item["classification"] == "valid"
    ]

    duplicate_count = sum(
        item["classification"] == "duplicate" for item in classified
    )
    invalid_count = sum(
        item["classification"] == "invalid" for item in classified
    )

    contacts_to_create = [
        Contact(
            user_id=current_user.id,
            full_name=item["normalized"].get("full_name"),
            phone_number=item["normalized"].get("phone_number"),
            email=item["normalized"].get("email"),
            custom_fields={},
            is_active=True,
        )
        for item in valid_records
    ]

    try:
        db.add_all(contacts_to_create)
        db.flush()

        for contact in contacts_to_create:
            add_attested_whatsapp_consents(
                db,
                contact,
                current_user.id,
                source="user_attested_import",
            )

        if contact_list:
            db.add_all(
                [
                    ContactListMember(
                        contact_id=contact.id,
                        contact_list_id=contact_list.id,
                    )
                    for contact in contacts_to_create
                ]
            )

        upload.status = "imported"
        db.commit()

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=(
                "A contact was added concurrently. "
                "Preview the file again before confirming."
            ),
        ) from exc

    return {
        "upload_id": str(upload.id),
        "status": "imported",
        "total_records": len(records),
        "created": len(contacts_to_create),
        "skipped_duplicates": duplicate_count,
        "skipped_invalid": invalid_count,
        "contact_list": contact_list.name if contact_list else None,
        "message": "Contact import completed",
    }




