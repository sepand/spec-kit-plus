#!/usr/bin/env python3
"""plus-mutation-check: make small faults in the changed lines and see whether a test notices.

Usage: python .specify/extensions/plus-mutation-check/scripts/mutants.py <command>

  run [--base <commit>]        mutate the lines changed since the implement run started
  again                        try the open survivors once more, after tests were added
  sort <ID> <kind> <reason>    settle a survivor that needs no test; kind: equivalent, not-in-spec or bug
  status                       show the last result

Exit codes: 0 no open survivors, 1 open survivors, 2 something was not measured, or an error.
Every command that changes the result also writes tdd/mutation.md in the feature folder.
Limits can be changed in .specify/memory/mutation-check.json. It uses the project's own StrykerJS and installs nothing.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import date

DEFAULTS = {"max_seconds": 300, "max_shown": 7, "max_rounds": 2, "ignore": []}
KINDS = {"equivalent": "no visible difference", "not-in-spec": "the spec does not ask for this", "bug": "a real bug"}
CAN_MUTATE = re.compile(r"\.[cm]?[jt]sx?$")
OTHER_CODE = re.compile(r"\.(py|cs|java|kt|go|rs|rb|php|swift|scala|ex|exs|dart|c|cc|cpp|h|hpp|vue|svelte|astro)$")
# Not product code: tests and their helpers, settings, type declarations, hidden folders, Spec Kit's own files.
SKIP = re.compile(
    r"(^|/)(tests?|specs?|e2e|cypress|__\w+__|fixtures?|mocks?|node_modules)/|[._-](test|spec|stories|e2e|cy)s?\."
    r"|(^|/)test_|\.config\.[cm]?[jt]s$|\.d\.[cm]?ts$|(^|/)\.|Tests?\.(cs|java|kt)$")
SETTINGS_NAMES = [f"{dot}stryker.{mid}.{ext}" for dot in ("", ".") for mid in ("conf", "config")
                  for ext in ("json", "js", "mjs", "cjs")]
TEMP = ".stryker-tmp-mutation-check"
CAUGHT, MISSED = ("Killed", "Timeout"), ("Survived", "NoCoverage")


class Problem(Exception):
    """A reason why nothing could be measured."""


def find_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while os.path.basename(d) != ".specify":
        parent = os.path.dirname(d)
        if parent == d:
            raise Problem("this script is not inside a .specify folder; install the extension first")
        d = parent
    return os.path.dirname(d)


ROOT = os.environ.get("MUTATION_CHECK_ROOT") or find_root()
HOME = os.path.join(ROOT, ".specify", "mutation-check")
STATE = os.path.join(HOME, "state.json")


def read_json(*rel):
    try:
        with open(os.path.join(ROOT, *rel), encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def load_limits():
    path = os.path.join(ROOT, ".specify", "memory", "mutation-check.json")
    own = read_json(path)
    if not own and os.path.exists(path):
        raise Problem(".specify/memory/mutation-check.json is empty or not valid JSON")
    if not isinstance(own, dict):
        raise Problem(".specify/memory/mutation-check.json must hold an object")
    limits = {**DEFAULTS, **own}
    for key in ("max_seconds", "max_shown", "max_rounds"):
        if type(limits[key]) not in (int, float) or limits[key] < 1:
            raise Problem(f"mutation-check.json: {key} must be a number of 1 or more")
    if not isinstance(limits["ignore"], list):
        raise Problem("mutation-check.json: ignore must be a list")
    return limits


# ---------------------------------------------------------------- the change


def git(*args, ok=(0,), stdin=None):
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, input=stdin, capture_output=True)
    except OSError:
        raise Problem("git was not found")
    if r.returncode not in ok:
        raise Problem(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout.decode("utf-8", "replace")


def commit(ref):
    return git("rev-parse", "--verify", "-q", ref + "^{commit}", ok=(0, 1, 128)).strip()


def feature():
    return read_json(".specify", "feature.json").get("feature_directory")


def quality_bar_base(empty):
    """The commit where plus-quality-bar started watching this feature, if it did."""
    state = read_json(".specify", "quality-bar", "state.json")
    base = state.get("base")
    if not base or state.get("feature") != feature() or not (feature() or state.get("armed")):
        return None
    if base == empty:
        return base
    # After a rebase or a switch of branch, the old starting point says nothing about this work.
    r = subprocess.run(["git", "merge-base", "--is-ancestor", base, "HEAD"], cwd=ROOT, capture_output=True)
    return base if r.returncode == 0 else None


def find_base(wanted):
    """Return (commit, how it was chosen). Never fall back to HEAD: the TDD loop commits as it goes."""
    empty = git("hash-object", "-t", "tree", "--stdin", stdin=b"").strip()
    if wanted:
        if not commit(wanted):
            raise Problem(f"there is no commit called {wanted}")
        return commit(wanted), "the commit you named"
    base = quality_bar_base(empty)
    if base:
        return base, "where the quality bar started watching"
    if not commit("HEAD"):
        return empty, "nothing was committed yet"
    main = git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", ok=(0, 1)).strip()
    main = main or next((b for b in ("main", "master") if commit("refs/heads/" + b)), "")
    branch = git("symbolic-ref", "-q", "--short", "HEAD", ok=(0, 1)).strip()
    if main and main.split("/", 1)[-1] != branch:
        fork = git("merge-base", main, "HEAD", ok=(0, 1)).strip()
        if fork:
            return fork, f"where this work left {main}"
    if feature():
        added = git("log", "--diff-filter=A", "--format=%H", "--", os.path.join(ROOT, feature(), "spec.md"), ok=(0, 128)).split()
        if added:
            return commit(added[-1] + "~1") or empty, "just before this feature's spec was added"
    raise Problem("the starting commit is unknown. Name it: run --base <commit>")


def changed_lines(base):
    """Return {file: [[first, last], ...]} for lines that are new since base, committed or not."""
    text = git("diff", "--no-color", "--no-ext-diff", "--unified=0", "-M", "--relative", "--src-prefix=a/", "--dst-prefix=b/",
               base, "--")
    out, path, header = {}, None, False
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            path, header = None, True
        elif header and line.startswith("+++ "):
            name = line[4:].rstrip("\t").strip('"')
            path = None if name == "/dev/null" else name[2:]
        elif line.startswith("@@"):
            header = False
            m = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
            first, count = int(m.group(1)), int(m.group(2) or 1)
            if path and count:
                out.setdefault(path, []).append([first, first + count - 1])
    for path in git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
        if path and (CAN_MUTATE.search(path) or OTHER_CODE.search(path)):
            with open(os.path.join(ROOT, path), "rb") as f:
                count = len(f.read().splitlines())
            if count:
                out[path] = [[1, count]]
    return out


# ------------------------------------------------------------------ StrykerJS


def parents(path):
    while path:
        path = os.path.dirname(path)
        yield path


def find_stryker(path):
    """Return (folder, settings file, program) for a changed file, looking upwards from it. None if not set up."""
    for folder in parents(path):
        for name in SETTINGS_NAMES:
            if os.path.isfile(os.path.join(ROOT, folder, name)):
                for up in parents(os.path.join(ROOT, folder, "x")):
                    program = os.path.join(up, "node_modules", "@stryker-mutator", "core", "bin", "stryker.js")
                    if os.path.isfile(program):
                        return folder, os.path.join(ROOT, folder, name), program
                    if up == os.path.dirname(up):
                        break
                return None
    return None


def literal(path):
    """Escape a file name such as app/[id]/page.tsx. A backslash would not survive on Windows."""
    return re.sub(r"[][{}*?()]", lambda m: f"[{m.group()}]", path)


def run_program(args, folder, seconds, env):
    """Return (exit code or None if it timed out, output)."""
    with tempfile.TemporaryFile() as out:
        flags = {} if os.name == "nt" else {"start_new_session": True}
        p = subprocess.Popen(args, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **flags)
        try:
            code = p.wait(timeout=max(seconds, 1))
        except subprocess.TimeoutExpired:
            code = None  # stop the whole tree: the test runners outlive their parent
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            else:
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        out.seek(0)
        return code, re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", out.read().decode("utf-8", "replace"))


def stryker(folder, config, program, patterns, seconds):
    """Mutate {file: [pattern, ...]} in one package. Return (mutants, reasons why something was not measured)."""
    # Run node itself: npx is a .cmd file on Windows, and it can download things.
    node = os.environ.get("MUTATION_CHECK_NODE") or shutil.which("node")
    if not node:
        raise Problem("node was not found")
    cwd = os.path.join(ROOT, folder)
    report, settings = os.path.join(HOME, "report.json"), os.path.join(HOME, "settings.json")
    if os.path.exists(report):
        os.remove(report)  # an old report must not count as a new one
    write(settings, json.dumps({"config": config, "report": report, "temp": TEMP,
                                "mutate": [p for ps in patterns.values() for p in ps]}, indent=1))
    try:
        code, output = run_program([node, program, "run", os.path.join(os.path.dirname(os.path.abspath(__file__)), "stryker.config.mjs")],
                                   cwd, seconds, dict(os.environ, MUTATION_CHECK_SETTINGS=settings, NO_COLOR="1"))
    finally:
        shutil.rmtree(os.path.join(cwd, TEMP), ignore_errors=True)
    where = folder or "the project"
    if code is None:
        return [], [f"{where}: time ran out"]
    result = read_json(report)
    if not result:
        if "No tests were executed" in output:
            return [], [f"{where}: no test runs any of the changed files"]
        # Shown here only: tool output can hold local paths, which do not belong in mutation.md.
        lines = [x.rstrip() for x in re.split(r"(?m)^file:.*$", output)[0].splitlines() if x.strip()]  # without the stack
        print("\n".join(lines[-15:])[-2000:])
        return [], [f"{where}: StrykerJS stopped without a result"]
    tests = {t["id"]: t["name"] for f in result.get("testFiles", {}).values() for t in f.get("tests", [])}
    missing = [path for path, ps in patterns.items() if f'"{ps[0]}" did not result in any files' in output]
    found = []
    for name, entry in result["files"].items():
        path = os.path.normpath(os.path.join(folder, name)).replace("\\", "/")
        for m in entry["mutants"]:
            a, b = m["location"]["start"], m["location"]["end"]
            by = [tests.get(t, t) for t in m.get("killedBy") or []]
            found.append({"file": path, "at": [a["line"], a["column"], b["line"], b["column"]], "mutator": m["mutatorName"],
                          "to": m.get("replacement") or "", "status": m["status"], "by": by[0] if by else ""})
    return found, [f"{path}: StrykerJS did not find this file" for path in missing]


def measure(targets, limits):
    """Mutate {file: [range, ...]}. Return (mutants, reasons why something was not measured)."""
    groups, mutants, gaps, unset = {}, [], [], []
    for path, ranges in sorted(targets.items()):
        found = find_stryker(path)
        if not found:
            unset.append(path)
            continue
        inside = os.path.relpath(path, found[0] or ".").replace("\\", "/")
        groups.setdefault(found, {})[path] = [f"{literal(inside)}:{r}" for r in ranges]
    if unset:
        gaps.append(f"{names(unset)}: StrykerJS is not set up here. It needs the packages and a stryker.config.json")
    end = time.monotonic() + limits["max_seconds"]
    for (folder, config, program), patterns in groups.items():
        left = end - time.monotonic()
        if left <= 0:
            gaps.append(f"{folder or 'the project'}: time ran out")
            continue
        found, why = stryker(folder, config, program, patterns, left)
        mutants += found
        gaps += why
    return mutants, gaps


# ----------------------------------------------------------------- the result


def names(paths):
    return ", ".join(paths[:5]) + (f" and {len(paths) - 5} more" if len(paths) > 5 else "")


def digest(path):
    try:
        with open(os.path.join(ROOT, path), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ""


def short(text):
    """One line of code, without the contents of strings: they can hold a secret."""
    text = re.sub(r"(['\"`])(?:\\.|(?!\1).)+\1", r"\1...\1", " ".join(text.split()))
    return text if len(text) <= 60 else text[:57] + "..."


def original(m):
    with open(os.path.join(ROOT, m["file"]), encoding="utf-8", errors="replace", newline="") as f:
        lines = re.split(r"\r\n|\n|\r", f.read())[m["at"][0] - 1:m["at"][2]]
    lines[-1] = lines[-1][:m["at"][3] - 1]
    lines[0] = lines[0][m["at"][1] - 1:]
    return short("\n".join(lines))


def is_open(m):
    return m["status"] in MISSED and not m.get("kind")


def save(state):
    write(os.path.join(HOME, ".gitignore"), "# Generated by the plus-mutation-check extension: this machine's last run.\n*\n")
    write(STATE, json.dumps(state, indent=1))
    folder = os.path.join(ROOT, state["feature"]) if state["feature"] else ""
    if folder and os.path.isdir(folder):
        write(os.path.join(folder, "tdd", "mutation.md"), markdown(state))
        return
    print("NOTE: no feature folder is set, so tdd/mutation.md was not written.")


def choose(state, limits):
    """Pick the survivors to work on now: at most one for each line first, then the rest."""
    waiting, seen, first, rest = [m for m in state["survivors"] if is_open(m)], set(), [], []
    for m in waiting:
        line = (m["file"], m["at"][0])
        (rest if line in seen else first).append(m)
        seen.add(line)
    chosen = (first + rest)[:int(limits["max_shown"])]
    for m in chosen:
        if not m.get("id"):
            state["ids"] += 1
            m["id"] = f"M{state['ids']}"
    return chosen


def scope(state):
    if not state["base"]:
        return "No lines were compared."
    return f"Lines changed since {state['base'][:8]}, {state['how']}."


def result(state):
    counts, waiting = state["counts"], sum(map(is_open, state["survivors"]))
    if not counts["tried"]:
        return "NOT MEASURED" if state["gaps"] else "nothing to measure"
    text = f"{waiting} open survivor(s)" if waiting else "no open survivors"
    return text + (", and PART OF THE CHANGE WAS NOT MEASURED" if state["gaps"] else "")


def exit_code(state):
    return 1 if any(map(is_open, state["survivors"])) else 2 if state["gaps"] else 0


def ending(m):
    if m["status"] in CAUGHT:
        by = f"by \"{m['by']}\"" if m["by"] else "because the tests ran out of time" if m["status"] == "Timeout" else "by a test"
        return f"caught in round {m['round']} {by}"
    if m.get("kind"):
        return f"{m['kind']} ({KINDS[m['kind']]}): {m['reason']}"
    return "OPEN" + (": no test runs this code" if m["status"] == "NoCoverage" else "")


def described(m, mark=""):
    return " became ".join(f"{mark}{x}{mark}" if x and not (mark and mark in x) else x or "nothing" for x in (m["from"], short(m["to"])))


def facts(state):
    c, survivors = state["counts"], state["survivors"]
    rows = [("Mutants tried", c["tried"]), ("Caught by the tests as they were", c["caught"]),
            ("Caught after a test was added or made stronger", sum(m["status"] in CAUGHT for m in survivors))]
    rows += [(f"Settled: {KINDS[k]}", sum(m.get("kind") == k for m in survivors)) for k in KINDS]
    rows.append(("Still open", sum(map(is_open, survivors))))
    rows.append(("Hidden by a disable comment or the project's settings", c["ignored"]))
    rows.append(("Broke the build, so they show nothing", c["broken"]))
    return [r for r in rows if r[1] or r[0] in ("Mutants tried", "Still open")]


def markdown(state):
    def cell(text):
        return str(text).replace("|", "\\|").replace("\n", " ")
    out = [f"# Mutation check: {os.path.basename(state['feature'].rstrip('/'))}", "",
           f"{state['date']}. {scope(state)}", "",
           f"**Result: {result(state)}.** This is not a score. A mutant is a small fault made on purpose: "
           "if the tests still pass, they would miss that fault.", ""]
    if state["counts"]["tried"]:
        out += ["| What | Count |", "|---|---|"] + [f"| {cell(a)} | {b} |" for a, b in facts(state)] + [""]
    listed = [m for m in state["survivors"] if m.get("id") or not is_open(m)]
    listed.sort(key=lambda m: int(m["id"][1:]) if m.get("id") else 10 ** 6)
    if listed:
        out += ["## Survivors of the first run", "", "| ID | Place | Change | End |", "|---|---|---|---|"]
        out += [f"| {m.get('id', '')} | {m['file']}:{m['at'][0]} | {cell(described(m, "`"))} | {cell(ending(m))} |" for m in listed] + [""]
    more = Counter(m["file"] for m in state["survivors"] if is_open(m) and not m.get("id"))
    if more:
        out += ["Open and not listed: " + ", ".join(f"{path} ({n})" for path, n in more.items()) + ".", ""]
    if state["gaps"]:
        out += ["## Not measured", ""] + [f"- {' '.join(g.split())}" for g in state["gaps"]] + [""]
    return "\n".join(out)


def show(state, limits, chosen):
    print(f"Mutation check: {result(state)}.")
    print(scope(state))
    if state["counts"]["tried"]:
        for name, n in facts(state):
            print(f"  {name}: {n}")
    for m in chosen:
        print(f"- {m['id']} {m['file']}:{m['at'][0]} [{m['mutator']}] {described(m)}"
              + (" (no test runs this code)" if m["status"] == "NoCoverage" else ""))
    hidden = sum(map(is_open, state["survivors"])) - len(chosen)
    if hidden:
        print(f"{hidden} more open survivor(s) are not listed. Say so in your report.")
    if chosen:
        print(f"Rounds used: {state['round']} of {int(limits['max_rounds'])}.")
    for g in state["gaps"]:
        print(f"NOT MEASURED: {g}. This is not a pass.")


# ------------------------------------------------------------------- commands


def fresh(base, how):
    return {"date": date.today().isoformat(), "feature": feature() or "", "base": base, "how": how, "round": 0, "ids": 0,
            "counts": dict.fromkeys(("tried", "caught", "ignored", "broken"), 0), "survivors": [], "gaps": [], "digests": {}}


def run(args):
    if args and (len(args) != 2 or args[0] != "--base"):
        raise Problem("use: run [--base <commit>]")
    limits = load_limits()
    state = fresh("", "")
    try:
        if git("rev-parse", "--is-inside-work-tree", ok=(0, 128)).strip() != "true":
            raise Problem("this folder is not a git repository, so the changed lines are unknown")
        state["base"], state["how"] = find_base(args[1] if args else None)
        targets, others = {}, []
        for path, blocks in changed_lines(state["base"]).items():
            if SKIP.search(path) or any(fnmatch.fnmatch(path, g) for g in limits["ignore"]):
                continue
            if CAN_MUTATE.search(path):
                targets[path] = [f"{a}-{b}" for a, b in blocks]
            elif OTHER_CODE.search(path):
                others.append(path)
        mutants, state["gaps"] = measure(targets, limits)
        if others:
            state["gaps"].append(f"{names(others)}: only JavaScript and TypeScript files are supported")
    except Problem as ex:
        state["gaps"].append(str(ex))
        mutants, targets = [], {}
    state["counts"] = {"tried": sum(m["status"] in CAUGHT + MISSED for m in mutants),
                       "caught": sum(m["status"] in CAUGHT for m in mutants),
                       "ignored": sum(m["status"] == "Ignored" for m in mutants),
                       "broken": sum(m["status"] in ("CompileError", "RuntimeError") for m in mutants)}
    if state["counts"]["broken"] and not state["counts"]["tried"]:
        state["gaps"].append("every mutant broke the build")
    state["survivors"] = [dict(m, **{"from": original(m)}) for m in mutants if m["status"] in MISSED]
    state["survivors"].sort(key=lambda m: (m["file"], m["at"]))
    state["digests"] = {m["file"]: digest(m["file"]) for m in state["survivors"]}
    chosen = choose(state, limits)
    save(state)
    show(state, limits, chosen)
    return exit_code(state)


def last():
    state = read_json(STATE)
    if not state:
        raise Problem("there is no result yet. The run command makes one")
    if state["feature"] != (feature() or ""):
        raise Problem(f"the last result is for {state['feature'] or 'no feature'}, not for the current feature. Start with run")
    return state


def key(m):
    return m["file"], tuple(m["at"]), m["mutator"], m["to"]


def again(args):
    state, limits = last(), load_limits()
    waiting = [m for m in state["survivors"] if is_open(m)]
    if not waiting:
        show(state, limits, [])
        return exit_code(state)
    if state["round"] >= limits["max_rounds"]:
        raise Problem(f"all {int(limits['max_rounds'])} rounds are used. Report what is still open")
    changed = sorted({m["file"] for m in waiting if digest(m["file"]) != state["digests"][m["file"]]})
    if changed:
        raise Problem(f"{names(changed)} changed since the mutants were made. A test must catch the mutant, not a change to the "
                      "code. If the code had to change, start with run")
    targets = {}
    for m in waiting:
        a, b, c, d = m["at"]  # the report counts columns from 1, the setting from 0
        where = targets.setdefault(m["file"], [])
        if f"{a}:{b - 1}-{c}:{d - 1}" not in where:
            where.append(f"{a}:{b - 1}-{c}:{d - 1}")
    mutants, gaps = measure(targets, limits)
    now = {key(m): m for m in mutants}
    if not any(key(m) in now for m in waiting):
        # Nothing was learned, so the round does not count and the last result stands.
        for g in gaps or ["StrykerJS did not make the same mutants again"]:
            print(f"NOT MEASURED: {g}. This is not a pass.")
        print("If a test failed in the initial run, it fails on the real code: fix the test, or sort the survivor as a bug.")
        return 2
    state["round"] += 1
    for m in waiting:
        if key(m) in now and now[key(m)]["status"] in CAUGHT:
            m.update(status=now[key(m)]["status"], by=now[key(m)]["by"], round=state["round"])
    state["gaps"] += [g for g in gaps if g not in state["gaps"]]
    chosen = choose(state, limits)
    save(state)
    show(state, limits, chosen)
    for m in state["survivors"]:
        if m.get("round") == state["round"]:
            print(f"{m.get('id') or m['file'] + ':' + str(m['at'][0])}: {ending(m)}")
    return exit_code(state)


def sort(args):
    state = last()
    if len(args) < 3 or args[1] not in KINDS:
        raise Problem(f"use: sort <ID> <{'|'.join(KINDS)}> <reason>")
    m = next((m for m in state["survivors"] if m.get("id") == args[0].upper()), None)
    if not m:
        raise Problem(f"there is no survivor {args[0]}")
    if m["status"] in CAUGHT:
        raise Problem(f"{m['id']} was already caught by a test")
    m.update(kind=args[1], reason=" ".join(" ".join(args[2:]).split()))
    save(state)
    print(f"{m['id']}: {ending(m)}")
    print(f"Mutation check: {result(state)}.")
    return 0


def status(args):
    state, limits = last(), load_limits()
    show(state, limits, [m for m in state["survivors"] if m.get("id") and is_open(m)])
    return exit_code(state)


COMMANDS = {f.__name__: f for f in (run, again, sort, status)}


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    command = COMMANDS.get(sys.argv[1].lower() if len(sys.argv) > 1 else "")
    if not command:
        print(__doc__)
        return 2
    try:
        return command(sys.argv[2:])
    except Problem as ex:
        sys.stderr.write(f"Mutation check stopped: {ex}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
