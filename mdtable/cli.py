"""Command line: read Markdown, line up its pipe tables, write it back.

`mdtable from-csv [FILE]` and `mdtable from-json [FILE]` instead turn CSV or
JSON data into a new table.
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


def format_text(text, width=None):
    """Return text with every pipe table formatted and all else untouched.

    With width, each table is fitted so its lines, indent included, take at
    most width columns where its columns' minimums allow.
    """
    parts = text.split("\n")
    # Each line keeps its own ending ("\n", "\r\n" or none) so it can be put back.
    bodies = [part[:-1] if part.endswith("\r") else part for part in parts]
    endings = [part[len(body):] + "\n" for part, body in zip(parts, bodies)]
    endings[-1] = endings[-1][:-1]  # nothing follows the last newline
    for start, end in find_tables(bodies):
        # format_table drops leading spaces; put the header's back so a table
        # nested under a list item stays in it.
        header = bodies[start]
        indent = header[: len(header) - len(header.lstrip(" "))]
        if width is None:
            rows = format_table(bodies[start:end])
        else:
            rows = format_table(bodies[start:end], width=max(1, width - len(indent)))
        bodies[start:end] = [indent + row for row in rows]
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
    args = parser.parse_args(argv)
    path = None if args.file in (None, "-") else args.file
    name = path or "stdin"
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
            headers, rows = read_csv(stream)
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


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    # `from-csv` or `from-json` first is a conversion, unless a file of that
    # name exists: then it is formatted as Markdown, as it always was.
    if argv and argv[0] in CONVERTERS and not os.path.exists(argv[0]):
        return convert(argv[0], argv[1:])
    parser = argparse.ArgumentParser(
        prog="mdtable",
        description="Line up the columns of Markdown pipe tables. "
        "See also: mdtable from-csv [FILE], mdtable from-json [FILE].",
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
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.write and not args.files:
        parser.error("--write needs at least one FILE")
    if len(args.files) > 1 and not (args.check or args.write):
        parser.error("several files need --check or --write")

    status = 0
    for path in args.files or [None]:
        name = path or "stdin"
        try:
            if path is None:
                data = sys.stdin.buffer.read()
            else:
                with open(path, "rb") as handle:
                    data = handle.read()
            # Bytes in and out: text mode would rewrite line endings.
            text = data.decode("utf-8")
            result = format_text(text, width=args.width)
            if args.check:
                if result != text:
                    print(f"mdtable: {name} is not formatted", file=sys.stderr)
                    status = max(status, 1)
            elif args.write:
                if result != text:
                    _replace(path, result.encode("utf-8"))
                    # Bytes, so a name the terminal's encoding lacks still prints.
                    sys.stdout.buffer.write(os.fsencode(path) + b"\n")
            else:
                sys.stdout.buffer.write(result.encode("utf-8"))
        except UnicodeDecodeError:
            print(f"mdtable: {name}: not valid UTF-8", file=sys.stderr)
            status = 2
        except OSError as error:
            print(f"mdtable: {name}: {error.strerror}", file=sys.stderr)
            status = 2
    return status
