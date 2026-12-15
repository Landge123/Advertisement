
from io import BytesIO

import pytest
from docx import Document

from app.modules.imports.parsers.docx_parser import parse_docx


def create_docx_file():
    document = Document()

    document.add_paragraph("Rahul Sharma")
    document.add_paragraph("Phone: 9876543210")
    document.add_paragraph("")

    buffer = BytesIO()
    document.save(buffer)

    return buffer.getvalue()


def test_parse_valid_docx():
    content = create_docx_file()

    records = parse_docx(content)

    assert len(records) == 2
    assert records[0]["value"] == "Rahul Sharma"
    assert records[1]["value"] == "Phone: 9876543210"


def test_parse_docx_with_table():
    document = Document()

    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Rahul"
    table.rows[0].cells[1].text = "9876543210"

    buffer = BytesIO()
    document.save(buffer)

    records = parse_docx(buffer.getvalue())

    assert len(records) == 1
    assert records[0]["value"] == "Rahul | 9876543210"


def test_parse_empty_docx():
    document = Document()

    buffer = BytesIO()
    document.save(buffer)

    with pytest.raises(ValueError, match="no readable text"):
        parse_docx(buffer.getvalue())


def test_parse_invalid_docx():
    with pytest.raises(ValueError, match="Unable to read Word"):
        parse_docx(b"not a valid Word document")
