
import pymupdf
import pytest

from app.modules.imports.parsers.pdf_parser import parse_pdf


def create_pdf(pages):
    document = pymupdf.open()

    for text in pages:
        page = document.new_page()
        page.insert_text((72, 72), text)

    content = document.tobytes()
    document.close()

    return content


def test_parse_valid_pdf():
    content = create_pdf([
        "Rahul Sharma",
        "Priya Patil",
    ])

    records = parse_pdf(content)

    assert len(records) == 2
    assert records[0]["value"] == "Rahul Sharma"
    assert records[0]["_row_number"] == 1
    assert records[1]["value"] == "Priya Patil"
    assert records[1]["_row_number"] == 2


def test_parse_pdf_with_blank_page():
    content = create_pdf([
        "Rahul Sharma",
        "",
        "Priya Patil",
    ])

    records = parse_pdf(content)

    assert len(records) == 2
    assert records[1]["_row_number"] == 3


def test_parse_empty_pdf():
    document = pymupdf.open()
    document.new_page()

    content = document.tobytes()
    document.close()

    with pytest.raises(ValueError, match="no readable text"):
        parse_pdf(content)

def test_parse_invalid_pdf():
    with pytest.raises(ValueError, match="Unable to read PDF"):
        parse_pdf(b"not a valid PDF")


def test_parse_pdf_page_numbers():
    content = create_pdf([
        "",
        "Contact information",
    ])

    records = parse_pdf(content)

    assert records[0]["_row_number"] == 2
