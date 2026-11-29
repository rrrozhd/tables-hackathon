import io
import unittest

from mdtable.convert import numeric_columns, read_csv, read_json, read_tsv, to_markdown
from mdtable.tables import find_tables


def csv_of(text):
    return read_csv(io.StringIO(text, newline=""))


def json_of(text):
    return read_json(io.StringIO(text))


class ReadCsvTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(csv_of("a,b\n1,2\n3,4\n"), (["a", "b"], [["1", "2"], ["3", "4"]]))

    def test_quoted_comma(self):
        self.assertEqual(csv_of('name,city\n"Doe, Jane","Paris, FR"\n'),
                         (["name", "city"], [["Doe, Jane", "Paris, FR"]]))

    def test_doubled_quotes(self):
        self.assertEqual(csv_of('q\n"say ""hi"""\n'), (["q"], [['say "hi"']]))

    def test_newline_inside_quotes(self):
        self.assertEqual(csv_of('a,b\n"line 1\nline 2",x\n'),
                         (["a", "b"], [["line 1\nline 2", "x"]]))

    def test_crlf_line_endings(self):
        self.assertEqual(csv_of("a,b\r\n1,2\r\n"), (["a", "b"], [["1", "2"]]))

    def test_short_rows_padded(self):
        self.assertEqual(csv_of("a,b,c\n1\n1,2\n"),
                         (["a", "b", "c"], [["1", "", ""], ["1", "2", ""]]))

    def test_long_row_pads_header(self):
        self.assertEqual(csv_of("a\n1,2\n"), (["a", ""], [["1", "2"]]))

    def test_blank_lines_skipped(self):
        self.assertEqual(csv_of("a\n\n1\n\n"), (["a"], [["1"]]))

    def test_header_only(self):
        self.assertEqual(csv_of("a,b\n"), (["a", "b"], []))

    def test_empty_input_rejected(self):
        with self.assertRaises(ValueError):
            csv_of("")


class ReadTsvTest(unittest.TestCase):
    def tsv_of(self, text):
        return read_tsv(io.StringIO(text, newline=""))

    def test_plain(self):
        self.assertEqual(self.tsv_of("a\tb\n1\t2\n"), (["a", "b"], [["1", "2"]]))

    def test_commas_are_data(self):
        self.assertEqual(self.tsv_of("a\tb\n1,5\tx, y\n"), (["a", "b"], [["1,5", "x, y"]]))

    def test_quoted_tab_is_one_cell(self):
        self.assertEqual(self.tsv_of('a\tb\n"left\tright"\t2\n'),
                         (["a", "b"], [["left\tright", "2"]]))

    def test_short_rows_padded(self):
        self.assertEqual(self.tsv_of("a\tb\tc\n1\n"), (["a", "b", "c"], [["1", "", ""]]))

    def test_empty_input_rejected(self):
        with self.assertRaisesRegex(ValueError, "TSV"):
            self.tsv_of("")


class ReadJsonTest(unittest.TestCase):
    def test_objects_keys_in_first_seen_order(self):
        data = '[{"a": 1, "b": 2}, {"c": 3, "a": 4}]'
        self.assertEqual(json_of(data),
                         (["a", "b", "c"], [["1", "2", ""], ["4", "", "3"]]))

    def test_ragged_objects(self):
        data = '[{"x": 1}, {}, {"y": "z"}]'
        self.assertEqual(json_of(data), (["x", "y"], [["1", ""], ["", ""], ["", "z"]]))

    def test_later_key_order_does_not_reorder_columns(self):
        data = '[{"b": 1, "a": 2}, {"a": 3, "c": 4, "b": 5}, {"d": 6}]'
        self.assertEqual(json_of(data), (
            ["b", "a", "c", "d"],
            [["1", "2", "", ""], ["5", "3", "4", ""], ["", "", "", "6"]],
        ))

    def test_lists_first_is_header(self):
        self.assertEqual(json_of('[["a", "b"], [1, 2]]'), (["a", "b"], [["1", "2"]]))

    def test_ragged_lists(self):
        data = '[["a", "b", "c"], [1], [1, 2], [1, 2, 3, 4]]'
        self.assertEqual(json_of(data), (
            ["a", "b", "c", ""],
            [["1", "", "", ""], ["1", "2", "", ""], ["1", "2", "3", "4"]],
        ))

    def test_value_conversion(self):
        data = '[{"n": null, "t": true, "f": false, "i": 3, "x": 1.5, "s": "é", "o": {"k": [1]}}]'
        self.assertEqual(json_of(data), (
            ["n", "t", "f", "i", "x", "s", "o"],
            [["", "true", "false", "3", "1.5", "é", '{"k": [1]}']],
        ))

    def test_other_shapes_rejected(self):
        for data in ('{"a": 1}', "[]", "[1, 2]", '[{"a": 1}, [1]]', '"text"', "[{}]"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                json_of(data)

    def test_invalid_json_is_value_error(self):
        with self.assertRaises(ValueError):
            json_of("[")


class NumericColumnsTest(unittest.TestCase):
    def test_ints_floats_negatives(self):
        rows = [["1", "1.5", "-3", "+2", "1e3"], ["20", ".5", "-0.25", "7", "2.5E-2"]]
        self.assertEqual(numeric_columns(rows), {0, 1, 2, 3, 4})

    def test_empty_cells_ignored(self):
        self.assertEqual(numeric_columns([["1", ""], ["", ""], [" 2 ", ""]]), {0})

    def test_mixed_column_not_numeric(self):
        self.assertEqual(numeric_columns([["1", "x"], ["n/a", "2"]]), set())

    def test_rejected_forms(self):
        for cell in ("1,000", "nan", "inf", "1.2.3", "0x10", "-", "1 2", "$5", "true"):
            with self.subTest(cell=cell):
                self.assertEqual(numeric_columns([[cell]]), set())

    def test_no_rows(self):
        self.assertEqual(numeric_columns([]), set())


class ToMarkdownTest(unittest.TestCase):
    def test_numeric_columns_right_aligned(self):
        result = to_markdown(["Fruit", "Price", "Stock"],
                             [["Apple", "1.20", "14"], ["Watermelon", "3.5", ""]])
        self.assertEqual(result, (
            "| Fruit      | Price | Stock |\n"
            "| ---------- | ----: | ----: |\n"
            "| Apple      |  1.20 |    14 |\n"
            "| Watermelon |   3.5 |       |"
        ))

    def test_pipes_escaped_and_newlines_flattened(self):
        result = to_markdown(["a|b", "c"], [["x\ny", "p\r\nq"]])
        self.assertEqual(result, (
            "| a\\|b | c   |\n"
            "| ---- | --- |\n"
            "| x y  | p q |"
        ))

    def test_backslash_before_pipe_kept(self):
        result = to_markdown(["a\\|b", "c"], [])
        lines = result.split("\n")
        self.assertEqual(lines[0], "| a\\\\\\|b | c   |")
        self.assertEqual(find_tables(lines), [(0, 2)])

    def test_output_is_a_table_in_both_readers(self):
        for headers, rows in (
            csv_of('id,note\n1,"a, b"\n2,"say ""x"" | y"\n'),
            json_of('[["id", "note"], [1], [2, "z"]]'),
        ):
            lines = to_markdown(headers, rows).split("\n")
            self.assertEqual(find_tables(lines), [(0, len(lines))])
            markers = lines[1].strip("| ").split(" | ")
            self.assertEqual([m.endswith(":") for m in markers], [True, False])

    def test_ragged_objects_keep_numeric_alignment(self):
        headers, rows = json_of(
            '[{"name": "a", "n": 1}, {"name": "b", "m": "x"}, {"n": null, "name": "c", "m": "y"}, {"n": -2.5}]'
        )
        self.assertEqual(to_markdown(headers, rows), (
            "| name |    n | m   |\n"
            "| ---- | ---: | --- |\n"
            "| a    |    1 |     |\n"
            "| b    |      | x   |\n"
            "| c    |      | y   |\n"
            "|      | -2.5 |     |"
        ))

    def test_header_only(self):
        self.assertEqual(to_markdown(["a"], []), "| a   |\n| --- |")


if __name__ == "__main__":
    unittest.main()
