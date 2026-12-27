"""tools/install_rewrite.py (points the installed files at the installed Python and at the
right tool's folder) and doctor.py (the setup check).

Nothing here runs an installer or touches your home folder. The installer itself is
tested by tests/test_install_sandbox.sh.
"""

import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "skill" / "scripts"
REWRITE = REPO / "tools" / "install_rewrite.py"
sys.path[:0] = [str(SCRIPTS), str(REWRITE.parent)]

import doctor as setup_check  # noqa: E402
import install_rewrite  # noqa: E402
from install_rewrite import Layout, rewrite_markdown  # noqa: E402

NAME = "ai-search-report-card"
FETCH = "python3 ~/.claude/skills/ai-search-report-card/scripts/fetch_page.py"

CLAUDE = Layout("claude", "~/.claude", "bin/python3")
CODEX = Layout("codex", "~/.agents", "bin/python3")
CLAUDE_WIN = Layout("claude", "C:/Users/Jo Smith/.claude", "Scripts/python.exe")
CODEX_WIN = Layout("codex", "C:/Users/Jo Smith/.agents", "Scripts/python.exe")
CODEX_WIN_PLAIN = Layout("codex", "C:/Users/jo/.agents", "Scripts/python.exe")
ALL_LAYOUTS = [CLAUDE, CODEX, CLAUDE_WIN, CODEX_WIN, CODEX_WIN_PLAIN]

ONE_LINE_HEADER = "---\nname: x\nallowed-tools: Read, Bash\n---\n\nBody\n"
LIST_HEADER = "---\nname: x\nallowed-tools:\n  - Read\n  - Bash\ntags: [a]\n---\n\nBody\n"


def source_markdown():
    """Every Markdown file the installer ships, straight from this repo."""
    return sorted((REPO / "skill").glob("**/*.md"))


def build_tree(folder):
    """Lay the repo out the way the installer does, without running it."""
    base = Path(folder)
    shutil.copytree(REPO / "skill", base / "skills" / NAME, ignore=shutil.ignore_patterns("__pycache__"))
    return base


def run_rewrite(tree, layout):
    return subprocess.run(
        [sys.executable, str(REWRITE), "--target", layout.target,
         "--tree", str(tree), "--base", layout.base, "--venv-python", layout.venv_python],
        capture_output=True, text=True, encoding="utf-8")


class ClaudeTarget(unittest.TestCase):
    def test_script_command_gets_the_installed_python_and_nothing_else_changes(self):
        self.assertEqual(
            rewrite_markdown("Run `%s <url> verify`. Then read." % FETCH, CLAUDE),
            "Run `~/.claude/skills/ai-search-report-card/.venv/bin/python3 "
            "~/.claude/skills/ai-search-report-card/scripts/fetch_page.py <url> verify`. Then read.")

    def test_inline_snippets_get_the_installed_python(self):
        self.assertEqual(rewrite_markdown('  python3 -c "\nimport x', CLAUDE),
                         '  ~/.claude/skills/ai-search-report-card/.venv/bin/python3 -c "\nimport x')
        self.assertEqual(rewrite_markdown("python3 -m pip install x", CLAUDE),
                         "~/.claude/skills/ai-search-report-card/.venv/bin/python3 -m pip install x")

    def test_other_mentions_of_python_are_left_alone(self):
        for text in ("```python3\nx = 1\n```", "Use `python3`.", "/usr/bin/python3 -m venv x",
                     "~/.claude/skills/ai-search-report-card/.venv/bin/python3 -c 'x'", "mypython3 -c x"):
            self.assertEqual(rewrite_markdown(text, CLAUDE), text)

    def test_header_and_commands_are_kept(self):
        text = LIST_HEADER + "Run `/ai-search-report-card <url>`.\n"
        self.assertEqual(rewrite_markdown(text, CLAUDE), text)


class CodexTarget(unittest.TestCase):
    def test_paths_move_to_the_codex_folder(self):
        self.assertEqual(
            rewrite_markdown(FETCH + " <url>", CODEX),
            "~/.agents/skills/ai-search-report-card/.venv/bin/python3 ~/.agents/skills/ai-search-report-card/scripts/fetch_page.py <url>")

    def test_home_variable_form(self):
        self.assertEqual(rewrite_markdown('"$HOME/.claude/skills/ai-search-report-card/x"', CODEX),
                         '"$HOME/.agents/skills/ai-search-report-card/x"')
        self.assertEqual(rewrite_markdown('"${HOME}/.claude/skills/ai-search-report-card/x"', CODEX_WIN),
                         '"C:/Users/Jo Smith/.agents/skills/ai-search-report-card/x"')

    def test_commands_use_the_codex_form(self):
        for source, expected in (
            ("| `/ai-search-report-card <url>` | Make a report card |", "| `$ai-search-report-card <url>` | Make a report card |"),
            ("/ai-search-report-card https://example.com", "$ai-search-report-card https://example.com"),
            ("Run /ai-search-report-card.", "Run $ai-search-report-card."),
            ("(/ai-search-report-card x)", "($ai-search-report-card x)"),
        ):
            self.assertEqual(rewrite_markdown(source, CODEX), expected)

    def test_a_path_or_address_is_not_a_command(self):
        for text in ("`skills/ai-search-report-card/`", "https://example.com/ai-search-report-card page", "/ai-search-report-card/scripts",
                     "/ai-search-report-card-two", "/ai-search-report-card.md"):
            self.assertEqual(rewrite_markdown(text, CODEX), text)

    def test_a_line_that_names_both_forms_is_left_as_written(self):
        for text in ("Type `/ai-search-report-card <url>` (Codex: `$ai-search-report-card <url>`)", "Claude Code: `/ai-search-report-card <url>`"):
            self.assertEqual(rewrite_markdown(text, CODEX), text)

    def test_allowed_tools_is_removed_from_the_header_in_both_forms(self):
        self.assertEqual(rewrite_markdown(ONE_LINE_HEADER, CODEX), "---\nname: x\n---\n\nBody\n")
        self.assertEqual(rewrite_markdown(LIST_HEADER, CODEX),
                         "---\nname: x\ntags: [a]\n---\n\nBody\n")

    def test_body_text_about_allowed_tools_is_kept(self):
        text = "---\nname: x\n---\n\nBots are allowed.\nallowed-tools: this is prose\n  - kept\n---\n"
        self.assertEqual(rewrite_markdown(text, CODEX), text)


class PermissionPrompts(unittest.TestCase):
    """"allowed-tools" lets a tool run without asking. Only tools that read may be listed."""

    def test_no_skill_switches_off_the_prompts(self):
        seen = 0
        for path in sorted(REPO.rglob("SKILL.md")):
            head = path.read_text(encoding="utf-8").split("\n---", 1)[0]
            self.assertTrue(head.startswith("---"), path)
            seen += 1
            listed = head.partition("allowed-tools:")[2]
            for tool in ("Bash", "Write", "Edit", "PowerShell"):
                self.assertNotRegex(listed, r"\b%s\b" % tool, str(path))
        self.assertGreater(seen, 0)


class WindowsForm(unittest.TestCase):
    PY = '"C:/Users/Jo Smith/.claude/skills/ai-search-report-card/.venv/Scripts/python.exe"'

    def test_command_in_backticks_is_quoted_when_the_home_folder_has_a_space(self):
        self.assertEqual(
            rewrite_markdown("Run `%s <url> verify`." % FETCH, CLAUDE_WIN),
            'Run `%s "C:/Users/Jo Smith/.claude/skills/ai-search-report-card/scripts/fetch_page.py" <url> verify`.'
            % self.PY)

    def test_command_in_a_code_block_is_quoted(self):
        out = rewrite_markdown(
            "```bash\npandoc \\\n  --css ~/.claude/skills/ai-search-report-card/a.css \\\n```\n", CLAUDE_WIN)
        self.assertIn('  --css "C:/Users/Jo Smith/.claude/skills/ai-search-report-card/a.css" \\\n', out)

    def test_a_path_that_stands_alone_is_not_quoted(self):
        self.assertEqual(rewrite_markdown("Read `~/.claude/skills/ai-search-report-card/A.md` first.", CLAUDE_WIN),
                         "Read `C:/Users/Jo Smith/.claude/skills/ai-search-report-card/A.md` first.")

    def test_no_quotes_when_there_is_no_space(self):
        self.assertEqual(
            rewrite_markdown("```\n%s u\n```" % FETCH, CODEX_WIN_PLAIN),
            "```\nC:/Users/jo/.agents/skills/ai-search-report-card/.venv/Scripts/python.exe "
            "C:/Users/jo/.agents/skills/ai-search-report-card/scripts/fetch_page.py u\n```")

    def test_no_tilde_or_backslash_path_is_written(self):
        checked = 0
        for path in source_markdown():
            text = path.read_text(encoding="utf-8")
            if "~/.claude/skills/" not in text:
                continue
            checked += 1
            out = rewrite_markdown(text, CLAUDE_WIN)
            self.assertNotIn("~/.claude/skills/", out, str(path))
            self.assertNotIn("Smith\\", out, str(path))
        self.assertGreater(checked, 2)


class EveryShippedFile(unittest.TestCase):
    def test_rewriting_twice_gives_the_same_file(self):
        changed = 0
        for layout in ALL_LAYOUTS:
            for path in source_markdown():
                text = path.read_text(encoding="utf-8")
                once = rewrite_markdown(text, layout)
                changed += once != text
                self.assertEqual(rewrite_markdown(once, layout), once, "%s %s" % (layout, path))
        self.assertGreater(changed, 10)

    def test_line_endings_are_kept_and_do_not_change_the_result(self):
        checked = 0
        extra = [ONE_LINE_HEADER, LIST_HEADER, "```\n%s u\n```\n| `/ai-search-report-card` | x |\n" % FETCH]
        texts = [p.read_bytes().decode("utf-8") for p in source_markdown()] + extra
        for layout in ALL_LAYOUTS:
            for text in texts:
                unix = text.replace("\r\n", "\n")
                windows = unix.replace("\n", "\r\n")
                out_unix = rewrite_markdown(unix, layout)
                out_windows = rewrite_markdown(windows, layout)
                self.assertNotIn("\r", out_unix)
                self.assertNotRegex(out_windows, r"(?<!\r)\n")
                self.assertEqual(out_windows.replace("\r\n", "\n"), out_unix)
                checked += 1
        self.assertGreater(checked, 40)


class WholeTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.TemporaryDirectory(prefix="card rewrite ")
        cls.trees, cls.runs = {}, {}
        for layout in (CLAUDE, CODEX):
            tree = build_tree(Path(cls.shared.name) / layout.target)
            cls.runs[layout.target] = run_rewrite(tree, layout)
            cls.trees[layout.target] = tree

    @classmethod
    def tearDownClass(cls):
        cls.shared.cleanup()

    def setUp(self):
        for done in self.runs.values():
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.tmp = tempfile.TemporaryDirectory(prefix="card rewrite ")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_both_tools_get_the_same_skills_and_codex_has_no_path_to_the_other_tool(self):
        files = {target: {str(p.relative_to(tree)) for p in tree.rglob("*") if p.is_file()}
                 for target, tree in self.trees.items()}
        self.assertEqual(files["claude"], files["codex"])

        texts = 0
        for path in self.trees["codex"].rglob("*"):
            if path.is_file():
                texts += 1
                self.assertNotIn(b".claude", path.read_bytes(), str(path))
        self.assertGreater(texts, 15)

    def test_a_leftover_path_makes_the_codex_rewrite_fail(self):
        skill = self.folder / "t" / "skills" / NAME / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("Edit ~/.claude/settings.json\n", encoding="utf-8")
        done = run_rewrite(self.folder / "t", CODEX)
        self.assertEqual(done.returncode, 1)
        self.assertIn(NAME, done.stdout + done.stderr)

    def test_every_installed_path_named_in_the_codex_tree_exists(self):
        tree = self.trees["codex"]
        made_later = re.compile(r"\.venv/")
        seen = 0
        for path in tree.rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r"~/\.agents/([A-Za-z0-9_./-]+\.(?:md|py|json))", text):
                if made_later.search(name):
                    continue
                seen += 1
                self.assertTrue((tree / name).is_file(), "%s names %s" % (path, name))
        self.assertGreater(seen, 10)

    def test_files_keep_their_own_line_endings_on_disk(self):
        folder = self.folder / "t" / "skills" / NAME
        folder.mkdir(parents=True)
        (folder / "unix.md").write_bytes(b"/ai-search-report-card\nx\n")
        (folder / "windows.md").write_bytes(b"/ai-search-report-card\r\nx\r\n")
        self.assertEqual(run_rewrite(self.folder / "t", CODEX).returncode, 0)
        self.assertEqual((folder / "unix.md").read_bytes(), b"$ai-search-report-card\nx\n")
        self.assertEqual((folder / "windows.md").read_bytes(), b"$ai-search-report-card\r\nx\r\n")

    def test_an_empty_tree_is_an_error_not_a_success(self):
        (self.folder / "empty").mkdir()
        self.assertNotEqual(run_rewrite(self.folder / "empty", CODEX).returncode, 0)

    def test_shebangs_are_pinned_only_when_the_path_has_no_space(self):
        folder = self.folder / "t" / "skills" / NAME / "scripts"
        folder.mkdir(parents=True)
        (folder.parent / "SKILL.md").write_text("x\n", encoding="utf-8")
        script = folder / "a.py"
        for python, first in (("/opt/card/bin/python3", b"#!/opt/card/bin/python3\n"),
                              ("/opt/my card/bin/python3", b"#!/usr/bin/env python3\n")):
            script.write_bytes(b"#!/usr/bin/env python3\nprint(1)\n")
            install_rewrite.pin_shebangs(self.folder / "t", python)
            self.assertEqual(script.read_bytes(), first + b"print(1)\n")


class Doctor(unittest.TestCase):
    """Runs the doctor from an installed-looking tree, with this Python."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="card doctor ")
        cls.tree = build_tree(Path(cls.tmp.name) / "tree")
        cls.root = cls.tree / "skills" / NAME

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def doctor(self):
        done = subprocess.run(
            [sys.executable, str(self.root / "scripts" / "doctor.py")],
            capture_output=True, text=True, encoding="utf-8", cwd=self.tmp.name,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        return done.returncode, done.stdout + done.stderr

    def hide(self, path):
        """Take a file away for one test and put it back afterwards."""
        kept = path.read_bytes()
        self.addCleanup(path.write_bytes, kept)
        path.unlink()

    def test_full_install_passes_and_leaves_nothing_behind(self):
        before = sorted(p for p in Path(self.tmp.name).rglob("*"))
        code, out = self.doctor()
        self.assertEqual(code, 0, out)
        self.assertIn("Everything needed is in place", out)
        self.assertIn("test report", out.lower())
        self.assertEqual(sorted(p for p in Path(self.tmp.name).rglob("*")), before)

    def check(self, name):
        """Run one check of the installed copy in this process: (failed, output)."""
        spec = importlib.util.spec_from_file_location(
            "installed_doctor", self.root / "scripts" / "doctor.py")
        doctor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(doctor)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            getattr(doctor, name)()
        return bool(doctor.problems), out.getvalue()

    def test_a_deleted_script_is_named(self):
        self.hide(self.root / "scripts" / "advice_check.py")
        failed, out = self.check("check_files")
        self.assertTrue(failed, out)
        self.assertIn("advice_check.py", out)

    def test_a_deleted_file_from_the_install_record_is_named(self):
        manifest = self.root / ".install-manifest"
        self.addCleanup(manifest.unlink)
        listed = "# x\nfile\t1\t1\tskills/ai-search-report-card/SKILL.md\n"
        manifest.write_text(listed, encoding="utf-8")
        self.assertEqual(self.check("check_files"), (False, "OK       All 1 installed files\n"))
        manifest.write_text(listed + "file\t1\t1\tskills/ai-search-report-card/gone.md\n", encoding="utf-8")
        failed, out = self.check("check_files")
        self.assertTrue(failed, out)
        self.assertIn("gone.md", out)
        self.assertNotIn("ai-search-report-card/SKILL.md", out)

    def test_a_damaged_sample_fails_the_test_report(self):
        sample = self.root / "samples" / "sample-data.json"
        self.addCleanup(sample.write_bytes, sample.read_bytes())
        sample.write_text("{ not json", encoding="utf-8")
        failed, out = self.check("check_test_report")
        self.assertTrue(failed, out)
        self.assertRegex(out, r"MISSING.*test report")

    def test_a_missing_package_is_named_with_the_fix(self):
        with mock.patch.dict(sys.modules, {"lxml": None}):  # None makes the import fail
            failed, out = self.check("check_packages")
        self.assertTrue(failed, out)
        self.assertIn("lxml", out)
        self.assertIn("installer", out)

    def test_a_path_into_another_tools_folder_is_named(self):
        self.assertFalse(self.check("check_paths")[0])
        skill = self.tree / "skills" / NAME / "SKILL.md"
        self.addCleanup(skill.write_bytes, skill.read_bytes())
        with open(skill, "a", encoding="utf-8") as handle:
            handle.write("\nRead `~/.agents/skills/ai-search-report-card/x.md`\n")
        failed, out = self.check("check_paths")
        self.assertTrue(failed, out)
        self.assertIn(NAME, out)

    def test_foreign_paths_finder_checks_both_directions(self):
        find = setup_check.foreign_paths
        self.assertTrue(find("see ~/.claude/skills/ai-search-report-card/x", "codex"))
        self.assertTrue(find("see C:/Users/Jo Smith/.agents/skills/ai-search-report-card/x", "claude"))
        self.assertFalse(find("see ~/.agents/skills/ai-search-report-card/x", "codex"))
        self.assertFalse(find("see ~/.claude/skills/ai-search-report-card/x", "claude"))


if __name__ == "__main__":
    unittest.main()
