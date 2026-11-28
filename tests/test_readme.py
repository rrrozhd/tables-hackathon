import io
import os
import re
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

    def test_readme_is_formatted(self):
        text = read_readme()
        self.assertEqual(format_text(text), text)


if __name__ == "__main__":
    unittest.main()
