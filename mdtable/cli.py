"""Command line: read Markdown, line up its pipe tables, write it back."""

import argparse
import os
import shutil
import sys
import tempfile

from . import __version__
from .format import format_table
from .tables import find_tables


def format_text(text):
    """Return text with every pipe table formatted and all else untouched."""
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
        rows = format_table(bodies[start:end])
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


MARKDOWN_SUFFIXES = (".md", ".markdown")


def _print_path(path):
    # Bytes, so a name the terminal's encoding lacks still prints.
    sys.stdout.flush()
    sys.stdout.buffer.write(os.fsencode(path) + b"\n")
    sys.stdout.buffer.flush()


def _process(paths, mode, list_unformatted=False):
    """Format each path (None is stdin) and return the exit status.

    mode is "print" (write the result to stdout), "check" (report files that
    are not formatted) or "write" (rewrite them in place and print their
    paths). With list_unformatted, check mode prints each unformatted path to
    stdout instead of a message on stderr.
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
            result = format_text(text)
            if mode == "check":
                if result != text:
                    if list_unformatted:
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
    parser.add_argument(
        "--fix",
        action="store_true",
        help="rewrite unformatted files in place and print their paths",
    )
    args = parser.parse_args(argv)
    files, status = _collect(args.paths)
    if args.fix:
        result = _process(files, "write")
    else:
        result = _process(files, "check", list_unformatted=True)
    return max(status, result)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    # Only a first argument of exactly "check" is the subcommand, so
    # `mdtable ./check` and `mdtable -- check` still format a file named check.
    if argv and argv[0] == "check":
        return check_main(argv[1:])
    parser = argparse.ArgumentParser(
        prog="mdtable",
        description="Line up the columns of Markdown pipe tables.",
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
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.write and not args.files:
        parser.error("--write needs at least one FILE")
    if len(args.files) > 1 and not (args.check or args.write):
        parser.error("several files need --check or --write")

    mode = "check" if args.check else "write" if args.write else "print"
    return _process(args.files or [None], mode)
