
from typing import Any


def parse_txt(file_content: bytes) -> list[dict[str, Any]]:
    """Parse a TXT file containing one contact per line."""

    try:
        text = file_content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = file_content.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise ValueError("Unable to decode TXT file") from exc

    records = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()

        if not line:
            continue

        records.append({
            "value": line,
            "_row_number": line_number,
        })

    if not records:
        raise ValueError("TXT file contains no records")

    return records
