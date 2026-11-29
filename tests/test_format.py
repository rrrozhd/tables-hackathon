import unicodedata
import unittest

from mdtable.format import _split_row, display_width, format_table


class FormatTableTests(unittest.TestCase):
    def check_table(self, source, expected):
        result = format_table(source)
        self.assertEqual(result, expected)
        self.assertEqual(len(result), len(source))
        self.assertEqual(format_table(result), result)

    def test_alignments_and_longest_cell_determine_padding(self):
        self.check_table(
            ["L|R|C|N", ":---|---:|:---:|---", "longer|123456|ab|界"],
            ["| L      |      R |   C   | N   |",
             "| :----- | -----: | :---: | --- |",
             "| longer | 123456 |  ab   | 界  |"],
        )

    def test_wide_characters_count_two_columns(self):
        self.check_table(
            ["Name|Left|Mid|Right", ":-|:-|:-:|-:",
             "東京都|x|日本|😀", "a|漢字漢字|b|c"],
            ["| Name   | Left     |  Mid  | Right |",
             "| :----- | :------- | :---: | ----: |",
             "| 東京都 | x        | 日本  |    😀 |",
             "| a      | 漢字漢字 |   b   |     c |"],
        )

    def test_fullwidth_forms_count_two_columns(self):
        self.check_table(
            ["a|b", "-|-", "ＡＢ|x"],
            ["| a    | b   |", "| ---- | --- |", "| ＡＢ | x   |"],
        )

    def test_combining_and_format_characters_count_zero_columns(self):
        decomposed = "été"  # "été" with combining acute accents
        emoji = "❤️"  # heart with a variation selector
        self.check_table(
            ["word|x", "-|-", decomposed + "|" + emoji],
            ["| word | x   |", "| ---- | --- |",
             "| " + decomposed + "  | " + emoji + "   |"],
        )

    def test_display_width(self):
        cases = {
            "": 0, "abc": 3, "界": 2, "日本語": 6, "😀": 2, "ＡＢ": 4,
            "é": 1, "​": 0, "a‍b": 2, "ｱ": 1,
        }
        for text, width in cases.items():
            with self.subTest(text=text):
                self.assertEqual(display_width(text), width)

    def test_narrow_centered_column_fits_the_marker(self):
        self.check_table(["|x|", "|:-:|"], ["|   x   |", "| :---: |"])

    def test_short_and_long_rows_extend_to_same_width(self):
        self.check_table(
            ["a|b", "---|---:", "|s|", "||z|third|"],
            ["| a   |    b |       |", "| --- | ---: | ----- |",
             "| s   |      |       |", "|     |    z | third |"],
        )

    def test_escaped_pipes_and_outer_pipes(self):
        self.check_table(
            ["a|b", "-|-", r"one\|two|tail\|", r"a\\|b", "|end||"],
            ["| a        | b      |", "| -------- | ------ |",
             r"| one\|two | tail\| |", r"| a\\      | b      |",
             "| end      |        |"],
        )


FAMILY = "\U0001F468‍\U0001F469‍\U0001F467"  # man, woman, girl
THUMBS_UP = "\U0001F44D\U0001F3FD"  # with a skin tone modifier
FLAGS = "\U0001F1EB\U0001F1F7\U0001F1EF\U0001F1F5"  # France, Japan

MIXED = [
    "Name|City|Note|Mood",
    ":-|-|-|-:",
    "Alice|東京都千代田区丸の内一丁目"
    "|Loves long walks on the beach and writing very long Markdown tables"
    "|😀😀😀",
    "Bob|서울특별시 강남구|家族 " + FAMILY + " trip to the mountains with friends"
    "|" + THUMBS_UP + " ok",
    "Chloé|Paris|Short|" + FLAGS,
    r"Dan|a\|b|an escaped pipe\|in a long cell|x",
]


def _starts_cluster(char):
    """Whether a cut may fall just before char."""
    return not (
        unicodedata.category(char) in ("Mn", "Me", "Mc", "Cf")
        or 0x1F3FB <= ord(char) <= 0x1F3FF
    )


class WidthTests(unittest.TestCase):
    def check_fits(self, source, width):
        result = format_table(source, width)
        self.assertEqual(len(result), len(source))
        widths = {display_width(row) for row in result}
        self.assertEqual(len(widths), 1, result)
        self.assertLessEqual(widths.pop(), width, result)
        self.assertEqual(format_table(result, width), result)

        originals = [_split_row(line) for line in source]
        cut = 0
        rows = list(zip(result, originals))
        del rows[1]  # the delimiter row
        for row, original in rows:
            for cell, text in zip(_split_row(row), original):
                if cell == text:
                    continue
                cut += 1
                with self.subTest(cell=cell):
                    self.assertTrue(cell.endswith("…"))
                    kept = cell[:-1]
                    self.assertTrue(text.startswith(kept))
                    rest = text[len(kept):].lstrip(" ")
                    self.assertTrue(_starts_cluster(rest[0]))
                    if kept:
                        self.assertNotEqual(kept[-1], "‍")
                        self.assertNotEqual(kept[-1], "\\")
                        # A flag is two regional indicators: keep both or none.
                        indicators = 0
                        for char in reversed(kept):
                            if not 0x1F1E6 <= ord(char) <= 0x1F1FF:
                                break
                            indicators += 1
                        self.assertEqual(indicators % 2, 0)
        self.assertGreater(cut, 0, "the table should need cutting")
        return result

    def test_width_40(self):
        self.assertEqual(
            self.check_fits(MIXED, 40),
            ["| Name  | City    | Note     |    Mood |",
             "| :---- | ------- | -------- | ------: |",
             "| Alice | 東京都… | Loves l… |  😀😀😀 |",
             "| Bob   | 서울특… | 家族…    | " + THUMBS_UP + " ok |",
             "| Chloé | Paris   | Short    |    " + FLAGS + " |",
             r"| Dan   | a\|b    | an esca… |       x |"],
        )

    def test_width_80(self):
        result = self.check_fits(MIXED, 80)
        self.assertEqual(display_width(result[0]), 80)
        self.assertIn("| 東京都千代田区丸の内一丁目 |", result[2])
        self.assertIn("| 家族 " + FAMILY + " trip to the moun… |", result[3])

    def test_cut_never_splits_an_emoji_sequence(self):
        for emoji in (FAMILY, THUMBS_UP, FLAGS, "❤️"):
            for width in range(13, 22):
                with self.subTest(emoji=emoji, width=width):
                    self.check_fits(
                        ["a|b", "-|-", "x|abc " + emoji * 4 + " def"], width
                    )

    def test_widest_column_narrows_first(self):
        self.assertEqual(
            format_table(["a|b", "-|-", "hello world|界界界界"], 20),
            ["| a      | b       |",
             "| ------ | ------- |",
             "| hello… | 界界界… |"],
        )

    def test_table_that_fits_is_unchanged(self):
        source = ["a|b|c", ":-|:-:|-:", "東京|😀|" + FAMILY, "x|y|z"]
        for width in (40, 80):
            with self.subTest(width=width):
                self.assertEqual(
                    format_table(source, width), format_table(source)
                )

    def test_no_width_is_the_default(self):
        self.assertEqual(format_table(MIXED, None), format_table(MIXED))
        self.assertTrue(all("…" not in row for row in format_table(MIXED)))

    def test_columns_keep_room_for_their_delimiter(self):
        # Width 10 is too narrow for three columns; each keeps its delimiter's width.
        result = format_table(["left|center|right", ":-|:-:|-:", "a|b|c"], 10)
        self.assertEqual(
            result,
            ["| left | cent… | rig… |",
             "| :--- | :---: | ---: |",
             "| a    |   b   |    c |"],
        )


class AlignTests(unittest.TestCase):
    def test_align_replaces_markers_and_pads(self):
        source = ["|a|bb|c|", "|--:|:-:|-|", "|1|2|3|"]
        self.assertEqual(
            format_table(source, align=["l", "r"]),
            ["| a    |   bb | c    |",
             "| :--- | ---: | :--- |",
             "| 1    |    2 | 3    |"],
        )

    def test_centre_wide_characters(self):
        self.assertEqual(
            format_table(["|x|", "|-|", "|東|", "|東京都|"], align=["c"]),
            ["|   x    |",
             "| :----: |",
             "|   東   |",
             "| 東京都 |"],
        )

    def test_no_align_keeps_markers(self):
        source = ["| a |", "| --: |", "| 1 |"]
        self.assertEqual(format_table(source), format_table(source, align=None))
        self.assertEqual(format_table(source)[1], "| ---: |")
