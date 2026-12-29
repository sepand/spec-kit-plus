"""Tests for the plus-mutation-check extension. Run: python -m unittest discover tests

StrykerJS is replaced by a small Python program that writes the same report, so these tests need no node_modules.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extensions", "plus-mutation-check", "scripts")
# Reads fake.json from the package it runs in: {"mutants": {file: [...]}, "do": what to do instead of reporting}.
FAKE = '''
import json, os, subprocess, sys, time
with open(os.environ["MUTATION_CHECK_SETTINGS"], encoding="utf-8") as f:
    settings = json.load(f)
with open("fake.json", encoding="utf-8") as f:
    fake = json.load(f)
with open("asked.json", "w", encoding="utf-8") as f:
    json.dump(settings["mutate"], f)
os.makedirs(os.path.join(settings["temp"], "sandbox-1"))
if fake.get("do") == "hang":  # with a child, as a real tool has test runners
    subprocess.Popen([sys.executable, "-c", "import time\\nwhile True: open('beat', 'a').write('x'); time.sleep(0.05)"])
    time.sleep(60)
if fake.get("do") == "empty":
    sys.exit("ConfigError: No tests were executed. Stryker will exit prematurely.")
if fake.get("do") == "fail":
    sys.exit("One or more tests failed in the initial test run")
if fake.get("do") == "miss":
    print(f'WARN Glob pattern "{settings["mutate"][0]}" did not result in any files.')
with open(settings["report"], "w", encoding="utf-8") as f:
    json.dump({"files": {k: {"mutants": v} for k, v in fake["mutants"].items()},
               "testFiles": {"a.test.js": {"tests": [{"id": "7", "name": "is 10% from 100"}]}}}, f)
'''
CODE = "export function rate(total) {\n  return total >= 100 ? 0.1 : 0;\n}\n"
MUTANT = {"mutatorName": "EqualityOperator", "replacement": "total > 100", "status": "Survived",
          "location": {"start": {"line": 2, "column": 10}, "end": {"line": 2, "column": 22}}}
OTHER = {"mutatorName": "ConditionalExpression", "replacement": "true", "status": "NoCoverage",
         "location": {"start": {"line": 2, "column": 10}, "end": {"line": 2, "column": 22}}}
FEATURE = '{"feature_directory": "specs/001-rate"}'
KILLED = dict(MUTANT, status="Killed", killedBy=["7"])


class ProjectCase(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="mutation check "))
        self.addCleanup(self.clean)
        self.git("init", "-q", "-b", "main")
        self.write(".gitignore", "node_modules/\nfake.json\nasked.json\n")
        self.write("src/old.js", "a();\nb();\nc();\n")
        self.write("specs/001-rate/plan.md", "x\n")
        self.write(".specify/feature.json", FEATURE)
        self.set_up_tool("")
        self.base = self.commit()
        self.watch(self.base)

    def clean(self):
        def writable(func, path, _):  # git marks its objects read-only on Windows
            os.chmod(path, 0o700)
            func(path)
        shutil.rmtree(self.root, onerror=writable)

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false", *args],
                              cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.root, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def set_up_tool(self, folder):
        self.write(folder + "stryker.config.json", "{}")
        self.write(folder + "node_modules/@stryker-mutator/core/bin/stryker.js", FAKE)

    def watch(self, base, feature="specs/001-rate"):
        self.write(".specify/quality-bar/state.json", json.dumps({"armed": True, "feature": feature, "base": base}))
        self.write(".specify/quality-bar/.gitignore", "*\n")

    def fake(self, *mutants, folder="", file="src/rate.js", **more):
        self.write(folder + "fake.json", json.dumps({"mutants": {file: mutants}, **more}))

    def asked(self, folder=""):
        return json.loads(self.read(folder + "asked.json"))

    def run_(self, *args, code=None):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "mutants.py"), *args], cwd=self.root, capture_output=True,
                           encoding="utf-8", env=dict(os.environ, MUTATION_CHECK_ROOT=self.root, MUTATION_CHECK_NODE=sys.executable))
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def doc(self):
        return self.read("specs/001-rate/tdd/mutation.md")


class ScopeTests(ProjectCase):
    def test_asks_only_for_changed_product_lines_committed_or_not(self):
        self.fake()
        self.write("src/rate.js", CODE)
        self.commit()  # the TDD loop commits as it goes
        self.write("src/old.js", "a();\nB();\nc();\nd();\n")
        self.write("app/[id]/page.tsx", "x();\n")
        for name in ("src/rate.test.js", "tests/helper.js", "vite.config.ts", "src/types.d.ts", ".husky/x.js", "README.md"):
            self.write(name, "x();\n")
        self.run_("run", code=0)
        self.assertEqual(sorted(self.asked()), ["app/[[]id[]]/page.tsx:1-1", "src/old.js:2-2", "src/old.js:4-4", "src/rate.js:1-3"])

    def test_removed_lines_and_the_users_git_settings(self):
        self.git("config", "diff.noprefix", "true")
        self.write("src/old.js", "a();\nc();\nd();\n")  # b() is gone, d() is new
        self.fake()
        self.run_("run", code=0)
        self.assertEqual(self.asked(), ["src/old.js:3-3"])

    def test_a_project_inside_a_larger_repository(self):
        top, inner = self.root, os.path.join(self.root, "inner")
        self.root = inner
        self.write("src/old.js", "a();\n")
        self.write(".specify/feature.json", FEATURE)
        self.set_up_tool("")
        base = self.commit()
        self.watch(base)
        self.write("src/old.js", "a();\nb();\n")
        self.fake()
        self.run_("run", code=0)
        self.assertEqual(self.asked(), ["src/old.js:2-2"])
        self.root = top

    def test_ignored_files_and_a_named_base(self):
        self.write("src/gen/a.js", "x();\n")
        self.write("src/rate.js", CODE)
        self.write(".specify/memory/mutation-check.json", '{"ignore": ["src/gen/*"]}')
        self.fake()
        second = self.commit()
        self.run_("run", code=0)
        self.assertEqual(self.asked(), ["src/rate.js:1-3"])
        self.assertIn("nothing to measure", self.run_("run", "--base", second, code=0))
        self.assertIn("no commit called nope", self.run_("run", "--base", "nope", code=2))

    def test_starting_commit_without_the_quality_bar(self):
        shutil.rmtree(os.path.join(self.root, ".specify", "quality-bar"))
        self.fake()
        self.assertIn("starting commit is unknown", self.run_("run", code=2))  # and never a silent "HEAD"
        self.write("specs/001-rate/spec.md", "x\n")
        self.commit()
        self.write("src/rate.js", CODE)
        self.commit()
        out = self.run_("run", code=0)
        self.assertIn(f"since {self.base[:8]}, just before this feature's spec", out)
        self.git("checkout", "-qb", "feature")
        self.write("src/more.js", CODE)
        self.commit()
        self.assertIn("where this work left main", self.run_("run", code=0))
        self.assertEqual(self.asked(), ["src/more.js:1-3"])

    def test_a_starting_commit_of_other_work_is_not_used(self):
        self.write("src/rate.js", CODE)
        self.commit()
        self.fake()
        self.watch(self.git("commit-tree", "-m", "x", "HEAD^{tree}"))  # not part of this history, as after a rebase
        self.assertIn("starting commit is unknown", self.run_("run", code=2))
        self.watch(self.base, feature="specs/000-before")
        self.assertIn("starting commit is unknown", self.run_("run", code=2))


class SurvivorTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.write("src/rate.js", CODE)

    def test_a_survivor_is_open_until_a_test_catches_it(self):
        self.fake(MUTANT, dict(KILLED, replacement="total < 100"))
        out = self.run_("run", code=1)
        self.assertIn("M1 src/rate.js:2 [EqualityOperator] total >= 100 became total > 100", out)
        self.assertIn("Caught by the tests as they were: 1", out)
        self.assertIn("| OPEN |", self.doc())
        self.fake(KILLED)
        self.assertIn('M1: caught in round 1 by "is 10% from 100"', self.run_("again", code=0))
        self.assertIn("M1 was already caught", self.run_("sort", "M1", "bug", "x", code=2))
        self.assertEqual(self.asked(), ["src/rate.js:2:9-2:21"])
        self.assertIn("no open survivors", self.doc())
        self.assertIn("| Caught after a test was added or made stronger | 1 |", self.doc())

    def test_a_settled_survivor_is_not_open_but_stays_in_the_report(self):
        self.fake(MUTANT)
        self.run_("run", code=1)
        self.assertIn("use: sort", self.run_("sort", "M1", "equivalent", code=2))  # a reason is required
        self.assertIn("use: sort", self.run_("sort", "M1", "boring", "x", code=2))
        self.assertIn("no survivor M9", self.run_("sort", "M9", "bug", "x", code=2))
        self.run_("sort", "M1", "not-in-spec", "no limit | is named", code=0)
        self.assertIn("not-in-spec (the spec does not ask for this): no limit \\| is named", self.doc())
        self.assertIn("no open survivors", self.run_("status", code=0))
        self.write(".specify/feature.json", '{"feature_directory": "specs/002-next"}')
        self.assertIn("not for the current feature", self.run_("status", code=2))

    def test_changed_product_code_does_not_count_as_caught(self):
        self.fake(MUTANT)
        self.run_("run", code=1)
        self.write("src/rate.js", CODE.replace("100", "50"))
        self.fake(KILLED)
        self.assertIn("src/rate.js changed since the mutants were made", self.run_("again", code=2))
        self.assertIn("| OPEN |", self.doc())

    def test_a_test_that_fails_on_the_real_code_uses_no_round(self):
        self.fake(MUTANT)
        self.run_("run", code=1)
        self.fake(do="fail")
        self.assertIn("it fails on the real code", self.run_("again", code=2))
        self.fake(MUTANT)
        self.assertIn("Rounds used: 1 of 2", self.run_("again", code=1))
        self.run_("again", code=1)
        self.assertIn("all 2 rounds are used", self.run_("again", code=2))

    def test_shows_one_for_each_line_first_and_counts_the_rest(self):
        self.write(".specify/memory/mutation-check.json", '{"max_shown": 2}')
        third = {"start": {"line": 3, "column": 1}, "end": {"line": 3, "column": 2}}
        self.fake(MUTANT, OTHER, dict(OTHER, location=third))
        out = self.run_("run", code=1)
        self.assertIn("M1 src/rate.js:2", out)
        self.assertIn("M2 src/rate.js:3 [ConditionalExpression] } became true (no test runs this code)", out)
        self.assertIn("1 more open survivor(s) are not listed", out)
        self.assertIn("Open and not listed: src/rate.js (1).", self.doc())
        self.assertIn("Still open | 3", self.doc())

    def test_never_shows_the_contents_of_a_string(self):
        self.write("src/rate.js", "x();\nconst key = `a` + 'hunter2';\n")
        self.fake(dict(MUTANT, location={"start": {"line": 2, "column": 1}, "end": {"line": 2, "column": 30}}))
        self.assertNotIn("hunter2", self.run_("run", code=1) + self.doc() + self.read(".specify/mutation-check/state.json"))


class NotMeasuredTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.write("src/rate.js", CODE)
        self.fake(KILLED)

    def refused(self, expected):
        out = self.run_("run", code=2)
        self.assertIn(expected, out)
        self.assertIn("This is not a pass", out)
        self.assertNotIn("no open survivors.", out)
        self.assertIn("## Not measured", self.doc())

    def test_without_the_tool(self):
        os.remove(os.path.join(self.root, "stryker.config.json"))
        self.refused("StrykerJS is not set up here")

    def test_time_runs_out(self):
        self.write(".specify/memory/mutation-check.json", '{"max_seconds": 1}')
        self.fake(do="hang")
        began = time.monotonic()
        self.refused("time ran out")
        self.assertLess(time.monotonic() - began, 20)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".stryker-tmp-mutation-check")))  # no copies left behind
        beats = self.read("beat")
        time.sleep(0.5)
        self.assertEqual(self.read("beat"), beats)  # its children were stopped too

    def test_the_tool_stops_or_does_not_know_the_file(self):
        self.run_("run", code=0)
        self.fake(do="fail")
        self.refused("stopped without a result")  # and the report of the run before is not used
        self.fake(do="empty")
        self.refused("no test runs any of the changed files")
        self.fake(do="miss")
        self.refused("src/rate.js: StrykerJS did not find this file")

    def test_every_mutant_breaks_the_build(self):
        self.fake(dict(MUTANT, status="CompileError"))
        self.refused("every mutant broke the build")

    def test_part_of_the_change_in_another_language(self):
        self.write("api/main.py", "x = 1\n")
        out = self.run_("run", code=2)
        self.assertIn("no open survivors, and PART OF THE CHANGE WAS NOT MEASURED", out)
        self.assertIn("api/main.py: only JavaScript and TypeScript", out)

    def test_hidden_mutants_are_counted(self):
        self.fake(KILLED, dict(MUTANT, status="Ignored"))
        self.assertIn("Hidden by a disable comment or the project's settings: 1", self.run_("run", code=0))

    def test_a_folder_without_git_and_broken_limits(self):
        self.write(".specify/memory/mutation-check.json", '{"max_rounds": 0}')
        self.assertIn("max_rounds must be a number of 1 or more", self.run_("run", code=2))
        self.write(".specify/memory/mutation-check.json", "{ nope")
        self.assertIn("not valid JSON", self.run_("run", code=2))
        os.remove(os.path.join(self.root, ".specify", "memory", "mutation-check.json"))
        os.rename(os.path.join(self.root, ".git"), os.path.join(self.root, "not-git"))
        self.refused("not a git repository")
        os.rename(os.path.join(self.root, "not-git"), os.path.join(self.root, ".git"))


class PackageTests(ProjectCase):
    def test_each_package_uses_its_own_settings(self):
        self.set_up_tool("web/")
        self.write("web/src/rate.js", CODE)
        self.write("src/rate.js", CODE)
        self.fake(KILLED)
        self.fake(MUTANT, folder="web/")
        self.assertIn("M1 web/src/rate.js:2", self.run_("run", code=1))
        self.assertEqual((self.asked(), self.asked("web/")), (["src/rate.js:1-3"], ["src/rate.js:1-3"]))
        self.assertIn("Mutants tried | 2", self.doc())

    def test_the_result_is_kept_out_of_git_except_the_report(self):
        self.write("src/rate.js", CODE)
        self.fake(MUTANT)
        self.run_("run", code=1)
        self.git("add", "-A")
        files = self.git("ls-files").splitlines()
        self.assertIn("specs/001-rate/tdd/mutation.md", files)
        self.assertFalse([f for f in files if f.startswith(".specify/mutation-check")])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class SettingsTests(ProjectCase):
    def test_keeps_the_projects_settings_except_those_that_hide_a_result(self):
        own = {"testRunner": "vitest", "mutate": ["src/**/*.js", "!src/gen.js"], "inPlace": True, "incremental": True, "allowEmpty": True,
               "reporters": ["dashboard"], "thresholds": {"high": 90, "break": 80}}
        self.write("a.json", json.dumps(own))
        self.write("b.mjs", "export default " + json.dumps(own))
        for name in ("a.json", "b.mjs"):
            self.write("settings.json", json.dumps({"config": os.path.join(self.root, name), "report": "r.json", "temp": "t",
                                                    "mutate": ["src/a.js:1-2"]}))
            self.write("print.mjs", "import { pathToFileURL } from 'node:url';\n"
                       "console.log(JSON.stringify((await import(pathToFileURL(process.argv[2]).href)).default));\n")
            r = subprocess.run([shutil.which("node"), "print.mjs", os.path.join(SCRIPTS, "stryker.config.mjs")], cwd=self.root,
                               env=dict(os.environ, MUTATION_CHECK_SETTINGS=os.path.join(self.root, "settings.json")),
                               capture_output=True, encoding="utf-8")
            used = json.loads(r.stdout or self.fail(r.stderr))
            self.assertEqual((used["testRunner"], used["mutate"]), ("vitest", ["src/a.js:1-2", "!src/gen.js"]))
            self.assertEqual((used["inPlace"], used["incremental"], used["reporters"]), (False, False, ["json"]))
            self.assertEqual(used["thresholds"], {"high": 90, "break": None})
            self.assertFalse(used["allowEmpty"])


if __name__ == "__main__":
    unittest.main()
