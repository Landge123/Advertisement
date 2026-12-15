
from io import BytesIO

import pytest
from openpyxl import Workbook

from app.modules.imports.parsers.excel_parser import parse_excel


def create_excel_file(rows):
    workbook = Workbook()
    worksheet = workbook.active

    for row in rows:
        worksheet.append(row)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_parse_valid_excel():
    content = create_excel_file([
        ["full_name", "phone_number", "email"],
        ["Rahul Sharma", "9876543210", "rahul@example.com"],
        ["Priya Patil", "9876543211", "priya@example.com"],
    ])

    records = parse_excel(content)

    assert len(records) == 2
    assert records[0]["full_name"] == "Rahul Sharma"
    assert records[0]["phone_number"] == "9876543210"
    assert records[0]["_row_number"] == 2


def test_parse_excel_with_blank_rows():
    content = create_excel_file([
        ["full_name", "phone_number"],
        ["Rahul", "9876543210"],
        [None, None],
    ])

    records = parse_excel(content)

    assert len(records) == 1


def test_parse_excel_without_headers():
    content = create_excel_file([])

    with pytest.raises(ValueError, match="column headers"):
        parse_excel(content)


def test_parse_excel_with_empty_headers():
    content = create_excel_file([
        ["", "phone_number"],
        ["Rahul", "9876543210"],
    ])

    with pytest.raises(ValueError, match="empty headers"):
        parse_excel(content)


def test_parse_excel_with_duplicate_headers():
    content = create_excel_file([
        ["name", "name"],
        ["Rahul", "Sharma"],
    ])

    with pytest.raises(ValueError, match="duplicate"):
        parse_excel(content)


def test_parse_excel_with_whitespace_headers():
    content = create_excel_file([
        [" full_name ", " phone_number "],
        ["Rahul", "9876543210"],
    ])

    records = parse_excel(content)

    assert records[0]["full_name"] == "Rahul"
    assert records[0]["phone_number"] == "9876543210"


def test_parse_invalid_excel():
    with pytest.raises(ValueError, match="Unable to read Excel"):
        parse_excel(b"this is not an excel file")
