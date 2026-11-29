# Changelog

## 2026-11-29

### Added

- `--trim` strips every kind of leading and trailing whitespace, such as
  no-break and ideographic spaces, from each cell before measuring it;
  without it, only spaces and tabs are stripped, as before.
- `--pad N` puts `N` spaces on each side of every cell (default 1, the
  output so far; 0 allowed, negative rejected). `--width` counts them.
- `--min-width N` pads every column to at least `N` columns; wider columns
  are left alone. CJK text and emoji are measured by display width.
- `--max-width N` cuts every cell wider than `N` columns to `N` columns,
  ending in `…`; shorter cells are left alone. CJK text and emoji are
  measured by display width and never split.
- `--align l,r,c` sets each column's alignment, one letter per column
  (`l` left, `r` right, `c` center); columns without a letter are
  left-aligned.
- `from-csv --delimiter CHAR` reads fields separated by another single
  character, such as `;`. A quoted field may hold the delimiter.
- `--version` is documented, and the package version is now kept only in
  `mdtable/__init__.py`; `pyproject.toml` reads it from there.

## 2026-11-28

### Added

- `from-csv` and `from-json` turn CSV or JSON data into a new Markdown table
  and print it to stdout. A column whose cells are all numbers is
  right-aligned.
- `from-csv` reads TSV too: a `.tsv` file is detected, and `--from tsv`
  reads TSV from any file or stdin. A quoted field may hold a tab.
- `--width N` fits every table into `N` columns: the widest columns are
  narrowed first and a cell that no longer fits is cut and ends in `…`,
  keeping CJK text and emoji lined up. It works with `--check` and `--write`
  too.
- `check --fix` rewrites the Markdown files whose tables are not formatted,
  in place, instead of only reporting them. A pre-commit hook,
  `mdtable-check`, runs `mdtable check` on committed Markdown files.
