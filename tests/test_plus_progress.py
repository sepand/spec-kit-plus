"""Tests for the plus-progress extension. Run: python -m unittest discover tests"""
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extensions", "speckit-progress")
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
        with socket.socket() as s:  # a free port: never the user's own dashboard
            s.bind(("127.0.0.1", 0))
            self.env = dict(os.environ, SPECKIT_PROGRESS_PORT=str(s.getsockname()[1]),
                            SPECKIT_PROGRESS_NO_OPEN="1")  # start_and_open() is the exception

    def script(self):
        return os.path.join(self.ext, "scripts", "python", "progress.py")

    def serve(self):
        p = subprocess.Popen([sys.executable, self.script(), "serve"], cwd=self.root, env=self.env,
                             stdout=subprocess.PIPE, encoding="utf-8")
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        while (line := p.stdout.readline()) and "Serving" not in line:
            pass
        self.assertIn("Serving", line)
        return "http://localhost:" + self.env["SPECKIT_PROGRESS_PORT"]

    @staticmethod
    def stop(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass  # it stopped by itself: the port was taken

    def start_and_open(self):
        """Run start for real, but print what it would open and which server it starts."""
        code = """if True:
            import runpy, subprocess, sys, webbrowser
            webbrowser.open = lambda url: print("OPENED", url)
            class Popen(subprocess.Popen):
                def __init__(self, args, *a, **k):
                    super().__init__(args, *a, **k)
                    if args[-1] == "serve":
                        print("SERVER", self.pid, args[1])
            subprocess.Popen = Popen
            sys.argv = [sys.argv[1], "start"]
            runpy.run_path(sys.argv[0], run_name="__main__")
        """
        env = {k: v for k, v in self.env.items() if k != "SPECKIT_PROGRESS_NO_OPEN"}
        r = subprocess.run([sys.executable, "-c", code, self.script()], cwd=self.root, env=env,
                           capture_output=True, encoding="utf-8", timeout=60)
        for pid in re.findall(r"^SERVER (\d+)", r.stdout, re.M):
            self.addCleanup(self.stop, int(pid))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def get(self, url):
        with urllib.request.urlopen(url.replace("localhost", "127.0.0.1"), timeout=10) as r:
            return r.read().decode("utf-8")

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
        r = subprocess.run([sys.executable, self.script(), command],
                           cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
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


    def test_an_event_that_finds_the_lock_taken_is_counted_by_the_next_hook(self):
        self.cli("start")
        self.write(".specify/progress/data/.lock", "")
        event = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "pytest"},
                 "tool_response": "5 passed in 0.1s"}
        self.hook({**event, "tool_use_id": "a"})
        self.assertEqual(self.status()["tool_counts"], {})
        os.remove(self.path(".specify/progress/data/.lock"))
        self.hook({**event, "tool_use_id": "b"})
        self.assertEqual(self.status()["tool_counts"], {"Bash": 2})
        self.assertEqual(os.listdir(self.path(".specify/progress/data/deferred")), [])


class WorktreeTests(ProjectCase):
    """The Claude desktop app runs the main checkout's hooks for a session in a worktree."""

    def setUp(self):
        super().setUp()
        self.main = self.root
        self.tree = os.path.join(self.main, ".claude", "worktrees", "feature one")
        self.git("init", "-q")
        self.write(".gitignore", ".claude/\n.specify/progress/\n")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "first")
        self.git("worktree", "add", "-q", "-b", "feature", self.tree)
        self.addCleanup(self.use, self.main)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.main, check=True, capture_output=True)

    def use(self, root):
        self.root, self.ext = root, os.path.join(root, ".specify", "extensions", "plus-progress")

    def start_both(self):
        self.cli("start")
        self.use(self.tree)
        out = self.cli("start")
        self.use(self.main)
        return out

    def test_the_main_checkouts_hook_records_in_the_worktree_the_session_is_in(self):
        self.start_both()
        nested = os.path.join(self.tree, "vendor", "lib")
        os.makedirs(os.path.join(nested, ".git"))
        before = self.status()
        self.use(self.tree)
        self.write("specs/001-demo/tasks.md", TASKS.replace("[ ] T002", "[X] T002"))
        self.use(self.main)
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "pytest"},
                   "tool_response": {"stdout": "5 passed in 0.1s"}, "cwd": nested})
        self.assertEqual(self.status(), before)
        self.use(self.tree)
        self.assertEqual([t["id"] for t in self.status()["tasks"] if t["done"]], ["T001", "T002"])
        self.assertEqual(self.status()["commands"]["test"]["status"], "pass")

    def test_events_from_elsewhere_stay_in_the_hooks_own_project(self):
        self.start_both()
        other = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        shutil.copytree(os.path.join(self.main, ".specify"), os.path.join(other, ".specify"))
        for cwd in (self.main, other, os.path.join(self.main, "gone"), None):
            with self.subTest(cwd=cwd):
                self.hook({"hook_event_name": "Stop", "session_id": str(cwd), "cwd": cwd})
                self.assertEqual(self.status()["last_event"]["event"], "Stop")
                self.assertIn(str(cwd), json.loads(self.read(".specify/progress/data/state.json"))["session_ids"])

    def test_an_event_that_reaches_both_hooks_counts_once(self):
        self.start_both()
        events = [{"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": "a", "session_id": "s",
                   "tool_input": {"command": "pytest"}, "tool_response": "5 passed in 0.1s", "cwd": self.tree},
                  {"hook_event_name": "Stop", "session_id": "s", "cwd": self.tree}]
        for event in events:
            for root in (self.main, self.tree):
                self.use(root)
                self.hook(event)
        d = self.status()
        self.assertEqual(d["tool_counts"], {"Bash": 1})
        self.assertEqual(sum(e["type"] == "stop" for e in d["events"]), 1)

    def test_start_in_a_worktree_says_when_the_main_checkout_is_not_ready(self):
        self.use(self.tree)
        self.assertIn("main checkout", self.cli("start"))
        self.use(self.main)
        self.assertNotIn("main checkout", self.start_both())
        self.write(".specify/progress/launch.py", "# an older launcher")
        self.use(self.tree)
        self.assertIn("main checkout", self.cli("start"))


    def test_the_served_page_follows_the_checkout_with_the_latest_activity(self):
        self.start_both()
        base = self.serve()
        main = os.path.basename(self.main)
        for n, (root, name) in enumerate(((self.tree, "feature one"), (self.main, main), (self.tree, "feature one"))):
            self.hook({"hook_event_name": "Stop", "session_id": str(n), "cwd": root})
            s = self.get(base + "/data/status.js?t=1")
            self.assertIn(f"SPECKIT_CHECKOUT = {json.dumps(name)}".lower(), s.lower())
        self.use(self.tree)
        self.assertIn("Already running", self.cli("serve"))
        self.assertIn(f"Dashboard: {base}", self.cli("link"))

    def test_the_server_runs_from_the_main_checkout(self):
        self.use(self.tree)
        server = re.search(r"^SERVER \d+ (.+)$", self.start_and_open(), re.M).group(1)
        self.assertTrue(os.path.samefile(server, os.path.join(self.main, os.path.relpath(self.script(), self.tree))))


class OpenTests(ProjectCase):
    def test_start_serves_and_opens_the_page(self):
        url = "http://localhost:" + self.env["SPECKIT_PROGRESS_PORT"]
        out = self.start_and_open()
        self.assertIn(f"OPENED {url}", out)
        self.assertIn("SERVER", out)
        self.assertNotIn("NOT SERVED", out)
        self.assertIn("SPECKIT_STATUS", self.get(url + "/"))  # it outlives the command
        again = self.start_and_open()
        self.assertIn(f"OPENED {url}", again)
        self.assertNotIn("SERVER", again)

    def test_a_port_used_by_another_program_opens_nothing(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            self.env["SPECKIT_PROGRESS_PORT"] = str(s.getsockname()[1])
            out = self.start_and_open()
        self.assertNotIn("OPENED", out)
        self.assertIn("NOT SERVED", out)


class ServeTests(ProjectCase):
    def test_one_server_per_port_and_nothing_but_the_page(self):
        self.assertIn("NOT SERVED", self.cli("start"))
        base = self.serve()
        self.assertIn("SPECKIT_STATUS", self.get(base + "/"))
        self.assertIn("Already running", self.cli("serve"))
        for path in ("/launch.py", "/data/events.jsonl", "/../feature.json"):
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError):
                self.get(base + path)

    def test_a_port_used_by_another_program_is_reported(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            self.env["SPECKIT_PROGRESS_PORT"] = str(s.getsockname()[1])
            r = subprocess.run([sys.executable, self.script(), "serve"], cwd=self.root, env=self.env, capture_output=True,
                               encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("another program", r.stderr)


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

    def test_a_build_fails_on_an_error_line_not_on_the_word(self):
        self.assertEqual(self.hook.summarise("build", "0 errors, no error found\nbuilt in 2.1s", False, 0), ("pass", "built"))
        self.assertEqual(self.hook.summarise("build", "catch (error) {\ndist/sw.js", False, 0)[0], "pass")
        self.assertEqual(self.hook.summarise("build", "ok\nerror: no such file", False, 0)[0], "fail")


if __name__ == "__main__":
    unittest.main()
