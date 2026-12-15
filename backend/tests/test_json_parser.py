
import json

import pytest

from app.modules.imports.parsers.json_parser import parse_json


def test_parse_json_list():
    content = json.dumps([
        {"full_name": "Rahul Sharma", "phone_number": "9876543210"},
        {"full_name": "Priya Patil", "phone_number": "9876543211"},
    ]).encode("utf-8")

    records = parse_json(content)

    assert len(records) == 2
    assert records[0]["full_name"] == "Rahul Sharma"
    assert records[0]["_row_number"] == 1


def test_parse_json_single_object():
    content = json.dumps({
        "full_name": "Rahul Sharma",
        "phone_number": "9876543210",
    }).encode("utf-8")

    records = parse_json(content)

    assert len(records) == 1
    assert records[0]["full_name"] == "Rahul Sharma"


def test_parse_json_contacts_wrapper():
    content = json.dumps({
        "contacts": [
            {"full_name": "Rahul Sharma"},
            {"full_name": "Priya Patil"},
        ]
    }).encode("utf-8")

    records = parse_json(content)

    assert len(records) == 2


def test_parse_invalid_json():
    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_json(b"{invalid json}")


def test_parse_json_with_empty_list():
    with pytest.raises(ValueError, match="no records"):
        parse_json(b"[]")


def test_parse_json_with_non_object_record():
    content = json.dumps(["Rahul", "Priya"]).encode("utf-8")

    with pytest.raises(ValueError, match="expected an object"):
        parse_json(content)


def test_parse_json_with_utf8_bom():
    content = (
        '\ufeff[{"full_name": "Rahul"}]'
    ).encode("utf-8")

    records = parse_json(content)

    assert records[0]["full_name"] == "Rahul"


def test_parse_json_with_blank_record():
    content = json.dumps([
        {"full_name": None, "phone_number": None},
        {"full_name": "Rahul"},
    ]).encode("utf-8")

    records = parse_json(content)

    assert len(records) == 1
    assert records[0]["_row_number"] == 2
