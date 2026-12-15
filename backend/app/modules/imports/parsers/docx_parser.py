
from io import BytesIO
from typing import Any

from docx import Document


def parse_docx(file_content: bytes) -> list[dict[str, Any]]:
    """Extract non-empty paragraphs from a DOCX file."""

    try:
        document = Document(BytesIO(file_content))
    except Exception as exc:
        raise ValueError("Unable to read Word document") from exc

    records = []

    for paragraph_number, paragraph in enumerate(
        document.paragraphs,
        start=1,
    ):
        text = paragraph.text.strip()

        if text:
            records.append({
                "value": text,
                "_row_number": paragraph_number,
            })

    # Also extract text from tables.
    for table in document.tables:
        for row in table.rows:
            values = [
                cell.text.strip()
                for cell in row.cells
            ]

            if any(values):
                records.append({
                    "value": " | ".join(values),
                    "_row_number": len(records) + 1,
                })

    if not records:
        raise ValueError("Word document contains no readable text")

    return records
