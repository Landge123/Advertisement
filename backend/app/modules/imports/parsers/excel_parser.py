
from io import BytesIO
from typing import Any

from openpyxl import load_workbook


def parse_excel(file_content: bytes) -> list[dict[str, Any]]:
    """Parse an XLSX file into a list of dictionaries."""

    try:
        workbook = load_workbook(
            BytesIO(file_content),
            read_only=True,
            data_only=True,
        )
    except Exception as exc:
        raise ValueError("Unable to read Excel file") from exc

    try:
        worksheet = workbook.active

        if worksheet is None:
            raise ValueError("Excel file contains no worksheets")

        rows = worksheet.iter_rows(values_only=True)

        headers_row = next(rows, None)

        if not headers_row:
            raise ValueError("Excel file must contain column headers")

        headers = [
            str(header).strip() if header is not None else ""
            for header in headers_row
        ]

        if not all(headers):
            raise ValueError("Excel file contains empty headers")

        if len(headers) != len(set(headers)):
            raise ValueError("Excel file contains duplicate column headers")

        records = []

        for row_number, row in enumerate(rows, start=2):
            record = {
                header: (
                    str(value).strip() if value is not None else None
                )
                for header, value in zip(headers, row)
            }

            if any(value is not None for value in record.values()):
                record["_row_number"] = row_number
                records.append(record)

        return records

    finally:
        workbook.close()
