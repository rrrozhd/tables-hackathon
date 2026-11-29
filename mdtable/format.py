"""Format the lines of one Markdown pipe table."""

import re
import unicodedata


def display_width(text: str) -> int:
    """Return how many columns text takes in a monospace terminal.

    East Asian wide and fullwidth characters take two columns; combining
    marks, enclosing marks and format characters (such as zero-width joiners
    and variation selectors) take none; everything else takes one.
    """
    width = 0
    for char in text:
        if unicodedata.category(char) in ("Mn", "Me", "Cf"):
            continue
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _split_row(line: str) -> list[str]:
    line = line.strip(" \t")
    cells = []
    start = 0
    # Consume backslash escapes as pairs so only unescaped pipes split cells.
    for token in re.finditer(r"\\.|[|]", line):
        if token[0] == "|":
            if token.start() > 0:
                cells.append(line[start:token.start()].strip(" \t"))
            start = token.end()
    if start < len(line):
        cells.append(line[start:].strip(" \t"))
    return cells


def _pad(cell: str, width: int, marker: str) -> str:
    space = width - display_width(cell)
    if marker.endswith(":"):
        if marker.startswith(":"):
            left = space // 2
            return " " * left + cell + " " * (space - left)
        return " " * space + cell
    return cell + " " * space


ELLIPSIS = "…"

_REGIONAL_INDICATORS = range(0x1F1E6, 0x1F200)
_EMOJI_MODIFIERS = range(0x1F3FB, 0x1F400)
_ZWJ = "‍"


def _hangul_kind(char: str) -> str:
    """Return the Hangul syllable type of char ("L", "V", "T", "LV", "LVT" or "")."""
    code = ord(char)
    if 0x1100 <= code <= 0x115F or 0xA960 <= code <= 0xA97F:
        return "L"
    if 0x1160 <= code <= 0x11A7 or 0xD7B0 <= code <= 0xD7C6:
        return "V"
    if 0x11A8 <= code <= 0x11FF or 0xD7CB <= code <= 0xD7FB:
        return "T"
    if 0xAC00 <= code <= 0xD7A3:
        return "LV" if (code - 0xAC00) % 28 == 0 else "LVT"
    return ""


_HANGUL_JOINS = {
    "L": {"L", "V", "LV", "LVT"},
    "V": {"V", "T"},
    "LV": {"V", "T"},
    "T": {"T"},
    "LVT": {"T"},
}


def _clusters(text: str) -> list[str]:
    """Split text into the units a terminal draws as one character.

    Combining marks, format characters (zero-width joiners, variation
    selectors, emoji tags), emoji skin tone modifiers, the character after a
    zero-width joiner, the second of a pair of regional indicators (a flag)
    and conjoining Hangul jamo stay with the character before them.
    """
    clusters: list[str] = []
    for char in text:
        if clusters:
            last = clusters[-1]
            previous = last[-1]
            joins = (
                unicodedata.category(char) in ("Mn", "Me", "Mc", "Cf")
                or ord(char) in _EMOJI_MODIFIERS
                or previous == _ZWJ
                or (
                    ord(char) in _REGIONAL_INDICATORS
                    and len(last) == 1
                    and ord(previous) in _REGIONAL_INDICATORS
                )
                or _hangul_kind(char) in _HANGUL_JOINS.get(_hangul_kind(previous), ())
            )
            if joins:
                clusters[-1] += char
                continue
        clusters.append(char)
    return clusters


def _units(cell: str) -> list[str]:
    """Split a cell into pieces that may not be cut apart.

    A piece is one drawn character, or a backslash escape together with the
    character it escapes, so a cut never turns an escaped pipe into a column
    separator.
    """
    units: list[str] = []
    clusters = _clusters(cell)
    index = 0
    while index < len(clusters):
        unit = clusters[index]
        if unit == "\\" and index + 1 < len(clusters):
            index += 1
            unit += clusters[index]
        units.append(unit)
        index += 1
    return units


def _truncate(cell: str, width: int, strip: bool = True) -> str:
    """Cut cell to at most width columns, ending it in an ellipsis if cut.

    With strip, spaces left before the ellipsis are dropped; without it, a
    cut cell takes exactly width columns unless a wide character or emoji
    sequence would straddle the cut, which leaves it one column short.
    """
    if display_width(cell) <= width:
        return cell
    room = width - display_width(ELLIPSIS)
    kept = ""
    used = 0
    for unit in _units(cell):
        unit_width = display_width(unit)
        if used + unit_width > room:
            break
        kept += unit
        used += unit_width
    if strip:
        kept = kept.rstrip(" \t")
    return kept + ELLIPSIS


def _fit_widths(widths: list[int], minimums: list[int], budget: int) -> list[int]:
    """Narrow the widest columns, one column at a time, until they fit budget.

    No column goes below its minimum, so when even the minimums are wider
    than budget the result is the minimums.
    """
    widths = list(widths)
    excess = sum(widths) - budget
    while excess > 0:
        shrinkable = [c for c in range(len(widths)) if widths[c] > minimums[c]]
        if not shrinkable:
            break
        column = max(shrinkable, key=lambda c: widths[c])
        widths[column] -= 1
        excess -= 1
    return widths


ALIGN_MARKERS = {"l": ":--", "r": "--:", "c": ":-:"}


def format_table(
    lines: list[str],
    width: int | None = None,
    align: list[str] | None = None,
    max_width: int | None = None,
    min_width: int | None = None,
    header: bool = True,
    trim: bool = False,
    pad: int = 1,
) -> list[str]:
    """Align a header, delimiter row, and optional body, without line endings.

    With width, cells are cut (ending in an ellipsis) so each row takes at
    most width display columns: the widest columns are narrowed first, and a
    cut never splits a wide character, an emoji sequence or a backslash
    escape. A column is never narrower than its delimiter needs (three
    dashes plus any colons), so a width too small for that is exceeded.

    With align, a list of "l", "r" or "c" (one per column), each column is
    aligned left, right or centre and its delimiter shows it (":--", "--:",
    ":-:"); columns past the end of the list are aligned left.

    With max_width, every cell (header included) wider than max_width
    display columns is cut to max_width columns, the last of them an
    ellipsis; a wide character or emoji sequence that would straddle the cut
    is dropped whole, leaving the cell one column short. This happens before
    width is applied.

    With min_width, every column is padded to at least min_width display
    columns; wider columns are unchanged. width never narrows a column below
    min_width, so a width too small for that is exceeded.

    With header False, the first row is laid out as a data row and the
    delimiter row is left out of the result. Its markers still set each
    column's alignment, but no longer hold a column at three dashes or more.

    With trim, leading and trailing whitespace of every kind (such as
    no-break spaces, U+00A0, and ideographic spaces, U+3000) is removed from
    each cell before it is measured; spaces and tabs are always removed.
    This happens before max_width and width are applied.

    pad is the number of spaces on each side of every cell, between it and
    the pipes (default 1). width counts these spaces.
    """
    if pad < 0:
        raise ValueError(f"pad must be 0 or more, not {pad}")
    rows = [_split_row(line) for line in lines]
    markers = rows[1]
    column_count = max(map(len, rows))
    markers.extend(["---"] * (column_count - len(markers)))
    if align is not None:
        for column in range(column_count):
            letter = align[column] if column < len(align) else "l"
            markers[column] = ALIGN_MARKERS[letter]
    data = [rows[0], *rows[2:]]
    for row in data:
        row.extend([""] * (column_count - len(row)))
        if trim:
            row[:] = [cell.strip() for cell in row]
        if max_width is not None:
            row[:] = [_truncate(cell, max_width, strip=False) for cell in row]

    if header:
        minimums = [
            3 + marker.startswith(":") + marker.endswith(":") for marker in markers
        ]
    else:
        minimums = [1] * column_count
    if min_width is not None:
        minimums = [max(minimum, min_width) for minimum in minimums]
    widths = [
        max(minimums[column], max(display_width(row[column]) for row in data))
        for column in range(column_count)
    ]
    if width is not None:
        # "|" + pad + cells joined by pad + "|" + pad, + pad + "|"
        budget = width - (2 * pad + 1) * column_count - 1
        widths = _fit_widths(widths, minimums, budget)
        for column in range(column_count):
            for row in data:
                row[column] = _truncate(row[column], widths[column])
            # A cut next to a wide character can leave a column one short;
            # size it to what is left so formatting again changes nothing.
            widths[column] = max(
                minimums[column], max(display_width(row[column]) for row in data)
            )

    for column, marker in enumerate(markers):
        left = ":" if marker.startswith(":") else ""
        right = ":" if marker.endswith(":") else ""
        column_width = widths[column]
        markers[column] = left + "-" * (column_width - len(left) - len(right)) + right
        for row in data:
            row[column] = _pad(row[column], column_width, marker)

    space = " " * pad
    return [
        "|" + space + (space + "|" + space).join(row) + space + "|"
        for row in (rows if header else data)
    ]
