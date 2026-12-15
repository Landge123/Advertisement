
import pytest

from app.modules.imports.parsers.parser_registry import (
    get_parser,
    parse_file,
)
from app.modules.imports.parsers.csv_parser import parse_csv
from app.modules.imports.parsers.excel_parser import parse_excel
from app.modules.imports.parsers.txt_parser import parse_txt
from app.modules.imports.parsers.docx_parser import parse_docx
from app.modules.imports.parsers.pdf_parser import parse_pdf
from app.modules.imports.parsers.json_parser import parse_json


@pytest.mark.parametrize(
    "extension, expected_parser",
    [
        (".csv", parse_csv),
        (".xlsx", parse_excel),
        (".txt", parse_txt),
        (".docx", parse_docx),
        (".pdf", parse_pdf),
        (".json", parse_json),
    ],
)
def test_get_parser(extension, expected_parser):
    assert get_parser(extension) is expected_parser


def test_get_parser_without_dot():
    assert get_parser("csv") is parse_csv


def test_get_parser_uppercase():
    assert get_parser(".CSV") is parse_csv


def test_get_parser_unsupported_extension():
    with pytest.raises(ValueError, match="Unsupported file format"):
        get_parser(".exe")


def test_parse_file_csv():
    content = b"name,phone\nRahul,9876543210"

    records = parse_file("contacts.csv", content)

    assert len(records) == 1
    assert records[0]["name"] == "Rahul"


def test_parse_file_unsupported_extension():
    with pytest.raises(ValueError, match="Unsupported file format"):
        parse_file("contacts.exe", b"sample")

