import os
import subprocess
import sys
import tempfile
import unittest

from mdtable import __version__
from mdtable.cli import format_text
from mdtable.format import display_width

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MESSY = b"# Title\n\n|a|b|\n|-|-:|\n|long cell|1|\n\nafter\n"
TIDY = (
    b"# Title\n\n"
    b"| a         |    b |\n"
    b"| --------- | ---: |\n"
    b"| long cell |    1 |\n"
    b"\nafter\n"
)


def run(*args, stdin=None, env=None):
    return subprocess.run(
        [sys.executable, "-m", "mdtable", *args],
        input=stdin,
        capture_output=True,
        cwd=ROOT,
        env=env,
    )


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def test_version_prints_package_version(self):
        result = run("--version")
        expected = (__version__ + "\n").encode("ascii")
        self.assertEqual((result.stdout, result.returncode), (expected, 0))

    def test_pyproject_takes_version_from_package(self):
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('dynamic = ["version"]', text)
        self.assertIn('version = {attr = "mdtable.__version__"}', text)

    def test_version_wins_over_other_arguments(self):
        expected = (__version__ + "\n").encode("ascii")
        for args in (["--version"], ["--write", "--version"], ["--check", "nope.md", "--version"]):
            result = run(*args)
            self.assertEqual((result.stdout, result.returncode), (expected, 0))

    def test_help_mentions_check(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"--check", result.stdout)

    def write(self, data):
        path = os.path.join(self.directory, "doc.md")
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def test_file_argument_writes_formatted_markdown(self):
        result = run(self.write(MESSY))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, TIDY)

    def test_stdin_writes_formatted_markdown(self):
        result = run(stdin=MESSY)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, TIDY)

    def test_check_passes_on_formatted_input(self):
        result = run("--check", self.write(TIDY))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")

    def test_check_fails_on_unformatted_input(self):
        result = run("--check", self.write(MESSY))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"not formatted", result.stderr)

    def test_check_reads_stdin(self):
        self.assertEqual(run("--check", stdin=MESSY).returncode, 1)
        self.assertEqual(run("--check", stdin=TIDY).returncode, 0)

    def test_missing_file_exits_2(self):
        result = run(os.path.join(self.directory, "absent.md"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"mdtable:", result.stderr)

    def test_invalid_utf8_exits_2(self):
        result = run(stdin=b"\xff\xfe|a|\n")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")

    def test_crlf_without_final_newline_is_kept(self):
        messy = b"intro  \r\n\r\n|a|b|\r\n|-|-|\r\n|1|2|\r\n\r\ntail\twith tab"
        result = run(stdin=messy)
        self.assertEqual(
            result.stdout,
            b"intro  \r\n\r\n"
            b"| a   | b   |\r\n| --- | --- |\r\n| 1   | 2   |\r\n"
            b"\r\ntail\twith tab",
        )

    def test_table_as_last_line_without_newline(self):
        result = run(stdin=b"|a|b|\n|-|-|\n|1|2|")
        self.assertEqual(result.stdout, b"| a   | b   |\n| --- | --- |\n| 1   | 2   |")

    def test_table_in_fenced_block_is_untouched(self):
        fenced = b"```\n|a|b|\n|-|-|\n|1|2|\n```\n"
        self.assertEqual(run(stdin=fenced).stdout, fenced)

    def test_table_in_block_quote_is_untouched(self):
        quoted = b"> |a|b|\n> |-|-|\n> |1|2|\n"
        self.assertEqual(run(stdin=quoted).stdout, quoted)
        self.assertEqual(run("--check", stdin=quoted).returncode, 0)

    def test_document_without_tables_is_untouched(self):
        plain = b"no | table here\r\njust text\n\n\n"
        self.assertEqual(run(stdin=plain).stdout, plain)

    def test_empty_input(self):
        result = run(stdin=b"")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")


class SeveralFilesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def path(self, name):
        return os.path.join(self.directory, name)

    def write(self, name, data):
        with open(self.path(name), "wb") as handle:
            handle.write(data)
        return self.path(name)

    def read(self, name):
        with open(self.path(name), "rb") as handle:
            return handle.read()

    def test_write_rewrites_only_files_that_change(self):
        messy = self.write("messy.md", MESSY)
        tidy = self.write("tidy.md", TIDY)
        os.utime(tidy, (1_000_000_000, 1_000_000_000))
        result = run("--write", messy, tidy)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.decode().splitlines(), [messy])
        self.assertEqual(self.read("messy.md"), TIDY)
        self.assertEqual(self.read("tidy.md"), TIDY)
        self.assertEqual(os.stat(tidy).st_mtime, 1_000_000_000)
        self.assertEqual(sorted(os.listdir(self.directory)), ["messy.md", "tidy.md"])

    def test_second_write_changes_nothing(self):
        messy = self.write("messy.md", MESSY)
        run("--write", messy)
        result = run("--write", messy)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(self.read("messy.md"), TIDY)

    def test_write_keeps_crlf_and_missing_final_newline(self):
        path = self.write("crlf.md", b"x\r\n\r\n|a|b|\r\n|-|-|\r\n\r\nend")
        run("--write", path)
        self.assertEqual(
            self.read("crlf.md"),
            b"x\r\n\r\n| a   | b   |\r\n| --- | --- |\r\n\r\nend",
        )

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_write_keeps_permission_bits(self):
        messy = self.write("messy.md", MESSY)
        os.chmod(messy, 0o640)
        run("--write", messy)
        self.assertEqual(os.stat(messy).st_mode & 0o777, 0o640)

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_write_follows_a_symlink(self):
        self.write("real.md", MESSY)
        link = self.path("link.md")
        os.symlink("real.md", link)
        result = run("--write", link)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(os.path.islink(link))
        self.assertEqual(self.read("real.md"), TIDY)

    @unittest.skipIf(os.name == "nt", "hard links differ on Windows")
    def test_write_refuses_a_file_with_other_hard_links(self):
        messy = self.write("messy.md", MESSY)
        os.link(messy, self.path("twin.md"))
        result = run("--write", messy)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"hard links", result.stderr)
        self.assertEqual(self.read("messy.md"), MESSY)
        self.assertEqual(self.read("twin.md"), MESSY)

    @unittest.skipIf(
        os.name == "nt" or os.geteuid() == 0, "needs a folder that refuses writes"
    )
    def test_failed_write_keeps_the_original(self):
        messy = self.write("messy.md", MESSY)
        os.chmod(self.directory, 0o555)
        self.addCleanup(os.chmod, self.directory, 0o755)
        result = run("--write", messy)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"messy.md", result.stderr)
        self.assertEqual(self.read("messy.md"), MESSY)
        self.assertEqual(os.listdir(self.directory), ["messy.md"])

    def test_write_reports_names_the_output_encoding_lacks(self):
        accented = self.write("caf\u00e9.md", MESSY)
        plain = self.write("next.md", MESSY)
        result = run(
            "--write", accented, plain, env={**os.environ, "PYTHONIOENCODING": "ascii"}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(), [os.fsencode(accented), os.fsencode(plain)]
        )
        self.assertEqual(self.read("caf\u00e9.md"), TIDY)
        self.assertEqual(self.read("next.md"), TIDY)

    def test_write_carries_on_after_a_bad_file(self):
        messy = self.write("messy.md", MESSY)
        binary = self.write("binary.md", b"\xff\xfe|a|\n")
        result = run("--write", self.path("absent.md"), binary, messy)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"absent.md", result.stderr)
        self.assertIn(b"binary.md: not valid UTF-8", result.stderr)
        self.assertEqual(self.read("messy.md"), TIDY)
        self.assertEqual(self.read("binary.md"), b"\xff\xfe|a|\n")

    def test_check_names_every_unformatted_file(self):
        one = self.write("one.md", MESSY)
        two = self.write("two.md", MESSY)
        tidy = self.write("tidy.md", TIDY)
        result = run("--check", one, tidy, two)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"one.md is not formatted", result.stderr)
        self.assertIn(b"two.md is not formatted", result.stderr)
        self.assertNotIn(b"tidy.md", result.stderr)
        self.assertEqual(self.read("one.md"), MESSY)

    def test_check_reports_a_bad_file_over_an_unformatted_one(self):
        messy = self.write("messy.md", MESSY)
        result = run("--check", messy, self.path("absent.md"))
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"messy.md is not formatted", result.stderr)

    def test_usage_errors_write_nothing(self):
        messy = self.write("messy.md", MESSY)
        other = self.write("other.md", MESSY)
        for arguments in (
            ["--write", "--check", messy],
            ["--write"],
            [messy, other],
        ):
            with self.subTest(arguments=arguments):
                result = run(*arguments, stdin=b"")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
        self.assertEqual(self.read("messy.md"), MESSY)
        self.assertEqual(self.read("other.md"), MESSY)


CSV = b'name,qty,note\n"Smith, J",3,"say ""hi"""\nAda,12.5,"a | b"\n'
CSV_TABLE = (
    b"| name     |  qty | note     |\n"
    b"| -------- | ---: | -------- |\n"
    b'| Smith, J |    3 | say "hi" |\n'
    b"| Ada      | 12.5 | a \\| b   |\n"
)
JSON_RAGGED = b'[["id", "name"], [1, "Ada", "extra"], [2]]'
JSON_RAGGED_TABLE = (
    b"|   id | name |       |\n"
    b"| ---: | ---- | ----- |\n"
    b"|    1 | Ada  | extra |\n"
    b"|    2 |      |       |\n"
)
JSON_OBJECTS = b'[{"city": "Oslo", "temp": -3.5}, {"city": "Rome", "rain": true}]'
JSON_OBJECTS_TABLE = (
    b"| city | temp | rain |\n"
    b"| ---- | ---: | ---- |\n"
    b"| Oslo | -3.5 |      |\n"
    b"| Rome |      | true |\n"
)


def run_in(directory, *args, stdin=None):
    """Run mdtable with directory as the working directory."""
    env = dict(os.environ, PYTHONPATH=ROOT)
    return subprocess.run(
        [sys.executable, "-m", "mdtable", *args],
        input=stdin,
        capture_output=True,
        cwd=directory,
        env=env,
    )


class ConvertCommandTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def write(self, name, data):
        path = os.path.join(self.directory, name)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def check(self, result, stdout):
        self.assertEqual((result.stdout, result.stderr, result.returncode), (stdout, b"", 0))

    def test_csv_from_file(self):
        self.write("data.csv", CSV)
        self.check(run_in(self.directory, "from-csv", "data.csv"), CSV_TABLE)

    def test_csv_from_stdin(self):
        self.check(run_in(self.directory, "from-csv", stdin=CSV), CSV_TABLE)
        self.check(run_in(self.directory, "from-csv", "-", stdin=CSV), CSV_TABLE)

    def test_csv_quoted_newline_and_bom(self):
        data = b'\xef\xbb\xbfk,v\r\n"multi\r\nline",1\r\n'
        self.check(
            run_in(self.directory, "from-csv", stdin=data),
            b"| k          |    v |\n"
            b"| ---------- | ---: |\n"
            b"| multi line |    1 |\n",
        )

    TSV = b'item\tprice\tnote\n"tab\there"\t1.5\t"a, b"\nFig\t12\n'
    TSV_TABLE = (
        b"| item     | price | note |\n"
        b"| -------- | ----: | ---- |\n"
        b"| tab here |   1.5 | a, b |\n"
        b"| Fig      |    12 |      |\n"
    )

    def test_tsv_with_from_flag(self):
        self.write("data.txt", self.TSV)
        for args, stdin in (
            (["from-csv", "--from", "tsv"], self.TSV),
            (["from-csv", "--from", "tsv", "-"], self.TSV),
            (["from-csv", "--from", "tsv", "data.txt"], None),
            (["from-csv", "data.txt", "--from=tsv"], None),
        ):
            with self.subTest(arguments=args):
                # The quoted tab stays in its cell: three columns, not four.
                self.check(run_in(self.directory, *args, stdin=stdin), self.TSV_TABLE)

    def test_tsv_detected_by_extension(self):
        self.write("data.tsv", self.TSV)
        self.write("UPPER.TSV", self.TSV)
        self.check(run_in(self.directory, "from-csv", "data.tsv"), self.TSV_TABLE)
        self.check(run_in(self.directory, "from-csv", "UPPER.TSV"), self.TSV_TABLE)
        # Without the extension or the flag the same data is CSV: the header
        # has no comma, so it is one column.
        self.write("data.csv", self.TSV)
        as_csv = run_in(self.directory, "from-csv", "data.csv")
        self.assertEqual(as_csv.returncode, 0)
        self.assertTrue(as_csv.stdout.startswith(b"| item price note |"))
        # --from csv overrides the extension.
        forced = run_in(self.directory, "from-csv", "--from", "csv", "data.tsv")
        self.assertEqual(forced.stdout, as_csv.stdout)

    SEMICOLONS = b'item;price;note\n"semi;colon";1.5;"a, b"\nFig;12\n'
    SEMICOLON_TABLE = (
        b"| item       | price | note |\n"
        b"| ---------- | ----: | ---- |\n"
        b"| semi;colon |   1.5 | a, b |\n"
        b"| Fig        |    12 |      |\n"
    )

    def test_delimiter_option(self):
        self.write("data.csv", self.SEMICOLONS)
        self.write("data.tsv", self.SEMICOLONS)
        for args, stdin in (
            (["from-csv", "--delimiter", ";"], self.SEMICOLONS),
            (["from-csv", "--delimiter=;", "-"], self.SEMICOLONS),
            (["from-csv", "data.csv", "--delimiter", ";"], None),
            # The option overrides the .tsv extension and --from.
            (["from-csv", "--delimiter", ";", "data.tsv"], None),
            (["from-csv", "--from", "tsv", "--delimiter", ";", "data.csv"], None),
        ):
            with self.subTest(arguments=args):
                # The quoted ";" and the unquoted "," stay in their cells.
                self.check(
                    run_in(self.directory, *args, stdin=stdin), self.SEMICOLON_TABLE
                )

    def test_delimiter_default_is_comma(self):
        self.check(run_in(self.directory, "from-csv", stdin=CSV), CSV_TABLE)
        self.check(
            run_in(self.directory, "from-csv", "--delimiter", ",", stdin=CSV), CSV_TABLE
        )
        # Without the option, semicolons do not split fields.
        result = run_in(self.directory, "from-csv", stdin=b"item;price\nFig;12\n")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith(b"| item;price |"))

    def test_delimiter_tab_matches_tsv(self):
        self.check(
            run_in(self.directory, "from-csv", "--delimiter", "\t", stdin=self.TSV),
            self.TSV_TABLE,
        )

    def test_bad_delimiter_exits_2(self):
        for value in ("", ";;", "tab", '"', "\n"):
            with self.subTest(delimiter=value):
                result = run_in(
                    self.directory, "from-csv", "--delimiter", value, stdin=b"a\n"
                )
                self.assertEqual((result.stdout, result.returncode), (b"", 2))
                self.assertIn(b"--delimiter", result.stderr)

    def test_bad_from_value_exits_2(self):
        result = run_in(self.directory, "from-csv", "--from", "xml", stdin=b"a\n")
        self.assertEqual((result.stdout, result.returncode), (b"", 2))

    def test_json_from_file(self):
        self.write("data.json", JSON_RAGGED)
        self.check(run_in(self.directory, "from-json", "data.json"), JSON_RAGGED_TABLE)

    def test_json_from_stdin(self):
        self.check(run_in(self.directory, "from-json", stdin=JSON_OBJECTS), JSON_OBJECTS_TABLE)
        self.check(run_in(self.directory, "from-json", "-", stdin=JSON_RAGGED), JSON_RAGGED_TABLE)

    def test_file_named_like_the_command_is_still_formatted(self):
        self.write("from-csv", MESSY)
        self.write("from-json", MESSY)
        for args in (
            ["from-csv"],
            ["from-json"],
            ["./from-csv"],
            ["--", "from-csv"],
            ["./from-json"],
            ["--", "from-json"],
        ):
            with self.subTest(arguments=args):
                self.check(run_in(self.directory, *args), TIDY)

    def test_errors_exit_2(self):
        self.write("bad.csv", b"a,b\n\xff,1\n")
        cases = [
            (["from-csv", "missing.csv"], b""),
            (["from-csv", "bad.csv"], b""),
            (["from-csv"], b""),
            (["from-json"], b"{"),
            (["from-json"], b'{"a": 1}'),
            (["from-json"], b"[]"),
            (["from-json"], b"[1, 2]"),
            (["from-csv", "a.csv", "b.csv"], b""),
        ]
        for args, stdin in cases:
            with self.subTest(arguments=args, stdin=stdin):
                result = run_in(self.directory, *args, stdin=stdin)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"mdtable", result.stderr)


WIDE = (
    "intro\n\n"
    "|name|note|\n|-|-|\n"
    "|ascii|a sentence long enough that it can never fit in forty columns|\n"
    "|漢字|東京都の天気は晴れのち曇り、明日は雨が降るでしょう|\n"
    "|emoji|👍🏽 thumbs and ❤️ hearts and more words to overflow|\n"
    "\nafter\n"
).encode()


def table_lines(output):
    return [line for line in output.decode().splitlines() if line.lstrip().startswith("|")]


class WidthTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def write(self, data):
        path = os.path.join(self.directory, "doc.md")
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def test_width_40_fits_every_table_line(self):
        result = run("--width", "40", stdin=WIDE)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = table_lines(result.stdout)
        self.assertEqual(len(lines), 5)
        widths = {display_width(line) for line in lines}
        self.assertEqual(len(widths), 1, lines)
        self.assertLessEqual(widths.pop(), 40)
        self.assertIn("…", result.stdout.decode())
        self.assertTrue(result.stdout.startswith(b"intro\n\n"))
        self.assertTrue(result.stdout.endswith(b"\nafter\n"))

    def test_width_reads_a_file_too(self):
        stdin = run("--width", "40", stdin=WIDE).stdout
        self.assertEqual(run("--width", "40", self.write(WIDE)).stdout, stdin)

    def test_width_wider_than_the_table_changes_nothing(self):
        self.assertEqual(run("--width", "200", stdin=WIDE).stdout, run(stdin=WIDE).stdout)

    def test_width_counts_the_indent_of_a_nested_table(self):
        nested = b"- item\n\n" + b"\n".join(
            b"  " + line for line in WIDE.split(b"\n")[2:7]
        ) + b"\n"
        result = run("--width", "40", stdin=nested)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = table_lines(result.stdout)
        self.assertEqual(len(lines), 5)
        for line in lines:
            self.assertTrue(line.startswith("  | "), line)
            self.assertLessEqual(display_width(line), 40, line)

    def test_width_must_be_a_positive_whole_number(self):
        for value in ("0", "-3", "abc", "4.5"):
            with self.subTest(value=value):
                result = run("--width", value, stdin=WIDE)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"--width", result.stderr)

    def test_check_with_width(self):
        fitted = run("--width", "40", stdin=WIDE).stdout
        self.assertEqual(run("--check", "--width", "40", stdin=fitted).returncode, 0)
        self.assertEqual(run("--check", "--width", "40", stdin=WIDE).returncode, 1)
        # Formatted for the default but too wide for 40 columns.
        tidy = run(stdin=WIDE).stdout
        self.assertEqual(run("--check", stdin=tidy).returncode, 0)
        result = run("--check", "--width", "40", stdin=tidy)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"not formatted", result.stderr)

    def test_write_with_width(self):
        path = self.write(WIDE)
        result = run("--write", "--width", "40", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), run("--width", "40", stdin=WIDE).stdout)
        self.assertEqual(run("--write", "--width", "40", path).stdout, b"")


class FormatTextTest(unittest.TestCase):
    def test_formatting_twice_changes_nothing(self):
        once = format_text(MESSY.decode())
        self.assertEqual(format_text(once), once)

    def test_indented_table_keeps_its_indent(self):
        text = "- item\n\n  |a|b|\n  |-|-|\n  |1|2|\n"
        self.assertEqual(
            format_text(text),
            "- item\n\n  | a   | b   |\n  | --- | --- |\n  | 1   | 2   |\n",
        )

    def test_mixed_line_endings_are_kept(self):
        text = "one\r\ntwo\nthree\r\n"
        self.assertEqual(format_text(text), text)


FAMILY = "\U0001F468‍\U0001F469‍\U0001F467"  # joined with zero-width joiners
THUMBS_UP = "\U0001F44D\U0001F3FD"  # with a skin tone modifier
UK_FLAG = "\U0001F1EC\U0001F1E7"  # two regional indicators
HEART = "❤️"  # with an emoji variation selector

TRIPS = (
    "| Name | City | Trip | Mood |\n"
    "|:--|---|---|--:|\n"
    "| Aiko | 東京都千代田区丸の内一丁目 | 家族 " + FAMILY + " で富士山に登って、山頂で日の出を見ました | 😀😀😀 |\n"
    "| Ben | London " + UK_FLAG + " | a long weekend walking the coast path from Penzance to St Ives | " + THUMBS_UP + " ok |\n"
    "| 민준 | 서울특별시 | 친구들과 제주도 여행 🌊 바다가 정말 아름다웠어요 | " + HEART + " |\n"
)


class WidthEndToEndTest(unittest.TestCase):
    """`mdtable --width N` on a table of CJK text and emoji, output in full."""

    def check(self, width, expected):
        result = run("--width", str(width), stdin=TRIPS.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        output = result.stdout.decode()
        self.assertEqual(output, "".join(line + "\n" for line in expected))
        for line in expected:
            self.assertLessEqual(display_width(line), width, line)
        # Every row lines up: same display width, pipes in the same columns.
        self.assertEqual(len({display_width(line) for line in expected}), 1)
        # The fitted table is stable under the same width, and --check agrees.
        self.assertEqual(run("--width", str(width), stdin=result.stdout).stdout, result.stdout)
        self.assertEqual(run("--check", "--width", str(width), stdin=result.stdout).returncode, 0)

    def test_width_40(self):
        self.check(40, [
            "| Name | City    | Trip    |    Mood |",
            "| :--- | ------- | ------- | ------: |",
            "| Aiko | 東京都… | 家族…   |  😀😀😀 |",
            "| Ben  | London… | a long… | " + THUMBS_UP + " ok |",
            "| 민준 | 서울특… | 친구들… |       " + HEART + " |",
        ])

    def test_width_80(self):
        self.check(80, [
            "| Name | City                       | Trip                           |    Mood |",
            "| :--- | -------------------------- | ------------------------------ | ------: |",
            "| Aiko | 東京都千代田区丸の内一丁目 | 家族 " + FAMILY + " で富士山に登って…  |  😀😀😀 |",
            "| Ben  | London " + UK_FLAG + "                  | a long weekend walking the co… | " + THUMBS_UP + " ok |",
            "| 민준 | 서울특별시                 | 친구들과 제주도 여행 🌊 바다…  |       " + HEART + " |",
        ])

    def test_a_table_that_fits_is_unchanged(self):
        narrow = ("| Name | Mood |\n|---|--:|\n| 東京 | 😀 " + FAMILY + " |\n").encode()
        for width in ("40", "80"):
            with self.subTest(width=width):
                self.assertEqual(run("--width", width, stdin=narrow).stdout, run(stdin=narrow).stdout)


PLACES = (
    "| City | Landmark | Note |\n"
    "|--:|---|:-:|\n"
    "| 東京 | 東京スカイツリー | 🗼 634 m, the tallest tower in Japan |\n"
    "| Paris | Tour Eiffel | 🎉 built for the 1889 World's Fair |\n"
    "| 서울 | N서울타워 | 🌄 236 m up on Namsan |\n"
)


class AlignTest(unittest.TestCase):
    def check(self, args, expected):
        result = run(*args, stdin=PLACES.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(result.stdout.decode(), "".join(line + "\n" for line in expected))
        # Every row lines up, and formatting again with the same options
        # changes nothing, so --check agrees.
        self.assertEqual(len({display_width(line) for line in expected}), 1)
        self.assertEqual(run(*args, stdin=result.stdout).stdout, result.stdout)
        self.assertEqual(run("--check", *args, stdin=result.stdout).returncode, 0)

    def test_each_letter_sets_its_column_and_marker(self):
        self.check(["--align", "l,c,r"], [
            "| City  |     Landmark     |                                 Note |",
            "| :---- | :--------------: | -----------------------------------: |",
            "| 東京  | 東京スカイツリー | 🗼 634 m, the tallest tower in Japan |",
            "| Paris |   Tour Eiffel    |   🎉 built for the 1889 World's Fair |",
            "| 서울  |    N서울타워     |                🌄 236 m up on Namsan |",
        ])

    def test_missing_columns_are_aligned_left(self):
        self.check(["--align", "r"], [
            "|  City | Landmark         | Note                                 |",
            "| ----: | :--------------- | :----------------------------------- |",
            "|  東京 | 東京スカイツリー | 🗼 634 m, the tallest tower in Japan |",
            "| Paris | Tour Eiffel      | 🎉 built for the 1889 World's Fair   |",
            "|  서울 | N서울타워        | 🌄 236 m up on Namsan                |",
        ])

    def test_with_width_40(self):
        self.check(["--width", "40", "--align", "l,c,r"], [
            "| City  |  Landmark   |          Note |",
            "| :---- | :---------: | ------------: |",
            "| 東京  | 東京スカイ… | 🗼 634 m, th… |",
            "| Paris | Tour Eiffel | 🎉 built for… |",
            "| 서울  |  N서울타워  |  🌄 236 m up… |",
        ])

    def test_with_width_80(self):
        self.check(["--width", "80", "--align", "C,R"], [
            "| City  |         Landmark | Note                                 |",
            "| :---: | ---------------: | :----------------------------------- |",
            "| 東京  | 東京スカイツリー | 🗼 634 m, the tallest tower in Japan |",
            "| Paris |      Tour Eiffel | 🎉 built for the 1889 World's Fair   |",
            "| 서울  |        N서울타워 | 🌄 236 m up on Namsan                |",
        ])

    def test_extra_letters_are_ignored(self):
        self.assertEqual(
            run("--align", "r,r,r,c,c", stdin=PLACES.encode()).stdout,
            run("--align", "r,r,r", stdin=PLACES.encode()).stdout,
        )

    def test_bad_spec_is_a_usage_error(self):
        for spec in ("l,x", "", "l,,r", "left"):
            with self.subTest(spec=spec):
                result = run("--align", spec, stdin=PLACES.encode())
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"--align", result.stderr)

    def test_format_text_takes_align(self):
        self.assertEqual(
            format_text("|a|b|\n|-|-|\n|x|y|\n", align=["c", "r"]),
            "|   a   |    b |\n| :---: | ---: |\n|   x   |    y |\n",
        )


class MaxWidthTest(unittest.TestCase):
    def test_cuts_long_cells_to_n_columns(self):
        result = run("--max-width", "8", stdin=PLACES.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode(), (
            "|  City | Landmark |   Note   |\n"
            "| ----: | -------- | :------: |\n"
            "|  東京 | 東京ス…  | 🗼 634 … |\n"
            "| Paris | Tour Ei… | 🎉 buil… |\n"
            "|  서울 | N서울타… | 🌄 236 … |\n"
        ))
        self.assertEqual(run("--max-width", "8", stdin=result.stdout).stdout, result.stdout)
        self.assertEqual(
            run("--check", "--max-width", "8", stdin=result.stdout).returncode, 0
        )
        self.assertEqual(
            run("--check", "--max-width", "8", stdin=PLACES.encode()).returncode, 1
        )

    def test_wider_than_every_cell_changes_nothing(self):
        self.assertEqual(
            run("--max-width", "80", stdin=PLACES.encode()).stdout,
            run(stdin=PLACES.encode()).stdout,
        )

    def test_with_width_and_align(self):
        result = run(
            "--max-width", "10", "--width", "30", "--align", "l,c,r",
            stdin=PLACES.encode(),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.decode().splitlines()
        self.assertEqual(len({display_width(line) for line in lines}), 1, lines)
        self.assertLessEqual(display_width(lines[0]), 30)
        self.assertEqual(lines[1].split(" ")[1], ":----")

    def test_must_be_a_positive_whole_number(self):
        for value in ("0", "-3", "abc", "4.5"):
            with self.subTest(value=value):
                result = run("--max-width", value, stdin=PLACES.encode())
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"--max-width", result.stderr)

    def test_format_text_takes_max_width(self):
        self.assertEqual(
            format_text("|a|b|\n|-|-|\n|abcdef|xy|\n", max_width=4),
            "| a    | b   |\n| ---- | --- |\n| abc… | xy  |\n",
        )


class NoHeaderTest(unittest.TestCase):
    def check(self, args, expected):
        result = run("--no-header", *args, stdin=TRIPS.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(result.stdout.decode(), "".join(line + "\n" for line in expected))
        self.assertEqual(len({display_width(line) for line in expected}), 1)
        # The same rows as without --no-header, minus the delimiter row.
        with_header = run(*args, stdin=TRIPS.encode()).stdout.decode().splitlines()
        self.assertEqual(expected, [with_header[0], *with_header[2:]])

    def test_first_row_is_data_and_no_delimiter_row(self):
        self.assertEqual(
            run("--no-header", stdin=MESSY).stdout,
            b"# Title\n\n| a         | b |\n| long cell | 1 |\n\nafter\n",
        )

    def test_without_the_flag_output_is_unchanged(self):
        self.assertEqual(run(stdin=MESSY).stdout, TIDY)

    def test_with_width_40(self):
        self.check(["--width", "40"], [
            "| Name | City    | Trip    |    Mood |",
            "| Aiko | 東京都… | 家族…   |  😀😀😀 |",
            "| Ben  | London… | a long… | " + THUMBS_UP + " ok |",
            "| 민준 | 서울특… | 친구들… |       " + HEART + " |",
        ])

    def test_with_width_80(self):
        self.check(["--width", "80"], [
            "| Name | City                       | Trip                           |    Mood |",
            "| Aiko | 東京都千代田区丸の内一丁目 | 家族 " + FAMILY + " で富士山に登って…  |  😀😀😀 |",
            "| Ben  | London " + UK_FLAG + "                  | a long weekend walking the co… | " + THUMBS_UP + " ok |",
            "| 민준 | 서울특별시                 | 친구들과 제주도 여행 🌊 바다…  |       " + HEART + " |",
        ])

    def test_columns_need_not_fit_a_delimiter_row(self):
        self.assertEqual(
            format_text("|a|b|\n|:-:|-|\n|x|y|\n", header=False),
            "| a | b |\n| x | y |\n",
        )

    def test_line_endings_and_later_tables_are_kept(self):
        self.assertEqual(
            format_text("x\r\n|a|b|\r\n|-|-|\r\n|x|y|\r\n\r\n|c|\r\n|-|\r\n|z|", header=False),
            "x\r\n| a | b |\r\n| x | y |\r\n\r\n| c |\r\n| z |",
        )

    def test_changed_lines_are_the_original_header_lines(self):
        changed = []
        format_text("|a|\n|-|\n\n|b|\n|-|\n", header=False, changed_lines=changed)
        self.assertEqual(changed, [1, 4])

    def test_not_with_check_or_write(self):
        for mode in ("--check", "--write"):
            with self.subTest(mode=mode):
                result = run("--no-header", mode, stdin=MESSY)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"--no-header", result.stderr)

    def test_with_min_width(self):
        self.assertEqual(
            format_text("|a|b|\n|-|-|\n|x|y|\n", min_width=4, header=False),
            "| a    | b    |\n| x    | y    |\n",
        )


class MinWidthTest(unittest.TestCase):
    def test_pads_narrow_columns_to_n(self):
        result = run("--min-width", "12", stdin=PLACES.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode(), (
            "|         City | Landmark         |                 Note                 |\n"
            "| -----------: | ---------------- | :----------------------------------: |\n"
            "|         東京 | 東京スカイツリー | 🗼 634 m, the tallest tower in Japan |\n"
            "|        Paris | Tour Eiffel      |  🎉 built for the 1889 World's Fair  |\n"
            "|         서울 | N서울타워        |        🌄 236 m up on Namsan         |\n"
        ))
        self.assertEqual(
            run("--check", "--min-width", "12", stdin=result.stdout).returncode, 0
        )
        self.assertEqual(
            run("--check", "--min-width", "12", stdin=PLACES.encode()).returncode, 1
        )

    def test_with_width_40_and_80(self):
        for width in (40, 80):
            with self.subTest(width=width):
                result = run(
                    "--min-width", "8", "--width", str(width), stdin=PLACES.encode()
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                lines = result.stdout.decode().splitlines()
                self.assertEqual(len({display_width(line) for line in lines}), 1, lines)
                self.assertLessEqual(display_width(lines[0]), width)
                cells = [cell.strip() for cell in lines[1].strip("|").split("|")]
                self.assertTrue(all(len(cell) >= 8 for cell in cells), cells)

    def test_must_be_a_positive_whole_number(self):
        for value in ("0", "-3", "abc", "4.5"):
            with self.subTest(value=value):
                result = run("--min-width", value, stdin=PLACES.encode())
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"--min-width", result.stderr)

    def test_format_text_takes_min_width(self):
        self.assertEqual(
            format_text("|a|b|\n|-|-|\n|x|y|\n", min_width=4),
            "| a    | b    |\n| ---- | ---- |\n| x    | y    |\n",
        )


NBSP = "\u00a0"
IDEOGRAPHIC_SPACE = "\u3000"


def padded(table):
    """table with every body and header cell wrapped in whitespace that is
    not a plain space or tab, as text pasted from a word processor or a CJK
    input method often is."""
    lines = table.splitlines()
    out = []
    for number, line in enumerate(lines):
        cells = line.strip("|").split(" | ")
        if number != 1:
            cells = [
                NBSP + IDEOGRAPHIC_SPACE + cell.strip() + IDEOGRAPHIC_SPACE + NBSP
                for cell in cells
            ]
        out.append("|" + " | ".join(cells) + "|")
    return "".join(line + "\n" for line in out)


class TrimTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def test_padding_is_really_there(self):
        self.assertIn(IDEOGRAPHIC_SPACE + "東京都", padded(TRIPS))
        self.assertIn("😀😀😀" + IDEOGRAPHIC_SPACE + NBSP, padded(TRIPS))

    def test_trimmed_cells_measure_like_unpadded_ones(self):
        for args in ([], ["--width", "40"], ["--width", "80"]):
            with self.subTest(args=args):
                trimmed = run("--trim", *args, stdin=padded(TRIPS).encode())
                self.assertEqual(trimmed.returncode, 0, trimmed.stderr)
                self.assertEqual(trimmed.stderr, b"")
                plain = run(*args, stdin=TRIPS.encode()).stdout
                self.assertEqual(trimmed.stdout, plain)
                lines = trimmed.stdout.decode().splitlines()
                self.assertEqual(len({display_width(line) for line in lines}), 1, lines)
                if args:
                    self.assertLessEqual(display_width(lines[0]), int(args[1]))

    def test_with_width_40_cjk_and_emoji(self):
        result = run("--trim", "--width", "40", stdin=padded(TRIPS).encode())
        self.assertEqual(result.stdout.decode(), (
            "| Name | City    | Trip    |    Mood |\n"
            "| :--- | ------- | ------- | ------: |\n"
            "| Aiko | 東京都… | 家族…   |  😀😀😀 |\n"
            "| Ben  | London… | a long… | " + THUMBS_UP + " ok |\n"
            "| 민준 | 서울특… | 친구들… |       " + HEART + " |\n"
        ))

    def test_without_the_flag_padding_is_measured(self):
        untrimmed = run(stdin=padded(TRIPS).encode())
        self.assertEqual(untrimmed.returncode, 0, untrimmed.stderr)
        lines = untrimmed.stdout.decode().splitlines()
        # Each cell keeps its padding: 2 columns of no-break space + 4 of
        # ideographic space.
        self.assertIn("| " + NBSP + IDEOGRAPHIC_SPACE + "Name" + IDEOGRAPHIC_SPACE + NBSP + " |", lines[0])
        plain = run(stdin=TRIPS.encode()).stdout.decode().splitlines()
        self.assertEqual(display_width(lines[0]), display_width(plain[0]) + 4 * 6)
        self.assertNotEqual(untrimmed.stdout, run("--trim", stdin=padded(TRIPS).encode()).stdout)

    def test_without_the_flag_output_is_unchanged(self):
        self.assertEqual(run(stdin=MESSY).stdout, TIDY)
        self.assertEqual(run("--trim", stdin=MESSY).stdout, TIDY)

    def test_with_check_and_write(self):
        source = padded(PLACES).encode()
        trimmed = run("--trim", stdin=source).stdout
        self.assertEqual(run("--trim", "--check", stdin=trimmed).returncode, 0)
        self.assertEqual(run("--trim", "--check", stdin=source).returncode, 1)
        path = os.path.join(self.directory, "places.md")
        with open(path, "wb") as handle:
            handle.write(source)
        result = run("--trim", "--write", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), trimmed)

    def test_with_max_width_trims_first(self):
        self.assertEqual(
            format_text("|a|\n|-|\n|" + NBSP * 3 + "abcdef" + NBSP + "|\n", max_width=4, trim=True),
            "| a    |\n| ---- |\n| abc… |\n",
        )

    def test_format_text_takes_trim(self):
        cell = IDEOGRAPHIC_SPACE + "東京" + NBSP
        self.assertEqual(
            format_text("|a|b|\n|-|-|\n|" + cell + "|y|\n", trim=True),
            "| a    | b   |\n| ---- | --- |\n| 東京 | y   |\n",
        )
        self.assertEqual(
            format_text("|a|b|\n|-|-|\n|" + cell + "|y|\n"),
            "| a       | b   |\n| ------- | --- |\n| " + cell + " | y   |\n",
        )


class PadTest(unittest.TestCase):
    def test_default_output_is_unchanged(self):
        self.assertEqual(run("--pad", "1", stdin=MESSY).stdout, TIDY)
        self.assertEqual(run(stdin=MESSY).stdout, TIDY)

    def test_pad_0_and_3(self):
        result = run("--pad", "0", stdin=MESSY)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, (
            b"# Title\n\n|a        |   b|\n|---------|---:|\n|long cell|   1|\n\nafter\n"
        ))
        result = run("--pad", "3", stdin=MESSY)
        self.assertEqual(result.stdout, (
            b"# Title\n\n"
            b"|   a           |      b   |\n"
            b"|   ---------   |   ---:   |\n"
            b"|   long cell   |      1   |\n"
            b"\nafter\n"
        ))

    def test_check_uses_the_same_pad(self):
        tidy = run("--pad", "3", stdin=PLACES.encode()).stdout
        self.assertEqual(run("--check", "--pad", "3", stdin=tidy).returncode, 0)
        self.assertEqual(run("--check", stdin=tidy).returncode, 1)

    def test_with_width_40_and_80(self):
        for pad in ("0", "3"):
            for width in (40, 80):
                with self.subTest(pad=pad, width=width):
                    result = run("--pad", pad, "--width", str(width), stdin=PLACES.encode())
                    self.assertEqual(result.returncode, 0, result.stderr)
                    lines = result.stdout.decode().splitlines()
                    self.assertEqual(len({display_width(line) for line in lines}), 1, lines)
                    self.assertLessEqual(display_width(lines[0]), width)
                    space = " " * int(pad)
                    self.assertTrue(lines[1].startswith("|" + space + "-"), lines)
                    self.assertTrue(lines[1].endswith(":" + space + "|"), lines)

    def test_must_be_a_whole_number_0_or_more(self):
        for value in ("-1", "abc", "1.5"):
            with self.subTest(value=value):
                result = run("--pad", value, stdin=PLACES.encode())
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"--pad", result.stderr)
        self.assertIn(b"must be 0 or more", run("--pad", "-1", stdin=MESSY).stderr)

    def test_format_text_takes_pad(self):
        self.assertEqual(
            format_text("  |a|b|\n  |-|-|\n  |x|y|\n", pad=0),
            "  |a  |b  |\n  |---|---|\n  |x  |y  |\n",
        )


if __name__ == "__main__":
    unittest.main()
