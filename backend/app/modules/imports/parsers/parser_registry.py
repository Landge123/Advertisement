
from pathlib import Path
from typing import Any, Callable

from app.modules.imports.parsers.csv_parser import parse_csv
from app.modules.imports.parsers.excel_parser import parse_excel
from app.modules.imports.parsers.txt_parser import parse_txt
from app.modules.imports.parsers.docx_parser import parse_docx
from app.modules.imports.parsers.pdf_parser import parse_pdf
from app.modules.imports.parsers.json_parser import parse_json


PARSER_REGISTRY: dict[str, Callable[[bytes], list[dict[str, Any]]]] = {
    ".csv": parse_csv,
    ".xlsx": parse_excel,
    ".txt": parse_txt,
    ".docx": parse_docx,
    ".pdf": parse_pdf,
    ".json": parse_json,
}


def get_parser(extension: str) -> Callable[[bytes], list[dict[str, Any]]]:
    """Return the parser registered for a file extension."""

    normalized_extension = extension.lower()

    if not normalized_extension.startswith("."):
        normalized_extension = f".{normalized_extension}"

    parser = PARSER_REGISTRY.get(normalized_extension)

    if parser is None:
        raise ValueError(
            f"Unsupported file format: {normalized_extension}"
        )

    return parser


def parse_file(
    filename: str,
    file_content: bytes,
) -> list[dict[str, Any]]:
    """Select and execute the appropriate file parser."""

    extension = Path(filename).suffix.lower()

    parser = get_parser(extension)

    return parser(file_content)
