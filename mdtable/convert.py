"""Turn CSV or JSON data into a Markdown pipe table."""

import csv
import json
import re

from .format import format_table

# An int or a float with an optional sign and exponent; no thousands separators,
# no nan or inf.
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
# Line breaks and tabs inside a value each become one space in its cell.
_NEWLINE = re.compile(r"\r\n|\r|\n|\t")
_PIPE = re.compile(r"(\\*)\|")


def _pad(headers, rows):
    """Pad the header and every row with "" to the widest of them."""
    width = max([len(headers), *map(len, rows)])
    if width == 0:
        raise ValueError("no columns")
    headers = headers + [""] * (width - len(headers))
    rows = [row + [""] * (width - len(row)) for row in rows]
    return headers, rows


def read_csv(stream, delimiter=","):
    """Read CSV text and return (headers, rows), the first record being the header.

    Open files with newline="" so newlines inside quoted fields are kept.
    Blank lines are skipped; short rows are padded with "". delimiter "\\t"
    reads TSV, with the same quoting rules.
    """
    records = [record for record in csv.reader(stream, delimiter=delimiter) if record]
    if not records:
        raise ValueError("no TSV records" if delimiter == "\t" else "no CSV records")
    return _pad(records[0], records[1:])


def read_tsv(stream):
    """Read tab-separated text like read_csv: a quoted field may hold tabs."""
    return read_csv(stream, delimiter="\t")


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def read_json(stream):
    """Read JSON and return (headers, rows).

    The data is either a list of objects, whose keys in first-seen order are the
    headers, or a list of lists, whose first list is the header. Missing keys
    and short rows become "".
    """
    data = json.load(stream)
    if not isinstance(data, list) or not data:
        raise ValueError("expected a non-empty JSON list of objects or of lists")
    if all(isinstance(item, dict) for item in data):
        headers = list(dict.fromkeys(key for item in data for key in item))
        rows = [[_cell(item.get(key)) for key in headers] for item in data]
        return _pad(headers, rows)
    if all(isinstance(item, list) for item in data):
        rows = [[_cell(value) for value in item] for item in data]
        return _pad(rows[0], rows[1:])
    raise ValueError("expected a JSON list of objects or a list of lists")


def numeric_columns(rows):
    """Return the indexes of columns whose non-empty cells are all numbers.

    A column with no non-empty cell is not numeric.
    """
    width = max(map(len, rows), default=0)
    numeric = set()
    for column in range(width):
        cells = [row[column].strip() for row in rows if column < len(row)]
        cells = [cell for cell in cells if cell]
        if cells and all(_NUMBER.fullmatch(cell) for cell in cells):
            numeric.add(column)
    return numeric


def _escape(cell):
    """Make a value safe inside one table cell."""
    cell = _NEWLINE.sub(" ", cell)
    # Double any backslashes before a pipe so they don't escape the pipe's own.
    return _PIPE.sub(lambda m: m[1] * 2 + "\\|", cell)


def to_markdown(headers, rows):
    """Return an aligned pipe table, numeric columns right-aligned, without a final newline."""
    if not headers:
        raise ValueError("no columns")
    numeric = numeric_columns(rows)
    markers = ["---:" if i in numeric else "---" for i in range(len(headers))]
    lines = [
        "| " + " | ".join(_escape(cell) for cell in row) + " |"
        for row in [headers, markers, *rows]
    ]
    return "\n".join(format_table(lines))
