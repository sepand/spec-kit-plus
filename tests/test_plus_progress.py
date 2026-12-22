"""Tests for the plus-progress extension. Run: python -m unittest discover tests"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extensions", "plus-progress")
TASKS = """# Tasks: Demo

## Phase 1: Setup

- [x] T001 Create the project in src/app.py
- [ ] T002 [P] Add config in src/config.py

## Phase 2: User Story 1 - Greet (Priority: P1) MVP

**Goal**: Say hello

### Tests for User Story 1

- [ ] T003 [P] [US1] Greeting test in tests/test_app.py

## Phase 3: Convergence

- [ ] T1004 Close the gap per FR-001 (missing)
"""


class ProjectCase(unittest.TestCase):
    def setUp(self):
        # realpath: Windows and macOS temp folders can be aliases of the real path
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="plus progress "))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.ext = self.path(".specify/extensions/plus-progress")
        shutil.copytree(SOURCE, self.ext)
        self.write("specs/001-demo/tasks.md", TASKS)
        self.write(".specify/feature.json", json.dumps({"feature_directory": "specs/001-demo"}))
        self.registry(True)

    def path(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def write(self, rel, text):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as f:
            return f.read()

    def registry(self, enabled):
        self.write(".specify/extensions/.registry", json.dumps({"extensions": {"plus-progress": {"enabled": enabled}}}))

    def cli(self, command, code=0):
        r = subprocess.run([sys.executable, os.path.join(self.ext, "scripts", "python", "progress.py"), command],
                           cwd=self.root, capture_output=True, encoding="utf-8")
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout

    def hook(self, payload):
        r = subprocess.run([sys.executable, self.path(".specify/progress/launch.py")], cwd=self.root,
                           input=json.dumps(payload).encode(), capture_output=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def status(self):
        s = self.read(".specify/progress/data/status.js")
        return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


class RecordingTests(ProjectCase):
    def test_records_task_completion_including_four_digit_ids(self):
        self.cli("start")
        self.write("specs/001-demo/tasks.md", TASKS.replace("[ ] T002", "[X] T002").replace("[ ] T1004", "[X] T1004"))
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {"file_path": "x"}})
        d = self.status()
        self.assertEqual([t["id"] for t in d["tasks"] if t["done"]], ["T001", "T002", "T1004"])
        self.assertIsNone(d["completions"]["T001"])  # done before monitoring: no invented time
        self.assertTrue(d["completions"]["T1004"])
        self.assertIn("overall  : 3/4 (75%)", self.cli("status"))

    def test_records_a_failed_command(self):
        self.cli("start")
        self.hook({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
                   "tool_input": {"command": "pytest -q"}, "error": "Exit code 1\n2 failed, 5 passed in 0.1s"})
        d = self.status()
        self.assertEqual((d["commands"]["test"]["status"], d["commands"]["test"]["summary"]), ("fail", "5 passed, 2 failed"))
        self.assertEqual(len(d["failures"]), 1)

    def test_a_new_feature_archives_the_old_history(self):
        self.cli("start")
        self.write("specs/002-next/tasks.md", TASKS)
        self.write(".specify/feature.json", json.dumps({"feature_directory": "specs/002-next"}))
        self.hook({"hook_event_name": "Stop"})
        self.assertEqual(self.status()["feature"]["tasks_path"].replace("\\", "/"), "specs/002-next/tasks.md")
        self.assertTrue(os.listdir(self.path(".specify/progress/data/archive"))[0].startswith("001-demo-"))

    def test_moving_the_project_folder_keeps_the_history(self):
        self.cli("start")
        self.addCleanup(shutil.rmtree, self.root + " moved", ignore_errors=True)
        os.rename(self.root, self.root + " moved")
        self.root += " moved"
        self.hook({"hook_event_name": "Stop"})
        self.assertFalse(os.path.exists(self.path(".specify/progress/data/archive")))
        self.assertEqual(len(self.status()["runs"]), 1)

    def test_project_without_specs_reports_no_tasks(self):
        shutil.rmtree(self.path("specs"))
        os.remove(self.path(".specify/feature.json"))
        self.assertIn("tasks.md not found", self.cli("start"))
        self.assertFalse(os.path.exists(self.path(".specify/progress/data/hook-errors.log")))

    def test_reset_archives_history(self):
        self.cli("start")
        self.cli("reset")
        self.assertEqual(self.status()["runs"], [])
        self.assertTrue(os.listdir(self.path(".specify/progress/data/archive"))[0].startswith("reset-"))


class LifecycleTests(ProjectCase):
    def test_does_nothing_when_disabled(self):
        self.cli("start")
        before = self.status()
        self.registry(False)
        self.hook({"hook_event_name": "Stop"})
        self.assertEqual(self.status(), before)

    def test_does_nothing_after_the_extension_is_removed(self):
        self.cli("start")
        shutil.rmtree(self.ext)
        self.hook({"hook_event_name": "Stop"})

    def test_leaves_no_generated_files_in_the_extension_folder(self):
        def files():
            return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.ext) for f in fs)
        before = files()
        self.cli("start")
        self.assertEqual(files(), before)


class SettingsTests(ProjectCase):
    LOCAL, SHARED = ".claude/settings.local.json", ".claude/settings.json"
    THEIRS = {"permissions": {"allow": ["Bash(ls)"]},
              "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "their-hook é"}]}], "PreToolUse": []}}

    def test_install_twice_then_uninstall_restores_the_users_settings(self):
        self.write(self.LOCAL, json.dumps(self.THEIRS, ensure_ascii=False))
        self.assertIn("Installed", self.cli("ensure"))
        first = self.read(self.LOCAL)
        self.assertIn("Already installed", self.cli("ensure"))
        self.assertEqual(self.read(self.LOCAL), first)
        self.assertEqual(len(json.loads(first)["hooks"]["Stop"]), 2)
        self.cli("uninstall")
        self.assertEqual(json.loads(self.read(self.LOCAL)), self.THEIRS)

    def test_replaces_hooks_of_the_loose_file_version(self):
        old = {"type": "command", "command": '"python" "C:/p/.specify/progress/hook.py"'}
        theirs = {"type": "command", "command": "their-hook"}
        self.write(self.SHARED, json.dumps({"hooks": {"Stop": [{"hooks": [old, theirs]}], "PostToolUse": [{"hooks": [old]}]}}))
        self.assertIn("Removed the old progress hooks", self.cli("ensure"))
        self.assertEqual(json.loads(self.read(self.SHARED)), {"hooks": {"Stop": [{"hooks": [theirs]}]}})

    def test_refuses_to_touch_invalid_settings(self):
        self.write(self.LOCAL, "{ not json")
        self.assertIn("ERROR", self.cli("start", code=1))
        self.assertEqual(self.read(self.LOCAL), "{ not json")


class ClassifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, tmp, ignore_errors=True)
        target = os.path.join(tmp, ".specify", "hook.py")
        os.makedirs(os.path.dirname(target))
        shutil.copyfile(os.path.join(SOURCE, "scripts", "python", "hook.py"), target)
        spec = importlib.util.spec_from_file_location("hook_under_test", target)
        cls.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hook)

    def test_commands(self):
        for command, kind in {
            "npx vitest run": "test", "npm test": "test", "npm run test:e2e": "e2e", "npx playwright test": "e2e",
            "npx playwright install": None, "cd api && pytest -q": "test", "FOO=1 pytest": "test",
            "python -m pytest": "test", "uv run pytest": "test", "pip install pytest": "install",
            "cargo test": "test", "go test ./...": "test", "dotnet test": "test", "./gradlew clean test": "test",
            "npm run typecheck": "typecheck", "mypy src": "typecheck", "npx eslint .": "lint", "ruff check .": "lint",
            "npm run build": "build", "cargo build": "build", "npm ci": "install", "git status": None,
            "echo 'npm test'": None, "cat pytest.ini": None, "cat <<EOF\nnpm test\nEOF": None,
        }.items():
            with self.subTest(command=command):
                self.assertEqual(self.hook.classify_command(command), kind)

    def test_summaries(self):
        for text, expected in {
            "==== 5 passed in 0.12s ====": ("pass", "5 passed"),
            "==== 2 failed, 5 passed, 1 error in 1s ====": ("fail", "5 passed, 3 failed"),
            "test result: FAILED. 3 passed; 1 failed; 0 ignored": ("fail", "3 passed, 1 failed"),
            "Passed!  - Failed:     0, Passed:     7, Skipped:     0": ("pass", "7 passed"),
            "      Tests  1 failed | 9 passed (10)": ("fail", "9 passed, 1 failed"),
        }.items():
            with self.subTest(text=text):
                self.assertEqual(self.hook.summarise("test", text, False, 0), expected)


if __name__ == "__main__":
    unittest.main()
