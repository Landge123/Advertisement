
import json
from typing import Any


def parse_json(file_content: bytes) -> list[dict[str, Any]]:
    """Parse JSON contact data into a list of dictionaries."""

    try:
        text = file_content.decode("utf-8-sig")
        data = json.loads(text)
    except UnicodeDecodeError as exc:
        raise ValueError("Unable to decode JSON file") from exc
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON file") from exc

    if isinstance(data, dict):
        if "contacts" in data:
            data = data["contacts"]
        else:
            data = [data]

    if not isinstance(data, list):
        raise ValueError("JSON must contain a list of contact objects")

    if not data:
        raise ValueError("JSON file contains no records")

    records = []

    for row_number, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(
                f"Invalid record at position {row_number}: expected an object"
            )

        record = {
            str(key).strip(): (
                str(value).strip() if value is not None else None
            )
            for key, value in item.items()
        }

        if not any(value is not None for value in record.values()):
            continue

        record["_row_number"] = row_number
        records.append(record)

    if not records:
        raise ValueError("JSON file contains no usable records")

    return records
