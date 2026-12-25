import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import engine, get_db


@pytest.fixture
def client():
    with engine.connect() as connection:
        transaction = connection.begin()
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db

        try:
            with TestClient(app) as test_client:
                yield test_client
        finally:
            app.dependency_overrides.clear()
            db.close()
            transaction.rollback()


@pytest.fixture
def auth_headers(client):
    email = f"import_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Import Test User",
            "password": password,
        },
    )
    assert register.status_code == 201, register.text

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text

    return {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }


@pytest.fixture
def stored_upload(monkeypatch, tmp_path):
    from app.api.v1 import imports as imports_api

    def save_file(content, extension):
        filename = f"{uuid.uuid4().hex}{extension}"
        path = tmp_path / filename
        path.write_bytes(content)
        return filename, str(path)

    monkeypatch.setattr(
        imports_api.local_storage,
        "save_file",
        save_file,
    )
    return tmp_path


def test_import_upload_preview_and_confirm(
    client,
    auth_headers,
    stored_upload,
):
    phone = "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    duplicate_phone = phone
    second_phone = "8" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)

    csv_content = (
        "Name,Phone,Email\n"
        f"Asha Sharma,{phone},asha_{uuid.uuid4().hex[:6]}@example.com\n"
        f"Duplicate Contact,{duplicate_phone},duplicate_{uuid.uuid4().hex[:6]}@example.com\n"
        "Missing Contact,,\n"
    )

    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "contacts.csv",
                csv_content.encode("utf-8"),
                "text/csv",
            )
        },
    )

    assert upload_response.status_code == 201, upload_response.text
    upload = upload_response.json()

    assert upload["total_records"] == 3
    assert set(upload["available_columns"]) == {"Name", "Phone", "Email"}

    mapping = {
        "column_mapping": {
            "full_name": "Name",
            "phone_number": "Phone",
            "email": "Email",
        }
    }

    preview_response = client.post(
        f"/api/v1/imports/{upload['id']}/preview",
        headers=auth_headers,
        json=mapping,
    )

    assert preview_response.status_code == 200, preview_response.text
    preview = preview_response.json()

    assert preview["total_records"] == 3
    assert preview["valid_records"] == 1
    assert preview["duplicate_records"] == 1
    assert preview["invalid_records"] == 1
    assert len(preview["records"]) == 3

    confirm_response = client.post(
        f"/api/v1/imports/{upload['id']}/confirm",
        headers=auth_headers,
        json={"confirm": True, **mapping},
    )

    assert confirm_response.status_code == 200, confirm_response.text
    result = confirm_response.json()

    assert result["status"] == "imported"
    assert result["created"] == 1
    assert result["skipped_duplicates"] == 1
    assert result["skipped_invalid"] == 1

    second_confirm = client.post(
        f"/api/v1/imports/{upload['id']}/confirm",
        headers=auth_headers,
        json={"confirm": True, **mapping},
    )

    assert second_confirm.status_code == 409


def test_import_routes_are_in_openapi():
    schema = app.openapi()
    paths = schema["paths"]

    assert "/api/v1/imports/uploads" in paths
    assert "/api/v1/imports/{upload_id}/preview" in paths
    assert "/api/v1/imports/{upload_id}/confirm" in paths


def test_import_upload_requires_authentication(client):
    response = client.post(
        "/api/v1/imports/uploads",
        files={
            "file": (
                "contacts.csv",
                b"Name,Phone\nTest,9876543210\n",
                "text/csv",
            )
        },
    )

    assert response.status_code == 401


def test_import_upload_rejects_unsupported_file_type(client, auth_headers):
    response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "contacts.exe",
                b"not a supported contact file",
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


def test_import_preview_rejects_upload_owned_by_another_user(
    client,
    auth_headers,
    stored_upload,
):
    csv_content = (
        "Name,Phone\n"
        "Asha Sharma,9876543210\n"
    )

    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "contacts.csv",
                csv_content.encode("utf-8"),
                "text/csv",
            )
        },
    )

    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    other_email = f"other_import_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": other_email,
            "full_name": "Other Import User",
            "password": password,
        },
    )
    assert register.status_code == 201, register.text

    login = client.post(
        "/api/v1/auth/login",
        json={"email": other_email, "password": password},
    )
    assert login.status_code == 200, login.text

    other_headers = {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }

    response = client.post(
        f"/api/v1/imports/{upload_id}/preview",
        headers=other_headers,
        json={
            "column_mapping": {
                "full_name": "Name",
                "phone_number": "Phone",
            }
        },
    )

    assert response.status_code == 404


def test_import_preview_returns_gone_when_file_is_missing(
    client,
    auth_headers,
    stored_upload,
):
    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "contacts.csv",
                b"Name,Phone\nAsha,9876543210\n",
                "text/csv",
            )
        },
    )

    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    saved_files = list(stored_upload.glob("*.csv"))
    assert len(saved_files) == 1

    saved_files[0].unlink()

    response = client.post(
        f"/api/v1/imports/{upload_id}/preview",
        headers=auth_headers,
        json={
            "column_mapping": {
                "full_name": "Name",
                "phone_number": "Phone",
            }
        },
    )

    assert response.status_code == 410
    assert "no longer available" in response.json()["detail"]


def test_import_confirmation_can_be_cancelled(
    client,
    auth_headers,
    stored_upload,
):
    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "contacts.csv",
                b"Name,Phone\nAsha,9876543210\n",
                "text/csv",
            )
        },
    )

    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    response = client.post(
        f"/api/v1/imports/{upload_id}/confirm",
        headers=auth_headers,
        json={
            "confirm": False,
            "column_mapping": {
                "full_name": "Name",
                "phone_number": "Phone",
            },
        },
    )

    assert response.status_code == 400
    assert "confirmation was not provided" in response.json()["detail"]


def test_import_detects_duplicate_emails_and_prioritizes_invalid_records(
    client,
    auth_headers,
    stored_upload,
):
    unique = uuid.uuid4().hex[:8]

    phone_one = "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    phone_two = "8" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    phone_three = "7" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)

    shared_email = f"shared_{unique}@example.com"

    csv_content = (
        "Name,Phone,Email\n"
        f"First Contact,{phone_one},{shared_email}\n"
        f"Duplicate Email,{phone_two},{shared_email}\n"
        f"Invalid And Duplicate,{phone_one},not-an-email\n"
        f"Another Valid,{phone_three},valid_{unique}@example.com\n"
    )

    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "duplicate_email_test.csv",
                csv_content.encode("utf-8"),
                "text/csv",
            )
        },
    )

    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    mapping = {
        "column_mapping": {
            "full_name": "Name",
            "phone_number": "Phone",
            "email": "Email",
        }
    }

    preview_response = client.post(
        f"/api/v1/imports/{upload_id}/preview",
        headers=auth_headers,
        json=mapping,
    )

    assert preview_response.status_code == 200, preview_response.text

    preview = preview_response.json()

    assert preview["total_records"] == 4
    assert preview["valid_records"] == 2
    assert preview["duplicate_records"] == 1
    assert preview["invalid_records"] == 1

    duplicate_row = preview["records"][1]
    assert duplicate_row["is_valid"] is False
    assert "Duplicate email address" in duplicate_row["errors"]

    invalid_row = preview["records"][2]
    assert invalid_row["is_valid"] is False
    assert "Invalid email address" in invalid_row["errors"]
    assert "Duplicate phone number" in invalid_row["errors"]

    confirm_response = client.post(
        f"/api/v1/imports/{upload_id}/confirm",
        headers=auth_headers,
        json={"confirm": True, **mapping},
    )

    assert confirm_response.status_code == 200, confirm_response.text

    result = confirm_response.json()

    assert result["created"] == 2
    assert result["skipped_duplicates"] == 1
    assert result["skipped_invalid"] == 1


def test_upload_file_removed_when_database_commit_fails(
    client,
    auth_headers,
    stored_upload,
    monkeypatch,
):
    from app.api.v1 import imports as imports_api

    deleted_filenames = []

    original_delete = imports_api.local_storage.delete_file

    def track_delete(filename):
        deleted_filenames.append(filename)
        file_path = stored_upload / filename

        if file_path.exists():
            file_path.unlink()
            return True

        return False

    def fail_commit(self):
        raise IntegrityError(
            "Forced commit failure",
            {},
            Exception("Forced test failure"),
        )

    monkeypatch.setattr(
        imports_api.local_storage,
        "delete_file",
        track_delete,
    )
    monkeypatch.setattr(Session, "commit", fail_commit)

    response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "cleanup_test.csv",
                b"Name,Phone\nCleanup Test,9876543210\n",
                "text/csv",
            )
        },
    )

    assert response.status_code == 409, response.text
    assert len(deleted_filenames) == 1
    assert not list(stored_upload.glob("*.csv"))



def test_import_confirmation_rejects_upload_owned_by_another_user(
    client,
    auth_headers,
    stored_upload,
):
    csv_content = (
        "Name,Phone\n"
        "Asha Sharma,9876543210\n"
    )

    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "foreign-confirm.csv",
                csv_content.encode("utf-8"),
                "text/csv",
            )
        },
    )
    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    email = f"other_confirm_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Other Import Confirmation User",
            "password": password,
        },
    )
    assert registered.status_code == 201, registered.text

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200, logged_in.text

    other_headers = {
        "Authorization": f"Bearer {logged_in.json()['access_token']}"
    }

    response = client.post(
        f"/api/v1/imports/{upload_id}/confirm",
        headers=other_headers,
        json={
            "column_mapping": {
                "full_name": "Name",
                "phone_number": "Phone",
            },
            "confirm": True,
        },
    )

    assert response.status_code == 404


def test_import_confirmation_rejects_another_users_contact_list(
    client,
    auth_headers,
    stored_upload,
):
    # User A creates a contact list.
    list_response = client.post(
        "/api/v1/contact-lists/",
        headers=auth_headers,
        json={
            "name": f"Private Import List {uuid.uuid4().hex[:8]}",
            "description": "Must not be used by another workspace",
        },
    )
    assert list_response.status_code == 201, list_response.text
    foreign_list_id = list_response.json()["id"]

    # Register User B.
    email = f"foreign_list_import_{uuid.uuid4().hex[:10]}@example.com"
    password = "TestPassword123!"

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Foreign List Import User",
            "password": password,
        },
    )
    assert registered.status_code == 201, registered.text

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200, logged_in.text

    other_headers = {
        "Authorization": f"Bearer {logged_in.json()['access_token']}"
    }

    # User B uploads their own file but attempts to target User A's list.
    phone = "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    csv_content = f"Name,Phone\nImported Contact,{phone}\n"

    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=other_headers,
        files={
            "file": (
                "own-upload.csv",
                csv_content.encode("utf-8"),
                "text/csv",
            )
        },
    )
    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    response = client.post(
        f"/api/v1/imports/{upload_id}/confirm",
        headers=other_headers,
        json={
            "column_mapping": {
                "full_name": "Name",
                "phone_number": "Phone",
            },
            "contact_list_id": foreign_list_id,
            "confirm": True,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Contact list not found"


def test_imported_contact_gets_attested_whatsapp_consent(
    client,
    auth_headers,
    stored_upload,
):
    channel_response = client.post(
        "/api/v1/channels/",
        headers=auth_headers,
        json={
            "name": f"Import WhatsApp {uuid.uuid4().hex[:8]}",
            "channel_type": "messaging",
            "provider_name": "msg91",
            "capabilities": {},
            "is_active": True,
        },
    )
    assert channel_response.status_code == 201, channel_response.text
    channel_id = channel_response.json()["id"]

    provider_response = client.post(
        "/api/v1/provider-accounts/",
        headers=auth_headers,
        json={
            "channel_id": channel_id,
            "provider_key": "mock",
            "display_name": "Import Test Mock",
            "config": {},
            "is_active": True,
        },
    )
    assert provider_response.status_code == 201, provider_response.text

    phone = "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
    csv_content = f"Name,Phone\nImported Consent Contact,{phone}\n".encode()

    upload_response = client.post(
        "/api/v1/imports/uploads",
        headers=auth_headers,
        files={
            "file": (
                "consent_contacts.csv",
                csv_content,
                "text/csv",
            )
        },
    )
    assert upload_response.status_code == 201, upload_response.text
    upload_id = upload_response.json()["id"]

    mapping = {
        "column_mapping": {
            "full_name": "Name",
            "phone_number": "Phone",
        }
    }

    preview_response = client.post(
        f"/api/v1/imports/{upload_id}/preview",
        headers=auth_headers,
        json=mapping,
    )
    assert preview_response.status_code == 200, preview_response.text

    confirm_response = client.post(
        f"/api/v1/imports/{upload_id}/confirm",
        headers=auth_headers,
        json={"confirm": True, **mapping},
    )
    assert confirm_response.status_code == 200, confirm_response.text
    assert confirm_response.json()["created"] == 1

    contacts_response = client.get(
        "/api/v1/contacts/",
        headers=auth_headers,
    )
    assert contacts_response.status_code == 200, contacts_response.text

    contacts_payload = contacts_response.json()
    contact_items = (
        contacts_payload
        if isinstance(contacts_payload, list)
        else contacts_payload.get("items", contacts_payload.get("contacts", []))
    )
    contact = next(
        item for item in contact_items
        if item["phone_number"] == f"+91{phone}"
    )

    consent_response = client.get(
        f"/api/v1/consents/contact/{contact['id']}",
        headers=auth_headers,
    )
    assert consent_response.status_code == 200, consent_response.text

    records = [
        item for item in consent_response.json()
        if item["channel_id"] == channel_id
    ]
    assert len(records) == 1
    assert records[0]["status"] == "granted"
    assert records[0]["source"] == "user_attested_import"
    assert records[0]["metadata_json"]["attestation_type"] == (
        "workspace_user_confirmation"
    )
