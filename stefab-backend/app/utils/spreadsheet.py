"""Safe CSV response helpers.

Spreadsheet applications execute cells beginning with =, +, - or @ as
formulas. Any text we export is neutralised by prefixing a single quote.
"""

import csv
import io
from typing import Iterable, Sequence

from fastapi.responses import Response

_FORMULA_PREFIXES = ("=", "+", "-", "@")
_CONTROL_PREFIXES = ("\t", "\r", "\n")


def neutralize_csv_cell(value) -> str:
    """Return a CSV-safe representation of a value."""
    if value is None:
        return ""
    text_value = str(value)
    if text_value.startswith(_CONTROL_PREFIXES):
        return "'" + text_value
    if text_value.lstrip().startswith(_FORMULA_PREFIXES):
        return "'" + text_value
    return text_value


def neutralize_row(values: Sequence) -> list:
    return [neutralize_csv_cell(value) for value in values]


def build_csv(header: Sequence, rows: Iterable[Sequence]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(neutralize_row(header))
    for row in rows:
        writer.writerow(neutralize_row(row))
    return buffer.getvalue()


def csv_response(
    header: Sequence,
    rows: Iterable[Sequence],
    filename: str,
) -> Response:
    return Response(
        content=build_csv(header, rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
