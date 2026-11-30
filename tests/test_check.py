import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from .test_cli import MESSY, ROOT, TIDY

FIXTURES = os.path.join(ROOT, "tests", "fixtures", "check")
CLEAN = os.path.join(FIXTURES, "clean")
BAD = os.path.join(FIXTURES, "bad")


def run(*args, cwd=ROOT):
    env = {**os.environ, "PYTHONPATH": ROOT}
    return subprocess.run(
        [sys.executable, "-m", "mdtable", *args],
        capture_output=True,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
    )


def lines(output):
    return output.decode().splitlines()


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


class CheckTest(unittest.TestCase):
    """`mdtable check PATH...` on the fixture tree under tests/fixtures/check."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def test_clean_tree_exits_0(self):
        # The clean tree also holds a bad table in notes.txt and in
        # .hidden/draft.md: a walk skips both.
        result = run("check", CLEAN)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"")

    def test_bad_tree_exits_1_and_names_each_bad_file(self):
        result = run("check", BAD)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            lines(result.stdout),
            [os.path.join(BAD, "later.md"), os.path.join(BAD, "sub", "broken.md")],
        )
        self.assertNotIn(b"stale.md", result.stdout)
        self.assertNotIn(b"ok.md", result.stdout)

    def test_hidden_directory_named_directly_is_checked(self):
        hidden = os.path.join(CLEAN, ".hidden")
        result = run("check", hidden)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(lines(result.stdout), [os.path.join(hidden, "draft.md")])

    def test_json_clean_tree_has_no_diagnostics(self):
        result = run("check", "--format", "json", CLEAN)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    def test_json_bad_tree_reports_each_unformatted_table(self):
        result = run("check", "--format", "json", BAD)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(
            [json.loads(line) for line in lines(result.stdout)],
            [
                {
                    "path": path,
                    "line": 3,
                    "rule": "table-format",
                    "message": "Table is not formatted",
                }
                for path in (os.path.join(BAD, "later.md"), os.path.join(BAD, "sub", "broken.md"))
            ],
        )

    def test_json_reports_multiple_tables_in_one_file(self):
        self.write("two.md", MESSY + b"\r\n" + TIDY + b"\r\n" + MESSY)
        result = run("check", "--format", "json", "two.md", cwd=self.directory)
        self.assertEqual(result.returncode, 1, result.stderr)
        diagnostics = [json.loads(line) for line in lines(result.stdout)]
        self.assertEqual([item["path"] for item in diagnostics], ["two.md", "two.md"])
        self.assertEqual(
            [item["line"] for item in diagnostics],
            [3, 5 + MESSY.count(b"\n") + TIDY.count(b"\n")],
        )

    def test_json_keeps_path_errors_on_stderr(self):
        absent = os.path.join(self.directory, "absent.md")
        result = run("check", "--format", "json", absent, BAD)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"absent.md", result.stderr)
        self.assertEqual(len([json.loads(line) for line in lines(result.stdout)]), 2)

    def test_json_and_fix_are_mutually_exclusive(self):
        result = run("check", "--format", "json", "--fix", BAD)
        self.assertEqual((result.returncode, result.stdout), (2, b""))

    def test_hidden_file_named_directly_is_checked(self):
        hidden = os.path.join(CLEAN, ".hidden", "draft.md")
        result = run("check", hidden)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(lines(result.stdout), [hidden])

    def test_non_markdown_file_named_directly_is_checked(self):
        notes = os.path.join(CLEAN, "notes.txt")
        result = run("check", notes)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(lines(result.stdout), [notes])

    def test_missing_path_exits_2(self):
        absent = os.path.join(self.directory, "absent.md")
        result = run("check", absent)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"absent.md", result.stderr)

    def test_missing_path_and_bad_file_exits_2_and_names_the_bad_file(self):
        absent = os.path.join(self.directory, "absent.md")
        result = run("check", absent, BAD)
        self.assertEqual(result.returncode, 2)
        self.assertIn(os.path.join(BAD, "sub", "broken.md"), lines(result.stdout))
        self.assertIn(b"absent.md", result.stderr)

    def test_no_path_is_a_usage_error(self):
        self.assertEqual(run("check").returncode, 2)

    def test_fix_rewrites_then_check_passes_and_second_fix_changes_nothing(self):
        tree = os.path.join(self.directory, "bad")
        shutil.copytree(BAD, tree)
        broken = os.path.join(tree, "sub", "broken.md")
        later = os.path.join(tree, "later.md")

        result = run("check", "--fix", tree)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(lines(result.stdout), [later, broken])
        self.assertEqual(read(broken), TIDY)
        self.assertEqual(read(later), TIDY)
        # A file in a hidden directory is not touched by a walk.
        self.assertEqual(read(os.path.join(tree, ".cache", "stale.md")), MESSY)

        result = run("check", tree)
        self.assertEqual((result.returncode, result.stdout), (0, b""))

        before = {
            os.path.join(top, name): read(os.path.join(top, name))
            for top, _, names in os.walk(tree)
            for name in names
        }
        result = run("check", "--fix", tree)
        self.assertEqual((result.returncode, result.stdout), (0, b""))
        after = {
            os.path.join(top, name): read(os.path.join(top, name))
            for top, _, names in os.walk(tree)
            for name in names
        }
        self.assertEqual(after, before)

    def test_fix_reports_a_missing_path(self):
        absent = os.path.join(self.directory, "absent.md")
        result = run("check", "--fix", absent)
        self.assertEqual(result.returncode, 2)

    def write(self, name, data):
        with open(os.path.join(self.directory, name), "wb") as handle:
            handle.write(data)

    def test_dash_file_after_double_dash_is_checked(self):
        self.write("-draft.md", MESSY)
        result = run("check", "--", "-draft.md", cwd=self.directory)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(lines(result.stdout), ["-draft.md"])

    def test_dash_file_after_double_dash_is_fixed(self):
        self.write("-draft.md", MESSY)
        result = run("check", "--fix", "--", "-draft.md", cwd=self.directory)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(lines(result.stdout), ["-draft.md"])
        self.assertEqual(read(os.path.join(self.directory, "-draft.md")), TIDY)

    def test_a_file_named_check_is_still_a_file(self):
        self.write("check", MESSY)
        for arguments in (["./check"], ["--", "check"]):
            with self.subTest(arguments=arguments):
                result = run(*arguments, cwd=self.directory)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, TIDY)

    def test_old_check_flag_is_unchanged(self):
        result = run("--check", os.path.join(BAD, "sub", "broken.md"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"is not formatted", result.stderr)


class HookTest(unittest.TestCase):
    """The pre-commit hook entry and the command it calls."""

    def test_hook_runs_mdtable_check_on_markdown(self):
        with open(os.path.join(ROOT, ".pre-commit-hooks.yaml"), encoding="utf-8") as handle:
            hook = handle.read()
        # Each entry ends in "--" so a staged file whose name starts with "-"
        # is still read as a path.
        hooks = hook.split("- id: ")[1:]
        self.assertEqual(
            [h.splitlines()[0] for h in hooks], ["mdtable-check", "mdtable-fix"]
        )
        check, fix = hooks
        self.assertIn("  entry: mdtable check --\n", check)
        self.assertIn("  entry: mdtable check --fix --\n", fix)
        for entry in hooks:
            self.assertIn("  language: python\n", entry)
            self.assertIn("  types: [markdown]\n", entry)

    def test_package_provides_the_mdtable_command(self):
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as handle:
            project = handle.read()
        self.assertIn('[project.scripts]\nmdtable = "mdtable.cli:main"\n', project)

    def test_console_entry_point_checks_files_given_by_the_hook(self):
        # pre-commit appends the staged file names to the entry; the console
        # script calls main() and exits with its result.
        code = "import sys; from mdtable.cli import main; sys.exit(main())"
        env = {**os.environ, "PYTHONPATH": ROOT}
        broken = os.path.join(BAD, "sub", "broken.md")
        ok = os.path.join(BAD, "ok.md")
        result = subprocess.run(
            [sys.executable, "-c", code, "check", ok, broken],
            capture_output=True,
            env=env,
            stdin=subprocess.DEVNULL,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(lines(result.stdout), [broken])


if __name__ == "__main__":
    unittest.main()
