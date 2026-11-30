# mdtable

`mdtable` lines up the columns of Markdown pipe tables. It pads every cell to
its column's width, keeps and obeys the alignment row (`:---` left, `:---:`
centre, `---:` right), and leaves everything outside a table exactly as it
was, including line endings and tables inside fenced code blocks.

It needs only Python 3 and its standard library; there is nothing to install.

## Usage

Run it from the repository's root.

Format a file and write the result to stdout:

```sh
python3 -m mdtable notes.md
```

Read from stdin instead:

```sh
python3 -m mdtable < notes.md
```

Check whether files are already formatted, without writing anything:

```sh
python3 -m mdtable --check notes.md docs/*.md
```

Format files in place:

```sh
python3 -m mdtable --write notes.md docs/*.md
```

`--write` rewrites only the files that change and prints their paths. Each one
is written to a temporary file and then renamed over the original, so an
interrupted run cannot leave half a file. Permission bits are kept, and a
symlink's target is rewritten rather than the link. A file that has other hard
links is reported and left alone, because a rename would leave its other names
on the old contents.

Fit every table into a terminal or page `N` columns wide:

```sh
python3 -m mdtable --width 40 notes.md
```

`--width N` works with `--check` and `--write` too. See
[Fitting a width](#fitting-a-width) below.

Cut every cell wider than `N` columns to `N` columns, the last an ellipsis
(see [Fitting a width](#fitting-a-width)):

```sh
python3 -m mdtable --max-width 10 notes.md
```

Pad every column to at least `N` columns, counting CJK text and emoji by the
width they take (wider columns are left alone):

```sh
python3 -m mdtable --min-width 8 notes.md
```

`--min-width` works with `--width`, `--max-width`, `--align`, `--check` and
`--write`; `--width` never narrows a column below `N`, so a width too small
for that is exceeded.

Put `N` spaces on each side of every cell instead of one (`--pad 0` leaves
none); it works with every other option, and `--width` counts the spaces.
See [Padding cells](#padding-cells):

```sh
python3 -m mdtable --pad 0 notes.md
```

Treat each table's first row as data, writing it like the other rows and
leaving out the delimiter row (`| --- |`), so the result is no longer a
Markdown table; it works with `--width`, `--max-width`, `--min-width` and
`--align`, but not with `--check` or `--write`:

```sh
python3 -m mdtable --no-header --width 40 notes.md
```

Strip every kind of leading and trailing whitespace from each cell before
measuring it, not only spaces and tabs (which are always stripped), so a
no-break space (U+00A0) or ideographic space (U+3000) pasted around CJK
text or emoji no longer widens its column; it works with every other option:

```sh
python3 -m mdtable --trim --width 40 notes.md
```

Print the installed version and exit:

```sh
python3 -m mdtable --version
```

More than one file needs `--check` or `--write`. A file that cannot be read is
reported and skipped, and the others are still handled.

| Exit code | Meaning                                                                                                                  |
| --------- | ------------------------------------------------------------------------------------------------------------------------ |
| 0         | output written, nothing to change, or `--write` finished                                                                 |
| 1         | `--check` found a table that is not formatted, and no file failed                                                        |
| 2         | wrong usage, or any file failed: it could not be read, is not valid UTF-8, could not be written, or has other hard links |

Exit code 2 wins: a `--check` run that finds an unformatted file and also
fails on another file exits 2.

## Checking a tree

`check` takes files and directories and reports every Markdown file whose
tables are not formatted, one path per line on stdout:

```sh
python3 -m mdtable check README.md docs
```

A directory is searched for `*.md` and `*.markdown` files, in sorted order,
skipping hidden directories such as `.git`. A path named on the command line
is always checked, hidden or not and whatever its extension.

Use `--format json` to print one JSON object per unformatted table on stdout, with `path`, the 1-based header `line`, `rule` (`table-format`), and `message`.

Add `--fix` to rewrite those files in place instead, the same way `--write`
does, and print their paths:

```sh
python3 -m mdtable check --fix README.md docs
```

Put `--` before the paths to end the options, so a file whose name starts
with `-` is still read as a path:

```sh
python3 -m mdtable check -- -draft.md
python3 -m mdtable check --fix -- -draft.md
```

`check` is a command only as the first argument. To format a file that is
itself named `check`, write `python3 -m mdtable ./check` (or
`python3 -m mdtable -- check`).

| Exit code | Meaning                                                                           |
| --------- | --------------------------------------------------------------------------------- |
| 0         | every table is formatted, or `--fix` finished                                     |
| 1         | a table is not formatted (without `--fix`), and no path failed                    |
| 2         | wrong usage, or a path is missing or a file could not be read, decoded or written |

Exit code 2 wins: a run with a missing path and an unformatted file exits 2,
and still prints the unformatted file.

### pre-commit

The repository defines two [pre-commit](https://pre-commit.com) hooks for
the Markdown files being committed:

- `mdtable-check` runs `mdtable check --` and fails the commit if a table is
  not formatted.
- `mdtable-fix` runs `mdtable check --fix --` and rewrites those tables in
  place. pre-commit still fails the commit when a hook changes files, so you
  can review the changes and add them again.

Add one of them to your `.pre-commit-config.yaml`, with `rev` set to a tag or
commit of this repository:

```yaml
repos:
  - repo: https://github.com/rrrozhd/tables-hackathon
    rev: main
    hooks:
      - id: mdtable-check
      # - id: mdtable-fix  # rewrite the files instead of only reporting them
```

The hook installs this repository as a package, which provides an `mdtable`
command; `python3 -m mdtable` still works without installing anything.

## Converting CSV and JSON

`from-csv` and `from-json` turn data into a new table and print it to stdout.
Each reads the file it is given, or stdin when there is none or it is `-`.
A column whose non-empty cells are all numbers (such as `3`, `-0.5` or `1e3`)
is right-aligned; `1,000`, `$5`, `nan` and `inf` count as text.

```sh
python3 -m mdtable from-csv prices.csv
python3 -m mdtable from-json < prices.json
```

The first CSV record is the header. Quoted fields may hold commas, doubled
quotes and newlines; a newline or tab inside a value (CSV, TSV or JSON)
becomes a space, and a `|` is escaped so it stays in its cell. A short row
gains empty cells.

`from-csv` reads tab-separated values too: a file ending in `.tsv` is read as
TSV, and `--from tsv` reads TSV from any file or stdin
(`python3 -m mdtable from-csv --from tsv < prices.txt`). The quoting rules are
the same, so a quoted field may hold a tab, which becomes a space in its cell;
`--from csv` forces CSV.

`--delimiter CHAR` reads fields separated by any other single character,
such as `;` (`python3 -m mdtable from-csv --delimiter ';' prices.csv`). It
defaults to a comma, or a tab for TSV, and overrides both `--from` and the
`.tsv` extension. The quoting rules stay the same, so a quoted field may
hold the delimiter.

CSV input:

```csv
item,price,note
Apple,1.20,"red, crisp"
Watermelon,3.5,"says ""hi"""
Fig,12
```

Output:

```markdown
| item       | price | note       |
| ---------- | ----: | ---------- |
| Apple      |  1.20 | red, crisp |
| Watermelon |   3.5 | says "hi"  |
| Fig        |    12 |            |
```

JSON input is a list of objects or a list of lists. With objects, every key
seen becomes a column, in the order first seen, and a missing key is an empty
cell. With lists, the first is the header and rows may differ in length:
short rows gain empty cells and the header gains empty cells for long ones.
`null` is empty, `true` and `false` are written out, and nested values are
shown as JSON.

JSON input:

```json
[
  {"city": "Oslo", "temp": -3.5},
  {"city": "Rome", "temp": 18, "rain": true},
  {"city": "Lima"}
]
```

Output:

```markdown
| city | temp | rain |
| ---- | ---: | ---- |
| Oslo | -3.5 |      |
| Rome |   18 | true |
| Lima |      |      |
```

A file that cannot be read, is not valid UTF-8, or is not CSV or JSON of that
shape is reported on stderr with exit code 2.

If a file named `from-csv` exists in the current directory, `mdtable from-csv`
formats that file as Markdown, as it always has; run the converter from another
directory in that case. The same goes for `from-json`.

## Examples

Each column follows its alignment marker.

Before:

```markdown
| Fruit | Price | Stock |
|:--|:-:|--:|
| Apple | 1.20 | 14 |
| Watermelon | 3.5 | 2 |
```

After:

```markdown
| Fruit      | Price | Stock |
| :--------- | :---: | ----: |
| Apple      | 1.20  |    14 |
| Watermelon |  3.5  |     2 |
```

An escaped pipe stays inside its cell, and a short row gains empty cells.

Before:

```markdown
| Command | What it does |
|---|---|
| `mdtable FILE` | format a file |
| `a \| b` | an escaped pipe stays in its cell |
| short |
```

After:

```markdown
| Command        | What it does                      |
| -------------- | --------------------------------- |
| `mdtable FILE` | format a file                     |
| `a \| b`       | an escaped pipe stays in its cell |
| short          |                                   |
```

Cells are padded by the width they take in a monospace terminal, not by their
number of characters, so CJK text and emoji line up. East Asian wide and
fullwidth characters count as two columns; combining marks and invisible
format characters (zero-width joiners, variation selectors) count as none.

Before:

```markdown
| City | Population |
|---|--:|
| 東京 | 14 million |
| Paris 🗼 | 2 million |
```

After:

```markdown
| City     | Population |
| -------- | ---------: |
| 東京     | 14 million |
| Paris 🗼 |  2 million |
```

## Fitting a width

With `--width N`, each table is fitted so that every one of its lines takes
at most `N` columns (counting a nested table's indent). The widest columns
are narrowed first, and a cell that no longer fits is cut and ends in `…`.
A cut never splits a wide character, an emoji sequence or a backslash
escape, so a row can end up a column or so short of `N`, and the columns stay
lined up. A table that already fits is left as it would be without
`--width`. Each column keeps room for its alignment row (three dashes plus
any colons), so a width too small for that is exceeded.

Input, `notes.md`:

```markdown
| City | Landmark | Note |
|---|---|---|
| 東京 | 東京スカイツリー | 🗼 634 m, the tallest tower in Japan |
| Paris | Tour Eiffel | 🎉 built for the 1889 World's Fair |
| 서울 | N서울타워 | 🌄 236 m up on Namsan |
```

Output of `python3 -m mdtable --width 40 notes.md`:

```markdown
| City  | Landmark    | Note          |
| ----- | ----------- | ------------- |
| 東京  | 東京スカイ… | 🗼 634 m, th… |
| Paris | Tour Eiffel | 🎉 built for… |
| 서울  | N서울타워   | 🌄 236 m up…  |
```

Add `--align` to set each column's alignment: one letter per column, `l`
(left), `r` (right) or `c` (centre), separated by commas. A column without a
letter is aligned left. The alignment row shows the result (`:--`, `--:`,
`:-:`), replacing whatever markers the table had, and it works with or
without `--width`.

Output of `python3 -m mdtable --width 40 --align l,c,r notes.md`:

```markdown
| City  |  Landmark   |          Note |
| :---- | :---------: | ------------: |
| 東京  | 東京スカイ… | 🗼 634 m, th… |
| Paris | Tour Eiffel | 🎉 built for… |
| 서울  |  N서울타워  |  🌄 236 m up… |
```

`--max-width N` instead caps each cell on its own: a cell, header included,
that takes more than `N` columns is cut to `N` columns, the last of them `…`;
a cell of `N` columns or fewer is left alone. As with `--width`, a wide
character, emoji sequence or backslash escape is never split, so a cut next
to one leaves the cell a column short. It works with `--width`, `--align`,
`--check` and `--write`; with `--width`, cells are capped first and the
table is then fitted.

Output of `python3 -m mdtable --max-width 10 notes.md`:

```markdown
| City  | Landmark   | Note       |
| ----- | ---------- | ---------- |
| 東京  | 東京スカ…  | 🗼 634 m,… |
| Paris | Tour Eiff… | 🎉 built … |
| 서울  | N서울타워  | 🌄 236 m … |
```

## Padding cells

`--pad N` sets how many spaces sit between each cell and the pipes on either
side; the default is 1. `N` may be 0 but not negative. The alignment row is
padded the same way, and `--check` compares against the same padding. With
`--width`, the padding counts toward the width, so wider padding leaves less
room for the cells.

Output of `python3 -m mdtable --pad 0 notes.md`:

```markdown
|City |Landmark        |Note                                |
|-----|----------------|------------------------------------|
|東京 |東京スカイツリー|🗼 634 m, the tallest tower in Japan|
|Paris|Tour Eiffel     |🎉 built for the 1889 World's Fair  |
|서울 |N서울타워       |🌄 236 m up on Namsan               |
```

## Limits

- Display width follows Unicode's East Asian Width property, as most
  terminals do. A character Unicode does not mark as wide (such as `❤`, even
  followed by an emoji variation selector) counts as one column, and an emoji sequence joined with zero-width joiners counts as
  each of its parts, so a terminal that draws these differently may not line
  them up.
- A table inside a block quote (lines starting with `>`) is left as it is,
  and `--check` does not report it.

## Tests

```sh
python3 -m unittest -v
python3 -m unittest tests.test_format
```

The tests need Python 3.10 or newer.

The tests also run every example above through the formatter and compare the
result with its "After" or "Output" block.

## Contributing

You need Python 3.10 or newer. Before sending a change, run the whole test
suite from the repository's root:

```sh
python3 -m unittest
```

`tests/test_readme.py` checks this README: it runs every "Before"/"After",
CSV, JSON, `--width`, `--align`, `--max-width` and `--pad` example through `mdtable` and fails if the output
differs from the block shown, and it checks that the README's own tables are
formatted. If you change how tables are formatted, update the examples to
match; if you add an example, use the same "Before:"/"After:" layout so it is
checked too.
