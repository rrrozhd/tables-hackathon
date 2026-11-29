"""Command line: read Markdown, line up its pipe tables, write it back.

`mdtable from-csv [--from tsv] [--delimiter CHAR] [FILE]` and `mdtable from-json [FILE]` instead
turn CSV, TSV or JSON data into a new table.
"""

import argparse
import csv
import io
import json
import os
import shutil
import sys
import tempfile

from . import __version__
from .convert import read_csv, read_json, to_markdown
from .format import format_table
from .tables import find_tables

CONVERTERS = {"from-csv": "CSV", "from-json": "JSON"}


def format_text(
    text,
    width=None,
    align=None,
    *,
    max_width=None,
    min_width=None,
    header=True,
    trim=False,
    changed_lines=None,
    pad=1,
):
    """Return text with every pipe table formatted and all else untouched.

    With width, each table is fitted so its lines, indent included, take at
    most width columns where its columns' minimums allow. With align, a list
    of "l", "r" or "c", each table's columns are aligned that way (see
    format_table). With max_width, every cell wider than max_width columns
    is cut to max_width columns ending in an ellipsis. With min_width, every
    column is padded to at least min_width columns. With header False, each
    table's first row is written as a data row and its delimiter row is
    dropped. With trim, every kind of leading and trailing whitespace (not
    only spaces and tabs) is removed from each cell. pad is the number of
    spaces on each side of every cell (default 1). If changed_lines is
    supplied, append the 1-based header line of each changed table.
    """
    parts = text.split("\n")
    # Each line keeps its own ending ("\n", "\r\n" or none) so it can be put back.
    bodies = [part[:-1] if part.endswith("\r") else part for part in parts]
    endings = [part[len(body):] + "\n" for part, body in zip(parts, bodies)]
    endings[-1] = endings[-1][:-1]  # nothing follows the last newline
    changed = []
    # Last table first: without a header a table loses its delimiter row,
    # which would shift the line numbers of every table after it.
    for start, end in reversed(find_tables(bodies)):
        # format_table drops leading spaces; put the header's back so a table
        # nested under a list item stays in it.
        first = bodies[start]
        indent = first[: len(first) - len(first.lstrip(" "))]
        rows = format_table(
            bodies[start:end],
            width=None if width is None else max(1, width - len(indent)),
            align=align,
            max_width=max_width,
            min_width=min_width,
            header=header,
            trim=trim,
            pad=pad,
        )
        rows = [indent + row for row in rows]
        if rows != bodies[start:end]:
            changed.append(start + 1)
        bodies[start:end] = rows
        if not header:
            del endings[start + 1]  # the delimiter row's
    if changed_lines is not None:
        changed_lines.extend(reversed(changed))
    return "".join(body + ending for body, ending in zip(bodies, endings))


def _replace(path, data):
    """Give path new contents without ever leaving half a file behind."""
    target = os.path.realpath(path)  # rewrite a symlink's target, keep the link
    if os.stat(target).st_nlink > 1:
        # A rename would leave the file's other names on the old contents.
        raise OSError(0, "has other hard links, not rewritten")
    descriptor, temporary = tempfile.mkstemp(
        dir=os.path.dirname(target), prefix=".mdtable-"
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        shutil.copymode(target, temporary)
        os.replace(temporary, target)
    except BaseException:
        os.unlink(temporary)
        raise


def _positive_int(value):
    """argparse type: a whole number of columns, at least 1."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number")
    if number <= 0:
        raise argparse.ArgumentTypeError(f"must be at least 1, not {number}")
    return number


def _non_negative_int(value):
    """argparse type: a whole number of spaces, 0 or more."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number")
    if number < 0:
        raise argparse.ArgumentTypeError(f"must be 0 or more, not {number}")
    return number


def _alignments(value):
    """argparse type: comma-separated l, r or c, one per column."""
    letters = [part.strip().lower() for part in value.split(",")]
    for letter in letters:
        if letter not in ("l", "r", "c"):
            raise argparse.ArgumentTypeError(
                f"{letter!r} is not l, r or c (expected e.g. l,r,c)"
            )
    return letters


def _delimiter(value):
    """argparse type: the one character that separates CSV fields."""
    if len(value) != 1:
        raise argparse.ArgumentTypeError(
            f"{value!r} is not a single character"
        )
    if value in ('"', "\r", "\n"):
        raise argparse.ArgumentTypeError(f"{value!r} cannot separate fields")
    return value


def convert(command, argv):
    """Run `mdtable from-csv` or `mdtable from-json`; return the exit code."""
    kind = CONVERTERS[command]
    parser = argparse.ArgumentParser(
        prog=f"mdtable {command}",
        description=f"Print {kind} data as a Markdown pipe table, "
        "numeric columns right-aligned.",
    )
    parser.add_argument(
        "file", nargs="?", metavar="FILE", help=f"{kind} file (default or -: stdin)"
    )
    if command == "from-csv":
        parser.add_argument(
            "--from",
            dest="source",
            choices=("csv", "tsv"),
            help="input format (default: tsv for a FILE ending in .tsv, else csv)",
        )
        parser.add_argument(
            "--delimiter",
            type=_delimiter,
            metavar="CHAR",
            help="character between fields (default: ',', or a tab for TSV); "
            "overrides --from",
        )
    args = parser.parse_args(argv)
    path = None if args.file in (None, "-") else args.file
    name = path or "stdin"
    if command == "from-csv" and args.source is None:
        tsv = path is not None and path.lower().endswith(".tsv")
        args.source = "tsv" if tsv else "csv"
    try:
        if path is None:
            data = sys.stdin.buffer.read()
        else:
            with open(path, "rb") as handle:
                data = handle.read()
        if command == "from-csv":
            # utf-8-sig drops a byte order mark; newline="" keeps newlines
            # inside quoted fields for the csv module.
            stream = io.StringIO(data.decode("utf-8-sig"), newline="")
            if args.delimiter is not None:
                delimiter = args.delimiter
            else:
                delimiter = "\t" if args.source == "tsv" else ","
            headers, rows = read_csv(stream, delimiter=delimiter)
        else:
            headers, rows = read_json(io.StringIO(data.decode("utf-8")))
        table = to_markdown(headers, rows)
    except UnicodeDecodeError:
        print(f"mdtable: {name}: not valid UTF-8", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"mdtable: {name}: {error.strerror}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"mdtable: {name}: invalid JSON: {error}", file=sys.stderr)
        return 2
    except (csv.Error, ValueError) as error:
        print(f"mdtable: {name}: {error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write((table + "\n").encode("utf-8"))
    return 0


MARKDOWN_SUFFIXES = (".md", ".markdown")


def _print_path(path):
    # Bytes, so a name the terminal's encoding lacks still prints.
    sys.stdout.flush()
    sys.stdout.buffer.write(os.fsencode(path) + b"\n")
    sys.stdout.buffer.flush()


def _process(
    paths,
    mode,
    list_unformatted=False,
    width=None,
    align=None,
    *,
    max_width=None,
    min_width=None,
    header=True,
    trim=False,
    json_diagnostics=False,
    pad=1,
):
    """Format each path (None is stdin) and return the exit status.

    mode is "print" (write the result to stdout), "check" (report files that
    are not formatted) or "write" (rewrite them in place and print their
    paths). With list_unformatted, check mode prints each unformatted path to
    stdout instead of a message on stderr. With json_diagnostics, it prints
    one JSON object per unformatted table instead. width, align, max_width,
    min_width, header, trim and pad are passed to format_text.
    """
    status = 0
    for path in paths:
        name = path or "stdin"
        try:
            if path is None:
                data = sys.stdin.buffer.read()
            else:
                with open(path, "rb") as handle:
                    data = handle.read()
            # Bytes in and out: text mode would rewrite line endings.
            text = data.decode("utf-8")
            changed_lines = [] if json_diagnostics else None
            result = format_text(
                text,
                width=width,
                align=align,
                max_width=max_width,
                min_width=min_width,
                header=header,
                trim=trim,
                changed_lines=changed_lines,
                pad=pad,
            )
            if mode == "check":
                if result != text:
                    if json_diagnostics:
                        for line in changed_lines:
                            print(json.dumps({
                                "path": name,
                                "line": line,
                                "rule": "table-format",
                                "message": "Table is not formatted",
                            }))
                    elif list_unformatted:
                        _print_path(path)
                    else:
                        print(f"mdtable: {name} is not formatted", file=sys.stderr)
                    status = max(status, 1)
            elif mode == "write":
                if result != text:
                    _replace(path, result.encode("utf-8"))
                    _print_path(path)
            else:
                sys.stdout.buffer.write(result.encode("utf-8"))
        except UnicodeDecodeError:
            print(f"mdtable: {name}: not valid UTF-8", file=sys.stderr)
            status = 2
        except OSError as error:
            print(f"mdtable: {name}: {error.strerror}", file=sys.stderr)
            status = 2
    return status


def _collect(paths):
    """Expand directories into their Markdown files; return (files, status).

    A path named on the command line is used as given, hidden or not and
    whatever its extension. A directory is walked for *.md and *.markdown
    files in sorted order, skipping hidden directories inside it.
    """
    files = []
    status = 0

    def walk_error(error):
        nonlocal status
        print(f"mdtable: {error.filename}: {error.strerror}", file=sys.stderr)
        status = 2

    for path in paths:
        if os.path.isdir(path):
            for top, directories, names in os.walk(path, onerror=walk_error):
                directories[:] = sorted(d for d in directories if not d.startswith("."))
                for name in sorted(names):
                    if name.lower().endswith(MARKDOWN_SUFFIXES):
                        files.append(os.path.join(top, name))
        elif os.path.exists(path):
            files.append(path)
        else:
            print(f"mdtable: {path}: No such file or directory", file=sys.stderr)
            status = 2
    return files, status


def check_main(argv):
    """The `mdtable check [--fix] PATH...` subcommand."""
    parser = argparse.ArgumentParser(
        prog="mdtable check",
        description=(
            "Check that every Markdown table under PATH is formatted. "
            "Exit 1 if one is not, 2 if a path is missing or cannot be read."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="+",
        metavar="PATH",
        help="Markdown file, or directory to search for *.md and *.markdown",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--fix",
        action="store_true",
        help="rewrite unformatted files in place and print their paths",
    )
    mode.add_argument(
        "--format",
        choices=("json",),
        help="print one JSON diagnostic per unformatted table",
    )
    args = parser.parse_args(argv)
    files, status = _collect(args.paths)
    if args.fix:
        result = _process(files, "write")
    else:
        result = _process(
            files, "check", list_unformatted=True, json_diagnostics=args.format == "json"
        )
    return max(status, result)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    # Only a first argument of exactly "check" is the subcommand, so
    # `mdtable ./check` and `mdtable -- check` still format a file named check.
    if argv and argv[0] == "check":
        return check_main(argv[1:])
    # `from-csv` or `from-json` first is a conversion, unless a file of that
    # name exists: then it is formatted as Markdown, as it always was.
    if argv and argv[0] in CONVERTERS and not os.path.exists(argv[0]):
        return convert(argv[0], argv[1:])
    parser = argparse.ArgumentParser(
        prog="mdtable",
        description="Line up the columns of Markdown pipe tables. "
        "See also: mdtable check [--fix] PATH..., "
        "mdtable from-csv [--from tsv] [FILE], mdtable from-json [FILE].",
    )
    parser.add_argument(
        "files", nargs="*", metavar="FILE", help="Markdown file (default: stdin)"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="write nothing; exit 1 if any input is not formatted",
    )
    mode.add_argument(
        "--write",
        action="store_true",
        help="rewrite each FILE in place and print the ones that changed",
    )
    parser.add_argument(
        "--width",
        type=_positive_int,
        metavar="N",
        help="fit each table into N columns, cutting long cells with …",
    )
    parser.add_argument(
        "--max-width",
        type=_positive_int,
        metavar="N",
        help="cut every cell wider than N columns to N, ending in …",
    )
    parser.add_argument(
        "--min-width",
        type=_positive_int,
        metavar="N",
        help="pad every column to at least N columns",
    )
    parser.add_argument(
        "--align",
        type=_alignments,
        metavar="SPEC",
        help="align columns: l, r or c per column, comma-separated "
        "(e.g. l,r,c); columns not listed are aligned left",
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="treat each table's first row as data: write it like the other "
        "rows and leave out the delimiter row (not with --check or --write)",
    )
    parser.add_argument(
        "--trim",
        action="store_true",
        help="strip leading and trailing whitespace of every kind, such as "
        "no-break and ideographic spaces, from cells before measuring them",
    )
    parser.add_argument(
        "--pad",
        type=_non_negative_int,
        default=1,
        metavar="N",
        help="put N spaces on each side of every cell (default: 1)",
    )
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.no_header and (args.check or args.write):
        # The result is no longer a Markdown table, so it cannot be checked
        # or written back and formatted again.
        parser.error("--no-header cannot be used with --check or --write")
    if args.write and not args.files:
        parser.error("--write needs at least one FILE")
    if len(args.files) > 1 and not (args.check or args.write):
        parser.error("several files need --check or --write")

    mode = "check" if args.check else "write" if args.write else "print"
    return _process(
        args.files or [None],
        mode,
        width=args.width,
        align=args.align,
        max_width=args.max_width,
        min_width=args.min_width,
        header=not args.no_header,
        trim=args.trim,
        pad=args.pad,
    )
