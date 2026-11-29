import io
import os
import re
import subprocess
import sys
import unittest

from mdtable.cli import format_text
from mdtable.convert import read_csv, read_json, to_markdown

README = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")

EXAMPLE = re.compile(
    r"Before:\n\n```markdown\n(.*?)```\n\nAfter:\n\n```markdown\n(.*?)```",
    re.DOTALL,
)

CONVERSION = re.compile(
    r"(CSV|JSON) input:\n\n```(?:csv|json)\n(.*?)```\n\nOutput:\n\n```markdown\n(.*?)```",
    re.DOTALL,
)

WIDTH = re.compile(
    r"Input, `notes.md`:\n\n```markdown\n(.*?)```\n\n"
    r"Output of `python3 -m mdtable --width (\d+) notes.md`:\n\n```markdown\n(.*?)```",
    re.DOTALL,
)

ALIGN = re.compile(
    r"Output of `python3 -m mdtable --width (\d+) --align ([lrc,]+) notes.md`:\n\n"
    r"```markdown\n(.*?)```",
    re.DOTALL,
)

MAX_WIDTH = re.compile(
    r"Output of `python3 -m mdtable --max-width (\d+) notes.md`:\n\n"
    r"```markdown\n(.*?)```",
    re.DOTALL,
)

PAD = re.compile(
    r"Output of `python3 -m mdtable --pad (\d+) notes.md`:\n\n"
    r"```markdown\n(.*?)```",
    re.DOTALL,
)

ROOT = os.path.dirname(README)


def read_readme():
    with open(README, encoding="utf-8", newline="") as handle:
        return handle.read()


class ReadmeTest(unittest.TestCase):
    def test_examples_show_real_output(self):
        examples = EXAMPLE.findall(read_readme())
        self.assertGreaterEqual(len(examples), 2, "README examples not found")
        for before, after in examples:
            with self.subTest(before=before):
                self.assertEqual(format_text(before), after)

    def test_conversion_examples_show_real_output(self):
        examples = CONVERSION.findall(read_readme())
        self.assertEqual(sorted(kind for kind, _, _ in examples), ["CSV", "JSON"])
        for kind, data, table in examples:
            with self.subTest(kind=kind):
                if kind == "CSV":
                    headers, rows = read_csv(io.StringIO(data, newline=""))
                else:
                    headers, rows = read_json(io.StringIO(data))
                self.assertEqual(to_markdown(headers, rows) + "\n", table)

    def test_width_example_shows_real_output(self):
        examples = WIDTH.findall(read_readme())
        self.assertEqual(len(examples), 1, "README --width example not found")
        for source, width, output in examples:
            with self.subTest(width=width):
                self.assertEqual(format_text(source, width=int(width)), output)
                result = subprocess.run(
                    [sys.executable, "-m", "mdtable", "--width", width],
                    input=source.encode("utf-8"),
                    capture_output=True,
                    cwd=ROOT,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode("utf-8"), output)

    def test_align_example_shows_real_output(self):
        text = read_readme()
        sources = WIDTH.findall(text)
        examples = ALIGN.findall(text)
        self.assertEqual(len(sources), 1, "README notes.md input not found")
        self.assertEqual(len(examples), 1, "README --align example not found")
        source = sources[0][0]
        for width, spec, output in examples:
            with self.subTest(width=width, spec=spec):
                self.assertEqual(
                    format_text(source, width=int(width), align=spec.split(",")), output
                )
                result = subprocess.run(
                    [sys.executable, "-m", "mdtable", "--width", width, "--align", spec],
                    input=source.encode("utf-8"),
                    capture_output=True,
                    cwd=ROOT,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode("utf-8"), output)

    def test_max_width_example_shows_real_output(self):
        text = read_readme()
        sources = WIDTH.findall(text)
        examples = MAX_WIDTH.findall(text)
        self.assertEqual(len(sources), 1, "README notes.md input not found")
        self.assertEqual(len(examples), 1, "README --max-width example not found")
        source = sources[0][0]
        for width, output in examples:
            with self.subTest(width=width):
                self.assertEqual(format_text(source, max_width=int(width)), output)
                result = subprocess.run(
                    [sys.executable, "-m", "mdtable", "--max-width", width],
                    input=source.encode("utf-8"),
                    capture_output=True,
                    cwd=ROOT,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode("utf-8"), output)

    def test_pad_example_shows_real_output(self):
        text = read_readme()
        sources = WIDTH.findall(text)
        examples = PAD.findall(text)
        self.assertEqual(len(sources), 1, "README notes.md input not found")
        self.assertEqual(len(examples), 1, "README --pad example not found")
        source = sources[0][0]
        for pad, output in examples:
            with self.subTest(pad=pad):
                self.assertEqual(format_text(source, pad=int(pad)), output)
                result = subprocess.run(
                    [sys.executable, "-m", "mdtable", "--pad", pad],
                    input=source.encode("utf-8"),
                    capture_output=True,
                    cwd=ROOT,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode("utf-8"), output)

    def test_readme_is_formatted(self):
        text = read_readme()
        self.assertEqual(format_text(text), text)


if __name__ == "__main__":
    unittest.main()
