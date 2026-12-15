
import pytest

from app.modules.imports.parsers.csv_parser import parse_csv


def test_parse_valid_csv():
    content = (
        b"full_name,phone_number,email\n"
        b"Rahul Sharma,9876543210,rahul@example.com\n"
        b"Priya Patil,9876543211,priya@example.com\n"
    )

    records = parse_csv(content)

    assert len(records) == 2
    assert records[0]["full_name"] == "Rahul Sharma"
    assert records[0]["phone_number"] == "9876543210"
    assert records[0]["_row_number"] == 2


def test_parse_csv_with_bom():
    content = (
        "\ufefffull_name,phone_number\n"
        "Rahul,9876543210\n"
    ).encode("utf-8")

    records = parse_csv(content)

    assert records[0]["full_name"] == "Rahul"


def test_parse_csv_with_blank_rows():
    content = b"full_name,phone_number\nRahul,9876543210\n,\n"

    records = parse_csv(content)

    assert len(records) == 1


def test_parse_csv_without_headers():
    with pytest.raises(ValueError, match="column headers"):
        parse_csv(b"")


def test_parse_csv_with_duplicate_headers():
    content = b"name,name\nRahul,Sharma\n"

    with pytest.raises(ValueError, match="duplicate"):
        parse_csv(content)


def test_parse_csv_with_empty_headers():
    content = b",\nRahul\n"

    with pytest.raises(ValueError, match="empty headers"):
        parse_csv(content)


def test_parse_csv_with_whitespace_headers():
    content = b" full_name , phone_number \nRahul,9876543210\n"

    records = parse_csv(content)

    assert records[0]["full_name"] == "Rahul"
    assert records[0]["phone_number"] == "9876543210"
