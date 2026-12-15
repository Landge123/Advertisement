
import csv
import io
from typing import Any


def parse_csv(file_content: bytes) -> list[dict[str, Any]]:
    """
    Parse CSV file content into a list of dictionaries.
    """

    try:
        text = file_content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = file_content.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise ValueError("Unable to decode CSV file") from exc

    try:
        reader = csv.DictReader(io.StringIO(text))

        if not reader.fieldnames:
            raise ValueError("CSV file must contain column headers")

        
        headers = [
            header.strip() if header else ""
            for header in reader.fieldnames
        ]
        

        if not any(headers):
            raise ValueError("CSV file contains empty headers")

        if len(headers) != len(set(headers)):
            raise ValueError("CSV file contains duplicate column headers")

        reader.fieldnames = headers

        records = []

        for row_number, row in enumerate(reader, start=2):
            record = {
                header: (value.strip() if value else None)
                for header, value in row.items()
                if header is not None and header.strip()
            }

            if any(value is not None for value in record.values()):
                record["_row_number"] = row_number
                records.append(record)

        return records

    except csv.Error as exc:
        raise ValueError(f"Invalid CSV file: {exc}") from exc
