"""Tests for the plus-quality-bar extension. Run: python -m unittest discover tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "extensions", "plus-quality-bar", "scripts", "quality.py")
PASS, FAIL = f'"{sys.executable}" -c "pass"', f'"{sys.executable}" -c "print(\'boom\'); raise SystemExit(3)"'
TEST = "test('adds', () => {\n  expect(add(1, 2)).toBe(3);\n  expect(add(0, 0)).toBe(0);\n});\n"


class ProjectCase(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="quality bar "))
        self.addCleanup(self.clean)
        self.git("init", "-q")
        self.write("src/add.js", "export const add = (a, b) => a + b;\n")
        self.write("tests/add.test.js", TEST)
        self.commit()

    def clean(self):
        def writable(func, path, _):  # git marks its objects read-only on Windows
            os.chmod(path, 0o700)
            func(path)
        shutil.rmtree(self.root, onerror=writable)

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false", *args],
                       cwd=self.root, check=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def bar(self, **bar):
        self.write(".specify/memory/quality-bar.json", json.dumps(bar))

    def run_(self, command, code=None, stdin="{}"):
        r = subprocess.run([sys.executable, SCRIPT, command], input=stdin, cwd=self.root, capture_output=True,
                           encoding="utf-8", env=dict(os.environ, QUALITY_BAR_ROOT=self.root))
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr


class RuleTests(ProjectCase):
    def test_catches_each_way_of_lowering_the_bar(self):
        self.write("tests/old.test.js", TEST)
        self.commit()
        self.run_("start", 0)
        self.write("src/a.ts", "ok();\n// @ts-ignore\nbad();\n")
        self.write("src/b.js", "try { x(); } catch (e) {\n}\n// TODO finish\n")
        self.write("src/c.py", "try:\n    x()\nexcept Exception:\n    pass\n")
        self.write("tests/add.test.js", "test.skip('adds', () => {\n  expect(add(1, 2)).toBe(3);\n});\n")
        os.remove(os.path.join(self.root, "tests", "old.test.js"))
        out = self.run_("check", 1)
        for expected in ("[silenced-checker] src/a.ts:2", "[unfinished-work] src/b.js:1", "[unfinished-work] src/b.js:3",
                         "[unfinished-work] src/c.py:3", "[skipped-test] tests/add.test.js:1",
                         "[fewer-assertions] tests/add.test.js", "[deleted-test] tests/old.test.js", "7 new problem(s)"):
            self.assertIn(expected, out)

    def test_leaves_harmless_changes_alone(self):
        self.run_("start", 0)
        self.git("mv", "tests/add.test.js", "tests/sum.test.js")
        self.write("tests/sum.test.js", TEST.replace("toBe(3)", "toEqual(3)"))
        self.write("README.md", "TODO: write docs\n")
        self.write("specs/001/tasks.md", "- [ ] T001 TODO\n")
        self.write("src/todo.js", "export const todoList = ['skip', 'only'];\nlist.only(1);\n")
        self.assertIn("no new problems", self.run_("check", 0))

    def test_counts_only_new_problems_and_still_sees_committed_ones(self):
        self.write("src/old.js", "// TODO old\n")
        self.run_("start", 0)
        self.assertIn("no new problems", self.run_("check", 0))
        self.write("src/new.js", "// TODO new\n")
        self.commit()
        out = self.run_("check", 1)
        self.assertIn("src/new.js", out)
        self.assertNotIn("src/old.js", out)

    def test_never_prints_the_offending_text(self):
        self.run_("start", 0)
        self.write("src/k.js", "const key = 'hunter2'; // eslint-disable-line\n")
        self.assertNotIn("hunter2", self.run_("check", 1))
        with open(os.path.join(self.root, ".specify", "quality-bar", "state.json"), encoding="utf-8") as f:
            self.assertNotIn("hunter2", f.read())


class RepositoryTests(ProjectCase):
    def test_works_before_the_first_commit(self):
        self.clean()
        os.makedirs(self.root)
        self.git("init", "-q")
        self.write("src/a.js", "ok();\n")
        self.run_("start", 0)
        self.write("src/b.js", "// FIXME\n")
        self.assertIn("src/b.js:1", self.run_("check", 1))

    def test_skips_a_folder_without_git(self):
        self.clean()
        os.makedirs(self.root)
        self.assertIn("skipped", self.run_("start", 0))
        self.run_("hook", 0)

    def test_state_is_not_committed(self):
        self.run_("start", 0)
        self.git("add", "-A")
        out = subprocess.run(["git", "ls-files", ".specify"], cwd=self.root, capture_output=True, text=True).stdout
        self.assertEqual(out, "")


class BarTests(ProjectCase):
    LINT = {"name": "lint", "command": PASS}

    def test_a_lowered_bar_is_reported_and_the_agreed_check_still_runs(self):
        self.bar(checks=[{"name": "lint", "command": f'"{sys.executable}" lint.py'}])
        self.write("lint.py", "pass\n")
        self.run_("start", 0)
        self.write("lint.py", "raise SystemExit(1)\n")
        self.bar(mode="warn", checks=[self.LINT], exceptions=[
            {"rule": "x", "file": "y", "reason": "z", "expires": "2999-01-01"}])
        out = self.run_("check", 1)
        for expected in ("check lint was changed", "exception added", "block to warn", "[check lint] failed"):
            self.assertIn(expected, out)
        self.bar(checks=[{"name": "lint", "command": f'"{sys.executable}" lint.py'}, {"name": "more", "command": PASS}])
        self.write("lint.py", "pass\n")
        self.assertIn("no new problems", self.run_("check", 0))  # raising the bar is fine

    def test_patterns_and_exceptions(self):
        pattern = {"name": "raw-color", "pattern": "#[0-9a-f]{6}", "files": "src/**/*.css", "message": "use a token"}
        self.bar(patterns=[pattern], exceptions=[
            {"rule": "raw-color", "file": "src/live.css", "reason": "r", "expires": "2999-01-01"},
            {"rule": "raw-color", "file": "src/expired.css", "reason": "r", "expires": "2020-01-01"}])
        self.run_("start", 0)
        for name in ("src/live.css", "src/expired.css", "src/deep/x.css", "src/x.js"):
            self.write(name, "a { color: #ffffff }\n")
        out = self.run_("check", 1)
        self.assertIn("2 new problem(s)", out)
        self.assertIn("src/expired.css:1: use a token", out)
        self.assertIn("src/deep/x.css:1", out)

    def test_a_check_that_already_failed_is_named_but_does_not_count(self):
        self.bar(checks=[{"name": "unit", "command": FAIL}])
        self.assertIn("already failing", self.run_("start", 0))
        self.assertIn("unit: was already failing before this run. This is not a pass", self.run_("check", 0))

    def test_a_slow_check_is_stopped_and_is_not_a_pass(self):
        self.bar(max_seconds=2, checks=[{"name": "slow", "command": f'"{sys.executable}" -c "import time; time.sleep(60)"'}])
        began = time.monotonic()
        self.run_("start", 0)
        self.assertIn("slow: timed out. This is not a pass", self.run_("check", 0))
        self.assertLess(time.monotonic() - began, 20)

    def test_refuses_a_broken_bar(self):
        self.write(".specify/memory/quality-bar.json", "{ nope")
        self.assertIn("not valid JSON", self.run_("start", 1))
        self.bar(patterns=[{"name": "a", "pattern": "(", "message": "m"}])
        self.assertIn("not a valid regular expression", self.run_("start", 1))


class WatchTests(ProjectCase):
    def test_hook_blocks_once_then_lets_go(self):
        self.assertEqual(self.run_("hook", 0), "")  # no watch: silent
        self.run_("start", 0)
        self.assertEqual(self.run_("hook", 0), "")
        self.write("src/a.js", "// TODO\n")
        self.assertIn("src/a.js:1", self.run_("hook", 2))
        self.assertEqual(self.run_("hook", 0, stdin='{"stop_hook_active": true}'), "")

    def test_hook_does_not_block_in_warn_mode(self):
        self.bar(mode="warn")
        self.run_("start", 0)
        self.write("src/a.js", "// TODO\n")
        self.assertIn("src/a.js:1", self.run_("hook", 1))

    def test_hook_does_not_repeat_checks_on_an_unchanged_tree(self):
        log = os.path.join(self.root, ".specify", "runs.txt").replace("\\", "/")
        self.write("count.py", f"open({log!r}, 'a').write('x')\n")
        self.bar(checks=[{"name": "count", "command": f'"{sys.executable}" count.py'}])
        self.write(".gitignore", ".specify/runs.txt\n")
        self.run_("start", 0)
        for _ in range(3):
            self.run_("hook", 0)
        with open(log, encoding="utf-8") as f:
            self.assertEqual(f.read(), "xx")  # start, then one hook

    def test_finish_ends_the_watch_only_when_clean_and_start_does_not_forgive(self):
        self.run_("start", 0)
        self.write("src/a.js", "// TODO\n")
        self.run_("finish", 1)
        self.assertIn("already watching", self.run_("start", 0))
        self.assertIn("src/a.js", self.run_("finish", 1))
        self.write("src/a.js", "done();\n")
        self.run_("finish", 0)
        self.assertIn("no watch is on", self.run_("check", 0))

    def test_accept_and_off(self):
        self.run_("start", 0)
        self.write("src/a.js", "// TODO\n")
        self.run_("accept", 0)
        self.assertIn("no new problems", self.run_("check", 0))
        self.run_("off", 0)
        self.assertIn("Watch: off", self.run_("status", 0))


if __name__ == "__main__":
    unittest.main()
