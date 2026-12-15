
import pytest

from app.modules.imports.parsers.txt_parser import parse_txt


def test_parse_valid_txt():
    content = (
        b"Rahul Sharma,9876543210\n"
        b"Priya Patil,9876543211\n"
    )

    records = parse_txt(content)

    assert len(records) == 2
    assert records[0]["value"] == "Rahul Sharma,9876543210"
    assert records[0]["_row_number"] == 1
    assert records[1]["_row_number"] == 2


def test_parse_txt_with_blank_lines():
    content = b"Rahul\n\nPriya\n"

    records = parse_txt(content)

    assert len(records) == 2


def test_parse_txt_with_utf8_bom():
    content = "\ufeffRahul\n".encode("utf-8")

    records = parse_txt(content)

    assert records[0]["value"] == "Rahul"


def test_parse_txt_with_whitespace():
    content = b"  Rahul Sharma  \n"

    records = parse_txt(content)

    assert records[0]["value"] == "Rahul Sharma"


def test_parse_empty_txt():
    with pytest.raises(ValueError, match="no records"):
        parse_txt(b"")


def test_parse_txt_with_cp1252():
    content = "André\n".encode("cp1252")

    records = parse_txt(content)

    assert records[0]["value"] == "André"
