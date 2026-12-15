
import pytest

from app.modules.imports.validators.file_validator import (
    validate_uploaded_file,
)


@pytest.mark.parametrize(
    "filename",
    [
        "contacts.csv",
        "contacts.xlsx",
        "contacts.txt",
        "contacts.docx",
        "contacts.pdf",
        "contacts.json",
    ],
)
def test_valid_file_extensions(filename):
    extension = validate_uploaded_file(filename, b"sample content")

    assert extension == "." + filename.split(".")[-1]


@pytest.mark.parametrize(
    "filename",
    [
        "contacts.exe",
        "contacts.zip",
        "contacts.jpg",
        "contacts",
    ],
)
def test_invalid_file_extensions(filename):
    with pytest.raises(ValueError, match="Unsupported file format"):
        validate_uploaded_file(filename, b"sample content")


def test_empty_filename():
    with pytest.raises(ValueError, match="Filename is required"):
        validate_uploaded_file("", b"sample content")


def test_empty_file():
    with pytest.raises(ValueError, match="Uploaded file is empty"):
        validate_uploaded_file("contacts.csv", b"")


def test_file_exceeding_size_limit(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)

    large_content = b"x" * (1024 * 1024 + 1)

    with pytest.raises(ValueError, match="File size exceeds"):
        validate_uploaded_file("contacts.csv", large_content)
