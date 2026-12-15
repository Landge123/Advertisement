
from typing import Any

import pymupdf


def parse_pdf(file_content: bytes) -> list[dict[str, Any]]:
    """Extract text from each page of a PDF document."""

    try:
        document = pymupdf.open(
            stream=file_content,
            filetype="pdf",
        )
    except Exception as exc:
        raise ValueError("Unable to read PDF file") from exc

    records = []

    try:
        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()

            if text:
                records.append({
                    "value": text,
                    "_row_number": page_number,
                })

    finally:
        document.close()

    if not records:
        raise ValueError(
            "PDF contains no readable text. Scanned PDFs require OCR."
        )

    return records
