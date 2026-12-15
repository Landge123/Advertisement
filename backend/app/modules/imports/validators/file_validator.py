
from pathlib import Path

from app.core.config import settings


ALLOWED_EXTENSIONS = {
    ".csv",
    ".xlsx",
    ".txt",
    ".docx",
    ".pdf",
    ".json",
}


def validate_uploaded_file(
    filename: str,
    file_content: bytes,
) -> str:
    """
    Validate uploaded file extension, content, and size.

    Returns:
        Normalized file extension.
    """

    if not filename or not filename.strip():
        raise ValueError("Filename is required")

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format: {extension or 'unknown'}"
        )

    if not file_content:
        raise ValueError("Uploaded file is empty")

    max_size_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    if len(file_content) > max_size_bytes:
        raise ValueError(
            f"File size exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit"
        )

    return extension
